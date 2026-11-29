"""Emision, renovacion y revocacion transaccional de sesiones."""

import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.errores import ErrorAplicacion
from app.models import AuthPrincipal, Cliente, RefreshSession
from app.schemas.autenticacion import ClienteRegistrar
from app.security import (
    PERMISOS_INVENTARIO,
    Principal,
    crear_access_token,
    hash_password,
    hash_token,
    validar_configuracion_jwt,
    verify_password,
)

DURACION_REFRESH = timedelta(days=30)


@dataclass(frozen=True)
class TokensSesion:
    access_token: str
    refresh_token: str
    csrf_token: str
    expira_access: datetime


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _crear_sesion(
    session: Session,
    principal: Principal,
    token_version: int,
    *,
    family_id: str | None = None,
    mfa: bool,
) -> TokensSesion:
    familia = family_id or str(uuid.uuid4())
    access_token, expira_access = crear_access_token(principal, token_version, familia, mfa=mfa)
    refresh_token = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    session.add(
        RefreshSession(
            token_hash=hash_token(refresh_token),
            family_id=familia,
            principal_type=principal.tipo,
            principal_id=principal.id,
            token_version=token_version,
            permissions_json=json.dumps(sorted(principal.permisos)),
            expires_at=_ahora() + DURACION_REFRESH,
            csrf_hash=hash_token(csrf_token),
        )
    )
    return TokensSesion(access_token, refresh_token, csrf_token, expira_access)


def registrar_cliente(entrada: ClienteRegistrar) -> tuple[dict[str, object], TokensSesion]:
    from app.schemas.clientes import ClienteCrear
    from app.services.clientes import crear_cliente

    validar_configuracion_jwt()
    datos = ClienteCrear.model_validate(entrada.model_dump(exclude={"contrasena"}))
    clave_hash = hash_password(entrada.contrasena)
    cliente = crear_cliente(datos, contrasena_hash=clave_hash)
    tokens = iniciar_sesion_cliente(datos.rut, entrada.contrasena)
    return cliente, tokens


def iniciar_sesion_cliente(rut: str, password: str) -> TokensSesion:
    from app.services.clientes import _normalizar_rut

    rut_normalizado = _normalizar_rut(rut)
    with SessionLocal.begin() as session:
        cliente = session.scalar(
            select(Cliente).where(Cliente.rut == rut_normalizado).with_for_update()
        )
        if cliente is None or not verify_password(password, cliente.contrasena_hash):
            raise ErrorAplicacion(401, "INVALID_CREDENTIALS", "Credenciales incorrectas")
        estado = session.scalar(
            select(AuthPrincipal)
            .where(
                AuthPrincipal.tipo == "cliente",
                AuthPrincipal.principal_id == cliente.id,
            )
            .with_for_update()
        )
        if estado is None:
            raise ErrorAplicacion(401, "INVALID_CREDENTIALS", "Credenciales incorrectas")
        return _crear_sesion(
            session,
            Principal("cliente", cliente.id, frozenset()),
            estado.token_version,
            mfa=False,
        )


def emitir_sesion_personal_tras_mfa(
    personal_id: int,
    permisos: set[str] | frozenset[str],
) -> TokensSesion:
    """Emite una sesion de personal para llamar solo despues de validar MFA."""
    if personal_id <= 0 or not set(permisos).issubset(PERMISOS_INVENTARIO):
        raise ValueError("Identidad o permisos de personal invalidos")
    with SessionLocal.begin() as session:
        estado = session.scalar(
            select(AuthPrincipal).where(
                AuthPrincipal.tipo == "personal",
                AuthPrincipal.principal_id == personal_id,
            )
        )
        if estado is None:
            estado = AuthPrincipal(tipo="personal", principal_id=personal_id)
            session.add(estado)
            session.flush()
        return _crear_sesion(
            session,
            Principal("personal", personal_id, frozenset(permisos)),
            estado.token_version,
            mfa=True,
        )


def rotar_refresh(refresh_token: str) -> TokensSesion:
    ahora = _ahora()
    resultado: TokensSesion | None = None
    invalido = False
    with SessionLocal.begin() as session:
        registro = session.scalar(
            select(RefreshSession)
            .where(RefreshSession.token_hash == hash_token(refresh_token))
            .with_for_update()
        )
        if registro is None:
            invalido = True
        elif registro.used_at is not None or registro.revoked_at is not None:
            session.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.family_id == registro.family_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=ahora)
                .execution_options(synchronize_session=False)
            )
            invalido = True
        elif registro.expires_at <= ahora:
            registro.revoked_at = ahora
            invalido = True
        else:
            estado = session.scalar(
                select(AuthPrincipal)
                .where(
                    AuthPrincipal.tipo == registro.principal_type,
                    AuthPrincipal.principal_id == registro.principal_id,
                )
                .with_for_update()
            )
            if estado is None or estado.token_version != registro.token_version:
                registro.revoked_at = ahora
                invalido = True
            else:
                try:
                    permisos = frozenset(json.loads(registro.permissions_json))
                except (TypeError, ValueError):
                    permisos = frozenset()
                    invalido = True
                if not invalido:
                    reclamo = session.execute(
                        update(RefreshSession)
                        .where(
                            RefreshSession.id == registro.id,
                            RefreshSession.used_at.is_(None),
                            RefreshSession.revoked_at.is_(None),
                            RefreshSession.expires_at > ahora,
                        )
                        .values(used_at=ahora)
                        .execution_options(synchronize_session=False)
                    )
                    if reclamo.rowcount != 1:
                        session.execute(
                            update(RefreshSession)
                            .where(
                                RefreshSession.family_id == registro.family_id,
                                RefreshSession.revoked_at.is_(None),
                            )
                            .values(revoked_at=ahora)
                            .execution_options(synchronize_session=False)
                        )
                        invalido = True
                    else:
                        resultado = _crear_sesion(
                            session,
                            Principal(registro.principal_type, registro.principal_id, permisos),
                            estado.token_version,
                            family_id=registro.family_id,
                            mfa=registro.principal_type == "personal",
                        )
    if invalido or resultado is None:
        raise ErrorAplicacion(401, "INVALID_REFRESH_TOKEN", "El refresh token no es valido")
    return resultado


def validar_csrf(refresh_token: str, csrf_token: str) -> bool:
    with SessionLocal() as session:
        registro = session.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == hash_token(refresh_token))
        )
        return bool(
            registro is not None
            and registro.csrf_hash is not None
            and secrets.compare_digest(registro.csrf_hash, hash_token(csrf_token))
        )


def cerrar_sesion(refresh_token: str) -> None:
    ahora = _ahora()
    with SessionLocal.begin() as session:
        registro = session.scalar(
            select(RefreshSession)
            .where(RefreshSession.token_hash == hash_token(refresh_token))
            .with_for_update()
        )
        if registro is not None:
            session.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.family_id == registro.family_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=ahora)
                .execution_options(synchronize_session=False)
            )


def restablecer_contrasena_cliente(cliente_id: int, nueva_contrasena: str) -> None:
    """Llamar solo despues de verificar el mecanismo externo de restablecimiento."""
    nuevo_hash = hash_password(nueva_contrasena)
    ahora = _ahora()
    with SessionLocal.begin() as session:
        cliente = session.scalar(select(Cliente).where(Cliente.id == cliente_id).with_for_update())
        if cliente is None:
            raise ErrorAplicacion(404, "RESOURCE_NOT_FOUND", "El cliente no existe")
        estado = session.scalar(
            select(AuthPrincipal)
            .where(
                AuthPrincipal.tipo == "cliente",
                AuthPrincipal.principal_id == cliente_id,
            )
            .with_for_update()
        )
        if estado is None:
            estado = AuthPrincipal(tipo="cliente", principal_id=cliente_id)
            session.add(estado)
        else:
            estado.token_version += 1
        cliente.contrasena_hash = nuevo_hash
        session.execute(
            update(RefreshSession)
            .where(
                RefreshSession.principal_type == "cliente",
                RefreshSession.principal_id == cliente_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=ahora)
            .execution_options(synchronize_session=False)
        )

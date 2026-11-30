"""Autenticacion, emision y revocacion transaccional de sesiones."""

import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.errores import ErrorAplicacion
from app.models import AuthPrincipal, FactorTotp, RefreshSession, Usuario
from app.repositories import recuperacion as repositorio_recuperacion
from app.repositories import usuarios as repositorio_usuarios
from app.schemas.autenticacion import ClienteRegistrar
from app.schemas.clientes import ClienteCrear
from app.security import (
    PERMISOS_PERSONAL,
    Principal,
    crear_access_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    validar_configuracion_jwt,
    verify_password,
)
from app.services.clientes import _registro, crear_cliente_en_sesion

DURACION_REFRESH = timedelta(days=30)
MAX_INTENTOS_FALLIDOS = 5
DURACION_BLOQUEO = timedelta(minutes=15)

HASH_SIMULADO = hash_password(secrets.token_urlsafe(32))


@dataclass(frozen=True)
class TokensSesion:
    access_token: str
    refresh_token: str
    csrf_token: str
    expira_access: datetime


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _credenciales_invalidas() -> ErrorAplicacion:
    """Evita revelar el estado o existencia de una cuenta."""
    return ErrorAplicacion(
        401,
        "INVALID_CREDENTIALS",
        "Credenciales incorrectas",
    )


def _es_correo_duplicado(error: IntegrityError) -> bool:
    """Identifica conflictos de correo en SQLite y PostgreSQL."""
    mensaje = str(error.orig).lower()

    if "unique constraint failed" in mensaje and "usuarios.correo" in mensaje:
        return True

    codigo = getattr(error.orig, "sqlstate", None)
    diagnostico = getattr(error.orig, "diag", None)
    restriccion = getattr(diagnostico, "constraint_name", None)

    return codigo == "23505" and restriccion == "uq_usuarios_correo"


def _serializar_escritura(session: Session) -> None:
    """Serializa transacciones sensibles en SQLite."""
    if session.get_bind().dialect.name == "sqlite":
        session.execute(text("BEGIN IMMEDIATE"))


def _reiniciar_intentos(usuario: Usuario) -> None:
    """Restablece los controles de intentos fallidos."""
    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None


def _registrar_intento_fallido(
    usuario: Usuario,
    ahora: datetime,
) -> None:
    """Incrementa el contador y aplica un bloqueo temporal."""
    usuario.intentos_fallidos += 1

    if usuario.intentos_fallidos >= MAX_INTENTOS_FALLIDOS:
        usuario.bloqueado_hasta = ahora + DURACION_BLOQUEO


def _obtener_principal_cliente(
    session: Session,
    cliente_id: int,
) -> AuthPrincipal | None:
    """Obtiene la identidad de autenticacion asociada al cliente."""
    return session.scalar(
        select(AuthPrincipal)
        .where(
            AuthPrincipal.tipo == "cliente",
            AuthPrincipal.principal_id == cliente_id,
        )
        .with_for_update()
    )


def _crear_sesion(
    session: Session,
    principal: Principal,
    token_version: int,
    *,
    family_id: str | None = None,
    mfa: bool,
) -> TokensSesion:
    familia = family_id or str(uuid.uuid4())

    access_token, expira_access = crear_access_token(
        principal,
        token_version,
        familia,
        mfa=mfa,
    )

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

    return TokensSesion(
        access_token,
        refresh_token,
        csrf_token,
        expira_access,
    )


def registrar_cliente(
    entrada: ClienteRegistrar,
) -> tuple[dict[str, object], TokensSesion]:
    """Registra cliente, usuario y sesion en una sola transaccion."""
    validar_configuracion_jwt()

    datos = ClienteCrear.model_validate(entrada.model_dump(exclude={"contrasena"}))

    correo = repositorio_usuarios.normalizar_correo(str(datos.correo))

    clave_hash = hash_password(entrada.contrasena)

    try:
        with SessionLocal.begin() as session:
            _serializar_escritura(session)

            usuario_existente = repositorio_usuarios.buscar_por_correo(
                session,
                correo,
            )

            if usuario_existente is not None:
                raise ErrorAplicacion(
                    409,
                    "DUPLICATE_RESOURCE",
                    "El correo ya se encuentra registrado",
                )

            cliente = crear_cliente_en_sesion(
                session,
                datos,
            )

            usuario = Usuario(
                cliente_id=cliente.id,
                correo=correo,
                contrasena_hash=clave_hash,
                rol="cliente",
                estado="activo",
                intentos_fallidos=0,
            )

            repositorio_usuarios.guardar(session, usuario)

            estado = AuthPrincipal(
                tipo="cliente",
                principal_id=cliente.id,
                token_version=0,
            )

            session.add(estado)
            session.flush()

            tokens = _crear_sesion(
                session,
                Principal(
                    "cliente",
                    cliente.id,
                    frozenset(),
                ),
                estado.token_version,
                mfa=False,
            )

            return _registro(cliente), tokens

    except IntegrityError as error:
        if not _es_correo_duplicado(error):
            raise

        raise ErrorAplicacion(
            409,
            "DUPLICATE_RESOURCE",
            "El correo ya se encuentra registrado",
        ) from error


def _validar_credenciales(session: Session, correo: str, password: str, rol: str) -> Usuario | None:
    """Actualiza los intentos en la transaccion del llamador."""
    usuario = repositorio_usuarios.buscar_por_correo(session, correo, bloquear=True)
    ahora = _ahora()
    if (
        usuario is None
        or usuario.rol != rol
        or usuario.estado != "activo"
        or (rol == "cliente" and usuario.cliente_id is None)
        or (usuario.bloqueado_hasta is not None and usuario.bloqueado_hasta > ahora)
    ):
        verify_password(password, HASH_SIMULADO)
        return None
    if usuario.bloqueado_hasta is not None:
        _reiniciar_intentos(usuario)
    if not verify_password(password, usuario.contrasena_hash):
        _registrar_intento_fallido(usuario, ahora)
        return None
    _reiniciar_intentos(usuario)
    if password_needs_rehash(usuario.contrasena_hash):
        usuario.contrasena_hash = hash_password(password)
    return usuario


def autenticar_personal(correo: str, password: str) -> int:
    """Comprueba credenciales de personal sin conceder una sesion."""
    usuario_id = None
    with SessionLocal.begin() as session:
        _serializar_escritura(session)
        usuario = _validar_credenciales(session, correo, password, "personal")
        if usuario is not None:
            usuario_id = usuario.id
    if usuario_id is None:
        raise _credenciales_invalidas()
    return usuario_id


def iniciar_sesion_cliente(correo: str, password: str) -> TokensSesion:
    """Autentica una cuenta de cliente mediante correo y contrasena."""
    validar_configuracion_jwt()
    resultado = None
    with SessionLocal.begin() as session:
        _serializar_escritura(session)
        usuario = _validar_credenciales(session, correo, password, "cliente")
        if usuario is not None:
            estado = _obtener_principal_cliente(session, usuario.cliente_id)
            if estado is not None:
                resultado = _crear_sesion(
                    session,
                    Principal("cliente", usuario.cliente_id, frozenset()),
                    estado.token_version,
                    mfa=False,
                )
    if resultado is None:
        raise _credenciales_invalidas()
    return resultado


def emitir_sesion_personal_tras_mfa(
    personal_id: int,
    permisos: set[str] | frozenset[str],
) -> TokensSesion:
    """Emite una sesion de personal solo despues de validar MFA."""
    if personal_id <= 0 or not set(permisos).issubset(PERMISOS_PERSONAL):
        raise ValueError("Identidad o permisos de personal invalidos")

    validar_configuracion_jwt()

    with SessionLocal.begin() as session:
        _serializar_escritura(session)

        usuario = repositorio_usuarios.obtener(
            session,
            personal_id,
            bloquear=True,
        )

        if usuario is None or usuario.estado != "activo" or usuario.rol != "personal":
            raise _credenciales_invalidas()

        estado = session.scalar(
            select(AuthPrincipal)
            .where(
                AuthPrincipal.tipo == "personal",
                AuthPrincipal.principal_id == personal_id,
            )
            .with_for_update()
        )

        if estado is None:
            estado = AuthPrincipal(
                tipo="personal",
                principal_id=personal_id,
                token_version=0,
            )
            session.add(estado)
            session.flush()

        return _crear_sesion(
            session,
            Principal(
                "personal",
                personal_id,
                frozenset(permisos),
            ),
            estado.token_version,
            mfa=True,
        )


def rotar_refresh(refresh_token: str) -> TokensSesion:
    ahora = _ahora()
    resultado: TokensSesion | None = None
    invalido = False

    with SessionLocal.begin() as session:
        _serializar_escritura(session)

        registro = session.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == hash_token(refresh_token))
        )

        if registro is None:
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

            registro = session.scalar(
                select(RefreshSession)
                .where(RefreshSession.id == registro.id)
                .with_for_update()
                .execution_options(populate_existing=True)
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

            elif estado is None or estado.token_version != registro.token_version:
                registro.revoked_at = ahora
                invalido = True

            else:
                usuario = None

                if registro.principal_type == "cliente":
                    usuario = repositorio_usuarios.buscar_por_cliente_id(
                        session,
                        registro.principal_id,
                    )

                elif registro.principal_type == "personal":
                    usuario = repositorio_usuarios.obtener(
                        session,
                        registro.principal_id,
                    )

                if (
                    usuario is None
                    or usuario.estado != "activo"
                    or usuario.rol != registro.principal_type
                ):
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

                try:
                    datos_permisos = json.loads(registro.permissions_json)

                    if not isinstance(datos_permisos, list) or not all(
                        isinstance(item, str) for item in datos_permisos
                    ):
                        raise ValueError("Permisos invalidos")

                    permisos = frozenset(datos_permisos)

                    if registro.principal_type == "cliente" and permisos:
                        raise ValueError("Permisos de cliente invalidos")

                    if registro.principal_type == "personal" and not permisos.issubset(
                        PERMISOS_PERSONAL
                    ):
                        raise ValueError("Permisos de personal invalidos")

                except (TypeError, ValueError):
                    permisos = frozenset()
                    registro.revoked_at = ahora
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
                            Principal(
                                registro.principal_type,
                                registro.principal_id,
                                permisos,
                            ),
                            estado.token_version,
                            family_id=registro.family_id,
                            mfa=registro.principal_type == "personal",
                        )

    if invalido or resultado is None:
        raise ErrorAplicacion(
            401,
            "INVALID_REFRESH_TOKEN",
            "El refresh token no es valido",
        )

    return resultado


def validar_csrf(
    refresh_token: str,
    csrf_token: str,
) -> bool:
    with SessionLocal() as session:
        registro = session.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == hash_token(refresh_token))
        )

        return bool(
            registro is not None
            and registro.csrf_hash is not None
            and secrets.compare_digest(
                registro.csrf_hash,
                hash_token(csrf_token),
            )
        )


def cerrar_sesion(refresh_token: str) -> None:
    ahora = _ahora()

    with SessionLocal.begin() as session:
        _serializar_escritura(session)

        registro = session.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == hash_token(refresh_token))
        )

        if registro is not None:
            session.scalar(
                select(AuthPrincipal)
                .where(
                    AuthPrincipal.tipo == registro.principal_type,
                    AuthPrincipal.principal_id == registro.principal_id,
                )
                .with_for_update()
            )

            session.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.family_id == registro.family_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=ahora)
                .execution_options(synchronize_session=False)
            )


def restablecer_contrasena_cliente_en_sesion(
    session: Session,
    cliente_id: int,
    nuevo_hash: str,
) -> None:
    """Actualiza credenciales y revoca sesiones y tokens de recuperacion."""
    usuario = repositorio_usuarios.buscar_por_cliente_id(
        session,
        cliente_id,
        bloquear=True,
    )

    if usuario is None:
        raise ErrorAplicacion(
            404,
            "RESOURCE_NOT_FOUND",
            "La cuenta del cliente no existe",
        )

    restablecer_contrasena_usuario_en_sesion(session, usuario, nuevo_hash)


def restablecer_contrasena_usuario_en_sesion(
    session: Session,
    usuario: Usuario,
    nuevo_hash: str,
) -> None:
    """Cambia la clave de la cuenta bloqueada, sin eliminar su segundo factor."""
    tipo = usuario.rol
    principal_id = usuario.cliente_id if tipo == "cliente" else usuario.id
    if tipo not in {"cliente", "personal"} or principal_id is None:
        raise ValueError("La cuenta no tiene una identidad recuperable")

    estado = session.scalar(
        select(AuthPrincipal)
        .where(AuthPrincipal.tipo == tipo, AuthPrincipal.principal_id == principal_id)
        .with_for_update()
    )
    if estado is None:
        session.add(AuthPrincipal(tipo=tipo, principal_id=principal_id, token_version=1))
    else:
        estado.token_version += 1

    usuario.contrasena_hash = nuevo_hash
    _reiniciar_intentos(usuario)
    ahora = _ahora()
    session.execute(
        update(RefreshSession)
        .where(
            RefreshSession.principal_type == tipo,
            RefreshSession.principal_id == principal_id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=ahora)
        .execution_options(synchronize_session=False)
    )
    if tipo == "personal":
        # Revocar desafios anteriores conserva secreto, activacion y proteccion de reuso.
        session.execute(
            update(FactorTotp)
            .where(FactorTotp.cuenta_id == usuario.id)
            .values(desafio_hash=None, vence_en=0, version=FactorTotp.version + 1)
            .execution_options(synchronize_session=False)
        )
    repositorio_recuperacion.revocar_pendientes(session, usuario.id, ahora)


def restablecer_contrasena_cliente(
    cliente_id: int,
    nueva_contrasena: str,
) -> None:
    """Llamar solo despues de verificar el mecanismo de restablecimiento."""
    nuevo_hash = hash_password(nueva_contrasena)

    with SessionLocal.begin() as session:
        _serializar_escritura(session)

        restablecer_contrasena_cliente_en_sesion(
            session,
            cliente_id,
            nuevo_hash,
        )

"""Dependencias de autenticacion y permisos para rutas protegidas."""

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.errores import ErrorAplicacion
from app.models import AuthPrincipal, RefreshSession, Usuario
from app.repositories import usuarios as repositorio_usuarios
from app.security import (
    PERMISOS_PERSONAL,
    Principal,
    exigir_autenticacion,
    validar_access_token,
)

_bearer_auth = HTTPBearer(auto_error=False)


def _obtener_usuario_autenticado(
    session: Session,
    tipo: str,
    principal_id: int,
) -> Usuario:
    """Obtiene la cuenta persistida asociada al principal autenticado."""
    if tipo == "cliente":
        usuario = repositorio_usuarios.buscar_por_cliente_id(
            session,
            principal_id,
        )

    elif tipo == "personal":
        usuario = repositorio_usuarios.obtener(
            session,
            principal_id,
        )

    else:
        raise exigir_autenticacion()

    if usuario is None or usuario.estado != "activo" or usuario.rol != tipo:
        raise exigir_autenticacion()

    return usuario


def get_current_principal(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(_bearer_auth),
    ],
) -> Principal:
    """Valida el token, la sesion y la cuenta del usuario autenticado."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise exigir_autenticacion()

    claims = validar_access_token(credentials.credentials)

    tipo = str(claims["principal_type"])
    principal_id = int(str(claims["sub"]))

    if principal_id <= 0:
        raise exigir_autenticacion()

    permisos = frozenset(str(item) for item in claims["permissions"])

    if tipo == "cliente" and permisos:
        raise exigir_autenticacion()

    if tipo == "personal":
        if claims["mfa"] is not True:
            raise exigir_autenticacion()

        if not permisos.issubset(PERMISOS_PERSONAL):
            raise exigir_autenticacion()

    with SessionLocal() as session:
        estado = session.scalar(
            select(AuthPrincipal).where(
                AuthPrincipal.tipo == tipo,
                AuthPrincipal.principal_id == principal_id,
            )
        )

        sesion_activa = session.scalar(
            select(RefreshSession.id)
            .where(
                RefreshSession.family_id == claims["sid"],
                RefreshSession.principal_type == tipo,
                RefreshSession.principal_id == principal_id,
                RefreshSession.token_version == claims["token_version"],
                RefreshSession.revoked_at.is_(None),
                RefreshSession.expires_at > datetime.now(timezone.utc).replace(tzinfo=None),
            )
            .limit(1)
        )

        if (
            estado is None
            or estado.token_version != claims["token_version"]
            or sesion_activa is None
        ):
            raise exigir_autenticacion()

        _obtener_usuario_autenticado(
            session,
            tipo,
            principal_id,
        )

    return Principal(
        tipo=tipo,
        id=principal_id,
        permisos=permisos,
    )


def get_current_user(
    principal: Annotated[
        Principal,
        Depends(get_current_principal),
    ],
) -> Usuario:
    """Obtiene la cuenta persistida del usuario autenticado."""
    with SessionLocal() as session:
        usuario = _obtener_usuario_autenticado(
            session,
            principal.tipo,
            principal.id,
        )

        session.expunge(usuario)

        return usuario


def require_permissions(*required: str) -> Callable[..., Principal]:
    """Exige una identidad de personal con los permisos solicitados."""

    def verificar(
        principal: Annotated[
            Principal,
            Depends(get_current_principal),
        ],
    ) -> Principal:
        if principal.tipo != "personal" or not set(required).issubset(principal.permisos):
            raise ErrorAplicacion(
                403,
                "INSUFFICIENT_PERMISSIONS",
                "No tienes permiso para esta operacion",
            )

        return principal

    return verificar

"""Dependencias de autenticacion y permisos para rutas protegidas."""

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.db import SessionLocal
from app.errores import ErrorAplicacion
from app.models import AuthPrincipal, RefreshSession
from app.security import Principal, exigir_autenticacion, validar_access_token

_bearer_auth = HTTPBearer(auto_error=False)


def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_auth)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise exigir_autenticacion()
    claims = validar_access_token(credentials.credentials)
    tipo = str(claims["principal_type"])
    principal_id = int(str(claims["sub"]))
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
    if tipo == "personal" and claims["mfa"] is not True:
        raise exigir_autenticacion()
    return Principal(
        tipo=tipo,
        id=principal_id,
        permisos=frozenset(str(item) for item in claims["permissions"]),
    )


def require_permissions(*required: str) -> Callable[..., Principal]:
    def verificar(
        principal: Annotated[Principal, Depends(get_current_principal)],
    ) -> Principal:
        if not set(required).issubset(principal.permisos):
            raise ErrorAplicacion(
                403, "INSUFFICIENT_PERMISSIONS", "No tienes permiso para esta operacion"
            )
        return principal

    return verificar

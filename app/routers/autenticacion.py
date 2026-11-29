"""Rutas de registro, inicio, renovacion y cierre de sesion."""

import os
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Header, Request, Response, status

from app.dependencies import get_current_principal, get_current_user
from app.errores import ErrorAplicacion
from app.models import Usuario
from app.schemas.autenticacion import (
    ClienteRegistrar,
    CredencialesCliente,
    RefreshSolicitud,
    RegistroClienteRespuesta,
    UsuarioActualRespuesta,
)
from app.security import Principal, exigir_autenticacion
from app.services import autenticacion as servicio

router = APIRouter(prefix="/auth", tags=["Autenticacion"])
COOKIE_REFRESH = "refresh_token"
COOKIE_CSRF = "csrf_token"


def _cors_origins() -> set[str]:
    return {
        origin.strip().rstrip("/")
        for origin in os.getenv("CONCESIONARIA_CORS_ORIGINS", "").split(",")
        if origin.strip()
    }


def _validar_origen(request: Request) -> str | None:
    origen = request.headers.get("origin")
    if origen is not None and origen.rstrip("/") not in _cors_origins():
        raise ErrorAplicacion(403, "ORIGIN_NOT_ALLOWED", "El origen no esta permitido")
    return origen


def _entregar_sesion(request: Request, response: Response, tokens) -> dict[str, object]:
    origen = _validar_origen(request)
    cuerpo: dict[str, object] = {
        "access_token": tokens.access_token,
        "token_type": "bearer",
        "expires_in": 300,
    }
    if origen is None:
        cuerpo["refresh_token"] = tokens.refresh_token
    else:
        secure = request.url.scheme == "https"
        response.set_cookie(
            COOKIE_REFRESH,
            tokens.refresh_token,
            max_age=30 * 24 * 60 * 60,
            path="/auth",
            secure=secure,
            httponly=True,
            samesite="lax",
        )
        response.set_cookie(
            COOKIE_CSRF,
            tokens.csrf_token,
            max_age=30 * 24 * 60 * 60,
            path="/auth",
            secure=secure,
            httponly=False,
            samesite="lax",
        )
    return cuerpo


def _token_refresh(
    request: Request,
    entrada: RefreshSolicitud | None,
    csrf_header: str | None,
) -> str:
    token_cookie = request.cookies.get(COOKIE_REFRESH)
    if token_cookie is not None:
        csrf_cookie = request.cookies.get(COOKIE_CSRF)
        if (
            not csrf_cookie
            or not csrf_header
            or csrf_cookie != csrf_header
            or not servicio.validar_csrf(token_cookie, csrf_header)
        ):
            from app.security import csrf_no_valido

            raise csrf_no_valido()
        return token_cookie
    if entrada is None:
        raise exigir_autenticacion()
    return entrada.refresh_token


@router.post(
    "/registro",
    status_code=status.HTTP_201_CREATED,
    response_model=RegistroClienteRespuesta,
    summary="Registrar un cliente con credenciales",
)
def registrar_cliente(
    entrada: ClienteRegistrar,
    request: Request,
    response: Response,
) -> dict[str, object]:
    _validar_origen(request)
    cliente, tokens = servicio.registrar_cliente(entrada)
    sesion = _entregar_sesion(request, response, tokens)
    return {"cliente": cliente, **sesion}


@router.post("/login", summary="Iniciar sesion de cliente mediante correo")
def iniciar_sesion(
    entrada: CredencialesCliente,
    request: Request,
    response: Response,
) -> dict[str, object]:
    _validar_origen(request)
    tokens = servicio.iniciar_sesion_cliente(
        str(entrada.correo),
        entrada.contrasena,
    )
    return _entregar_sesion(request, response, tokens)


@router.get(
    "/me",
    response_model=UsuarioActualRespuesta,
    summary="Obtener el usuario autenticado",
    responses={
        401: {"description": "Sesion invalida o cuenta inactiva"},
    },
)
def obtener_usuario_actual(
    response: Response,
    usuario: Annotated[Usuario, Depends(get_current_user)],
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> UsuarioActualRespuesta:
    """Devuelve la identidad y los permisos de la sesion actual."""
    response.headers["Cache-Control"] = "no-store"

    return UsuarioActualRespuesta(
        id=usuario.id,
        cliente_id=usuario.cliente_id,
        correo=usuario.correo,
        rol=usuario.rol,
        estado=usuario.estado,
        permisos=sorted(principal.permisos),
    )


@router.post("/refresh", summary="Rotar el refresh token")
def renovar_sesion(
    request: Request,
    response: Response,
    entrada: Annotated[RefreshSolicitud | None, Body()] = None,
    x_csrf_token: str | None = Header(default=None),
) -> dict[str, object]:
    _validar_origen(request)
    token = _token_refresh(request, entrada, x_csrf_token)
    tokens = servicio.rotar_refresh(token)
    return _entregar_sesion(request, response, tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def cerrar_sesion(
    request: Request,
    response: Response,
    entrada: Annotated[RefreshSolicitud | None, Body()] = None,
    x_csrf_token: str | None = Header(default=None),
) -> Response:
    _validar_origen(request)
    token = _token_refresh(request, entrada, x_csrf_token)
    servicio.cerrar_sesion(token)
    secure = request.url.scheme == "https"
    response.delete_cookie(COOKIE_REFRESH, path="/auth", secure=secure, samesite="lax")
    response.delete_cookie(COOKIE_CSRF, path="/auth", secure=secure, samesite="lax")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response

"""Rutas de autenticacion, sesiones y recuperacion de contrasenas."""

import os
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    Header,
    Request,
    Response,
    status,
)
from fastapi.responses import JSONResponse

from app.dependencies import get_current_principal, get_current_user
from app.errores import ErrorAplicacion, cuerpo_error
from app.models import Usuario
from app.schemas.autenticacion import (
    ClienteRegistrar,
    DesafioPersonalRespuesta,
    VerificacionPersonalSolicitud,
    CredencialesCliente,
    MensajeAutenticacionRespuesta,
    RecuperacionSolicitud,
    RefreshSolicitud,
    RegistroClienteRespuesta,
    RestablecimientoSolicitud,
    SesionRespuesta,
    UsuarioActualRespuesta,
)
from app.schemas.error import ErrorRespuesta
from app.security import DURACION_ACCESS, PERMISOS_PERSONAL, Principal, exigir_autenticacion
from app.services import autenticacion as servicio
from app.services import rate_limit, recuperacion
from app.services.totp import ServicioTotp

router = APIRouter(prefix="/auth", tags=["Autenticacion"])
COOKIE_REFRESH = "refresh_token"
COOKIE_CSRF = "csrf_token"

ERROR_401 = {"model": ErrorRespuesta, "description": "Credenciales o sesion invalidas"}
ERROR_403 = {"model": ErrorRespuesta, "description": "Origen no permitido"}
ERROR_403_CSRF = {"model": ErrorRespuesta, "description": "Origen no permitido o CSRF invalido"}
ERROR_422 = {"model": ErrorRespuesta, "description": "Datos o parametros invalidos"}


def _cors_origins() -> set[str]:
    return {
        origin.strip().rstrip("/")
        for origin in os.getenv("CONCESIONARIA_CORS_ORIGINS", "").split(",")
        if origin.strip()
    }


def _validar_origen(request: Request) -> str | None:
    origen = request.headers.get("origin")
    if origen is not None and origen.rstrip("/") not in _cors_origins():
        raise ErrorAplicacion(
            403,
            "ORIGIN_NOT_ALLOWED",
            "El origen no esta permitido",
        )
    return origen


def _entregar_sesion(
    request: Request,
    response: Response,
    tokens,
) -> dict[str, object]:
    origen = _validar_origen(request)

    cuerpo: dict[str, object] = {
        "access_token": tokens.access_token,
        "token_type": "bearer",
        "expires_in": int(DURACION_ACCESS.total_seconds()),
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

        response.delete_cookie(COOKIE_CSRF, path="/auth", secure=secure, samesite="lax")
        response.set_cookie(
            COOKIE_CSRF,
            tokens.csrf_token,
            max_age=30 * 24 * 60 * 60,
            path="/",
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
            or not servicio.validar_csrf(
                token_cookie,
                csrf_header,
            )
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
    responses={
        403: ERROR_403,
        409: {"model": ErrorRespuesta, "description": "RUT o correo duplicado"},
        422: ERROR_422,
    },
)
def registrar_cliente(
    entrada: ClienteRegistrar,
    request: Request,
    response: Response,
) -> dict[str, object]:
    _validar_origen(request)

    cliente, tokens = servicio.registrar_cliente(entrada)

    sesion = _entregar_sesion(
        request,
        response,
        tokens,
    )

    return {"cliente": cliente, **sesion}


@router.post(
    "/login",
    summary="Iniciar sesion de cliente mediante correo",
    response_model=SesionRespuesta,
    response_model_exclude_unset=True,
    responses={401: ERROR_401, 403: ERROR_403, 422: ERROR_422},
)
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

    return _entregar_sesion(
        request,
        response,
        tokens,
    )


@router.get(
    "/me",
    response_model=UsuarioActualRespuesta,
    summary="Obtener el usuario autenticado",
    responses={401: ERROR_401},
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


@router.post(
    "/refresh",
    summary="Rotar el refresh token",
    response_model=SesionRespuesta,
    response_model_exclude_unset=True,
    responses={401: ERROR_401, 403: ERROR_403_CSRF, 422: ERROR_422},
)
def renovar_sesion(
    request: Request,
    response: Response,
    entrada: Annotated[RefreshSolicitud | None, Body()] = None,
    x_csrf_token: str | None = Header(default=None),
) -> dict[str, object]:
    _validar_origen(request)

    token = _token_refresh(
        request,
        entrada,
        x_csrf_token,
    )

    tokens = servicio.rotar_refresh(token)

    return _entregar_sesion(
        request,
        response,
        tokens,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={401: ERROR_401, 403: ERROR_403_CSRF, 422: ERROR_422},
)
def cerrar_sesion(
    request: Request,
    response: Response,
    entrada: Annotated[RefreshSolicitud | None, Body()] = None,
    x_csrf_token: str | None = Header(default=None),
) -> Response:
    _validar_origen(request)

    token = _token_refresh(
        request,
        entrada,
        x_csrf_token,
    )

    servicio.cerrar_sesion(token)

    secure = request.url.scheme == "https"

    response.delete_cookie(
        COOKIE_REFRESH,
        path="/auth",
        secure=secure,
        samesite="lax",
    )

    response.delete_cookie(
        COOKIE_CSRF,
        path="/",
        secure=secure,
        samesite="lax",
    )

    response.status_code = status.HTTP_204_NO_CONTENT

    return response


@router.post(
    "/forgot-password",
    status_code=status.HTTP_200_OK,
    response_model=MensajeAutenticacionRespuesta,
    summary="Solicitar recuperacion de contrasena",
    description="Para cuentas activas de clientes y personal. Envia instrucciones al correo "
    "registrado y siempre responde de forma generica, exista o no una cuenta elegible.",
    responses={
        403: ERROR_403,
        422: ERROR_422,
        429: {
            "model": ErrorRespuesta,
            "description": "Limite de solicitudes por IP",
            "headers": {
                "Retry-After": {
                    "description": "Segundos de espera antes de reintentar",
                    "schema": {"type": "integer", "minimum": 1},
                },
            },
        },
    },
)
def solicitar_recuperacion(
    entrada: RecuperacionSolicitud,
    request: Request,
    response: Response,
    tareas: BackgroundTasks,
) -> MensajeAutenticacionRespuesta | JSONResponse:
    """Procesa una solicitud sin revelar la existencia de la cuenta."""

    _validar_origen(request)

    response.headers["Cache-Control"] = "no-store"

    espera = rate_limit.verificar_limite(request.client.host if request.client else None)
    if espera is not None:
        return JSONResponse(
            status_code=429,
            content=cuerpo_error("RECOVERY_RATE_LIMIT", "Demasiadas solicitudes de recuperacion"),
            headers={"Retry-After": str(espera), "Cache-Control": "no-store"},
        )

    tareas.add_task(
        recuperacion.solicitar_recuperacion,
        str(entrada.correo),
    )

    return MensajeAutenticacionRespuesta(
        mensaje=recuperacion.MENSAJE_SOLICITUD,
    )


@router.post(
    "/reset-password",
    status_code=status.HTTP_200_OK,
    response_model=MensajeAutenticacionRespuesta,
    summary="Restablecer contrasena mediante token de uso unico",
    description="Admite clientes y personal. Cambia la contrasena e invalida sesiones "
    "anteriores y otros tokens de recuperacion. Para personal conserva el segundo factor "
    "TOTP y exige iniciar sesion nuevamente con contrasena y codigo.",
    responses={
        400: {
            "model": ErrorRespuesta,
            "description": "Token invalido, expirado o utilizado",
        },
        403: ERROR_403,
        422: ERROR_422,
    },
)
def restablecer_contrasena(
    entrada: RestablecimientoSolicitud,
    request: Request,
    response: Response,
) -> MensajeAutenticacionRespuesta:
    """Actualiza las credenciales y revoca las sesiones anteriores."""

    _validar_origen(request)

    response.headers["Cache-Control"] = "no-store"

    mensaje = recuperacion.restablecer_contrasena(
        entrada.token,
        entrada.nueva_contrasena,
    )

    return MensajeAutenticacionRespuesta(
        mensaje=mensaje,
    )


@router.post(
    "/personal/login",
    response_model=DesafioPersonalRespuesta,
    summary="Validar contrasena del personal e iniciar el desafio TOTP",
    responses={
        401: ERROR_401,
        403: {"model": ErrorRespuesta, "description": "Origen no permitido o TOTP sin activar"},
        409: {"model": ErrorRespuesta, "description": "Estado concurrente del segundo factor"},
        422: ERROR_422,
        503: {"model": ErrorRespuesta, "description": "Segundo factor no disponible"},
    },
)
def iniciar_login_personal(
    entrada: CredencialesCliente, request: Request, response: Response
) -> DesafioPersonalRespuesta:
    _validar_origen(request)
    response.headers["Cache-Control"] = "no-store"
    cuenta_id = servicio.autenticar_personal(str(entrada.correo), entrada.contrasena)
    desafio = ServicioTotp().iniciar_desafio(cuenta_id)
    return DesafioPersonalRespuesta(desafio=desafio.token, vence_en=desafio.vence_en)


@router.post(
    "/personal/totp/verificar",
    response_model=SesionRespuesta,
    response_model_exclude_unset=True,
    summary="Completar el segundo factor y emitir la sesion del personal",
    responses={
        401: ERROR_401,
        403: ERROR_403,
        409: {"model": ErrorRespuesta, "description": "Desafio consumido concurrentemente"},
        422: ERROR_422,
        429: {"model": ErrorRespuesta, "description": "Limite de intentos TOTP"},
        503: {"model": ErrorRespuesta, "description": "Segundo factor no disponible"},
    },
)
def completar_login_personal(
    entrada: VerificacionPersonalSolicitud, request: Request, response: Response
) -> dict[str, object]:
    _validar_origen(request)
    response.headers["Cache-Control"] = "no-store"
    cuenta_id = servicio.autenticar_personal(str(entrada.correo), entrada.contrasena)
    ServicioTotp().verificar_desafio(entrada.desafio, entrada.codigo, cuenta_id=cuenta_id)
    tokens = servicio.emitir_sesion_personal_tras_mfa(cuenta_id, PERMISOS_PERSONAL)
    return _entregar_sesion(request, response, tokens)


@router.post(
    "/personal/totp/activar",
    response_class=Response,
    summary="Obtener el QR para vincular el telefono del personal",
    responses={
        200: {
            "description": "Escanea el QR y copia X-TOTP-Desafio para confirmar la activacion.",
            "content": {"image/png": {"schema": {"type": "string", "format": "binary"}}},
            "headers": {
                "X-TOTP-Desafio": {
                    "description": "Desafio de activacion de uso unico.",
                    "schema": {"type": "string"},
                },
                "X-TOTP-Vence-En": {
                    "description": "Vencimiento de la activacion en segundos Unix.",
                    "schema": {"type": "integer"},
                },
            },
        },
        401: ERROR_401,
        403: ERROR_403,
        409: {"model": ErrorRespuesta, "description": "Factor activo o activacion pendiente"},
        422: ERROR_422,
        503: {"model": ErrorRespuesta, "description": "Segundo factor no disponible"},
    },
)
def preparar_telefono_personal(entrada: CredencialesCliente, request: Request) -> Response:
    _validar_origen(request)
    cuenta_id = servicio.autenticar_personal(str(entrada.correo), entrada.contrasena)
    activacion = ServicioTotp().preparar_activacion(cuenta_id, etiqueta=str(entrada.correo))
    return Response(
        content=activacion.qr_png,
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-TOTP-Desafio": activacion.desafio.token,
            "X-TOTP-Vence-En": str(activacion.desafio.vence_en),
        },
    )


@router.post(
    "/personal/totp/confirmar",
    response_model=MensajeAutenticacionRespuesta,
    summary="Confirmar la vinculacion del telefono con su primer codigo",
    responses={
        401: ERROR_401,
        403: ERROR_403,
        409: {"model": ErrorRespuesta, "description": "Estado concurrente del segundo factor"},
        422: ERROR_422,
        429: {"model": ErrorRespuesta, "description": "Limite de intentos TOTP"},
        503: {"model": ErrorRespuesta, "description": "Segundo factor no disponible"},
    },
)
def confirmar_telefono_personal(
    entrada: VerificacionPersonalSolicitud, request: Request, response: Response
) -> MensajeAutenticacionRespuesta:
    _validar_origen(request)
    response.headers["Cache-Control"] = "no-store"
    cuenta_id = servicio.autenticar_personal(str(entrada.correo), entrada.contrasena)
    ServicioTotp().confirmar_activacion(cuenta_id, entrada.desafio, entrada.codigo)
    return MensajeAutenticacionRespuesta(
        mensaje="Telefono vinculado. Espera el siguiente codigo para iniciar sesion."
    )

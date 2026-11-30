"""Solicitud y restablecimiento seguro de contrasenas."""

import logging
from datetime import datetime, timedelta, timezone

from app.db import SessionLocal
from app.errores import ErrorAplicacion
from app.models import PasswordResetToken, Usuario
from app.repositories import recuperacion as repositorio
from app.repositories import usuarios as repositorio_usuarios
from app.security import (
    DURACION_PASSWORD_RESET,
    crear_password_reset_token,
    hash_password,
    hash_token,
    validar_password_reset_token,
)
from app.services.autenticacion import (
    _serializar_escritura,
    restablecer_contrasena_usuario_en_sesion,
)
from app.services.correo import (
    ErrorCorreo,
    ServicioCorreo,
    obtener_servicio_correo,
)

logger = logging.getLogger(__name__)

MAX_SOLICITUDES_RECUPERACION = 3
VENTANA_RECUPERACION = timedelta(minutes=15)

MENSAJE_SOLICITUD = (
    "Si existe una cuenta asociada al correo, recibiras instrucciones para recuperar tu contrasena."
)

MENSAJE_RESTABLECIMIENTO = "La contrasena se ha restablecido correctamente."


def _ahora() -> datetime:
    """Devuelve la fecha UTC utilizada por la persistencia."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _token_invalido() -> ErrorAplicacion:
    """Genera una respuesta uniforme para tokens rechazados."""
    return ErrorAplicacion(
        400,
        "INVALID_PASSWORD_RESET_TOKEN",
        "El token de recuperacion no es valido o ha expirado",
    )


def _usuario_elegible(usuario: Usuario | None) -> bool:
    """Comprueba si una cuenta admite recuperacion publica."""
    return (
        usuario is not None
        and usuario.rol in {"cliente", "personal"}
        and usuario.estado == "activo"
        and (usuario.rol == "personal" or usuario.cliente_id is not None)
    )


def solicitar_recuperacion(
    correo: str,
    *,
    servicio_correo: ServicioCorreo | None = None,
) -> str:
    """Emite un token de recuperacion sin revelar la cuenta."""

    correo = repositorio_usuarios.normalizar_correo(correo)

    with SessionLocal.begin() as session:
        _serializar_escritura(session)

        usuario = repositorio_usuarios.buscar_por_correo(
            session,
            correo,
            bloquear=True,
        )

        if not _usuario_elegible(usuario):
            return MENSAJE_SOLICITUD

        ahora = _ahora()

        cantidad = repositorio.contar_solicitudes_desde(
            session,
            usuario.id,
            ahora - VENTANA_RECUPERACION,
        )

        if cantidad >= MAX_SOLICITUDES_RECUPERACION:
            return MENSAJE_SOLICITUD

        token, expiracion = crear_password_reset_token(
            usuario.id,
        )

        expiracion = expiracion.replace(tzinfo=None)

        registro = PasswordResetToken(
            usuario_id=usuario.id,
            token_hash=hash_token(token),
            created_at=expiracion - DURACION_PASSWORD_RESET,
            expires_at=expiracion,
        )

        repositorio.guardar(session, registro)

        destinatario = usuario.correo

    # La conexion SMTP ocurre fuera de la transaccion.
    try:
        transporte = servicio_correo if servicio_correo is not None else obtener_servicio_correo()

        transporte.enviar_recuperacion(
            destinatario,
            token,
        )

    except ErrorCorreo:
        logger.warning("No se pudo entregar un correo de recuperacion.")

    return MENSAJE_SOLICITUD


def restablecer_contrasena(
    token: str,
    nueva_contrasena: str,
) -> str:
    """Consume el token y actualiza las credenciales atomicamente."""

    usuario_id = validar_password_reset_token(token)
    huella = hash_token(token)

    # Comprobacion preliminar antes del costoso hashing Argon2id.
    with SessionLocal() as session:
        registro = repositorio.buscar_por_hash(
            session,
            huella,
        )

        ahora = _ahora()

        if (
            registro is None
            or registro.usuario_id != usuario_id
            or registro.used_at is not None
            or registro.revoked_at is not None
            or registro.expires_at <= ahora
            or registro.created_at > ahora
        ):
            raise _token_invalido()

    nuevo_hash = hash_password(nueva_contrasena)

    with SessionLocal.begin() as session:
        _serializar_escritura(session)

        # Primero se bloquea la cuenta y despues el token.
        usuario = repositorio_usuarios.obtener(
            session,
            usuario_id,
            bloquear=True,
        )

        if not _usuario_elegible(usuario):
            raise _token_invalido()

        registro = repositorio.buscar_por_hash(
            session,
            huella,
            bloquear=True,
        )

        ahora = _ahora()

        if registro is None or registro.usuario_id != usuario.id:
            raise _token_invalido()

        consumido = repositorio.consumir(
            session,
            registro.id,
            ahora,
        )

        if not consumido:
            raise _token_invalido()

        restablecer_contrasena_usuario_en_sesion(
            session,
            usuario,
            nuevo_hash,
        )

    return MENSAJE_RESTABLECIMIENTO

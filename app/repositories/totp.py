"""Cifrado, QR y escritura concurrente del estado TOTP."""

import os
from io import BytesIO

import qrcode
from cryptography.fernet import Fernet, InvalidToken
from qrcode.image.pure import PyPNGImage
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.errores import ErrorAplicacion
from app.models import FactorTotp


def _cifrado() -> Fernet:
    try:
        return Fernet(os.environ["CONCESIONARIA_TOTP_KEY"].encode("ascii"))
    except (KeyError, ValueError):
        raise ErrorAplicacion(
            503, "TOTP_UNAVAILABLE", "TOTP no está disponible."
        ) from None


def cifrar_secreto(cuenta_id: int, secreto: str) -> bytes:
    return _cifrado().encrypt(f"{cuenta_id}:{secreto}".encode("ascii"))


def descifrar_secreto(factor: FactorTotp) -> str:
    try:
        cuenta, secreto = (
            _cifrado().decrypt(factor.secreto_cifrado).decode("ascii").split(":", 1)
        )
        if cuenta == str(factor.cuenta_id):
            return secreto
    except (InvalidToken, ValueError):
        pass
    raise ErrorAplicacion(503, "TOTP_UNAVAILABLE", "TOTP no está disponible.")


def crear_qr(uri: str) -> bytes:
    imagen = qrcode.make(uri, image_factory=PyPNGImage)
    with BytesIO() as salida:
        imagen.save(salida)
        return salida.getvalue()


def actualizar(session: Session, factor: FactorTotp, **cambios: object) -> None:
    """Aplica el cambio solo si el estado leído sigue vigente."""
    resultado = session.connection().execute(
        update(FactorTotp)
        .where(
            FactorTotp.cuenta_id == factor.cuenta_id,
            FactorTotp.version == factor.version,
        )
        .values(**cambios, version=FactorTotp.version + 1)
    )
    if resultado.rowcount != 1:
        raise ErrorAplicacion(
            409, "TOTP_STATE_CHANGED", "El estado TOTP cambió. Reintenta."
        )

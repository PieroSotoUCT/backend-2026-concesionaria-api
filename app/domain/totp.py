"""Reglas del código TOTP compatible con Google Authenticator."""

import re
from datetime import datetime, timezone

import pyotp


def paso_valido(secreto: str, codigo: str, ahora: int) -> int | None:
    """Devuelve el paso de 30 segundos vigente si coincide el código."""
    if re.fullmatch(r"[0-9]{6}", codigo) is None:
        return None

    totp = pyotp.TOTP(secreto)
    instante = datetime.fromtimestamp(ahora, timezone.utc)
    if totp.verify(codigo, for_time=instante):
        return totp.timecode(instante)
    return None

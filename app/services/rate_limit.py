"""Limita solicitudes de recuperacion antes de programar el envio."""

import hashlib
import hmac
import ipaddress
import math
import os
from datetime import datetime, timedelta, timezone

from app.db import SessionLocal
from app.repositories import rate_limit as repositorio

MAX_SOLICITUDES_IP = 10
VENTANA_IP = timedelta(minutes=15)


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _huella(host: str | None) -> str:
    try:
        ip = ipaddress.ip_address(host or "")
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        origen = str(ip)
    except ValueError:
        origen = "desconocido"
    secreto = os.getenv("CONCESIONARIA_JWT_SECRET", "").encode()
    if len(secreto) < 32:
        raise RuntimeError("CONCESIONARIA_JWT_SECRET debe tener al menos 32 bytes")
    return hmac.new(secreto, f"recuperacion-ip:{origen}".encode(), hashlib.sha256).hexdigest()


def verificar_limite(host: str | None) -> int | None:
    """Reserva un cupo o devuelve segundos de espera, sin consultar usuarios."""
    huella = _huella(host)
    ahora = _ahora()
    with SessionLocal.begin() as session:
        # Limpiar antes del UPSERT evita adquirir filas antiguas despues de la propia.
        repositorio.limpiar_vencidos(session, ahora - VENTANA_IP)
        fin = repositorio.admitir(session, huella, ahora, ahora + VENTANA_IP, MAX_SOLICITUDES_IP)
    if fin is None:
        return None
    return max(1, math.ceil((fin - _ahora()).total_seconds()))

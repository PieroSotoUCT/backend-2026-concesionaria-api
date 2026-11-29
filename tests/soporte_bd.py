"""Entorno de SQLite temporal para procesos de prueba independientes."""

import os
import secrets
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def entorno_base_temporal() -> Iterator[tuple[dict[str, str], Path]]:
    """Entrega entorno y ruta; pasarlos a migracion, fixtures y servidor."""
    temporal = tempfile.TemporaryDirectory(prefix="concesionaria-test-")
    try:
        ruta = Path(temporal.name) / "pruebas.db"
        entorno = os.environ.copy()
        entorno["CONCESIONARIA_DATABASE_URL"] = f"sqlite:///{ruta.as_posix()}"
        entorno["CONCESIONARIA_JWT_SECRET"] = secrets.token_urlsafe(32)
        entorno.pop("CONCESIONARIA_DATOS_DEMO", None)
        yield entorno, ruta
    finally:
        for intento in range(10):
            try:
                temporal.cleanup()
                break
            except PermissionError:
                if intento == 9:
                    raise
                time.sleep(0.2)

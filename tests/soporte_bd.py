"""Entornos SQLite temporales y aislados para las pruebas."""

import os
import secrets
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, event

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def entorno_base_temporal() -> Iterator[tuple[dict[str, str], Path]]:
    """Entrega entorno y ruta para migraciones, fixtures y servidores."""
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


@contextmanager
def base_orm_temporal():
    """Configura una base migrada y restaura las sesiones al finalizar."""
    from app.db import SessionLocal

    with entorno_base_temporal() as (entorno, ruta):
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=PROJECT_ROOT,
            env=entorno,
            check=True,
            capture_output=True,
            text=True,
        )

        motor = create_engine(
            f"sqlite:///{ruta.as_posix()}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(motor, "connect")
        def activar_claves_foraneas(conexion, _registro):
            cursor = conexion.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        motor_anterior = SessionLocal.kw.get("bind")

        try:
            with patch.dict(os.environ, entorno, clear=True):
                SessionLocal.configure(bind=motor)

                yield SessionLocal

        finally:
            SessionLocal.configure(bind=motor_anterior)
            motor.dispose()

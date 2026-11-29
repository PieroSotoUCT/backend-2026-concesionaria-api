"""Funciones auxiliares para crear cuentas de personal en pruebas."""

from uuid import uuid4

from sqlalchemy.orm import Session, sessionmaker

from app.db import SessionLocal
from app.models import Usuario
from app.security import hash_password


def crear_personal_prueba(
    *,
    correo: str | None = None,
    estado: str = "activo",
    fabrica_sesiones: sessionmaker[Session] | None = None,
) -> int:
    """Crea una cuenta de personal y devuelve su identificador real."""
    correo = correo or f"personal-{uuid4().hex}@example.com"

    sesiones = fabrica_sesiones if fabrica_sesiones is not None else SessionLocal

    with sesiones.begin() as session:
        usuario = Usuario(
            cliente_id=None,
            correo=correo.strip().lower(),
            contrasena_hash=hash_password("ContrasenaPersonalPrueba2026!"),
            rol="personal",
            estado=estado,
            intentos_fallidos=0,
        )

        session.add(usuario)
        session.flush()

        return usuario.id

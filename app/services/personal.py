"""Creacion controlada de cuentas de personal desde administracion local."""

from pydantic import EmailStr, TypeAdapter
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.errores import ErrorAplicacion
from app.models import Usuario
from app.repositories.usuarios import buscar_por_correo, normalizar_correo
from app.security import hash_password


def crear_personal(correo: str, password: str) -> int:
    """Crea una cuenta activa sin modificar cuentas existentes."""
    correo = normalizar_correo(str(TypeAdapter(EmailStr).validate_python(correo.strip())))
    clave = hash_password(password)
    try:
        with SessionLocal.begin() as session:
            if buscar_por_correo(session, correo) is not None:
                raise ErrorAplicacion(409, "DUPLICATE_RESOURCE", "La cuenta ya existe")
            usuario = Usuario(correo=correo, contrasena_hash=clave, rol="personal", estado="activo")
            session.add(usuario)
            session.flush()
            return usuario.id
    except IntegrityError:
        raise ErrorAplicacion(409, "DUPLICATE_RESOURCE", "La cuenta ya existe") from None

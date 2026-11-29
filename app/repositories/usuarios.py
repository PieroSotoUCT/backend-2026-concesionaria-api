"""Consultas ORM para la gestion de cuentas de usuario."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Usuario


def normalizar_correo(correo: str) -> str:
    """Elimina espacios exteriores y convierte el correo a minusculas."""
    return correo.strip().lower()


def obtener(
    session: Session,
    usuario_id: int,
    *,
    bloquear: bool = False,
) -> Usuario | None:
    """Busca una cuenta por su identificador."""
    consulta = select(Usuario).where(Usuario.id == usuario_id)

    if bloquear:
        consulta = consulta.with_for_update()

    return session.scalar(consulta)


def buscar_por_correo(
    session: Session,
    correo: str,
    *,
    bloquear: bool = False,
) -> Usuario | None:
    """Busca una cuenta mediante su correo normalizado."""
    consulta = select(Usuario).where(Usuario.correo == normalizar_correo(correo))

    if bloquear:
        consulta = consulta.with_for_update()

    return session.scalar(consulta)


def buscar_por_cliente_id(
    session: Session,
    cliente_id: int,
    *,
    bloquear: bool = False,
) -> Usuario | None:
    """Busca la cuenta asociada a un cliente."""
    consulta = select(Usuario).where(Usuario.cliente_id == cliente_id)

    if bloquear:
        consulta = consulta.with_for_update()

    return session.scalar(consulta)


def guardar(
    session: Session,
    usuario: Usuario,
) -> None:
    """Agrega una cuenta a la sesion de base de datos."""
    usuario.correo = normalizar_correo(usuario.correo)
    session.add(usuario)

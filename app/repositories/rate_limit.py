"""Operaciones atomicas del contador de recuperacion."""

from datetime import datetime

from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as insert_postgresql
from sqlalchemy.dialects.sqlite import insert as insert_sqlite
from sqlalchemy.orm import Session

from app.models import LimiteRecuperacionIP


def admitir(
    session: Session, ip_hash: str, ahora: datetime, fin: datetime, maximo: int
) -> datetime | None:
    """Devuelve None si admite; en caso contrario, el fin de la ventana."""
    tabla = LimiteRecuperacionIP.__table__
    dialecto = session.get_bind().dialect.name
    if dialecto == "sqlite":
        insertar = insert_sqlite
    elif dialecto == "postgresql":
        insertar = insert_postgresql
    else:
        raise RuntimeError("Dialectos admitidos: SQLite y PostgreSQL")
    vencida = tabla.c.ventana_fin <= ahora
    consulta = insertar(tabla).values(
        ip_hash=ip_hash, solicitudes=1, ventana_inicio=ahora, ventana_fin=fin
    )
    consulta = consulta.on_conflict_do_update(
        index_elements=[tabla.c.ip_hash],
        set_={
            "solicitudes": case((vencida, 1), else_=tabla.c.solicitudes + 1),
            "ventana_inicio": case((vencida, ahora), else_=tabla.c.ventana_inicio),
            "ventana_fin": case((vencida, fin), else_=tabla.c.ventana_fin),
        },
        where=or_(vencida, tabla.c.solicitudes < maximo),
    ).returning(tabla.c.ip_hash)
    if session.scalar(consulta) is not None:
        return None
    return session.execute(
        select(tabla.c.ventana_fin).where(tabla.c.ip_hash == ip_hash)
    ).scalar_one()


def limpiar_vencidos(session: Session, antes: datetime) -> None:
    """Elimina contadores antiguos; conserva un margen frente a concurrencia."""
    session.execute(delete(LimiteRecuperacionIP).where(LimiteRecuperacionIP.ventana_fin <= antes))

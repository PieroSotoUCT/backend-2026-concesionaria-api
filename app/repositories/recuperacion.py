"""Persistencia de tokens de recuperacion de contrasena."""

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import PasswordResetToken


def guardar(
    session: Session,
    token: PasswordResetToken,
) -> PasswordResetToken:
    """Incorpora un token a la transaccion actual."""
    session.add(token)
    session.flush()

    return token


def buscar_por_hash(
    session: Session,
    token_hash: str,
    *,
    bloquear: bool = False,
) -> PasswordResetToken | None:
    """Busca un token mediante su huella persistida."""
    consulta = select(PasswordResetToken).where(
        PasswordResetToken.token_hash == token_hash,
    )

    if bloquear:
        consulta = consulta.with_for_update()

    return session.scalar(consulta)


def contar_solicitudes_desde(
    session: Session,
    usuario_id: int,
    desde: datetime,
) -> int:
    """Cuenta los tokens emitidos para una cuenta desde una fecha."""
    consulta = (
        select(func.count())
        .select_from(PasswordResetToken)
        .where(
            PasswordResetToken.usuario_id == usuario_id,
            PasswordResetToken.created_at >= desde,
        )
    )

    return int(session.scalar(consulta) or 0)


def consumir(
    session: Session,
    token_id: int,
    ahora: datetime,
) -> bool:
    """Consume un token vigente mediante una actualizacion condicional."""
    resultado = session.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.id == token_id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
            PasswordResetToken.expires_at > ahora,
            PasswordResetToken.created_at <= ahora,
        )
        .values(used_at=ahora)
    )

    return resultado.rowcount == 1


def revocar_pendientes(
    session: Session,
    usuario_id: int,
    ahora: datetime,
) -> int:
    """Revoca los tokens vigentes y pendientes de una cuenta."""
    resultado = session.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.usuario_id == usuario_id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
            PasswordResetToken.expires_at > ahora,
        )
        .values(revoked_at=ahora)
    )

    return resultado.rowcount

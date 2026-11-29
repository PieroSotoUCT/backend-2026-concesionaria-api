"""Impide mas de una reserva activa por vehiculo."""

import sqlalchemy as sa

from alembic import op

revision = "20261128_reserva_activa_unica"
down_revision = "20261127_auth_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_reserva_activa_vehiculo",
        "reservas",
        ["vehiculo_id"],
        unique=True,
        postgresql_where=sa.text("estado = 'activa'"),
        sqlite_where=sa.text("estado = 'activa'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_reserva_activa_vehiculo",
        table_name="reservas",
    )

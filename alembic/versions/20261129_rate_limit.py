"""Crea contadores persistentes de recuperacion por IP."""

import sqlalchemy as sa

from alembic import op

revision = "20261129_rate_limit"
down_revision = "20261129_password_reset"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "limites_recuperacion_ip",
        sa.Column("ip_hash", sa.String(64), primary_key=True),
        sa.Column("solicitudes", sa.Integer(), nullable=False),
        sa.Column("ventana_inicio", sa.DateTime(), nullable=False),
        sa.Column("ventana_fin", sa.DateTime(), nullable=False),
        sa.CheckConstraint("solicitudes > 0", name="ck_limite_ip_solicitudes"),
        sa.CheckConstraint("ventana_fin > ventana_inicio", name="ck_limite_ip_ventana"),
    )
    op.create_index("ix_limite_ip_ventana_fin", "limites_recuperacion_ip", ["ventana_fin"])


def downgrade() -> None:
    op.drop_index("ix_limite_ip_ventana_fin", table_name="limites_recuperacion_ip")
    op.drop_table("limites_recuperacion_ip")

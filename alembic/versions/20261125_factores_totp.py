"""Almacena el segundo factor del personal."""

import sqlalchemy as sa

from alembic import op

revision = "20261125_factores_totp"
down_revision = "20261101_ids_sin_reuso"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "factores_totp",
        sa.Column("cuenta_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("secreto_cifrado", sa.LargeBinary(), nullable=False),
        sa.Column("ultimo_paso", sa.BigInteger()),
        sa.Column("desafio_hash", sa.String(64), unique=True),
        sa.Column("vence_en", sa.BigInteger()),
        sa.Column("intentos_fallidos", sa.Integer(), nullable=False),
        sa.Column("ventana_hasta", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("factores_totp")

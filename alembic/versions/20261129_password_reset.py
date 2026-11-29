"""Crea el almacenamiento de tokens de recuperacion de contrasena."""

import sqlalchemy as sa

from alembic import op

revision = "20261129_password_reset"
down_revision = "20261129_credenciales_usuario"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea la tabla de tokens de recuperacion."""

    op.create_table(
        "password_reset_tokens",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "token_hash",
            sa.String(64),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(),
            nullable=False,
        ),
        sa.Column(
            "used_at",
            sa.DateTime(),
            nullable=True,
        ),
        sa.Column(
            "revoked_at",
            sa.DateTime(),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.UniqueConstraint(
            "token_hash",
            name="uq_password_reset_token_hash",
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name="ck_reset_token_expiracion",
        ),
        sqlite_autoincrement=True,
    )

    op.create_index(
        "ix_password_reset_tokens_usuario_id",
        "password_reset_tokens",
        ["usuario_id"],
    )


def downgrade() -> None:
    """Elimina el almacenamiento de tokens de recuperacion."""

    op.drop_index(
        "ix_password_reset_tokens_usuario_id",
        table_name="password_reset_tokens",
    )

    op.drop_table("password_reset_tokens")

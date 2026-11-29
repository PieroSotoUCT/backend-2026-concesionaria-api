"""Crea cuentas de usuario independientes y conserva credenciales existentes."""

import sqlalchemy as sa

from alembic import op

revision = "20261128_usuarios"
down_revision = "20261128_reserva_activa_unica"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conexion = op.get_bind()

    clientes = sa.table(
        "clientes",
        sa.column("id", sa.Integer()),
        sa.column("correo", sa.String(254)),
        sa.column("contrasena_hash", sa.String(256)),
    )

    registros = (
        conexion.execute(
            sa.select(
                clientes.c.id,
                clientes.c.correo,
                clientes.c.contrasena_hash,
            )
            .where(clientes.c.contrasena_hash.is_not(None))
            .order_by(clientes.c.id)
        )
        .mappings()
        .all()
    )

    cuentas = []
    correos_registrados: set[str] = set()

    for registro in registros:
        correo = registro["correo"].strip().lower()

        if not correo:
            raise RuntimeError("No se puede migrar un cliente con credenciales y correo vacio.")

        if correo in correos_registrados:
            raise RuntimeError(
                "Existen correos duplicados entre clientes con credenciales. "
                "Resolver los conflictos antes de ejecutar la migracion."
            )

        correos_registrados.add(correo)

        cuentas.append(
            {
                "cliente_id": registro["id"],
                "correo": correo,
                "contrasena_hash": registro["contrasena_hash"],
                "rol": "cliente",
                "estado": "activo",
                "intentos_fallidos": 0,
            }
        )

    usuarios = op.create_table(
        "usuarios",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "cliente_id",
            sa.Integer(),
            sa.ForeignKey("clientes.id"),
            nullable=True,
        ),
        sa.Column(
            "correo",
            sa.String(254),
            nullable=False,
        ),
        sa.Column(
            "contrasena_hash",
            sa.String(256),
            nullable=False,
        ),
        sa.Column(
            "rol",
            sa.String(20),
            nullable=False,
        ),
        sa.Column(
            "estado",
            sa.String(20),
            nullable=False,
            server_default="activo",
        ),
        sa.Column(
            "intentos_fallidos",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "bloqueado_hasta",
            sa.DateTime(),
            nullable=True,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "correo",
            name="uq_usuarios_correo",
        ),
        sa.UniqueConstraint(
            "cliente_id",
            name="uq_usuarios_cliente_id",
        ),
        sa.CheckConstraint(
            "rol IN ('cliente', 'personal')",
            name="ck_usuarios_rol",
        ),
        sa.CheckConstraint(
            "estado IN ('activo', 'inactivo')",
            name="ck_usuarios_estado",
        ),
        sa.CheckConstraint(
            "intentos_fallidos >= 0",
            name="ck_usuarios_intentos_fallidos",
        ),
        sa.CheckConstraint(
            "(rol = 'cliente' AND cliente_id IS NOT NULL) OR "
            "(rol = 'personal' AND cliente_id IS NULL)",
            name="ck_usuarios_rol_cliente",
        ),
        sqlite_autoincrement=True,
    )

    if cuentas:
        conexion.execute(usuarios.insert(), cuentas)


def downgrade() -> None:
    op.drop_table("usuarios")

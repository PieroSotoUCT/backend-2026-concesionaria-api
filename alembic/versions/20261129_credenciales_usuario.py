"""Consolida las credenciales de autenticacion en la tabla usuarios."""

import sqlalchemy as sa

from alembic import op

revision = "20261129_credenciales_usuario"
down_revision = "20261128_usuarios"
branch_labels = None
depends_on = None


def _tabla_clientes():
    return sa.table(
        "clientes",
        sa.column("id", sa.Integer()),
        sa.column("correo", sa.String(254)),
        sa.column("contrasena_hash", sa.String(256)),
    )


def _tabla_usuarios():
    return sa.table(
        "usuarios",
        sa.column("id", sa.Integer()),
        sa.column("cliente_id", sa.Integer()),
        sa.column("correo", sa.String(254)),
        sa.column("contrasena_hash", sa.String(256)),
        sa.column("rol", sa.String(20)),
        sa.column("estado", sa.String(20)),
        sa.column("intentos_fallidos", sa.Integer()),
    )


def _tabla_principales():
    return sa.table(
        "auth_principals",
        sa.column("tipo", sa.String()),
        sa.column("principal_id", sa.Integer()),
        sa.column("token_version", sa.Integer()),
    )


def upgrade() -> None:
    """Migra credenciales pendientes y elimina la columna antigua."""
    conexion = op.get_bind()

    clientes = _tabla_clientes()
    usuarios = _tabla_usuarios()
    principales = _tabla_principales()

    cuentas_existentes = (
        conexion.execute(
            sa.select(
                usuarios.c.cliente_id,
                usuarios.c.correo,
            )
        )
        .mappings()
        .all()
    )

    clientes_con_usuario = {
        cuenta["cliente_id"] for cuenta in cuentas_existentes if cuenta["cliente_id"] is not None
    }

    correos_registrados = {cuenta["correo"].strip().lower() for cuenta in cuentas_existentes}

    credenciales_antiguas = (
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

    cuentas_pendientes = []

    for registro in credenciales_antiguas:
        cliente_id = registro["id"]

        # La cuenta vigente siempre tiene prioridad.
        if cliente_id in clientes_con_usuario:
            continue

        correo = registro["correo"].strip().lower()

        if not correo:
            raise RuntimeError("No se puede consolidar una credencial con correo vacio.")

        if correo in correos_registrados:
            raise RuntimeError(
                "Existen correos duplicados durante la consolidacion. "
                "Resolver los conflictos antes de continuar."
            )

        correos_registrados.add(correo)

        cuentas_pendientes.append(
            {
                "cliente_id": cliente_id,
                "correo": correo,
                "contrasena_hash": registro["contrasena_hash"],
                "rol": "cliente",
                "estado": "activo",
                "intentos_fallidos": 0,
            }
        )

    # No modificar datos hasta completar las validaciones.
    if cuentas_pendientes:
        conexion.execute(
            usuarios.insert(),
            cuentas_pendientes,
        )

    # Garantizar que las cuentas de clientes tengan identidad
    # de autenticacion sin alterar versiones existentes.
    clientes_autenticados = (
        conexion.execute(
            sa.select(usuarios.c.cliente_id).where(
                usuarios.c.rol == "cliente",
                usuarios.c.cliente_id.is_not(None),
            )
        )
        .scalars()
        .all()
    )

    principales_existentes = set(
        conexion.execute(
            sa.select(principales.c.principal_id).where(
                principales.c.tipo == "cliente",
            )
        ).scalars()
    )

    principales_pendientes = [
        {
            "tipo": "cliente",
            "principal_id": cliente_id,
            "token_version": 0,
        }
        for cliente_id in clientes_autenticados
        if cliente_id not in principales_existentes
    ]

    if principales_pendientes:
        conexion.execute(
            principales.insert(),
            principales_pendientes,
        )

    op.drop_column("clientes", "contrasena_hash")


def downgrade() -> None:
    """Restaura la columna antigua con las credenciales vigentes."""
    op.add_column(
        "clientes",
        sa.Column(
            "contrasena_hash",
            sa.String(256),
            nullable=True,
        ),
    )

    conexion = op.get_bind()

    clientes = _tabla_clientes()
    usuarios = _tabla_usuarios()

    cuentas = (
        conexion.execute(
            sa.select(
                usuarios.c.cliente_id,
                usuarios.c.contrasena_hash,
            ).where(
                usuarios.c.rol == "cliente",
                usuarios.c.cliente_id.is_not(None),
            )
        )
        .mappings()
        .all()
    )

    for cuenta in cuentas:
        conexion.execute(
            clientes.update()
            .where(clientes.c.id == cuenta["cliente_id"])
            .values(
                contrasena_hash=cuenta["contrasena_hash"],
            )
        )

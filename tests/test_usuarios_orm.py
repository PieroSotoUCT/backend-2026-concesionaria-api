"""Pruebas de integracion del modelo Usuario y su migracion."""

import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing

from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Cliente, Usuario
from app.security import hash_password, verify_password
from tests.soporte_bd import entorno_base_temporal

REVISION_ANTERIOR = "20261128_reserva_activa_unica"
REVISION_USUARIOS = "20261128_usuarios"


def _migrar(
    entorno: dict[str, str],
    operacion: str = "upgrade",
    revision: str = "head",
    *,
    comprobar: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Ejecuta Alembic sobre una base de datos temporal."""
    return subprocess.run(
        [sys.executable, "-m", "alembic", operacion, revision],
        env=entorno,
        capture_output=True,
        text=True,
        check=comprobar,
    )


def _insertar_cliente(
    conexion: sqlite3.Connection,
    rut: str,
    correo: str,
    contrasena_hash: str | None = None,
) -> int:
    """Inserta un cliente en el esquema anterior a Usuario."""
    cursor = conexion.execute(
        """
        INSERT INTO clientes (
            rut, nombre, correo, telefono,
            direccion, contrasena_hash
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            rut,
            "Cliente de prueba",
            correo,
            "912345678",
            "Direccion de prueba",
            contrasena_hash,
        ),
    )
    return cursor.lastrowid


class PruebasMigracionUsuarios(unittest.TestCase):
    """Comprueba la evolucion del esquema y la conservacion de datos."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.password = "ContrasenaSegura2026!"
        cls.clave_hash = hash_password(cls.password)

    def test_migracion_desde_cero(self) -> None:
        with entorno_base_temporal() as (entorno, ruta):
            _migrar(entorno, revision=REVISION_USUARIOS)

            with closing(sqlite3.connect(ruta)) as conexion:
                columnas = {fila[1] for fila in conexion.execute("PRAGMA table_info(usuarios)")}

                revision = conexion.execute("SELECT version_num FROM alembic_version").fetchone()[0]

                cantidad = conexion.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]

            self.assertEqual(revision, REVISION_USUARIOS)
            self.assertEqual(cantidad, 0)
            self.assertEqual(
                columnas,
                {
                    "id",
                    "cliente_id",
                    "correo",
                    "contrasena_hash",
                    "rol",
                    "estado",
                    "intentos_fallidos",
                    "bloqueado_hasta",
                    "creado_en",
                },
            )

    def test_migracion_conserva_credenciales_e_identidad(self) -> None:
        with entorno_base_temporal() as (entorno, ruta):
            _migrar(entorno, revision=REVISION_ANTERIOR)

            with closing(sqlite3.connect(ruta)) as conexion:
                with conexion:
                    cliente_id = _insertar_cliente(
                        conexion,
                        "12345678-9",
                        "Cliente@Example.com",
                        self.clave_hash,
                    )

                    conexion.execute(
                        """
                        INSERT INTO auth_principals (
                            tipo, principal_id, token_version
                        )
                        VALUES (?, ?, ?)
                        """,
                        ("cliente", cliente_id, 3),
                    )

            _migrar(entorno, revision=REVISION_USUARIOS)

            with closing(sqlite3.connect(ruta)) as conexion:
                usuario = conexion.execute(
                    """
                    SELECT cliente_id, correo, contrasena_hash,
                           rol, estado, intentos_fallidos
                    FROM usuarios
                    """
                ).fetchone()

                cliente = conexion.execute(
                    """
                    SELECT id, correo, contrasena_hash
                    FROM clientes
                    WHERE id = ?
                    """,
                    (cliente_id,),
                ).fetchone()

                principal = conexion.execute(
                    """
                    SELECT principal_id, token_version
                    FROM auth_principals
                    WHERE tipo = 'cliente'
                    """
                ).fetchone()

            self.assertEqual(
                usuario,
                (
                    cliente_id,
                    "cliente@example.com",
                    self.clave_hash,
                    "cliente",
                    "activo",
                    0,
                ),
            )

            self.assertTrue(verify_password(self.password, usuario[2]))

            self.assertEqual(
                cliente,
                (
                    cliente_id,
                    "Cliente@Example.com",
                    self.clave_hash,
                ),
            )

            self.assertEqual(principal, (cliente_id, 3))

    def test_cliente_sin_contrasena_no_genera_usuario(self) -> None:
        with entorno_base_temporal() as (entorno, ruta):
            _migrar(entorno, revision=REVISION_ANTERIOR)

            with closing(sqlite3.connect(ruta)) as conexion:
                with conexion:
                    _insertar_cliente(
                        conexion,
                        "12345678-9",
                        "cliente@example.com",
                    )

            _migrar(entorno, revision=REVISION_USUARIOS)

            with closing(sqlite3.connect(ruta)) as conexion:
                clientes = conexion.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]

                usuarios = conexion.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]

            self.assertEqual(clientes, 1)
            self.assertEqual(usuarios, 0)

    def test_migracion_rechaza_correos_duplicados(self) -> None:
        with entorno_base_temporal() as (entorno, ruta):
            _migrar(entorno, revision=REVISION_ANTERIOR)

            with closing(sqlite3.connect(ruta)) as conexion:
                with conexion:
                    _insertar_cliente(
                        conexion,
                        "12345678-9",
                        "Cliente@Example.com",
                        self.clave_hash,
                    )

                    _insertar_cliente(
                        conexion,
                        "98765432-1",
                        "cliente@example.com",
                        self.clave_hash,
                    )

            resultado = _migrar(
                entorno,
                revision=REVISION_USUARIOS,
                comprobar=False,
            )

            self.assertNotEqual(resultado.returncode, 0)

            self.assertIn(
                "correos duplicados",
                resultado.stderr + resultado.stdout,
            )

            with closing(sqlite3.connect(ruta)) as conexion:
                cantidad = conexion.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]

                tabla = conexion.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                    AND name = 'usuarios'
                    """
                ).fetchone()

                revision = conexion.execute("SELECT version_num FROM alembic_version").fetchone()[0]

            self.assertEqual(cantidad, 2)
            self.assertIsNone(tabla)
            self.assertEqual(revision, REVISION_ANTERIOR)

    def test_downgrade_conserva_clientes_y_credenciales(self) -> None:
        with entorno_base_temporal() as (entorno, ruta):
            _migrar(entorno, revision=REVISION_ANTERIOR)

            with closing(sqlite3.connect(ruta)) as conexion:
                with conexion:
                    cliente_id = _insertar_cliente(
                        conexion,
                        "12345678-9",
                        "cliente@example.com",
                        self.clave_hash,
                    )

            _migrar(entorno, revision=REVISION_USUARIOS)

            _migrar(
                entorno,
                operacion="downgrade",
                revision=REVISION_ANTERIOR,
            )

            with closing(sqlite3.connect(ruta)) as conexion:
                tabla = conexion.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                    AND name = 'usuarios'
                    """
                ).fetchone()

                cliente = conexion.execute(
                    """
                    SELECT id, contrasena_hash
                    FROM clientes
                    WHERE id = ?
                    """,
                    (cliente_id,),
                ).fetchone()

                revision = conexion.execute("SELECT version_num FROM alembic_version").fetchone()[0]

            self.assertIsNone(tabla)
            self.assertEqual(
                cliente,
                (cliente_id, self.clave_hash),
            )
            self.assertEqual(revision, REVISION_ANTERIOR)


class PruebasUsuarioORM(unittest.TestCase):
    """Comprueba restricciones y relaciones del modelo Usuario."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.clave_hash = hash_password("ContrasenaSegura2026!")

    def setUp(self) -> None:
        contexto = entorno_base_temporal()
        entorno, _ = contexto.__enter__()

        self.addCleanup(
            contexto.__exit__,
            None,
            None,
            None,
        )

        _migrar(entorno)

        self.engine = create_engine(entorno["CONCESIONARIA_DATABASE_URL"])

        self.addCleanup(self.engine.dispose)

        @event.listens_for(self.engine, "connect")
        def activar_claves_foraneas(
            dbapi_connection,
            _connection_record,
        ) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        with Session(self.engine) as session:
            with session.begin():
                cliente = Cliente(
                    rut="12345678-9",
                    nombre="Cliente de prueba",
                    correo="cliente@example.com",
                    telefono="912345678",
                    direccion="Direccion de prueba",
                )

                session.add(cliente)
                session.flush()

                self.cliente_id = cliente.id

    def _crear_usuario(self, **cambios) -> Usuario:
        datos = {
            "cliente_id": self.cliente_id,
            "correo": "cliente@example.com",
            "contrasena_hash": self.clave_hash,
            "rol": "cliente",
        }

        datos.update(cambios)

        return Usuario(**datos)

    def _comprobar_rechazo(self, usuario: Usuario) -> None:
        with Session(self.engine) as session:
            session.add(usuario)

            with self.assertRaises(IntegrityError):
                session.commit()

            session.rollback()

    def test_correo_duplicado_se_rechaza(self) -> None:
        with Session(self.engine) as session:
            session.add(self._crear_usuario())
            session.commit()

        self._comprobar_rechazo(
            self._crear_usuario(
                cliente_id=None,
                rol="personal",
            )
        )

    def test_cliente_no_puede_tener_dos_usuarios(self) -> None:
        with Session(self.engine) as session:
            session.add(self._crear_usuario())
            session.commit()

        self._comprobar_rechazo(
            self._crear_usuario(
                correo="otro@example.com",
            )
        )

    def test_cliente_inexistente_se_rechaza(self) -> None:
        self._comprobar_rechazo(
            self._crear_usuario(
                cliente_id=999999,
            )
        )

    def test_rol_invalido_se_rechaza(self) -> None:
        self._comprobar_rechazo(
            self._crear_usuario(
                rol="desconocido",
            )
        )

    def test_estado_invalido_se_rechaza(self) -> None:
        self._comprobar_rechazo(
            self._crear_usuario(
                estado="desconocido",
            )
        )

    def test_intentos_negativos_se_rechazan(self) -> None:
        self._comprobar_rechazo(
            self._crear_usuario(
                intentos_fallidos=-1,
            )
        )

    def test_relacion_incompatible_con_rol_se_rechaza(self) -> None:
        casos = (
            {"rol": "cliente", "cliente_id": None},
            {
                "rol": "personal",
                "cliente_id": self.cliente_id,
            },
        )

        for caso in casos:
            with self.subTest(caso=caso):
                self._comprobar_rechazo(self._crear_usuario(**caso))

    def test_valores_predeterminados_y_relacion(self) -> None:
        with Session(self.engine) as session:
            session.add(self._crear_usuario())
            session.commit()

        with Session(self.engine) as session:
            usuario = session.scalar(select(Usuario).where(Usuario.cliente_id == self.cliente_id))

            self.assertIsNotNone(usuario)
            self.assertEqual(usuario.estado, "activo")
            self.assertEqual(usuario.intentos_fallidos, 0)
            self.assertIsNone(usuario.bloqueado_hasta)
            self.assertIsNotNone(usuario.creado_en)

            self.assertEqual(
                usuario.cliente.id,
                self.cliente_id,
            )

            self.assertEqual(
                usuario.cliente.usuario.id,
                usuario.id,
            )

    def test_personal_puede_existir_sin_cliente(self) -> None:
        with Session(self.engine) as session:
            usuario = self._crear_usuario(
                cliente_id=None,
                correo="personal@example.com",
                rol="personal",
            )

            session.add(usuario)
            session.commit()

            self.assertIsNotNone(usuario.id)
            self.assertIsNone(usuario.cliente_id)
            self.assertIsNone(usuario.cliente)
            self.assertEqual(usuario.rol, "personal")


if __name__ == "__main__":
    unittest.main()

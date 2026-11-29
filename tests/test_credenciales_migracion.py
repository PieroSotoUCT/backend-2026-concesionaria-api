"""Pruebas de consolidacion de credenciales en Usuario."""

import sqlite3
import unittest
from contextlib import closing

from app.security import hash_password, verify_password
from tests.soporte_bd import entorno_base_temporal
from tests.test_usuarios_orm import _insertar_cliente, _migrar

REVISION_ANTERIOR = "20261128_usuarios"
REVISION_ACTUAL = "20261129_credenciales_usuario"


class PruebasConsolidacionCredenciales(unittest.TestCase):
    """Comprueba la conservacion de credenciales durante la migracion."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.password_antigua = "ContrasenaAntigua2026!"
        cls.password_vigente = "ContrasenaVigente2026!"

        cls.hash_antiguo = hash_password(cls.password_antigua)
        cls.hash_vigente = hash_password(cls.password_vigente)

    def setUp(self) -> None:
        self.entorno, self.ruta = self.enterContext(entorno_base_temporal())

        _migrar(
            self.entorno,
            revision=REVISION_ANTERIOR,
        )

    def _crear_cliente(
        self,
        *,
        rut="12345678-9",
        correo="cliente@example.com",
        clave_hash=None,
    ):
        with closing(sqlite3.connect(self.ruta)) as conexion:
            with conexion:
                return _insertar_cliente(
                    conexion,
                    rut,
                    correo,
                    clave_hash,
                )

    def _crear_usuario(
        self,
        cliente_id,
        *,
        correo="cliente@example.com",
        clave_hash=None,
    ):
        with closing(sqlite3.connect(self.ruta)) as conexion:
            with conexion:
                cursor = conexion.execute(
                    """
                    INSERT INTO usuarios (
                        cliente_id,
                        correo,
                        contrasena_hash,
                        rol,
                        estado,
                        intentos_fallidos
                    )
                    VALUES (?, ?, ?, 'cliente', 'activo', 0)
                    """,
                    (
                        cliente_id,
                        correo,
                        clave_hash or self.hash_vigente,
                    ),
                )

                return cursor.lastrowid

    def _crear_principal(self, cliente_id, version):
        with closing(sqlite3.connect(self.ruta)) as conexion:
            with conexion:
                conexion.execute(
                    """
                    INSERT INTO auth_principals (
                        tipo,
                        principal_id,
                        token_version
                    )
                    VALUES ('cliente', ?, ?)
                    """,
                    (cliente_id, version),
                )

    def _consultar(self, consulta, parametros=()):
        with closing(sqlite3.connect(self.ruta)) as conexion:
            return conexion.execute(
                consulta,
                parametros,
            ).fetchall()

    def _columnas_clientes(self):
        return {fila[1] for fila in self._consultar("PRAGMA table_info(clientes)")}

    def _upgrade(self):
        _migrar(
            self.entorno,
            revision=REVISION_ACTUAL,
        )

    def _downgrade(self):
        _migrar(
            self.entorno,
            operacion="downgrade",
            revision=REVISION_ANTERIOR,
        )

    def test_elimina_columna_antigua(self):
        self.assertIn(
            "contrasena_hash",
            self._columnas_clientes(),
        )

        self._upgrade()

        self.assertNotIn(
            "contrasena_hash",
            self._columnas_clientes(),
        )

        self.assertEqual(
            self._consultar("SELECT version_num FROM alembic_version"),
            [(REVISION_ACTUAL,)],
        )

    def test_migra_credenciales_pendientes(self):
        cliente_id = self._crear_cliente(
            correo="Cliente@Example.com",
            clave_hash=self.hash_antiguo,
        )

        self._upgrade()

        usuarios = self._consultar(
            """
            SELECT cliente_id, correo, contrasena_hash,
                   rol, estado, intentos_fallidos
            FROM usuarios
            """
        )

        self.assertEqual(
            usuarios,
            [
                (
                    cliente_id,
                    "cliente@example.com",
                    self.hash_antiguo,
                    "cliente",
                    "activo",
                    0,
                )
            ],
        )

        self.assertTrue(
            verify_password(
                self.password_antigua,
                usuarios[0][2],
            )
        )

        self.assertEqual(
            self._consultar(
                """
                SELECT principal_id, token_version
                FROM auth_principals
                WHERE tipo = 'cliente'
                """
            ),
            [(cliente_id, 0)],
        )

    def test_conserva_contrasena_vigente(self):
        cliente_id = self._crear_cliente(
            clave_hash=self.hash_antiguo,
        )

        usuario_id = self._crear_usuario(
            cliente_id,
            clave_hash=self.hash_vigente,
        )

        self._upgrade()

        usuarios = self._consultar(
            """
            SELECT id, contrasena_hash
            FROM usuarios
            WHERE cliente_id = ?
            """,
            (cliente_id,),
        )

        self.assertEqual(
            usuarios,
            [(usuario_id, self.hash_vigente)],
        )

        self.assertTrue(
            verify_password(
                self.password_vigente,
                usuarios[0][1],
            )
        )

        self.assertFalse(
            verify_password(
                self.password_antigua,
                usuarios[0][1],
            )
        )

    def test_conserva_version_de_autenticacion(self):
        cliente_id = self._crear_cliente(
            clave_hash=self.hash_antiguo,
        )

        self._crear_usuario(cliente_id)
        self._crear_principal(cliente_id, 7)

        self._upgrade()

        self.assertEqual(
            self._consultar(
                """
                SELECT principal_id, token_version
                FROM auth_principals
                WHERE tipo = 'cliente'
                """
            ),
            [(cliente_id, 7)],
        )

    def test_conserva_cliente_sin_cuenta(self):
        cliente_id = self._crear_cliente()

        self._upgrade()

        self.assertEqual(
            self._consultar("SELECT id FROM clientes"),
            [(cliente_id,)],
        )

        self.assertEqual(
            self._consultar("SELECT COUNT(*) FROM usuarios"),
            [(0,)],
        )

        self.assertEqual(
            self._consultar("SELECT COUNT(*) FROM auth_principals"),
            [(0,)],
        )

    def test_conflicto_de_correo_conserva_credenciales(self):
        cliente_id = self._crear_cliente(
            clave_hash=self.hash_antiguo,
        )

        self._crear_usuario(cliente_id)

        segundo_id = self._crear_cliente(
            rut="98765432-1",
            correo="CLIENTE@EXAMPLE.COM",
            clave_hash=self.hash_antiguo,
        )

        resultado = _migrar(
            self.entorno,
            revision=REVISION_ACTUAL,
            comprobar=False,
        )

        self.assertNotEqual(
            resultado.returncode,
            0,
        )

        self.assertIn(
            "correos duplicados",
            resultado.stdout + resultado.stderr,
        )

        self.assertIn(
            "contrasena_hash",
            self._columnas_clientes(),
        )

        self.assertEqual(
            self._consultar(
                """
                SELECT contrasena_hash
                FROM clientes
                WHERE id = ?
                """,
                (segundo_id,),
            ),
            [(self.hash_antiguo,)],
        )

        self.assertEqual(
            self._consultar("SELECT COUNT(*) FROM usuarios"),
            [(1,)],
        )

        self.assertEqual(
            self._consultar("SELECT version_num FROM alembic_version"),
            [(REVISION_ANTERIOR,)],
        )

    def test_downgrade_restaura_hash_vigente(self):
        cliente_id = self._crear_cliente(
            clave_hash=self.hash_antiguo,
        )

        self._crear_usuario(
            cliente_id,
            clave_hash=self.hash_vigente,
        )

        self._upgrade()
        self._downgrade()

        self.assertIn(
            "contrasena_hash",
            self._columnas_clientes(),
        )

        self.assertEqual(
            self._consultar(
                """
                SELECT contrasena_hash
                FROM clientes
                WHERE id = ?
                """,
                (cliente_id,),
            ),
            [(self.hash_vigente,)],
        )

    def test_ciclo_completo_de_migracion(self):
        cliente_id = self._crear_cliente(
            clave_hash=self.hash_antiguo,
        )

        self._crear_usuario(
            cliente_id,
            clave_hash=self.hash_vigente,
        )

        self._crear_principal(cliente_id, 5)

        self._upgrade()
        self._downgrade()
        self._upgrade()

        self.assertNotIn(
            "contrasena_hash",
            self._columnas_clientes(),
        )

        self.assertEqual(
            self._consultar(
                """
                SELECT cliente_id, contrasena_hash
                FROM usuarios
                """
            ),
            [(cliente_id, self.hash_vigente)],
        )

        self.assertEqual(
            self._consultar(
                """
                SELECT principal_id, token_version
                FROM auth_principals
                WHERE tipo = 'cliente'
                """
            ),
            [(cliente_id, 5)],
        )

        self.assertEqual(
            self._consultar("PRAGMA foreign_key_check"),
            [],
        )


if __name__ == "__main__":
    unittest.main()

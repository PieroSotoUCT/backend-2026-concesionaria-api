"""Pruebas E2E de autorizacion mediante un servidor HTTP independiente."""

import json
import socket
import subprocess
import sys
import time
import unittest
from urllib.error import URLError

from tests.soporte_bd import PROJECT_ROOT, entorno_base_temporal
from tests.test_autenticacion_http import solicitar

EMITIR_SESION_PERSONAL = """
import json
import sys

from app.services.autenticacion import emitir_sesion_personal_tras_mfa
from tests.soporte_personal import crear_personal_prueba

personal_id = crear_personal_prueba()
permisos = set(json.loads(sys.argv[1]))

tokens = emitir_sesion_personal_tras_mfa(
    personal_id,
    permisos,
)

print(json.dumps({
    "access_token": tokens.access_token,
    "refresh_token": tokens.refresh_token,
}))
"""


class PruebasAutorizacionE2E(unittest.TestCase):
    """Comprueba permisos y persistencia mediante peticiones HTTP reales."""

    def setUp(self):
        self.entorno, _ = self.enterContext(entorno_base_temporal())

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=PROJECT_ROOT,
            env=self.entorno,
            check=True,
            capture_output=True,
            text=True,
        )

        with socket.socket() as conexion:
            conexion.bind(("127.0.0.1", 0))
            puerto = conexion.getsockname()[1]

        self.url = f"http://127.0.0.1:{puerto}"

        self.proceso = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(puerto),
                "--log-level",
                "warning",
                "--no-proxy-headers",
            ],
            cwd=PROJECT_ROOT,
            env=self.entorno,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )

        self.addCleanup(self._detener_servidor)

        limite = time.monotonic() + 15

        while time.monotonic() < limite:
            if self.proceso.poll() is not None:
                self.fail("El servidor termino antes de iniciar")

            try:
                estado, _, _ = solicitar(
                    self.url,
                    "GET",
                    "/health",
                )

                if estado == 200:
                    return

            except (URLError, TimeoutError):
                pass

            time.sleep(0.1)

        self.fail("El servidor no inicio a tiempo")

    def _detener_servidor(self):
        """Finaliza el servidor antes de eliminar la base temporal."""
        if self.proceso.poll() is None:
            self.proceso.terminate()

            try:
                self.proceso.wait(timeout=10)

            except subprocess.TimeoutExpired:
                self.proceso.kill()
                self.proceso.wait(timeout=5)

    def _registrar_cliente(self):
        """Registra un cliente utilizando el endpoint publico."""
        estado, cuerpo, _ = solicitar(
            self.url,
            "POST",
            "/auth/registro",
            {
                "rut": "12345678-5",
                "nombre": "Cliente Autorizacion E2E",
                "correo": "cliente-e2e@example.com",
                "telefono": "912345678",
                "direccion": "Temuco",
                "contrasena": "ContrasenaSegura2026!",
            },
        )

        self.assertEqual(estado, 201)

        return cuerpo["access_token"]

    def _crear_personal(self, permisos: set[str]):
        """Prepara una cuenta y emite una sesion real para la prueba."""
        resultado = subprocess.run(
            [
                sys.executable,
                "-c",
                EMITIR_SESION_PERSONAL,
                json.dumps(sorted(permisos)),
            ],
            cwd=PROJECT_ROOT,
            env=self.entorno,
            check=True,
            capture_output=True,
            text=True,
        )

        return json.loads(resultado.stdout)

    def _listar_sucursales(self):
        """Consulta los registros persistidos mediante HTTP."""
        estado, cuerpo, _ = solicitar(
            self.url,
            "GET",
            "/sucursales",
        )

        self.assertEqual(estado, 200)
        self.assertIsInstance(cuerpo, list)

        return cuerpo

    def _crear_sucursal(self, datos, *, token=None):
        """Ejecuta la misma operacion con distintas credenciales."""
        return solicitar(
            self.url,
            "POST",
            "/sucursales",
            datos,
            token=token,
        )

    def test_permisos_y_persistencia_de_sucursal(self):
        datos = {
            "nombre": "Sucursal Autorizacion E2E",
            "direccion": "Av. Alemania 123",
            "ciudad": "Temuco",
            "telefono": "452123456",
            "horario_atencion": "09:00 a 18:00",
        }

        sucursales_iniciales = self._listar_sucursales()

        self.assertEqual(sucursales_iniciales, [])

        # 1. Una solicitud sin credenciales debe rechazarse.
        estado, cuerpo, _ = self._crear_sucursal(datos)

        self.assertEqual(estado, 401)
        self.assertIn("error", cuerpo)
        self.assertEqual(
            self._listar_sucursales(),
            sucursales_iniciales,
        )

        # 2. Un cliente autenticado no puede crear sucursales.
        token_cliente = self._registrar_cliente()

        estado, cuerpo, _ = self._crear_sucursal(
            datos,
            token=token_cliente,
        )

        self.assertEqual(estado, 403)
        self.assertEqual(
            cuerpo["error"]["code"],
            "INSUFFICIENT_PERMISSIONS",
        )
        self.assertEqual(
            self._listar_sucursales(),
            sucursales_iniciales,
        )

        # 3. Ser personal no implica tener todos los permisos.
        personal_restringido = self._crear_personal(
            {"clientes:escribir"},
        )

        estado, cuerpo, _ = self._crear_sucursal(
            datos,
            token=personal_restringido["access_token"],
        )

        self.assertEqual(estado, 403)
        self.assertEqual(
            cuerpo["error"]["code"],
            "INSUFFICIENT_PERMISSIONS",
        )
        self.assertEqual(
            self._listar_sucursales(),
            sucursales_iniciales,
        )

        # 4. El personal con el permiso correcto puede crear.
        personal_autorizado = self._crear_personal(
            {"sucursales:escribir"},
        )

        estado, creada, _ = self._crear_sucursal(
            datos,
            token=personal_autorizado["access_token"],
        )

        self.assertEqual(estado, 201)
        self.assertIsInstance(creada["id"], int)
        self.assertGreater(creada["id"], 0)

        self.assertEqual(
            creada,
            {"id": creada["id"], **datos},
        )

        # 5. Comprobar el registro mediante una nueva peticion HTTP.
        estado, detalle, _ = solicitar(
            self.url,
            "GET",
            f"/sucursales/{creada['id']}",
        )

        self.assertEqual(estado, 200)
        self.assertEqual(detalle, creada)

        self.assertEqual(
            self._listar_sucursales(),
            [creada],
        )

        # 6. Revocar la sesion y comprobar que pierde el acceso.
        estado, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/logout",
            {
                "refresh_token": personal_autorizado["refresh_token"],
            },
        )

        self.assertEqual(estado, 204)

        estado, _, _ = self._crear_sucursal(
            {
                **datos,
                "nombre": "Sucursal no autorizada",
            },
            token=personal_autorizado["access_token"],
        )

        self.assertEqual(estado, 401)
        self.assertEqual(
            self._listar_sucursales(),
            [creada],
        )


if __name__ == "__main__":
    unittest.main()

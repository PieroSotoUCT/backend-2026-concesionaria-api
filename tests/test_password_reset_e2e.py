"""Pruebas E2E de recuperacion mediante un servidor HTTP independiente."""

import json
import socket
import subprocess
import sys
import time
import unittest
from urllib.error import URLError

from tests.soporte_bd import PROJECT_ROOT, entorno_base_temporal
from tests.test_autenticacion_http import solicitar


SERVIDOR_PRUEBA = """
import json
import sys
from pathlib import Path

import uvicorn

from app.main import app
from app.services import recuperacion


class CorreoPrueba:
    def enviar_recuperacion(self, destinatario, token):
        destino = Path(sys.argv[2])
        temporal = destino.with_suffix(".tmp")

        temporal.write_text(
            json.dumps({
                "destinatario": destinatario,
                "token": token,
            }),
            encoding="utf-8",
        )

        temporal.replace(destino)


recuperacion.obtener_servicio_correo = CorreoPrueba

uvicorn.run(
    app,
    host="127.0.0.1",
    port=int(sys.argv[1]),
    log_level="warning",
    proxy_headers=False,
)
"""


class PruebasRecuperacionE2E(unittest.TestCase):
    CORREO = "cliente@example.com"
    PASSWORD = "ContrasenaOriginal2026!"
    NUEVA_PASSWORD = "ContrasenaRenovada2026!"

    def setUp(self):
        self.entorno, ruta = self.enterContext(entorno_base_temporal())

        self.buzon = ruta.parent / "correo.json"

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
                "-c",
                SERVIDOR_PRUEBA,
                str(puerto),
                str(self.buzon),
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
        if self.proceso.poll() is None:
            self.proceso.terminate()

            try:
                self.proceso.wait(timeout=10)

            except subprocess.TimeoutExpired:
                self.proceso.kill()
                self.proceso.wait(timeout=5)

    def _registrar(self):
        estado, cuerpo, _ = solicitar(
            self.url,
            "POST",
            "/auth/registro",
            {
                "rut": "12345678-5",
                "nombre": "Cliente E2E",
                "correo": self.CORREO,
                "telefono": "912345678",
                "direccion": "Direccion de prueba",
                "contrasena": self.PASSWORD,
            },
        )

        self.assertEqual(estado, 201)

        return cuerpo

    def _login(self, contrasena):
        return solicitar(
            self.url,
            "POST",
            "/auth/login",
            {
                "correo": self.CORREO,
                "contrasena": contrasena,
            },
        )

    def _solicitar_recuperacion(self, correo):
        return solicitar(
            self.url,
            "POST",
            "/auth/forgot-password",
            {"correo": correo},
        )

    def _obtener_token(self):
        estado, cuerpo, headers = self._solicitar_recuperacion(self.CORREO)

        self.assertEqual(estado, 200)
        self.assertEqual(set(cuerpo), {"mensaje"})
        self.assertEqual(
            headers.get("Cache-Control"),
            "no-store",
        )

        limite = time.monotonic() + 10

        while time.monotonic() < limite:
            if self.buzon.exists():
                mensaje = json.loads(self.buzon.read_text(encoding="utf-8"))

                self.assertEqual(
                    mensaje["destinatario"],
                    self.CORREO,
                )

                token = mensaje["token"]

                self.assertTrue(token)
                self.assertNotIn(token, json.dumps(cuerpo))

                return token

            time.sleep(0.05)

        self.fail("No se recibio el correo de prueba")

    def _restablecer(self, token):
        return solicitar(
            self.url,
            "POST",
            "/auth/reset-password",
            {
                "token": token,
                "nueva_contrasena": self.NUEVA_PASSWORD,
            },
        )

    def _usuario_actual(self, access):
        return solicitar(
            self.url,
            "GET",
            "/auth/me",
            token=access,
        )

    def _renovar(self, refresh):
        return solicitar(
            self.url,
            "POST",
            "/auth/refresh",
            {"refresh_token": refresh},
        )

    def test_recuperacion_completa(self):
        self._registrar()

        estado, _, _ = self._login(self.PASSWORD)
        self.assertEqual(estado, 200)

        token = self._obtener_token()

        estado, cuerpo, headers = self._restablecer(token)

        self.assertEqual(estado, 200)
        self.assertEqual(set(cuerpo), {"mensaje"})
        self.assertEqual(
            headers.get("Cache-Control"),
            "no-store",
        )

        estado, _, _ = self._login(self.PASSWORD)
        self.assertEqual(estado, 401)

        estado, sesion, _ = self._login(self.NUEVA_PASSWORD)

        self.assertEqual(estado, 200)

        estado, usuario, _ = self._usuario_actual(sesion["access_token"])

        self.assertEqual(estado, 200)
        self.assertEqual(usuario["correo"], self.CORREO)
        self.assertEqual(usuario["rol"], "cliente")

    def test_revocacion_y_token_de_uso_unico(self):
        primera = self._registrar()

        estado, segunda, _ = self._login(self.PASSWORD)
        self.assertEqual(estado, 200)

        sesiones = [primera, segunda]

        for sesion in sesiones:
            estado, _, _ = self._usuario_actual(sesion["access_token"])

            self.assertEqual(estado, 200)

        token = self._obtener_token()

        estado, _, _ = self._restablecer(token)
        self.assertEqual(estado, 200)

        for sesion in sesiones:
            estado, _, _ = self._usuario_actual(sesion["access_token"])

            self.assertEqual(estado, 401)

            estado, _, _ = self._renovar(sesion["refresh_token"])

            self.assertEqual(estado, 401)

        estado, cuerpo, _ = self._restablecer(token)

        self.assertEqual(estado, 400)
        self.assertEqual(
            cuerpo["error"]["code"],
            "INVALID_PASSWORD_RESET_TOKEN",
        )

        estado, nueva_sesion, _ = self._login(self.NUEVA_PASSWORD)

        self.assertEqual(estado, 200)

        estado, _, _ = self._usuario_actual(nueva_sesion["access_token"])

        self.assertEqual(estado, 200)

    def test_respuesta_generica_y_limite_por_ip(self):
        self._registrar()

        estado, conocida, _ = self._solicitar_recuperacion(self.CORREO)

        self.assertEqual(estado, 200)

        estado, desconocida, _ = self._solicitar_recuperacion("inexistente@example.com")

        self.assertEqual(estado, 200)
        self.assertEqual(conocida, desconocida)

        for indice in range(8):
            estado, cuerpo, _ = self._solicitar_recuperacion(f"desconocido{indice}@example.com")

            self.assertEqual(estado, 200)
            self.assertEqual(cuerpo, conocida)

        estado, cuerpo, headers = self._solicitar_recuperacion(self.CORREO)

        self.assertEqual(estado, 429)
        self.assertEqual(
            cuerpo["error"]["code"],
            "RECOVERY_RATE_LIMIT",
        )

        espera = int(headers["Retry-After"])

        self.assertGreater(espera, 0)
        self.assertLessEqual(espera, 900)
        self.assertEqual(
            headers.get("Cache-Control"),
            "no-store",
        )


if __name__ == "__main__":
    unittest.main()

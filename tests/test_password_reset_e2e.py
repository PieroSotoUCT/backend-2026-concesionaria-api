"""Pruebas E2E de recuperacion mediante un servidor HTTP independiente."""

import json
import re
import socket
import subprocess
import sys
import time
import unittest

import pyotp
from cryptography.fernet import Fernet
from urllib.error import URLError

from tests.soporte_bd import PROJECT_ROOT, entorno_base_temporal
from tests.soporte_smtp import REMITENTE, consultar_buzon, servidor_smtp
from tests.test_autenticacion_http import solicitar


class PruebasRecuperacionE2E(unittest.TestCase):
    CORREO = "cliente@example.com"
    PASSWORD = "ContrasenaOriginal2026!"
    NUEVA_PASSWORD = "ContrasenaRenovada2026!"

    def setUp(self):
        self.entorno, ruta = self.enterContext(entorno_base_temporal())

        configuracion, self.buzon = self.enterContext(servidor_smtp(ruta.parent / "smtp"))
        self.entorno.update(configuracion)
        self.entorno["CONCESIONARIA_TOTP_KEY"] = Fernet.generate_key().decode()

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

        limite = time.monotonic() + 20
        while time.monotonic() < limite:
            bandeja = consultar_buzon(self.buzon, "/api/v1/messages")
            for resumen in bandeja["messages"]:
                if not any(d["Address"] == self.CORREO for d in resumen["To"]):
                    continue
                mensaje = consultar_buzon(self.buzon, f"/api/v1/message/{resumen['ID']}")
                self.assertEqual(mensaje["From"]["Address"], REMITENTE)
                self.assertEqual(mensaje["Subject"], "Recuperacion de contrasena - Concesionaria")
                texto = mensaje["Text"]
                self.assertIn("15 minutos", texto)
                self.assertIn("una vez", texto)
                coincidencias = re.findall(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", texto)
                self.assertEqual(len(coincidencias), 1)
                token = coincidencias[0]
                self.assertNotIn(token, json.dumps(cuerpo))
                return token
            time.sleep(0.1)
        self.fail("No se recibio el correo SMTP de prueba")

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

        estado, _, _ = self._login(self.PASSWORD)
        self.assertEqual(estado, 401)

        estado, nueva_sesion, _ = self._login(self.NUEVA_PASSWORD)

        self.assertEqual(estado, 200)

        estado, _, _ = self._usuario_actual(nueva_sesion["access_token"])

        self.assertEqual(estado, 200)

    def test_personal_recupera_por_correo_y_conserva_login_totp(self):
        self.CORREO = "personal@example.com"
        # Preparacion administrativa en la BD aislada, sin sustituir HTTP ni SMTP.
        script = f"""
import json, pyotp
from app.db import SessionLocal
from app.models import FactorTotp
from app.repositories.totp import cifrar_secreto
from tests.soporte_personal import crear_personal_prueba
cuenta = crear_personal_prueba(correo={self.CORREO!r})
secreto = pyotp.random_base32()
with SessionLocal.begin() as sesion:
    sesion.add(FactorTotp(cuenta_id=cuenta, secreto_cifrado=cifrar_secreto(cuenta, secreto), ultimo_paso=0))
print(json.dumps({{"secreto": secreto}}))
"""
        datos = json.loads(
            subprocess.check_output(
                [sys.executable, "-c", script],
                cwd=PROJECT_ROOT,
                env=self.entorno,
                text=True,
            )
        )
        anteriores = {"correo": self.CORREO, "contrasena": "ContrasenaPersonalPrueba2026!"}
        estado, desafio_viejo, _ = solicitar(self.url, "POST", "/auth/personal/login", anteriores)
        self.assertEqual(estado, 200)
        token = self._obtener_token()
        self.assertEqual(self._restablecer(token)[0], 200)
        self.assertEqual(self._restablecer(token)[0], 400)
        self.assertEqual(solicitar(self.url, "POST", "/auth/personal/login", anteriores)[0], 401)
        nuevas = {"correo": self.CORREO, "contrasena": self.NUEVA_PASSWORD}
        codigo = pyotp.TOTP(datos["secreto"]).now()
        self.assertEqual(
            solicitar(
                self.url,
                "POST",
                "/auth/personal/totp/verificar",
                {
                    **nuevas,
                    "desafio": desafio_viejo["desafio"],
                    "codigo": codigo,
                },
            )[0],
            401,
        )
        estado, desafio, _ = solicitar(self.url, "POST", "/auth/personal/login", nuevas)
        self.assertEqual(estado, 200)
        self.assertNotIn("access_token", desafio)
        estado, sesion, _ = solicitar(
            self.url,
            "POST",
            "/auth/personal/totp/verificar",
            {
                **nuevas,
                "desafio": desafio["desafio"],
                "codigo": pyotp.TOTP(datos["secreto"]).now(),
            },
        )
        self.assertEqual(estado, 200)
        estado, usuario, _ = self._usuario_actual(sesion["access_token"])
        self.assertEqual(estado, 200)
        self.assertEqual(usuario["rol"], "personal")
        self.assertIsNone(usuario["cliente_id"])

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

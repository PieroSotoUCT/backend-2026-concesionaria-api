"""Pruebas de cache y sanitizacion de respuestas de autenticacion."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services import recuperacion
from tests.soporte_bd import base_orm_temporal


class PruebasSeguridadRespuestasAuth(unittest.TestCase):
    CORREO = "cliente@example.com"
    PASSWORD = "ContrasenaSegura2026!"

    def setUp(self):
        self.enterContext(base_orm_temporal())
        self.client = self.enterContext(TestClient(app))

    def _registrar(self):
        respuesta = self.client.post(
            "/auth/registro",
            json={
                "rut": "12345678-5",
                "nombre": "Cliente Prueba",
                "correo": self.CORREO,
                "telefono": "912345678",
                "direccion": "Direccion de prueba",
                "contrasena": self.PASSWORD,
            },
        )

        self.assertEqual(respuesta.status_code, 201)

        return respuesta

    def _verificar_no_store(self, respuesta, estado):
        self.assertEqual(respuesta.status_code, estado)
        self.assertEqual(
            respuesta.headers.get("Cache-Control"),
            "no-store",
        )

    def test_registro_no_store(self):
        respuesta = self._registrar()
        self._verificar_no_store(respuesta, 201)

    def test_login_no_store(self):
        self._registrar()

        respuesta = self.client.post(
            "/auth/login",
            json={
                "correo": self.CORREO,
                "contrasena": self.PASSWORD,
            },
        )

        self._verificar_no_store(respuesta, 200)

    def test_refresh_no_store(self):
        registro = self._registrar().json()

        respuesta = self.client.post(
            "/auth/refresh",
            json={
                "refresh_token": registro["refresh_token"],
            },
        )

        self._verificar_no_store(respuesta, 200)

    def test_logout_no_store(self):
        registro = self._registrar().json()

        respuesta = self.client.post(
            "/auth/logout",
            json={
                "refresh_token": registro["refresh_token"],
            },
        )

        self._verificar_no_store(respuesta, 204)

    def test_usuario_actual_no_store(self):
        registro = self._registrar().json()

        respuesta = self.client.get(
            "/auth/me",
            headers={
                "Authorization": (f"Bearer {registro['access_token']}"),
            },
        )

        self._verificar_no_store(respuesta, 200)

    def test_error_401_no_store(self):
        respuesta = self.client.get("/auth/me")

        self._verificar_no_store(respuesta, 401)

    def test_error_400_no_store(self):
        respuesta = self.client.post(
            "/auth/reset-password",
            json={
                "token": "token-invalido",
                "nueva_contrasena": self.PASSWORD,
            },
        )

        self._verificar_no_store(respuesta, 400)

    def test_error_422_no_store(self):
        respuesta = self.client.post(
            "/auth/login",
            json={},
        )

        self._verificar_no_store(respuesta, 422)

    def test_error_404_no_store(self):
        respuesta = self.client.get("/auth/ruta-inexistente")

        self._verificar_no_store(respuesta, 404)

    def test_error_405_no_store(self):
        respuesta = self.client.get("/auth/login")

        self._verificar_no_store(respuesta, 405)

    def test_error_429_conserva_retry_after(self):
        with patch.object(
            recuperacion,
            "solicitar_recuperacion",
        ):
            for _ in range(10):
                respuesta = self.client.post(
                    "/auth/forgot-password",
                    json={"correo": self.CORREO},
                )

                self._verificar_no_store(
                    respuesta,
                    200,
                )

            respuesta = self.client.post(
                "/auth/forgot-password",
                json={"correo": self.CORREO},
            )

        self._verificar_no_store(respuesta, 429)

        espera = int(respuesta.headers["Retry-After"])

        self.assertGreater(espera, 0)
        self.assertLessEqual(espera, 900)

    def test_validacion_no_expone_contrasena(self):
        secreto = "secreto123"

        respuesta = self.client.post(
            "/auth/reset-password",
            json={
                "token": "token-de-prueba",
                "nueva_contrasena": secreto,
            },
        )

        self.assertEqual(respuesta.status_code, 422)
        self.assertNotIn(secreto, respuesta.text)
        self.assertNotIn("token-de-prueba", respuesta.text)

    def test_validacion_no_expone_campo_arbitrario(self):
        secreto = "campo-secreto-no-publicar"

        respuesta = self.client.post(
            "/auth/forgot-password",
            json={
                "correo": self.CORREO,
                secreto: "valor-confidencial",
            },
        )

        self.assertEqual(respuesta.status_code, 422)
        self.assertNotIn(secreto, respuesta.text)
        self.assertNotIn(
            "valor-confidencial",
            respuesta.text,
        )

    def test_validacion_conserva_campo_conocido(self):
        respuesta = self.client.post(
            "/auth/forgot-password",
            json={"correo": "correo-invalido"},
        )

        self.assertEqual(respuesta.status_code, 422)

        detalles = respuesta.json()["error"]["details"]

        self.assertIn(
            {
                "campo": "body.correo",
                "mensaje": "Valor o campo invalido",
            },
            detalles,
        )

    def test_json_malformado_no_expone_contenido(self):
        secreto = "contenido-confidencial"

        respuesta = self.client.post(
            "/auth/login",
            content=f'{{"contrasena": "{secreto}"',
            headers={
                "Content-Type": "application/json",
            },
        )

        self._verificar_no_store(respuesta, 422)
        self.assertNotIn(secreto, respuesta.text)

    def test_health_no_recibe_politica_auth(self):
        respuesta = self.client.get("/health")

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn(
            "Cache-Control",
            respuesta.headers,
        )


if __name__ == "__main__":
    unittest.main()

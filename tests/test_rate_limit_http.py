"""Pruebas HTTP de la proteccion por IP."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services import recuperacion
from tests.soporte_bd import base_orm_temporal


class PruebasRateLimitHTTP(unittest.TestCase):
    def setUp(self):
        self.enterContext(base_orm_temporal())
        self.client = self.enterContext(TestClient(app))
        self.tarea = self.enterContext(patch.object(recuperacion, "solicitar_recuperacion"))

    def test_limite_no_depende_del_correo(self):
        for i in range(10):
            respuesta = self.client.post(
                "/auth/forgot-password", json={"correo": f"cuenta{i}@example.com"}
            )
            self.assertEqual(respuesta.status_code, 200)
        respuesta = self.client.post("/auth/forgot-password", json={"correo": "otra@example.com"})
        self.assertEqual(respuesta.status_code, 429)
        self.assertEqual(respuesta.json()["error"]["code"], "RECOVERY_RATE_LIMIT")
        self.assertGreater(int(respuesta.headers["Retry-After"]), 0)
        self.assertEqual(respuesta.headers["Cache-Control"], "no-store")
        self.assertEqual(self.tarea.call_count, 10)

    def test_cabecera_no_evade_limite(self):
        for i in range(11):
            respuesta = self.client.post(
                "/auth/forgot-password",
                json={"correo": "cliente@example.com"},
                headers={"X-Forwarded-For": f"192.0.2.{i + 1}"},
            )
        self.assertEqual(respuesta.status_code, 429)
        self.assertEqual(self.tarea.call_count, 10)

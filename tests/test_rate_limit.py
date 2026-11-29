"""Pruebas del contador persistente y su concurrencia."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy import select

from app.models import LimiteRecuperacionIP
from app.services import rate_limit
from tests.soporte_bd import base_orm_temporal


class PruebasRateLimit(unittest.TestCase):
    def setUp(self):
        self.sesiones = self.enterContext(base_orm_temporal())
        self.ip = "192.0.2.1"

    def test_limite(self):
        for _ in range(10):
            self.assertIsNone(rate_limit.verificar_limite(self.ip))
        self.assertGreater(rate_limit.verificar_limite(self.ip), 0)

    def test_ips_independientes(self):
        for _ in range(10):
            rate_limit.verificar_limite(self.ip)
        self.assertIsNone(rate_limit.verificar_limite("192.0.2.2"))

    def test_ventana_expirada(self):
        inicio = datetime(2026, 1, 1)
        with patch.object(rate_limit, "_ahora", return_value=inicio):
            for _ in range(10):
                rate_limit.verificar_limite(self.ip)
        with patch.object(rate_limit, "_ahora", return_value=inicio + timedelta(minutes=15)):
            self.assertIsNone(rate_limit.verificar_limite(self.ip))

    def test_concurrencia(self):
        with ThreadPoolExecutor(max_workers=8) as executor:
            resultados = list(executor.map(rate_limit.verificar_limite, [self.ip] * 20))
        self.assertEqual(resultados.count(None), 10)

    def test_huella_y_normalizacion(self):
        rate_limit.verificar_limite(self.ip)
        rate_limit.verificar_limite("::ffff:192.0.2.1")
        with self.sesiones() as session:
            fila = session.scalars(select(LimiteRecuperacionIP)).one()
            self.assertEqual(fila.solicitudes, 2)
            self.assertEqual(len(fila.ip_hash), 64)
            self.assertNotEqual(fila.ip_hash, self.ip)

    def test_limpieza(self):
        inicio = datetime(2026, 1, 1)
        with patch.object(rate_limit, "_ahora", return_value=inicio):
            rate_limit.verificar_limite(self.ip)
        with patch.object(rate_limit, "_ahora", return_value=inicio + timedelta(minutes=31)):
            rate_limit.verificar_limite("192.0.2.2")
        with self.sesiones() as session:
            self.assertEqual(len(session.scalars(select(LimiteRecuperacionIP)).all()), 1)

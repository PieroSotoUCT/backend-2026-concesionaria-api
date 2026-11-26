"""Pruebas de TOTP sobre SQLite migrada y con un reloj controlado."""

import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from threading import Barrier
from unittest.mock import patch

import pyotp
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker

from app.errores import ErrorAplicacion
from app.models import FactorTotp
from app.services import totp
from tests.soporte_bd import entorno_base_temporal


class PruebasTotp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recursos = ExitStack()
        cls.addClassCleanup(recursos.close)
        entorno, _ = recursos.enter_context(entorno_base_temporal())
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env=entorno,
            check=True,
        )
        motor = create_engine(entorno["CONCESIONARIA_DATABASE_URL"])
        recursos.callback(motor.dispose)
        cls.sesiones = sessionmaker(bind=motor)
        recursos.enter_context(patch.object(totp, "SessionLocal", cls.sesiones))

    def setUp(self):
        with self.sesiones.begin() as session:
            session.execute(delete(FactorTotp))
        self.ahora = 1_800_000_000
        self.clave = Fernet.generate_key()
        parches = ExitStack()
        self.addCleanup(parches.close)
        parches.enter_context(
            patch.dict("os.environ", {"CONCESIONARIA_TOTP_KEY": self.clave.decode()})
        )
        self.secreto = pyotp.random_base32()
        parches.enter_context(
            patch.object(totp.pyotp, "random_base32", return_value=self.secreto)
        )
        self.servicio = totp.ServicioTotp(reloj=lambda: self.ahora)
        self.generador = pyotp.TOTP(self.secreto)

    def codigo(self):
        return self.generador.at(self.ahora)

    def codigo_incorrecto(self):
        return f"{(int(self.codigo()) + 1) % 1_000_000:06d}"

    def activar(self):
        activacion = self.servicio.preparar_activacion(1)
        self.servicio.confirmar_activacion(1, activacion.desafio.token, self.codigo())
        self.ahora += 30
        return activacion

    def comprobar_error(self, codigo, operacion, *argumentos):
        with self.assertRaises(ErrorAplicacion) as contexto:
            operacion(*argumentos)
        self.assertEqual(contexto.exception.codigo, codigo)
        return contexto.exception.estado_http

    def test_qr_cifrado_y_confirmacion_de_activacion(self):
        activacion = self.servicio.preparar_activacion(1)
        self.assertTrue(activacion.qr_png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertNotIn(activacion.desafio.token, repr(activacion))
        with self.sesiones() as session:
            factor = session.get(FactorTotp, 1)
            self.assertNotIn(self.secreto.encode(), factor.secreto_cifrado)
            self.assertEqual(
                Fernet(self.clave).decrypt(factor.secreto_cifrado),
                f"1:{self.secreto}".encode(),
            )
            self.assertEqual(
                factor.desafio_hash,
                sha256(activacion.desafio.token.encode()).hexdigest(),
            )
            self.assertIsNone(factor.ultimo_paso)
        self.comprobar_error("TOTP_NOT_ENROLLED", self.servicio.iniciar_desafio, 1)
        self.comprobar_error(
            "TOTP_CODE_INVALID",
            self.servicio.confirmar_activacion,
            1,
            activacion.desafio.token,
            self.codigo_incorrecto(),
        )
        self.servicio.confirmar_activacion(1, activacion.desafio.token, self.codigo())
        with self.sesiones() as session:
            self.assertEqual(session.get(FactorTotp, 1).ultimo_paso, self.ahora // 30)
        self.comprobar_error(
            "TOTP_ALREADY_PROVISIONED", self.servicio.preparar_activacion, 1
        )

    def test_desafio_de_activacion_no_vale_como_login_ni_para_otra_cuenta(self):
        activacion = self.servicio.preparar_activacion(1)
        token = activacion.desafio.token
        self.comprobar_error(
            "TOTP_CHALLENGE_INVALID",
            self.servicio.verificar_desafio,
            token,
            self.codigo(),
        )
        self.comprobar_error(
            "TOTP_CHALLENGE_INVALID",
            self.servicio.confirmar_activacion,
            2,
            token,
            self.codigo(),
        )
        self.servicio.confirmar_activacion(1, token, self.codigo())
        token_login = self.servicio.iniciar_desafio(1).token
        self.comprobar_error(
            "TOTP_CHALLENGE_INVALID",
            self.servicio.confirmar_activacion,
            1,
            token_login,
            self.codigo(),
        )

    def test_activacion_vencida_se_puede_preparar_de_nuevo(self):
        primera = self.servicio.preparar_activacion(1)
        self.ahora = primera.desafio.vence_en
        self.comprobar_error(
            "TOTP_CHALLENGE_INVALID",
            self.servicio.confirmar_activacion,
            1,
            primera.desafio.token,
            self.codigo(),
        )
        segunda = self.servicio.preparar_activacion(1)
        self.assertNotEqual(primera.desafio.token, segunda.desafio.token)
        self.servicio.confirmar_activacion(1, segunda.desafio.token, self.codigo())

    def test_login_devuelve_la_cuenta_y_consume_el_desafio(self):
        self.activar()
        desafio = self.servicio.iniciar_desafio(1)
        self.assertEqual(
            self.servicio.verificar_desafio(desafio.token, self.codigo()), 1
        )
        self.comprobar_error(
            "TOTP_CHALLENGE_INVALID",
            self.servicio.verificar_desafio,
            desafio.token,
            self.codigo(),
        )

    def test_rechaza_reuso_del_codigo_en_otro_desafio(self):
        self.activar()
        self.ahora -= 30
        token = self.servicio.iniciar_desafio(1).token
        self.comprobar_error(
            "TOTP_CODE_INVALID", self.servicio.verificar_desafio, token, self.codigo()
        )
        self.ahora += 30
        self.servicio.verificar_desafio(token, self.codigo())
        otro_token = self.servicio.iniciar_desafio(1).token
        self.comprobar_error(
            "TOTP_CODE_INVALID",
            self.servicio.verificar_desafio,
            otro_token,
            self.codigo(),
        )

    def test_rechaza_codigo_vencido_y_desafio_vencido(self):
        self.activar()
        desafio = self.servicio.iniciar_desafio(1)
        codigo_anterior = self.codigo()
        self.ahora += 30
        while self.codigo() == codigo_anterior and self.ahora < desafio.vence_en:
            self.ahora += 30
        self.comprobar_error(
            "TOTP_CODE_INVALID",
            self.servicio.verificar_desafio,
            desafio.token,
            codigo_anterior,
        )
        self.ahora = desafio.vence_en
        self.comprobar_error(
            "TOTP_CHALLENGE_INVALID",
            self.servicio.verificar_desafio,
            desafio.token,
            self.codigo(),
        )

    def test_limite_por_cuenta_sobrevive_a_la_emision_de_otro_desafio(self):
        self.activar()
        token = self.servicio.iniciar_desafio(1).token
        for _ in range(totp.MAX_INTENTOS - 1):
            self.comprobar_error(
                "TOTP_CODE_INVALID",
                self.servicio.verificar_desafio,
                token,
                self.codigo_incorrecto(),
            )

        nuevo_token = self.servicio.iniciar_desafio(1).token
        self.comprobar_error(
            "TOTP_CHALLENGE_INVALID",
            self.servicio.verificar_desafio,
            token,
            self.codigo(),
        )
        self.assertEqual(
            self.comprobar_error(
                "TOTP_ATTEMPTS_EXCEEDED",
                self.servicio.verificar_desafio,
                nuevo_token,
                self.codigo_incorrecto(),
            ),
            429,
        )
        self.comprobar_error("TOTP_ATTEMPTS_EXCEEDED", self.servicio.iniciar_desafio, 1)
        self.comprobar_error(
            "TOTP_ATTEMPTS_EXCEEDED",
            self.servicio.verificar_desafio,
            nuevo_token,
            self.codigo(),
        )
        self.ahora += totp.VENTANA_INTENTOS
        token = self.servicio.iniciar_desafio(1).token
        self.assertEqual(self.servicio.verificar_desafio(token, self.codigo()), 1)

    def test_falla_de_forma_controlada_si_falta_la_clave_correcta(self):
        self.activar()
        token = self.servicio.iniciar_desafio(1).token
        for clave in ("", Fernet.generate_key().decode()):
            with patch.dict("os.environ", {"CONCESIONARIA_TOTP_KEY": clave}):
                self.comprobar_error(
                    "TOTP_UNAVAILABLE",
                    self.servicio.verificar_desafio,
                    token,
                    self.codigo(),
                )
        self.assertEqual(self.servicio.verificar_desafio(token, self.codigo()), 1)

    def test_dos_comprobaciones_simultaneas_consumen_el_desafio_una_vez(self):
        self.activar()
        token = self.servicio.iniciar_desafio(1).token
        barrera = Barrier(2, timeout=5)
        actualizar = totp.repositorio.actualizar

        def actualizar_juntos(*args, **kwargs):
            barrera.wait()
            actualizar(*args, **kwargs)

        def verificar():
            try:
                return self.servicio.verificar_desafio(token, self.codigo())
            except ErrorAplicacion as error:
                return error.codigo

        with (
            patch.object(totp.repositorio, "actualizar", side_effect=actualizar_juntos),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            resultados = list(pool.map(lambda _: verificar(), range(2)))
        self.assertCountEqual(resultados, [1, "TOTP_STATE_CHANGED"])

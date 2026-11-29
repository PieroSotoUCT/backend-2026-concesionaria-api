"""Comprobaciones de las entradas administrativas para personal."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pyotp
from cryptography.fernet import Fernet
from sqlalchemy import select

from app import personal as cli
from app.models import FactorTotp, Usuario
from app.security import verify_password
from app.repositories.totp import crear_qr
from app.services.personal import crear_personal
from app.services.totp import ServicioTotp
from tests.soporte_bd import base_orm_temporal

PASSWORD = "ContrasenaPersonalPrueba2026!"


class PruebasAdministracionPersonal(unittest.TestCase):
    def setUp(self):
        self.sesiones = self.enterContext(base_orm_temporal())
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "CONCESIONARIA_TOTP_KEY": Fernet.generate_key().decode(),
                },
            )
        )
        self.enterContext(redirect_stdout(io.StringIO()))

    def test_tres_cuentas_independientes_con_password_oculta(self):
        for nombre in ("piero.soto", "gabriel.rivas", "roberto.gonzalez"):
            correo = nombre + "@example.com"
            with (
                patch("sys.argv", ["personal", "crear", "--correo", correo]),
                patch.object(cli, "getpass", side_effect=[PASSWORD, PASSWORD]),
            ):
                cli.main()
        with self.sesiones() as session:
            usuarios = list(session.scalars(select(Usuario)))
            self.assertEqual(len(usuarios), 3)
            self.assertEqual(len({u.contrasena_hash for u in usuarios}), 3)
            for usuario in usuarios:
                self.assertEqual(usuario.rol, "personal")
                self.assertIsNone(usuario.cliente_id)
                self.assertTrue(verify_password(PASSWORD, usuario.contrasena_hash))

    def test_qr_se_escanea_confirma_y_elimina(self):
        correo = "piero.soto@example.com"
        cuenta = crear_personal(correo, PASSWORD)
        secreto = pyotp.random_base32()
        ahora = 2_000_000_000
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "qr.png"
            respuestas = iter([PASSWORD, pyotp.TOTP(secreto).at(ahora)])

            def leer_password_o_codigo(_mensaje):
                respuesta = next(respuestas)
                if respuesta != PASSWORD:
                    self.assertTrue(ruta.read_bytes().startswith(b"\x89PNG"))
                return respuesta

            with (
                patch("sys.argv", ["personal", "vincular", "--correo", correo, "--qr", str(ruta)]),
                patch.object(cli, "getpass", side_effect=leer_password_o_codigo),
                patch.object(cli, "ServicioTotp", return_value=ServicioTotp(reloj=lambda: ahora)),
                patch("app.services.totp.pyotp.random_base32", return_value=secreto),
                patch("app.repositories.totp.crear_qr", wraps=crear_qr) as qr,
            ):
                cli.main()
            self.assertFalse(ruta.exists())
            self.assertEqual(pyotp.parse_uri(qr.call_args.args[0]).name, correo)
        with self.sesiones() as session:
            factor = session.get(FactorTotp, cuenta)
            self.assertIsNotNone(factor.ultimo_paso)
            self.assertIsNone(factor.desafio_hash)

    def test_vinculacion_conserva_archivo_preexistente(self):
        correo = "piero.soto@example.com"
        crear_personal(correo, PASSWORD)
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "existente.png"
            ruta.write_bytes(b"archivo propio")
            with (
                patch("sys.argv", ["personal", "vincular", "--correo", correo, "--qr", str(ruta)]),
                patch.object(cli, "getpass", return_value=PASSWORD),
                self.assertRaises(SystemExit) as salida,
            ):
                cli.main()
            self.assertEqual(salida.exception.code, 1)
            self.assertEqual(ruta.read_bytes(), b"archivo propio")

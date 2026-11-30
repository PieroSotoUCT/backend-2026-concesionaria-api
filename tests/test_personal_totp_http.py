"""Recorridos HTTP reales de personal, TOTP, permisos y cookies."""

import json
import os
import socket
import subprocess
import sys
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from urllib.request import Request, urlopen

import pyotp
from cryptography.fernet import Fernet

from tests.soporte_bd import entorno_base_temporal
from tests.test_autenticacion_http import solicitar

RAIZ = Path(__file__).resolve().parents[1]
AHORA = 2_000_000_000
PASSWORD = "ContrasenaPersonalPrueba2026!"
ORIGEN = "https://demo.example.com"


class PruebasPersonalTotpHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recursos = ExitStack()
        cls.addClassCleanup(recursos.close)
        cls.entorno, ruta = recursos.enter_context(entorno_base_temporal())
        cls.reloj = ruta.with_suffix(".reloj")
        cls.reloj.write_text(str(AHORA))
        cls.entorno["CONCESIONARIA_TOTP_KEY"] = Fernet.generate_key().decode()
        cls.entorno["CONCESIONARIA_CORS_ORIGINS"] = ORIGEN
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=RAIZ,
            env=cls.entorno,
            capture_output=True,
            check=True,
        )
        cls.secreto = pyotp.random_base32()
        cls.numero = 0
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            puerto = sock.getsockname()[1]
        cls.url = f"http://127.0.0.1:{puerto}"
        # Solo se fija el reloj. API, JWT, cifrado y repositorios son reales.
        servidor = f"""
import uvicorn
from app.routers import autenticacion
from app.services.totp import ServicioTotp
from pathlib import Path
autenticacion.ServicioTotp = lambda: ServicioTotp(reloj=lambda: float(Path({str(cls.reloj)!r}).read_text()))
uvicorn.run("app.main:app", host="127.0.0.1", port={puerto}, log_level="warning")
"""
        proceso = subprocess.Popen(
            [sys.executable, "-c", servidor],
            cwd=RAIZ,
            env=cls.entorno,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

        def detener():
            proceso.terminate()
            try:
                proceso.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proceso.kill()
                proceso.wait(timeout=10)

        recursos.callback(detener)
        for _ in range(150):
            try:
                if solicitar(cls.url, "GET", "/health")[0] == 200:
                    return
            except OSError:
                if proceso.poll() is not None:
                    raise RuntimeError("La API de prueba no pudo iniciar")
                time.sleep(0.1)
        raise RuntimeError("La API de prueba no respondio")

    def setUp(self):
        self.reloj.write_text(str(AHORA))
        type(self).numero += 1
        self.correo = f"personal{self.numero}@example.com"
        self.credenciales = {"correo": self.correo, "contrasena": PASSWORD}
        self.ejecutar(f"""
from app.services.personal import crear_personal
from app.services.totp import ServicioTotp
from unittest.mock import patch
import pyotp
cuenta = crear_personal({self.correo!r}, {PASSWORD!r})
with patch("app.services.totp.pyotp.random_base32", return_value={self.secreto!r}):
    servicio = ServicioTotp(reloj=lambda: {AHORA - 30})
    alta = servicio.preparar_activacion(cuenta)
    servicio.confirmar_activacion(cuenta, alta.desafio.token, pyotp.TOTP({self.secreto!r}).at({AHORA - 30}))
""")

    def ejecutar(self, script):
        return subprocess.run(
            [sys.executable, "-c", script],
            cwd=RAIZ,
            env=self.entorno,
            capture_output=True,
            text=True,
            check=True,
        )

    def iniciar(self):
        estado, desafio, headers = solicitar(
            self.url, "POST", "/auth/personal/login", self.credenciales
        )
        self.assertEqual(estado, 200, desafio)
        self.assertTrue(desafio["requiere_totp"])
        self.assertNotIn("access_token", desafio)
        self.assertNotIn("refresh_token", desafio)
        self.assertIsNone(headers.get("Set-Cookie"))
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        return desafio

    def completar(self, desafio, **cambios):
        datos = {
            **self.credenciales,
            "desafio": desafio["desafio"],
            "codigo": pyotp.TOTP(self.secreto).at(AHORA),
            **cambios,
        }
        return solicitar(self.url, "POST", "/auth/personal/totp/verificar", datos)

    def test_sesion_solo_despues_de_totp_y_escritura_protegida(self):
        desafio = self.iniciar()
        entrada = {
            "marca": "Toyota",
            "modelo": "Yaris",
            "anio": 2024,
            "precio": 10000000,
            "kilometraje": 0,
            "transmision": "manual",
            "condicion": "usado",
            "sucursal_id": 1,
        }
        self.assertEqual(solicitar(self.url, "POST", "/vehiculos", entrada)[0], 401)
        estado, tokens, _ = self.completar(desafio)
        self.assertEqual(estado, 200, tokens)
        self.assertEqual(tokens["expires_in"], 18000)
        token = tokens["access_token"]
        estado, usuario, _ = solicitar(self.url, "GET", "/auth/me", token=token)
        self.assertEqual(estado, 200)
        self.assertEqual(usuario["correo"], self.correo)
        self.assertEqual(usuario["rol"], "personal")
        self.assertIn("inventario:escribir", usuario["permisos"])
        estado, sucursal, _ = solicitar(
            self.url,
            "POST",
            "/sucursales",
            {
                "nombre": "Centro",
                "direccion": "Calle prueba",
                "ciudad": "Temuco",
                "telefono": "123456789",
                "horario_atencion": "9-18",
            },
            token=token,
        )
        self.assertEqual(estado, 201, sucursal)
        entrada["sucursal_id"] = sucursal["id"]
        estado, vehiculo, _ = solicitar(self.url, "POST", "/vehiculos", entrada, token=token)
        self.assertEqual(estado, 201, vehiculo)
        self.assertEqual(solicitar(self.url, "GET", f"/vehiculos/{vehiculo['id']}")[0], 200)
        self.assertEqual(self.completar(desafio)[0], 401)
        self.assertEqual(
            solicitar(
                self.url,
                "POST",
                "/auth/logout",
                {
                    "refresh_token": tokens["refresh_token"],
                },
            )[0],
            204,
        )
        self.assertEqual(
            solicitar(
                self.url,
                "POST",
                "/auth/refresh",
                {
                    "refresh_token": tokens["refresh_token"],
                },
            )[0],
            401,
        )

    def test_codigo_erroneo_limita_intentos_sin_emitir_sesion(self):
        desafio = self.iniciar()
        codigo = pyotp.TOTP(self.secreto).at(AHORA)
        incorrecto = f"{(int(codigo) + 1) % 1000000:06d}"
        for intento in range(5):
            estado, cuerpo, _ = self.completar(desafio, codigo=incorrecto)
            self.assertEqual(estado, 429 if intento == 4 else 401, cuerpo)
            self.assertNotIn("access_token", cuerpo)
        self.assertEqual(self.completar(desafio)[0], 429)

    def test_password_actual_y_estado_se_revalidan_al_completar(self):
        desafio = self.iniciar()
        self.assertEqual(self.completar(desafio, contrasena="Equivocada12345")[0], 401)
        self.ejecutar(f"""
from sqlalchemy import update
from app.db import SessionLocal
from app.models import Usuario
with SessionLocal.begin() as session:
    session.execute(update(Usuario).where(Usuario.correo == {self.correo!r}).values(estado="inactivo"))
""")
        self.assertEqual(self.completar(desafio)[0], 401)

    def test_desafio_no_pertenece_a_otra_cuenta(self):
        desafio = self.iniciar()
        otro = f"otro{self.numero}@example.com"
        self.ejecutar(f"""
from app.services.personal import crear_personal
crear_personal({otro!r}, {PASSWORD!r})
""")
        self.assertEqual(self.completar(desafio, correo=otro)[0], 401)
        self.assertEqual(self.completar(desafio)[0], 200)

    def test_cliente_no_puede_obtener_login_de_personal(self):
        datos = {
            "rut": "12345678-K",
            "nombre": "Cliente prueba",
            "correo": "cliente@example.com",
            "telefono": "912345678",
            "direccion": "Temuco",
            "contrasena": PASSWORD,
        }
        self.assertEqual(solicitar(self.url, "POST", "/auth/registro", datos)[0], 201)
        self.assertEqual(
            solicitar(
                self.url,
                "POST",
                "/auth/personal/login",
                {
                    "correo": datos["correo"],
                    "contrasena": PASSWORD,
                },
            )[0],
            401,
        )

    def test_cuenta_sin_telefono_y_bloqueo_de_password(self):
        otro = f"sintelefono{self.numero}@example.com"
        self.ejecutar(f"""
from app.services.personal import crear_personal
crear_personal({otro!r}, {PASSWORD!r})
""")
        datos = {"correo": otro, "contrasena": PASSWORD}
        self.assertEqual(solicitar(self.url, "POST", "/auth/personal/login", datos)[0], 403)
        for _ in range(5):
            datos["contrasena"] = "Incorrecta12345"
            self.assertEqual(solicitar(self.url, "POST", "/auth/personal/login", datos)[0], 401)
        datos["contrasena"] = PASSWORD
        self.assertEqual(solicitar(self.url, "POST", "/auth/personal/login", datos)[0], 401)

    def test_origen_invalido_y_refresh_httponly(self):
        self.assertEqual(
            solicitar(
                self.url,
                "POST",
                "/auth/personal/login",
                self.credenciales,
                origen="https://ajeno.example.com",
            )[0],
            403,
        )
        desafio = self.iniciar()
        datos = {
            **self.credenciales,
            "desafio": desafio["desafio"],
            "codigo": pyotp.TOTP(self.secreto).at(AHORA),
        }
        estado, cuerpo, headers = solicitar(
            self.url,
            "POST",
            "/auth/personal/totp/verificar",
            datos,
            origen=ORIGEN,
        )
        self.assertEqual(estado, 200, cuerpo)
        self.assertNotIn("refresh_token", cuerpo)
        self.assertIn("HttpOnly", headers.get("Set-Cookie"))
        self.assertEqual(headers.get("Cache-Control"), "no-store")

    def test_cuenta_duplicada_conserva_password_y_rol(self):
        resultado = subprocess.run(
            [
                sys.executable,
                "-c",
                f"from app.services.personal import crear_personal; crear_personal({self.correo!r}, 'OtraContrasena12345!')",
            ],
            cwd=RAIZ,
            env=self.entorno,
            capture_output=True,
        )
        self.assertNotEqual(resultado.returncode, 0)
        self.assertEqual(self.completar(self.iniciar())[0], 200)

    def test_vinculacion_http_completa_y_primer_login(self):
        correo = f"vincular{self.numero}@example.com"
        self.ejecutar(f"""
from app.services.personal import crear_personal
crear_personal({correo!r}, {PASSWORD!r})
""")
        datos = {"correo": correo, "contrasena": PASSWORD}
        request = Request(
            self.url + "/auth/personal/totp/activar",
            data=json.dumps(datos).encode(),
            headers={"Content-Type": "application/json", "Origin": ORIGEN},
            method="POST",
        )
        with urlopen(request, timeout=10) as respuesta:
            self.assertEqual(respuesta.status, 200)
            self.assertEqual(respuesta.headers.get_content_type(), "image/png")
            self.assertTrue(respuesta.read().startswith(b"\x89PNG"))
            self.assertEqual(respuesta.headers.get("Cache-Control"), "no-store")
            desafio = respuesta.headers["X-TOTP-Desafio"]
            self.assertEqual(int(respuesta.headers["X-TOTP-Vence-En"]), AHORA + 600)
            self.assertIn(
                "x-totp-desafio", respuesta.headers["Access-Control-Expose-Headers"].lower()
            )

        self.assertEqual(solicitar(self.url, "POST", "/auth/personal/totp/activar", datos)[0], 409)
        secreto = self.ejecutar(f"""
from sqlalchemy import select
from app.db import SessionLocal
from app.models import Usuario, FactorTotp
from app.repositories.totp import descifrar_secreto
with SessionLocal() as session:
    usuario = session.scalar(select(Usuario).where(Usuario.correo == {correo!r}))
    print(descifrar_secreto(session.get(FactorTotp, usuario.id)))
""").stdout.strip()
        codigo = pyotp.TOTP(secreto).at(AHORA)
        confirmacion = {**datos, "desafio": desafio, "codigo": codigo}
        self.assertEqual(
            solicitar(self.url, "POST", "/auth/personal/totp/verificar", confirmacion)[0], 401
        )
        self.assertEqual(
            solicitar(
                self.url,
                "POST",
                "/auth/personal/totp/confirmar",
                {**self.credenciales, "desafio": desafio, "codigo": codigo},
            )[0],
            401,
        )
        estado, cuerpo, _ = solicitar(
            self.url, "POST", "/auth/personal/totp/confirmar", confirmacion
        )
        self.assertEqual(estado, 200, cuerpo)
        self.assertNotIn("access_token", cuerpo)
        self.assertEqual(
            solicitar(self.url, "POST", "/auth/personal/totp/confirmar", confirmacion)[0], 401
        )
        self.reloj.write_text(str(AHORA + 30))
        estado, login, _ = solicitar(self.url, "POST", "/auth/personal/login", datos)
        self.assertEqual(estado, 200, login)
        estado, sesion, _ = solicitar(
            self.url,
            "POST",
            "/auth/personal/totp/verificar",
            {**datos, "desafio": login["desafio"], "codigo": pyotp.TOTP(secreto).at(AHORA + 30)},
        )
        self.assertEqual(estado, 200, sesion)
        estado, usuario, _ = solicitar(self.url, "GET", "/auth/me", token=sesion["access_token"])
        self.assertEqual(estado, 200)
        self.assertEqual(usuario["correo"], correo)
        self.assertEqual(usuario["rol"], "personal")

    def test_qr_rechaza_password_origen_invalido_y_factor_activo(self):
        ruta = "/auth/personal/totp/activar"
        self.assertEqual(
            solicitar(
                self.url, "POST", ruta, {**self.credenciales, "contrasena": "Incorrecta12345"}
            )[0],
            401,
        )
        self.assertEqual(
            solicitar(
                self.url, "POST", ruta, self.credenciales, origen="https://ajeno.example.com"
            )[0],
            403,
        )
        self.assertEqual(solicitar(self.url, "POST", ruta, self.credenciales)[0], 409)
        self.assertEqual(self.completar(self.iniciar())[0], 200)

    def test_cliente_no_puede_obtener_qr_de_personal(self):
        datos = {
            "rut": "98765432-1",
            "nombre": "Cliente QR",
            "correo": "cliente.qr@example.com",
            "telefono": "912345678",
            "direccion": "Temuco",
            "contrasena": PASSWORD,
        }
        self.assertEqual(solicitar(self.url, "POST", "/auth/registro", datos)[0], 201)
        self.assertEqual(
            solicitar(
                self.url,
                "POST",
                "/auth/personal/totp/activar",
                {"correo": datos["correo"], "contrasena": PASSWORD},
            )[0],
            401,
        )

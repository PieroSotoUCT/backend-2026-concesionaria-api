"""Pruebas de integracion de cuentas, credenciales y sesiones."""

import hashlib
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.errores import ErrorAplicacion
from app.models import AuthPrincipal, Cliente, RefreshSession, Usuario
from app.schemas.autenticacion import ClienteRegistrar
from app.security import (
    ITERACIONES_PASSWORD,
    validar_access_token,
    verify_password,
)
from app.services import autenticacion as servicio
from tests.soporte_bd import entorno_base_temporal


class PruebasUsuariosAutenticacion(unittest.TestCase):
    """Comprueba la autenticacion con persistencia ORM real."""

    PASSWORD = "ContrasenaSegura2026!"
    PASSWORD_INCORRECTA = "ContrasenaIncorrecta2026!"
    PASSWORD_NUEVA = "NuevaContrasenaSegura2026!"
    CORREO = "cliente@example.com"

    def setUp(self):
        recursos = ExitStack()
        self.addCleanup(recursos.close)

        entorno, _ = recursos.enter_context(entorno_base_temporal())

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env=entorno,
            check=True,
            capture_output=True,
            text=True,
        )

        engine = create_engine(
            entorno["CONCESIONARIA_DATABASE_URL"],
            connect_args={
                "check_same_thread": False,
                "timeout": 30,
            },
        )

        recursos.callback(engine.dispose)

        @event.listens_for(engine, "connect")
        def activar_claves_foraneas(conexion, _registro):
            cursor = conexion.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        self.SessionLocal = sessionmaker(
            bind=engine,
            autoflush=False,
            expire_on_commit=False,
        )

        recursos.enter_context(
            patch.dict(
                os.environ,
                {
                    "CONCESIONARIA_JWT_SECRET": entorno["CONCESIONARIA_JWT_SECRET"],
                },
            )
        )

        recursos.enter_context(
            patch.object(
                servicio,
                "SessionLocal",
                self.SessionLocal,
            )
        )

    def _entrada(self, **cambios):
        datos = {
            "rut": "12.345.678-K",
            "nombre": "Cliente de prueba",
            "correo": self.CORREO,
            "telefono": "+56912345678",
            "direccion": "Direccion de prueba",
            "contrasena": self.PASSWORD,
        }

        datos.update(cambios)

        return ClienteRegistrar.model_validate(datos)

    def _registrar(self, **cambios):
        return servicio.registrar_cliente(self._entrada(**cambios))

    def _usuario(self):
        with self.SessionLocal() as session:
            return session.scalar(
                select(Usuario).where(
                    Usuario.correo == self.CORREO,
                )
            )

    def _cantidad(self, modelo):
        with self.SessionLocal() as session:
            return session.scalar(select(func.count()).select_from(modelo))

    def _error_login(self, correo, password):
        with self.assertRaises(ErrorAplicacion) as contexto:
            servicio.iniciar_sesion_cliente(correo, password)

        error = contexto.exception

        self.assertEqual(error.estado_http, 401)
        self.assertEqual(error.codigo, "INVALID_CREDENTIALS")
        self.assertEqual(error.mensaje, "Credenciales incorrectas")

        return error

    def _bloquear_usuario(self):
        for _ in range(5):
            self._error_login(
                self.CORREO,
                self.PASSWORD_INCORRECTA,
            )

    def _hash_pbkdf2(self):
        salt = bytes.fromhex("00112233445566778899aabbccddeeff")

        digest = hashlib.pbkdf2_hmac(
            "sha256",
            self.PASSWORD.encode("utf-8"),
            salt,
            ITERACIONES_PASSWORD,
        )

        return f"pbkdf2_sha256${ITERACIONES_PASSWORD}${salt.hex()}${digest.hex()}"

    # Registro de usuarios.

    def test_registro_asigna_rol_cliente(self):
        cliente, tokens = self._registrar()

        usuario = self._usuario()

        self.assertIsNotNone(usuario)
        self.assertEqual(usuario.rol, "cliente")
        self.assertEqual(usuario.estado, "activo")
        self.assertEqual(usuario.cliente_id, cliente["id"])
        self.assertEqual(usuario.intentos_fallidos, 0)

        claims = validar_access_token(tokens.access_token)

        self.assertEqual(claims["principal_type"], "cliente")
        self.assertEqual(claims["sub"], str(cliente["id"]))
        self.assertEqual(claims["permissions"], [])
        self.assertFalse(claims["mfa"])
        self.assertTrue(tokens.refresh_token)

    def test_cliente_y_usuario_se_almacenan_por_separado(self):
        cliente, _ = self._registrar()

        with self.SessionLocal() as session:
            registro = session.get(Cliente, cliente["id"])

            self.assertIsNotNone(registro)
            self.assertFalse(hasattr(registro, "contrasena_hash"))
            self.assertIsNotNone(registro.usuario)

            hashed = registro.usuario.contrasena_hash

            self.assertTrue(hashed.startswith("$argon2id$"))
            self.assertNotIn(self.PASSWORD, hashed)
            self.assertTrue(verify_password(self.PASSWORD, hashed))

        self.assertNotIn("contrasena", cliente)
        self.assertNotIn("contrasena_hash", cliente)

        self.assertEqual(self._cantidad(Cliente), 1)
        self.assertEqual(self._cantidad(Usuario), 1)
        self.assertEqual(self._cantidad(AuthPrincipal), 1)
        self.assertEqual(self._cantidad(RefreshSession), 1)

    def test_registro_normaliza_correo(self):
        self._registrar(
            correo="  CLIENTE@EXAMPLE.COM  ",
        )

        usuario = self._usuario()

        self.assertIsNotNone(usuario)
        self.assertEqual(usuario.correo, self.CORREO)

    def test_correo_duplicado_no_crea_registros(self):
        self._registrar()

        with self.assertRaises(ErrorAplicacion) as contexto:
            self._registrar(
                rut="11.111.111-1",
                correo="CLIENTE@EXAMPLE.COM",
            )

        self.assertEqual(
            contexto.exception.estado_http,
            409,
        )

        self.assertEqual(
            contexto.exception.codigo,
            "DUPLICATE_RESOURCE",
        )

        for modelo in (
            Cliente,
            Usuario,
            AuthPrincipal,
            RefreshSession,
        ):
            self.assertEqual(self._cantidad(modelo), 1)

    def test_registro_revierte_transaccion_completa(self):
        with (
            patch.object(
                servicio,
                "_crear_sesion",
                side_effect=RuntimeError("Fallo simulado"),
            ),
            self.assertRaisesRegex(
                RuntimeError,
                "Fallo simulado",
            ),
        ):
            self._registrar()

        for modelo in (
            Cliente,
            Usuario,
            AuthPrincipal,
            RefreshSession,
        ):
            self.assertEqual(self._cantidad(modelo), 0)

    # Autenticacion y credenciales.

    def test_login_correcto_mediante_correo(self):
        cliente, primera_sesion = self._registrar()

        tokens = servicio.iniciar_sesion_cliente(
            "  CLIENTE@EXAMPLE.COM  ",
            self.PASSWORD,
        )

        claims = validar_access_token(tokens.access_token)

        self.assertEqual(claims["sub"], str(cliente["id"]))
        self.assertEqual(claims["principal_type"], "cliente")

        self.assertNotEqual(
            tokens.refresh_token,
            primera_sesion.refresh_token,
        )

        self.assertEqual(self._cantidad(RefreshSession), 2)

    def test_contrasena_incorrecta_no_emite_sesion(self):
        self._registrar()

        self._error_login(
            self.CORREO,
            self.PASSWORD_INCORRECTA,
        )

        self.assertEqual(self._cantidad(RefreshSession), 1)

    def test_usuario_inexistente_devuelve_error_generico(self):
        self._registrar()

        error_existente = self._error_login(
            self.CORREO,
            self.PASSWORD_INCORRECTA,
        )

        error_inexistente = self._error_login(
            "inexistente@example.com",
            self.PASSWORD_INCORRECTA,
        )

        self.assertEqual(
            error_existente.codigo,
            error_inexistente.codigo,
        )

        self.assertEqual(
            error_existente.mensaje,
            error_inexistente.mensaje,
        )

        self.assertEqual(
            error_existente.detalles,
            error_inexistente.detalles,
        )

        self.assertEqual(self._cantidad(RefreshSession), 1)

    def test_cuenta_inactiva_no_puede_iniciar_sesion(self):
        self._registrar()

        with self.SessionLocal.begin() as session:
            usuario = session.scalar(select(Usuario))
            usuario.estado = "inactivo"

        self._error_login(
            self.CORREO,
            self.PASSWORD,
        )

        self.assertEqual(self._cantidad(RefreshSession), 1)

    def test_login_actualiza_hash_pbkdf2_a_argon2id(self):
        self._registrar()

        hash_anterior = self._hash_pbkdf2()

        with self.SessionLocal.begin() as session:
            usuario = session.scalar(select(Usuario))
            usuario.contrasena_hash = hash_anterior

        servicio.iniciar_sesion_cliente(
            self.CORREO,
            self.PASSWORD,
        )

        usuario = self._usuario()

        self.assertNotEqual(
            usuario.contrasena_hash,
            hash_anterior,
        )

        self.assertTrue(usuario.contrasena_hash.startswith("$argon2id$"))

        self.assertTrue(
            verify_password(
                self.PASSWORD,
                usuario.contrasena_hash,
            )
        )

    # Proteccion contra fuerza bruta.

    def test_intentos_fallidos_persisten_en_base(self):
        self._registrar()

        for intento in range(1, 4):
            self._error_login(
                self.CORREO,
                self.PASSWORD_INCORRECTA,
            )

            usuario = self._usuario()

            self.assertEqual(
                usuario.intentos_fallidos,
                intento,
            )

            self.assertIsNone(usuario.bloqueado_hasta)

    def test_cinco_intentos_aplican_bloqueo(self):
        self._registrar()

        ahora = servicio._ahora()

        with patch.object(
            servicio,
            "_ahora",
            return_value=ahora,
        ):
            self._bloquear_usuario()

        usuario = self._usuario()

        self.assertEqual(usuario.intentos_fallidos, 5)

        self.assertEqual(
            usuario.bloqueado_hasta,
            ahora + timedelta(minutes=15),
        )

    def test_contrasena_correcta_no_supera_bloqueo(self):
        self._registrar()
        self._bloquear_usuario()

        bloqueo_original = self._usuario().bloqueado_hasta

        self._error_login(
            self.CORREO,
            self.PASSWORD,
        )

        usuario = self._usuario()

        self.assertEqual(usuario.intentos_fallidos, 5)

        self.assertEqual(
            usuario.bloqueado_hasta,
            bloqueo_original,
        )

        self.assertEqual(self._cantidad(RefreshSession), 1)

    def test_bloqueo_expirado_permite_login(self):
        self._registrar()

        ahora = servicio._ahora()

        with patch.object(
            servicio,
            "_ahora",
            return_value=ahora,
        ):
            self._bloquear_usuario()

        with patch.object(
            servicio,
            "_ahora",
            return_value=ahora + timedelta(minutes=15),
        ):
            tokens = servicio.iniciar_sesion_cliente(
                self.CORREO,
                self.PASSWORD,
            )

        usuario = self._usuario()

        self.assertTrue(tokens.access_token)
        self.assertEqual(usuario.intentos_fallidos, 0)
        self.assertIsNone(usuario.bloqueado_hasta)

    def test_login_correcto_reinicia_intentos(self):
        self._registrar()

        for _ in range(3):
            self._error_login(
                self.CORREO,
                self.PASSWORD_INCORRECTA,
            )

        self.assertEqual(
            self._usuario().intentos_fallidos,
            3,
        )

        servicio.iniciar_sesion_cliente(
            self.CORREO,
            self.PASSWORD,
        )

        usuario = self._usuario()

        self.assertEqual(usuario.intentos_fallidos, 0)
        self.assertIsNone(usuario.bloqueado_hasta)

    def test_intentos_concurrentes_no_pierden_actualizaciones(self):
        self._registrar()

        barrera = Barrier(5)

        def intentar_login():
            barrera.wait(timeout=10)

            try:
                servicio.iniciar_sesion_cliente(
                    self.CORREO,
                    self.PASSWORD_INCORRECTA,
                )
            except ErrorAplicacion as error:
                return error.estado_http, error.codigo

            return 200, "LOGIN_EXITOSO"

        with ThreadPoolExecutor(max_workers=5) as executor:
            futuros = [executor.submit(intentar_login) for _ in range(5)]

            resultados = [futuro.result(timeout=30) for futuro in futuros]

        self.assertEqual(
            resultados,
            [(401, "INVALID_CREDENTIALS")] * 5,
        )

        usuario = self._usuario()

        self.assertEqual(usuario.intentos_fallidos, 5)
        self.assertIsNotNone(usuario.bloqueado_hasta)
        self.assertEqual(self._cantidad(RefreshSession), 1)

    # Restablecimiento de credenciales y sesiones.

    def test_restablecer_contrasena_actualiza_credenciales(self):
        cliente, _ = self._registrar()

        hash_anterior = self._usuario().contrasena_hash

        self._bloquear_usuario()

        servicio.restablecer_contrasena_cliente(
            cliente["id"],
            self.PASSWORD_NUEVA,
        )

        usuario = self._usuario()

        self.assertNotEqual(
            usuario.contrasena_hash,
            hash_anterior,
        )

        self.assertTrue(usuario.contrasena_hash.startswith("$argon2id$"))

        self.assertEqual(usuario.intentos_fallidos, 0)
        self.assertIsNone(usuario.bloqueado_hasta)

        self._error_login(
            self.CORREO,
            self.PASSWORD,
        )

        tokens = servicio.iniciar_sesion_cliente(
            self.CORREO,
            self.PASSWORD_NUEVA,
        )

        self.assertTrue(tokens.access_token)

    def test_restablecer_contrasena_revoca_todas_las_sesiones(self):
        cliente, primera = self._registrar()

        segunda = servicio.iniciar_sesion_cliente(
            self.CORREO,
            self.PASSWORD,
        )

        renovada = servicio.rotar_refresh(
            primera.refresh_token,
        )

        claims_anteriores = validar_access_token(
            primera.access_token,
        )

        servicio.restablecer_contrasena_cliente(
            cliente["id"],
            self.PASSWORD_NUEVA,
        )

        with self.SessionLocal() as session:
            principal = session.scalar(
                select(AuthPrincipal).where(
                    AuthPrincipal.tipo == "cliente",
                    AuthPrincipal.principal_id == cliente["id"],
                )
            )

            self.assertEqual(
                principal.token_version,
                claims_anteriores["token_version"] + 1,
            )

            sesiones = list(
                session.scalars(
                    select(RefreshSession).where(
                        RefreshSession.principal_type == "cliente",
                        RefreshSession.principal_id == cliente["id"],
                    )
                )
            )

            self.assertEqual(len(sesiones), 3)

            self.assertTrue(all(sesion.revoked_at is not None for sesion in sesiones))

        for tokens in (primera, segunda, renovada):
            with self.assertRaises(ErrorAplicacion) as contexto:
                servicio.rotar_refresh(tokens.refresh_token)

            self.assertEqual(
                contexto.exception.estado_http,
                401,
            )

            self.assertEqual(
                contexto.exception.codigo,
                "INVALID_REFRESH_TOKEN",
            )

        nueva_sesion = servicio.iniciar_sesion_cliente(
            self.CORREO,
            self.PASSWORD_NUEVA,
        )

        claims_nuevos = validar_access_token(
            nueva_sesion.access_token,
        )

        self.assertEqual(
            claims_nuevos["token_version"],
            claims_anteriores["token_version"] + 1,
        )


if __name__ == "__main__":
    unittest.main()

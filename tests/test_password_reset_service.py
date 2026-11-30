"""Pruebas de integracion del servicio de recuperacion."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Lock
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.errores import ErrorAplicacion
from app.main import app
from app.models import AuthPrincipal, PasswordResetToken, RefreshSession, Usuario
from app.schemas.autenticacion import ClienteRegistrar
from app.security import (
    crear_password_reset_token,
    hash_token,
    validar_access_token,
    validar_password_reset_token,
    verify_password,
)
from app.services import autenticacion, recuperacion
from app.services.correo import ErrorCorreo
from tests.soporte_bd import base_orm_temporal
from tests.soporte_personal import crear_personal_prueba


class CorreoPrueba:
    """Transporte de correo simulado y seguro para concurrencia."""

    def __init__(self) -> None:
        self.mensajes: list[tuple[str, str]] = []
        self._bloqueo = Lock()

    def enviar_recuperacion(
        self,
        destinatario: str,
        token: str,
    ) -> None:
        with self._bloqueo:
            self.mensajes.append((destinatario, token))


class PruebasServicioRecuperacion(unittest.TestCase):
    """Comprueba recuperacion, credenciales y revocacion."""

    CORREO = "cliente@example.com"
    PASSWORD = "ContrasenaSegura2026!"
    PASSWORD_NUEVA = "NuevaContrasenaSegura2026!"

    def setUp(self) -> None:
        self.sesiones = self.enterContext(base_orm_temporal())

        self.correo = CorreoPrueba()

        self.cliente, self.tokens = self._registrar()

    def _registrar(self, **cambios):
        datos = {
            "rut": "12.345.678-K",
            "nombre": "Cliente de prueba",
            "correo": self.CORREO,
            "telefono": "+56912345678",
            "direccion": "Direccion de prueba",
            "contrasena": self.PASSWORD,
        }

        datos.update(cambios)

        return autenticacion.registrar_cliente(ClienteRegistrar.model_validate(datos))

    def _usuario(self, correo=None):
        with self.sesiones() as session:
            return session.scalar(select(Usuario).where(Usuario.correo == (correo or self.CORREO)))

    def _registros(self):
        with self.sesiones() as session:
            return list(session.scalars(select(PasswordResetToken).order_by(PasswordResetToken.id)))

    def _registro_token(self, token):
        with self.sesiones() as session:
            return session.scalar(
                select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token))
            )

    def _solicitar(self, correo=None):
        return recuperacion.solicitar_recuperacion(
            correo or self.CORREO,
            servicio_correo=self.correo,
        )

    def _emitir_token(self, correo=None):
        cantidad_anterior = len(self.correo.mensajes)

        respuesta = self._solicitar(correo)

        self.assertEqual(
            respuesta,
            recuperacion.MENSAJE_SOLICITUD,
        )

        self.assertEqual(
            len(self.correo.mensajes),
            cantidad_anterior + 1,
        )

        return self.correo.mensajes[-1][1]

    def _error_token(self, token):
        with self.assertRaises(ErrorAplicacion) as contexto:
            recuperacion.restablecer_contrasena(
                token,
                self.PASSWORD_NUEVA,
            )

        self.assertEqual(
            contexto.exception.estado_http,
            400,
        )

        self.assertEqual(
            contexto.exception.codigo,
            "INVALID_PASSWORD_RESET_TOKEN",
        )

    def _error_login(self, correo, password):
        with self.assertRaises(ErrorAplicacion) as contexto:
            autenticacion.iniciar_sesion_cliente(
                correo,
                password,
            )

        self.assertEqual(
            contexto.exception.estado_http,
            401,
        )

        self.assertEqual(
            contexto.exception.codigo,
            "INVALID_CREDENTIALS",
        )

    def _desactivar_usuario(self):
        with self.sesiones.begin() as session:
            usuario = session.scalar(select(Usuario).where(Usuario.correo == self.CORREO))

            usuario.estado = "inactivo"

    # Solicitud y emision de tokens.

    def test_cliente_activo_recibe_token(self):
        token = self._emitir_token()

        self.assertEqual(
            self.correo.mensajes[0][0],
            self.CORREO,
        )

        self.assertEqual(
            validar_password_reset_token(token),
            self._usuario().id,
        )

        self.assertEqual(len(self._registros()), 1)

    def test_correo_inexistente_devuelve_respuesta_generica(self):
        respuesta = self._solicitar("inexistente@example.com")

        self.assertEqual(
            respuesta,
            recuperacion.MENSAJE_SOLICITUD,
        )

        self.assertEqual(self.correo.mensajes, [])
        self.assertEqual(self._registros(), [])

    def test_cuenta_inactiva_no_recibe_token(self):
        self._desactivar_usuario()

        self.assertEqual(
            self._solicitar(),
            recuperacion.MENSAJE_SOLICITUD,
        )

        self.assertEqual(self.correo.mensajes, [])
        self.assertEqual(self._registros(), [])

    def test_personal_activo_recupera_clave_y_revoca_solo_sus_sesiones(self):
        from app.models import FactorTotp
        from app.security import PERMISOS_PERSONAL

        correo = "personal@example.com"
        personal_id = crear_personal_prueba(correo=correo)
        tokens = autenticacion.emitir_sesion_personal_tras_mfa(personal_id, PERMISOS_PERSONAL)
        with self.sesiones.begin() as session:
            session.add(
                FactorTotp(
                    cuenta_id=personal_id,
                    secreto_cifrado=b"factor-conservado",
                    ultimo_paso=123,
                    desafio_hash="a" * 64,
                    vence_en=2000000000,
                )
            )
        token = self._emitir_token(correo)
        pendiente = self._emitir_token(correo)
        recuperacion.restablecer_contrasena(token, self.PASSWORD_NUEVA)
        usuario = self._usuario(correo)
        self.assertEqual(usuario.rol, "personal")
        self.assertIsNone(usuario.cliente_id)
        self.assertTrue(verify_password(self.PASSWORD_NUEVA, usuario.contrasena_hash))
        self.assertFalse(verify_password("ContrasenaPersonalPrueba2026!", usuario.contrasena_hash))
        self._error_token(token)
        self._error_token(pendiente)
        with TestClient(app) as client:
            self.assertEqual(
                client.get(
                    "/auth/me", headers={"Authorization": f"Bearer {tokens.access_token}"}
                ).status_code,
                401,
            )
            self.assertEqual(
                client.get(
                    "/auth/me", headers={"Authorization": f"Bearer {self.tokens.access_token}"}
                ).status_code,
                200,
            )
        with self.assertRaises(ErrorAplicacion):
            autenticacion.rotar_refresh(tokens.refresh_token)
        with self.sesiones() as session:
            factor = session.get(FactorTotp, personal_id)
            self.assertEqual(factor.secreto_cifrado, b"factor-conservado")
            self.assertEqual(factor.ultimo_paso, 123)
            self.assertIsNone(factor.desafio_hash)
            self.assertEqual(factor.vence_en, 0)

    def test_fallo_recuperacion_personal_revierte_clave_sesiones_y_factor(self):
        from app.models import FactorTotp

        correo = "rollback.personal@example.com"
        personal_id = crear_personal_prueba(correo=correo)
        tokens = autenticacion.emitir_sesion_personal_tras_mfa(personal_id, set())
        with self.sesiones.begin() as session:
            session.add(
                FactorTotp(
                    cuenta_id=personal_id,
                    secreto_cifrado=b"factor",
                    ultimo_paso=123,
                    desafio_hash="b" * 64,
                    vence_en=2000000000,
                )
            )
        token = self._emitir_token(correo)
        anterior = self._usuario(correo).contrasena_hash
        with patch.object(
            autenticacion.repositorio_recuperacion,
            "revocar_pendientes",
            side_effect=RuntimeError("Fallo simulado"),
        ):
            with self.assertRaises(RuntimeError):
                recuperacion.restablecer_contrasena(token, self.PASSWORD_NUEVA)
        self.assertEqual(self._usuario(correo).contrasena_hash, anterior)
        self.assertIsNone(self._registro_token(token).used_at)
        with self.sesiones() as session:
            factor = session.get(FactorTotp, personal_id)
            self.assertEqual(factor.desafio_hash, "b" * 64)
            self.assertEqual(factor.ultimo_paso, 123)
        self.assertTrue(autenticacion.rotar_refresh(tokens.refresh_token).access_token)

    def test_personal_inactivo_no_recibe_recuperacion(self):
        correo = "inactivo@example.com"
        crear_personal_prueba(correo=correo, estado="inactivo")
        self.assertEqual(self._solicitar(correo), recuperacion.MENSAJE_SOLICITUD)
        self.assertEqual(self.correo.mensajes, [])
        self.assertEqual(self._registros(), [])

    def test_solicitud_normaliza_correo(self):
        self._emitir_token("  CLIENTE@EXAMPLE.COM  ")

        self.assertEqual(
            self.correo.mensajes[0][0],
            self.CORREO,
        )

    def test_cuarta_solicitud_no_emite_token(self):
        for _ in range(4):
            self.assertEqual(
                self._solicitar(),
                recuperacion.MENSAJE_SOLICITUD,
            )

        self.assertEqual(len(self.correo.mensajes), 3)
        self.assertEqual(len(self._registros()), 3)

    def test_ventana_expirada_permite_nueva_emision(self):
        for _ in range(3):
            self._emitir_token()

        with self.sesiones.begin() as session:
            registros = session.scalars(select(PasswordResetToken))

            for registro in registros:
                registro.created_at -= timedelta(minutes=16)
                registro.expires_at -= timedelta(minutes=16)

        self._emitir_token()

        self.assertEqual(len(self.correo.mensajes), 4)
        self.assertEqual(len(self._registros()), 4)

    def test_solicitudes_concurrentes_respetan_limite(self):
        barrera = Barrier(5)

        def solicitar():
            barrera.wait(timeout=10)
            return self._solicitar()

        with ThreadPoolExecutor(max_workers=5) as ejecutor:
            futuros = [ejecutor.submit(solicitar) for _ in range(5)]

            resultados = [futuro.result(timeout=30) for futuro in futuros]

        self.assertEqual(
            resultados,
            [recuperacion.MENSAJE_SOLICITUD] * 5,
        )

        self.assertEqual(len(self.correo.mensajes), 3)
        self.assertEqual(len(self._registros()), 3)

    def test_fallo_smtp_devuelve_respuesta_generica(self):
        with (
            patch.object(
                self.correo,
                "enviar_recuperacion",
                side_effect=ErrorCorreo("Fallo simulado"),
            ),
            self.assertLogs(
                recuperacion.__name__,
                level="WARNING",
            ) as registros,
        ):
            respuesta = self._solicitar()

        self.assertEqual(
            respuesta,
            recuperacion.MENSAJE_SOLICITUD,
        )

        self.assertEqual(len(self._registros()), 1)
        self.assertEqual(self.correo.mensajes, [])

        self.assertNotIn(
            self.CORREO,
            " ".join(registros.output),
        )

    def test_persistencia_almacena_solo_huella(self):
        token = self._emitir_token()

        registro = self._registro_token(token)

        self.assertIsNotNone(registro)
        self.assertEqual(registro.token_hash, hash_token(token))
        self.assertEqual(len(registro.token_hash), 64)
        self.assertNotEqual(registro.token_hash, token)
        self.assertIsNone(registro.used_at)
        self.assertIsNone(registro.revoked_at)

        self.assertEqual(
            registro.expires_at - registro.created_at,
            timedelta(minutes=15),
        )

    # Restablecimiento de contrasenas.

    def test_restablecimiento_actualiza_contrasena(self):
        token = self._emitir_token()

        hash_anterior = self._usuario().contrasena_hash

        respuesta = recuperacion.restablecer_contrasena(
            token,
            self.PASSWORD_NUEVA,
        )

        self.assertEqual(
            respuesta,
            recuperacion.MENSAJE_RESTABLECIMIENTO,
        )

        usuario = self._usuario()

        self.assertNotEqual(
            usuario.contrasena_hash,
            hash_anterior,
        )

        self.assertTrue(usuario.contrasena_hash.startswith("$argon2id$"))

        self.assertTrue(
            verify_password(
                self.PASSWORD_NUEVA,
                usuario.contrasena_hash,
            )
        )

        self.assertIsNotNone(self._registro_token(token).used_at)

        self._error_login(
            self.CORREO,
            self.PASSWORD,
        )

        nueva_sesion = autenticacion.iniciar_sesion_cliente(
            self.CORREO,
            self.PASSWORD_NUEVA,
        )

        self.assertTrue(nueva_sesion.access_token)

    def test_token_reutilizado_se_rechaza(self):
        token = self._emitir_token()

        recuperacion.restablecer_contrasena(
            token,
            self.PASSWORD_NUEVA,
        )

        self._error_token(token)

    def test_token_persistido_expirado_se_rechaza(self):
        token = self._emitir_token()

        with self.sesiones.begin() as session:
            registro = session.scalar(select(PasswordResetToken))

            registro.created_at -= timedelta(minutes=16)
            registro.expires_at -= timedelta(minutes=16)

        self._error_token(token)

        self.assertIsNone(self._registro_token(token).used_at)

    def test_token_alterado_se_rechaza(self):
        token = self._emitir_token()

        cabecera, contenido, firma = token.split(".")

        primera_letra = "A" if firma[0] != "A" else "B"

        alterado = f"{cabecera}.{contenido}.{primera_letra}{firma[1:]}"

        self._error_token(alterado)

        self.assertIsNone(self._registro_token(token).used_at)

    def test_jwt_valido_no_registrado_se_rechaza(self):
        token, _ = crear_password_reset_token(self._usuario().id)

        self._error_token(token)

        self.assertEqual(self._registros(), [])

    def test_contrasena_invalida_no_consume_token(self):
        token = self._emitir_token()

        hash_anterior = self._usuario().contrasena_hash

        with self.assertRaises(ValueError):
            recuperacion.restablecer_contrasena(
                token,
                "corta",
            )

        self.assertIsNone(self._registro_token(token).used_at)

        self.assertEqual(
            self._usuario().contrasena_hash,
            hash_anterior,
        )

    def test_cuenta_desactivada_no_puede_restablecer(self):
        token = self._emitir_token()

        self._desactivar_usuario()

        self._error_token(token)

        self.assertIsNone(self._registro_token(token).used_at)

    def test_restablecimiento_revoca_otros_tokens(self):
        primero = self._emitir_token()
        segundo = self._emitir_token()
        tercero = self._emitir_token()

        recuperacion.restablecer_contrasena(
            primero,
            self.PASSWORD_NUEVA,
        )

        self.assertIsNotNone(self._registro_token(primero).used_at)

        for token in (segundo, tercero):
            registro = self._registro_token(token)

            self.assertIsNone(registro.used_at)
            self.assertIsNotNone(registro.revoked_at)

            self._error_token(token)

    # Revocacion de sesiones.

    def test_restablecimiento_invalida_access_tokens(self):
        segunda = autenticacion.iniciar_sesion_cliente(
            self.CORREO,
            self.PASSWORD,
        )

        anteriores = (
            self.tokens.access_token,
            segunda.access_token,
        )

        with TestClient(app) as client:
            for access in anteriores:
                respuesta = client.get(
                    "/auth/me",
                    headers={"Authorization": f"Bearer {access}"},
                )

                self.assertEqual(respuesta.status_code, 200)

            token = self._emitir_token()

            recuperacion.restablecer_contrasena(
                token,
                self.PASSWORD_NUEVA,
            )

            for access in anteriores:
                respuesta = client.get(
                    "/auth/me",
                    headers={"Authorization": f"Bearer {access}"},
                )

                self.assertEqual(respuesta.status_code, 401)

            nueva = autenticacion.iniciar_sesion_cliente(
                self.CORREO,
                self.PASSWORD_NUEVA,
            )

            respuesta = client.get(
                "/auth/me",
                headers={"Authorization": f"Bearer {nueva.access_token}"},
            )

            self.assertEqual(respuesta.status_code, 200)

    def test_restablecimiento_revoca_refresh_tokens(self):
        segunda = autenticacion.iniciar_sesion_cliente(
            self.CORREO,
            self.PASSWORD,
        )

        renovada = autenticacion.rotar_refresh(self.tokens.refresh_token)

        version_anterior = validar_access_token(self.tokens.access_token)["token_version"]

        token = self._emitir_token()

        recuperacion.restablecer_contrasena(
            token,
            self.PASSWORD_NUEVA,
        )

        with self.sesiones() as session:
            principal = session.scalar(
                select(AuthPrincipal).where(
                    AuthPrincipal.tipo == "cliente",
                    AuthPrincipal.principal_id == self.cliente["id"],
                )
            )

            self.assertEqual(
                principal.token_version,
                version_anterior + 1,
            )

            sesiones = list(
                session.scalars(
                    select(RefreshSession).where(
                        RefreshSession.principal_type == "cliente",
                        RefreshSession.principal_id == self.cliente["id"],
                    )
                )
            )

            self.assertEqual(len(sesiones), 3)

            self.assertTrue(all(registro.revoked_at is not None for registro in sesiones))

        for tokens in (self.tokens, segunda, renovada):
            with self.assertRaises(ErrorAplicacion) as contexto:
                autenticacion.rotar_refresh(tokens.refresh_token)

            self.assertEqual(
                contexto.exception.estado_http,
                401,
            )

            self.assertEqual(
                contexto.exception.codigo,
                "INVALID_REFRESH_TOKEN",
            )

    def test_cambio_interno_revoca_tokens_y_sesiones(self):
        primero = self._emitir_token()
        segundo = self._emitir_token()
        autenticacion.restablecer_contrasena_cliente(self.cliente["id"], self.PASSWORD_NUEVA)
        for token in (primero, segundo):
            registro = self._registro_token(token)
            self.assertIsNone(registro.used_at)
            self.assertIsNotNone(registro.revoked_at)
            self._error_token(token)
        with TestClient(app) as client:
            respuesta = client.get(
                "/auth/me",
                headers={"Authorization": f"Bearer {self.tokens.access_token}"},
            )
            self.assertEqual(respuesta.status_code, 401)
        with self.assertRaises(ErrorAplicacion) as contexto:
            autenticacion.rotar_refresh(self.tokens.refresh_token)
        self.assertEqual(contexto.exception.codigo, "INVALID_REFRESH_TOKEN")
        self._error_login(self.CORREO, self.PASSWORD)
        self.assertTrue(
            autenticacion.iniciar_sesion_cliente(self.CORREO, self.PASSWORD_NUEVA).access_token
        )

    def test_fallo_revocacion_en_cambio_interno_revierte_transaccion(self):
        token = self._emitir_token()
        hash_anterior = self._usuario().contrasena_hash
        version_anterior = validar_access_token(self.tokens.access_token)["token_version"]
        with (
            patch.object(
                autenticacion.repositorio_recuperacion,
                "revocar_pendientes",
                side_effect=RuntimeError("Fallo simulado"),
            ),
            self.assertRaisesRegex(RuntimeError, "Fallo simulado"),
        ):
            autenticacion.restablecer_contrasena_cliente(self.cliente["id"], self.PASSWORD_NUEVA)
        self.assertEqual(self._usuario().contrasena_hash, hash_anterior)
        self.assertIsNone(self._registro_token(token).revoked_at)
        self.assertIsNone(self._registro_token(token).used_at)
        with self.sesiones() as session:
            principal = session.scalar(
                select(AuthPrincipal).where(
                    AuthPrincipal.tipo == "cliente",
                    AuthPrincipal.principal_id == self.cliente["id"],
                )
            )
            self.assertEqual(principal.token_version, version_anterior)
            registro = session.scalar(select(RefreshSession))
            self.assertIsNone(registro.revoked_at)
        self.assertEqual(
            recuperacion.restablecer_contrasena(token, self.PASSWORD_NUEVA),
            recuperacion.MENSAJE_RESTABLECIMIENTO,
        )

    # Atomicidad y concurrencia.

    def test_fallo_restablecimiento_revierte_transaccion(self):
        token = self._emitir_token()
        otro_token = self._emitir_token()

        hash_anterior = self._usuario().contrasena_hash

        version_anterior = validar_access_token(self.tokens.access_token)["token_version"]

        with (
            patch.object(
                autenticacion.repositorio_recuperacion,
                "revocar_pendientes",
                side_effect=RuntimeError("Fallo simulado"),
            ),
            self.assertRaisesRegex(
                RuntimeError,
                "Fallo simulado",
            ),
        ):
            recuperacion.restablecer_contrasena(
                token,
                self.PASSWORD_NUEVA,
            )

        self.assertIsNone(self._registro_token(token).used_at)

        self.assertIsNone(self._registro_token(otro_token).revoked_at)

        self.assertEqual(
            self._usuario().contrasena_hash,
            hash_anterior,
        )

        with self.sesiones() as session:
            principal = session.scalar(
                select(AuthPrincipal).where(
                    AuthPrincipal.tipo == "cliente",
                    AuthPrincipal.principal_id == self.cliente["id"],
                )
            )

            self.assertEqual(
                principal.token_version,
                version_anterior,
            )

            sesiones = list(session.scalars(select(RefreshSession)))

            self.assertEqual(len(sesiones), 1)
            self.assertIsNone(sesiones[0].revoked_at)

        respuesta = recuperacion.restablecer_contrasena(
            token,
            self.PASSWORD_NUEVA,
        )

        self.assertEqual(
            respuesta,
            recuperacion.MENSAJE_RESTABLECIMIENTO,
        )

    def test_restablecimientos_concurrentes_solo_permiten_uno(self):
        token = self._emitir_token()

        barrera = Barrier(2)

        def restablecer():
            barrera.wait(timeout=10)

            try:
                recuperacion.restablecer_contrasena(
                    token,
                    self.PASSWORD_NUEVA,
                )

            except ErrorAplicacion as error:
                return error.estado_http, error.codigo

            return 200, "OK"

        with ThreadPoolExecutor(max_workers=2) as ejecutor:
            futuros = [ejecutor.submit(restablecer) for _ in range(2)]

            resultados = [futuro.result(timeout=30) for futuro in futuros]

        self.assertCountEqual(
            resultados,
            [
                (200, "OK"),
                (400, "INVALID_PASSWORD_RESET_TOKEN"),
            ],
        )

        self.assertIsNotNone(self._registro_token(token).used_at)

    def test_restablecimiento_no_afecta_otro_usuario(self):
        otro_correo = "otro@example.com"

        _, otras_sesiones = self._registrar(
            rut="11.111.111-1",
            correo=otro_correo,
        )

        token_propio = self._emitir_token()
        token_ajeno = self._emitir_token(otro_correo)

        hash_ajeno = self._usuario(otro_correo).contrasena_hash

        recuperacion.restablecer_contrasena(
            token_propio,
            self.PASSWORD_NUEVA,
        )

        self.assertEqual(
            self._usuario(otro_correo).contrasena_hash,
            hash_ajeno,
        )

        registro_ajeno = self._registro_token(token_ajeno)

        self.assertIsNone(registro_ajeno.used_at)
        self.assertIsNone(registro_ajeno.revoked_at)

        renovada = autenticacion.rotar_refresh(otras_sesiones.refresh_token)

        self.assertTrue(renovada.access_token)


if __name__ == "__main__":
    unittest.main()

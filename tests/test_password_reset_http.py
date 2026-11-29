"""Pruebas HTTP del flujo de recuperacion de contrasenas."""

import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import PasswordResetToken
from app.security import hash_token
from app.services import recuperacion
from app.services.correo import ErrorCorreo
from tests.soporte_bd import base_orm_temporal


class PruebasRecuperacionHTTP(unittest.TestCase):
    """Comprueba la recuperacion mediante los endpoints publicos."""

    CORREO = "cliente@example.com"
    PASSWORD = "ContrasenaOriginal2026!"
    NUEVA_PASSWORD = "ContrasenaRenovada2026!"

    def setUp(self) -> None:
        self.sesiones = self.enterContext(base_orm_temporal())

        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        self.correo_simulado = Mock()

        self.enterContext(
            patch.object(
                recuperacion,
                "obtener_servicio_correo",
                return_value=self.correo_simulado,
            )
        )

    def _registrar(self) -> dict:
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

        self.assertEqual(
            respuesta.status_code,
            201,
            respuesta.text,
        )

        return respuesta.json()

    def _solicitar(self, correo: str | None = None):
        return self.client.post(
            "/auth/forgot-password",
            json={"correo": correo or self.CORREO},
        )

    def _obtener_token(self) -> str:
        respuesta = self._solicitar()

        self.assertEqual(respuesta.status_code, 200)

        self.correo_simulado.enviar_recuperacion.assert_called()

        argumentos = self.correo_simulado.enviar_recuperacion.call_args.args

        self.assertEqual(argumentos[0], self.CORREO)

        return argumentos[1]

    def _restablecer(
        self,
        token: str,
        contrasena: str | None = None,
    ):
        return self.client.post(
            "/auth/reset-password",
            json={
                "token": token,
                "nueva_contrasena": (contrasena if contrasena is not None else self.NUEVA_PASSWORD),
            },
        )

    def _login(self, contrasena: str):
        return self.client.post(
            "/auth/login",
            json={
                "correo": self.CORREO,
                "contrasena": contrasena,
            },
        )

    def test_solicitud_publica_devuelve_200(self) -> None:
        self._registrar()

        respuesta = self._solicitar()

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json(),
            {"mensaje": recuperacion.MENSAJE_SOLICITUD},
        )

        self.correo_simulado.enviar_recuperacion.assert_called_once()

    def test_correo_inexistente_no_revela_cuenta(self) -> None:
        self._registrar()

        existente = self._solicitar()
        inexistente = self._solicitar("inexistente@example.com")

        self.assertEqual(existente.status_code, 200)
        self.assertEqual(inexistente.status_code, 200)
        self.assertEqual(existente.json(), inexistente.json())

        self.correo_simulado.enviar_recuperacion.assert_called_once()

    def test_solicitud_normaliza_correo(self) -> None:
        self._registrar()

        respuesta = self._solicitar(
            "  CLIENTE@EXAMPLE.COM  ",
        )

        self.assertEqual(respuesta.status_code, 200)

        destinatario, _ = self.correo_simulado.enviar_recuperacion.call_args.args

        self.assertEqual(destinatario, self.CORREO)

    def test_correo_invalido_da_422(self) -> None:
        respuesta = self._solicitar("correo-invalido")

        self.assertEqual(respuesta.status_code, 422)

        self.correo_simulado.enviar_recuperacion.assert_not_called()

    def test_campo_adicional_rol_da_422(self) -> None:
        respuesta = self.client.post(
            "/auth/forgot-password",
            json={
                "correo": self.CORREO,
                "rol": "personal",
            },
        )

        self.assertEqual(respuesta.status_code, 422)

        self.correo_simulado.enviar_recuperacion.assert_not_called()

    def test_respuesta_no_expone_token(self) -> None:
        self._registrar()

        respuesta = self._solicitar()

        self.assertEqual(respuesta.status_code, 200)

        _, token = self.correo_simulado.enviar_recuperacion.call_args.args

        self.assertNotIn(token, respuesta.text)
        self.assertNotIn("token", respuesta.json())

        self.assertEqual(
            respuesta.headers.get("cache-control"),
            "no-store",
        )

    def test_fallo_smtp_no_revela_cuenta(self) -> None:
        self._registrar()

        self.correo_simulado.enviar_recuperacion.side_effect = ErrorCorreo("Fallo SMTP simulado")

        respuesta = self._solicitar()

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json(),
            {"mensaje": recuperacion.MENSAJE_SOLICITUD},
        )

        self.assertNotIn("Fallo SMTP", respuesta.text)

    def test_limite_de_solicitudes_no_revela_cuenta(self) -> None:
        self._registrar()

        for _ in range(4):
            respuesta = self._solicitar()

            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(
                respuesta.json(),
                {"mensaje": recuperacion.MENSAJE_SOLICITUD},
            )

        self.assertEqual(
            self.correo_simulado.enviar_recuperacion.call_count,
            3,
        )

    def test_restablecimiento_publico_devuelve_200(self) -> None:
        self._registrar()

        token = self._obtener_token()
        respuesta = self._restablecer(token)

        self.assertEqual(
            respuesta.status_code,
            200,
            respuesta.text,
        )

        self.assertEqual(
            respuesta.json(),
            {"mensaje": recuperacion.MENSAJE_RESTABLECIMIENTO},
        )

        self.assertEqual(
            respuesta.headers.get("cache-control"),
            "no-store",
        )

        self.assertNotIn(token, respuesta.text)
        self.assertNotIn(self.NUEVA_PASSWORD, respuesta.text)

    def test_token_invalido_da_400(self) -> None:
        respuesta = self._restablecer("token-invalido")

        self.assertEqual(respuesta.status_code, 400)

        self.assertIn(
            "INVALID_PASSWORD_RESET_TOKEN",
            respuesta.text,
        )

    def test_token_reutilizado_da_400(self) -> None:
        self._registrar()

        token = self._obtener_token()

        primera = self._restablecer(token)
        segunda = self._restablecer(token)

        self.assertEqual(primera.status_code, 200)
        self.assertEqual(segunda.status_code, 400)

    def test_contrasena_corta_da_422_sin_consumir_token(self) -> None:
        self._registrar()

        token = self._obtener_token()

        invalida = self._restablecer(token, "corta")

        self.assertEqual(invalida.status_code, 422)

        valida = self._restablecer(token)

        self.assertEqual(valida.status_code, 200)

    def test_validacion_no_expone_campos_sensibles(self) -> None:
        token = "token-sensible-de-prueba"
        contrasena = "secreto"

        respuesta = self._restablecer(token, contrasena)

        self.assertEqual(respuesta.status_code, 422)
        self.assertNotIn(token, respuesta.text)
        self.assertNotIn(contrasena, respuesta.text)

    def test_access_token_no_permite_restablecimiento(self) -> None:
        registro = self._registrar()

        respuesta = self._restablecer(
            registro["access_token"],
        )

        self.assertEqual(respuesta.status_code, 400)

    def test_token_recuperacion_no_autoriza_usuario_actual(self) -> None:
        self._registrar()

        token = self._obtener_token()

        respuesta = self.client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(respuesta.status_code, 401)

    def test_token_consumido_persiste_en_base(self) -> None:
        self._registrar()

        token = self._obtener_token()

        respuesta = self._restablecer(token)

        self.assertEqual(respuesta.status_code, 200)

        with self.sesiones() as session:
            registro = session.scalar(
                select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token))
            )

            self.assertIsNotNone(registro)
            self.assertIsNotNone(registro.used_at)
            self.assertNotEqual(registro.token_hash, token)

    def test_recorrido_completo_revoca_sesiones(self) -> None:
        registro = self._registrar()

        segunda_sesion = self._login(self.PASSWORD)

        self.assertEqual(segunda_sesion.status_code, 200)

        sesiones = [
            registro,
            segunda_sesion.json(),
        ]

        token = self._obtener_token()

        respuesta = self._restablecer(token)

        self.assertEqual(respuesta.status_code, 200)

        for sesion in sesiones:
            with self.subTest(sesion=sesiones.index(sesion)):
                usuario_actual = self.client.get(
                    "/auth/me",
                    headers={
                        "Authorization": (f"Bearer {sesion['access_token']}"),
                    },
                )

                self.assertEqual(usuario_actual.status_code, 401)

                renovacion = self.client.post(
                    "/auth/refresh",
                    json={
                        "refresh_token": sesion["refresh_token"],
                    },
                )

                self.assertEqual(renovacion.status_code, 401)

        login_anterior = self._login(self.PASSWORD)
        login_nuevo = self._login(self.NUEVA_PASSWORD)

        self.assertEqual(login_anterior.status_code, 401)
        self.assertEqual(login_nuevo.status_code, 200)

        usuario_actual = self.client.get(
            "/auth/me",
            headers={
                "Authorization": (f"Bearer {login_nuevo.json()['access_token']}"),
            },
        )

        self.assertEqual(usuario_actual.status_code, 200)
        self.assertEqual(
            usuario_actual.json()["correo"],
            self.CORREO,
        )

    def test_origen_no_permitido_da_403(self) -> None:
        with patch.dict(
            "os.environ",
            {"CONCESIONARIA_CORS_ORIGINS": ""},
        ):
            for ruta, datos in (
                (
                    "/auth/forgot-password",
                    {"correo": self.CORREO},
                ),
                (
                    "/auth/reset-password",
                    {
                        "token": "token-simulado",
                        "nueva_contrasena": self.NUEVA_PASSWORD,
                    },
                ),
            ):
                with self.subTest(ruta=ruta):
                    respuesta = self.client.post(
                        ruta,
                        json=datos,
                        headers={
                            "Origin": "https://no-autorizado.example.com",
                        },
                    )

                    self.assertEqual(respuesta.status_code, 403)

        self.correo_simulado.enviar_recuperacion.assert_not_called()


if __name__ == "__main__":
    unittest.main()

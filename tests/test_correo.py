"""Pruebas unitarias del transporte de correo SMTP."""

import os
import smtplib
import unittest
from unittest.mock import patch

from app.services.correo import (
    ConfiguracionSMTP,
    CorreoSMTP,
    ErrorCorreo,
    obtener_servicio_correo,
)


class PruebasCorreoSMTP(unittest.TestCase):
    """Comprueba configuracion, seguridad y envio de mensajes."""

    def setUp(self) -> None:
        self.destinatario = "cliente@example.com"
        self.token = "token-recuperacion-de-prueba"

        self.variables = {
            "CONCESIONARIA_SMTP_HOST": "smtp.example.com",
            "CONCESIONARIA_SMTP_PORT": "587",
            "CONCESIONARIA_SMTP_FROM": "no-reply@example.com",
            "CONCESIONARIA_SMTP_USER": "usuario-prueba",
            "CONCESIONARIA_SMTP_PASSWORD": "secreto-prueba",
            "CONCESIONARIA_SMTP_SECURITY": "starttls",
        }

    def _configuracion(self, **cambios) -> ConfiguracionSMTP:
        datos = {
            "host": "smtp.example.com",
            "puerto": 587,
            "remitente": "no-reply@example.com",
            "usuario": "usuario-prueba",
            "contrasena": "secreto-prueba",
            "seguridad": "starttls",
        }

        datos.update(cambios)

        return ConfiguracionSMTP(**datos)

    def test_cargar_configuracion_desde_entorno(self) -> None:
        with patch.dict(os.environ, self.variables, clear=True):
            configuracion = ConfiguracionSMTP.desde_entorno()

        self.assertEqual(configuracion.host, "smtp.example.com")
        self.assertEqual(configuracion.puerto, 587)
        self.assertEqual(configuracion.seguridad, "starttls")
        self.assertEqual(
            configuracion.remitente,
            "no-reply@example.com",
        )

    def test_configuracion_incompleta_se_rechaza(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ErrorCorreo):
                ConfiguracionSMTP.desde_entorno()

    def test_puerto_no_numerico_se_rechaza(self) -> None:
        variables = {
            **self.variables,
            "CONCESIONARIA_SMTP_PORT": "invalido",
        }

        with patch.dict(os.environ, variables, clear=True):
            with self.assertRaises(ErrorCorreo):
                ConfiguracionSMTP.desde_entorno()

    def test_puertos_fuera_de_rango_se_rechazan(self) -> None:
        for puerto in (0, -1, 65536):
            with self.subTest(puerto=puerto):
                with self.assertRaises(ErrorCorreo):
                    CorreoSMTP(self._configuracion(puerto=puerto))

    def test_transporte_sin_tls_se_rechaza(self) -> None:
        with self.assertRaises(ErrorCorreo):
            CorreoSMTP(self._configuracion(seguridad="none"))

    def test_credenciales_incompletas_se_rechazan(self) -> None:
        for cambios in (
            {"usuario": ""},
            {"contrasena": ""},
        ):
            with self.subTest(cambios=cambios):
                with self.assertRaises(ErrorCorreo):
                    CorreoSMTP(self._configuracion(**cambios))

    def test_timeout_invalido_se_rechaza(self) -> None:
        with self.assertRaises(ErrorCorreo):
            CorreoSMTP(self._configuracion(timeout=0))

    def test_repr_no_expone_contrasena(self) -> None:
        configuracion = self._configuracion()

        self.assertNotIn(
            configuracion.contrasena,
            repr(configuracion),
        )

    def test_fabrica_construye_servicio_smtp(self) -> None:
        with patch.dict(os.environ, self.variables, clear=True):
            servicio = obtener_servicio_correo()

        self.assertIsInstance(servicio, CorreoSMTP)

    @patch("app.services.correo.smtplib.SMTP")
    def test_envio_mediante_starttls(self, smtp) -> None:
        servicio = CorreoSMTP(self._configuracion())

        servicio.enviar_recuperacion(
            self.destinatario,
            self.token,
        )

        smtp.assert_called_once_with(
            "smtp.example.com",
            587,
            timeout=10.0,
        )

        servidor = smtp.return_value.__enter__.return_value

        servidor.starttls.assert_called_once()
        servidor.login.assert_called_once_with(
            "usuario-prueba",
            "secreto-prueba",
        )
        servidor.send_message.assert_called_once()

        operaciones = [llamada[0] for llamada in servidor.method_calls]

        self.assertLess(
            operaciones.index("starttls"),
            operaciones.index("login"),
        )

        self.assertLess(
            operaciones.index("login"),
            operaciones.index("send_message"),
        )

    @patch("app.services.correo.smtplib.SMTP_SSL")
    def test_envio_mediante_ssl(self, smtp_ssl) -> None:
        servicio = CorreoSMTP(
            self._configuracion(
                puerto=465,
                seguridad="ssl",
            )
        )

        servicio.enviar_recuperacion(
            self.destinatario,
            self.token,
        )

        smtp_ssl.assert_called_once()

        argumentos = smtp_ssl.call_args.args
        self.assertEqual(
            argumentos,
            ("smtp.example.com", 465),
        )

        self.assertIn(
            "context",
            smtp_ssl.call_args.kwargs,
        )

        servidor = smtp_ssl.return_value.__enter__.return_value

        servidor.starttls.assert_not_called()
        servidor.login.assert_called_once()
        servidor.send_message.assert_called_once()

    @patch("app.services.correo.smtplib.SMTP")
    def test_mensaje_contiene_token_y_destinatario(
        self,
        smtp,
    ) -> None:
        servicio = CorreoSMTP(self._configuracion())

        servicio.enviar_recuperacion(
            self.destinatario,
            self.token,
        )

        servidor = smtp.return_value.__enter__.return_value
        mensaje = servidor.send_message.call_args.args[0]

        self.assertEqual(
            mensaje["To"],
            self.destinatario,
        )

        self.assertEqual(
            mensaje["From"],
            "no-reply@example.com",
        )

        contenido = mensaje.get_content()

        self.assertIn(self.token, contenido)
        self.assertIn("15 minutos", contenido)
        self.assertIn("una vez", contenido)
        self.assertNotIn("secreto-prueba", contenido)

    @patch("app.services.correo.smtplib.SMTP")
    def test_envio_sin_autenticacion_smtp(self, smtp) -> None:
        servicio = CorreoSMTP(
            self._configuracion(
                usuario="",
                contrasena="",
            )
        )

        servicio.enviar_recuperacion(
            self.destinatario,
            self.token,
        )

        servidor = smtp.return_value.__enter__.return_value

        servidor.starttls.assert_called_once()
        servidor.login.assert_not_called()
        servidor.send_message.assert_called_once()

    @patch("app.services.correo.smtplib.SMTP")
    def test_fallo_de_conexion_genera_error_controlado(
        self,
        smtp,
    ) -> None:
        smtp.side_effect = OSError("Detalle interno secreto-prueba")

        servicio = CorreoSMTP(self._configuracion())

        with self.assertRaises(ErrorCorreo) as contexto:
            servicio.enviar_recuperacion(
                self.destinatario,
                self.token,
            )

        self.assertNotIn(
            "secreto-prueba",
            str(contexto.exception),
        )

        self.assertNotIn(
            self.token,
            str(contexto.exception),
        )

    @patch("app.services.correo.smtplib.SMTP")
    def test_fallo_tls_impide_autenticar_y_enviar(
        self,
        smtp,
    ) -> None:
        servidor = smtp.return_value.__enter__.return_value

        servidor.starttls.side_effect = smtplib.SMTPException("TLS no disponible")

        servicio = CorreoSMTP(self._configuracion())

        with self.assertRaises(ErrorCorreo):
            servicio.enviar_recuperacion(
                self.destinatario,
                self.token,
            )

        servidor.login.assert_not_called()
        servidor.send_message.assert_not_called()

    @patch("app.services.correo.smtplib.SMTP")
    def test_fallo_de_envio_genera_error_controlado(
        self,
        smtp,
    ) -> None:
        servidor = smtp.return_value.__enter__.return_value

        servidor.send_message.side_effect = smtplib.SMTPException("Error interno de envio")

        servicio = CorreoSMTP(self._configuracion())

        with self.assertRaises(ErrorCorreo):
            servicio.enviar_recuperacion(
                self.destinatario,
                self.token,
            )

    @patch("app.services.correo.smtplib.SMTP")
    def test_inyeccion_de_cabeceras_se_rechaza(
        self,
        smtp,
    ) -> None:
        servicio = CorreoSMTP(self._configuracion())

        with self.assertRaises(ErrorCorreo):
            servicio.enviar_recuperacion(
                "cliente@example.com\nBcc: otro@example.com",
                self.token,
            )

        smtp.assert_not_called()


if __name__ == "__main__":
    unittest.main()

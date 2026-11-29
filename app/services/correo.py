"""Transporte de correo para la recuperacion de contrasenas."""

import os
import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol


class ErrorCorreo(RuntimeError):
    """Error controlado de configuracion o envio de correo."""


class ServicioCorreo(Protocol):
    """Contrato de envio utilizado por el servicio de recuperacion."""

    def enviar_recuperacion(
        self,
        destinatario: str,
        token: str,
    ) -> None:
        """Entrega un token de recuperacion al destinatario."""
        ...


@dataclass(frozen=True)
class ConfiguracionSMTP:
    """Configuracion SMTP obtenida desde variables de entorno."""

    host: str
    puerto: int
    remitente: str
    usuario: str = ""
    contrasena: str = field(default="", repr=False)
    seguridad: str = "starttls"
    timeout: float = 10.0

    @classmethod
    def desde_entorno(cls) -> "ConfiguracionSMTP":
        """Carga y valida la configuracion del transporte."""

        try:
            configuracion = cls(
                host=os.getenv("CONCESIONARIA_SMTP_HOST", "").strip(),
                puerto=int(os.getenv("CONCESIONARIA_SMTP_PORT", "587")),
                remitente=os.getenv("CONCESIONARIA_SMTP_FROM", "").strip(),
                usuario=os.getenv("CONCESIONARIA_SMTP_USER", ""),
                contrasena=os.getenv("CONCESIONARIA_SMTP_PASSWORD", ""),
                seguridad=os.getenv("CONCESIONARIA_SMTP_SECURITY", "starttls").strip().lower(),
            )
        except ValueError:
            raise ErrorCorreo("Configuracion SMTP invalida") from None

        configuracion.validar()

        return configuracion

    def validar(self) -> None:
        """Rechaza configuraciones incompletas o inseguras."""

        if not self.host or not self.remitente:
            raise ErrorCorreo("Configuracion SMTP incompleta")

        if not 1 <= self.puerto <= 65535:
            raise ErrorCorreo("Puerto SMTP invalido")

        if self.seguridad not in {"starttls", "ssl"}:
            raise ErrorCorreo("El transporte SMTP requiere TLS")

        if bool(self.usuario) != bool(self.contrasena):
            raise ErrorCorreo("Credenciales SMTP incompletas")

        if self.timeout <= 0:
            raise ErrorCorreo("Timeout SMTP invalido")


class CorreoSMTP:
    """Envia mensajes mediante un servidor SMTP protegido con TLS."""

    def __init__(
        self,
        configuracion: ConfiguracionSMTP,
    ) -> None:
        configuracion.validar()
        self.configuracion = configuracion

    def enviar_recuperacion(
        self,
        destinatario: str,
        token: str,
    ) -> None:
        """Envia el token sin exponerlo en registros de aplicacion."""

        configuracion = self.configuracion

        try:
            mensaje = EmailMessage()

            mensaje["From"] = configuracion.remitente
            mensaje["To"] = destinatario
            mensaje["Subject"] = "Recuperacion de contrasena - Concesionaria"

            mensaje.set_content(
                "Hemos recibido una solicitud para recuperar "
                "tu contrasena.\n\n"
                "Tu token de recuperacion es:\n\n"
                f"{token}\n\n"
                "El token tiene una vigencia de 15 minutos "
                "y solamente puede utilizarse una vez.\n\n"
                "Si no solicitaste este cambio, ignora "
                "este mensaje.\n\n"
                "No compartas este token con otras personas."
            )

            contexto = ssl.create_default_context()

            if configuracion.seguridad == "ssl":
                conexion = smtplib.SMTP_SSL(
                    configuracion.host,
                    configuracion.puerto,
                    timeout=configuracion.timeout,
                    context=contexto,
                )
            else:
                conexion = smtplib.SMTP(
                    configuracion.host,
                    configuracion.puerto,
                    timeout=configuracion.timeout,
                )

            with conexion as servidor:
                if configuracion.seguridad == "starttls":
                    servidor.ehlo()
                    servidor.starttls(context=contexto)
                    servidor.ehlo()

                if configuracion.usuario:
                    servidor.login(
                        configuracion.usuario,
                        configuracion.contrasena,
                    )

                servidor.send_message(mensaje)

        except (OSError, smtplib.SMTPException, ValueError):
            raise ErrorCorreo("No fue posible enviar el correo de recuperacion") from None


def obtener_servicio_correo() -> ServicioCorreo:
    """Construye el transporte configurado para la aplicacion."""

    return CorreoSMTP(
        ConfiguracionSMTP.desde_entorno(),
    )

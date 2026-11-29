"""Esquemas de entrada y salida de autenticacion."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.clientes import ClienteCrear, ClienteRespuesta


class ClienteRegistrar(ClienteCrear):
    """Datos necesarios para registrar una cuenta de cliente."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False,
    )

    contrasena: str = Field(min_length=12, max_length=128)

    @field_validator("correo", mode="before")
    @classmethod
    def normalizar_correo(cls, valor: object) -> object:
        """Normaliza el correo antes de validar su formato."""
        if isinstance(valor, str):
            return valor.strip().lower()

        return valor


class CredencialesCliente(BaseModel):
    """Credenciales necesarias para iniciar una sesion."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False,
    )

    correo: EmailStr
    contrasena: str = Field(min_length=1, max_length=128)

    @field_validator("correo", mode="before")
    @classmethod
    def normalizar_correo(cls, valor: object) -> object:
        """Normaliza el correo antes de validar su formato."""
        if isinstance(valor, str):
            return valor.strip().lower()

        return valor


class RefreshSolicitud(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=20, max_length=256)


class RegistroClienteRespuesta(BaseModel):
    cliente: ClienteRespuesta
    access_token: str
    token_type: str
    expires_in: int
    refresh_token: str | None = None

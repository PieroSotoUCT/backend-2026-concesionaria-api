"""Esquemas de autenticacion, sesiones y usuario actual."""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

from app.schemas.clientes import ClienteCrear, ClienteRespuesta
from app.security import (
    LONGITUD_MAXIMA_PASSWORD,
    LONGITUD_MINIMA_PASSWORD,
)


class ClienteRegistrar(ClienteCrear):
    """Datos necesarios para registrar un cliente con credenciales."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False,
    )

    contrasena: str = Field(
        min_length=LONGITUD_MINIMA_PASSWORD,
        max_length=LONGITUD_MAXIMA_PASSWORD,
        repr=False,
    )

    @field_validator("correo", mode="before")
    @classmethod
    def normalizar_correo(cls, valor: object) -> object:
        if isinstance(valor, str):
            return valor.strip().lower()
        return valor


class CredencialesCliente(BaseModel):
    """Credenciales utilizadas para iniciar sesion."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False,
    )

    correo: EmailStr

    contrasena: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_PASSWORD,
        repr=False,
    )

    @field_validator("correo", mode="before")
    @classmethod
    def normalizar_correo(cls, valor: object) -> object:
        if isinstance(valor, str):
            return valor.strip().lower()
        return valor


class RefreshSolicitud(BaseModel):
    """Token utilizado para renovar una sesion."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(
        min_length=20,
        max_length=256,
        repr=False,
    )


class SesionRespuesta(BaseModel):
    """Datos publicos de una sesion autenticada."""

    access_token: str = Field(
        repr=False,
        description="JWT de acceso a las operaciones protegidas.",
    )

    token_type: str = Field(
        description="Tipo de autenticacion: bearer.",
    )

    expires_in: int = Field(
        description="Vigencia del access token en segundos.",
    )

    refresh_token: str | None = Field(
        default=None,
        repr=False,
        description=(
            "Token de renovacion para clientes sin cabecera Origin. "
            "En navegadores autorizados se entrega mediante cookie HttpOnly."
        ),
    )


class RegistroClienteRespuesta(SesionRespuesta):
    """Datos publicos del cliente y su nueva sesion."""

    cliente: ClienteRespuesta


class UsuarioActualRespuesta(BaseModel):
    """Informacion publica de la cuenta autenticada."""

    id: int = Field(gt=0, strict=True)

    cliente_id: int | None = Field(
        default=None,
        gt=0,
        strict=True,
    )

    correo: EmailStr

    rol: Literal["cliente", "personal"]

    estado: Literal["activo", "inactivo"]

    permisos: list[str]


class RecuperacionSolicitud(BaseModel):
    """Correo asociado a una solicitud de recuperacion."""

    model_config = ConfigDict(extra="forbid")

    correo: EmailStr

    @field_validator("correo", mode="before")
    @classmethod
    def normalizar_correo(cls, valor: object) -> object:
        if isinstance(valor, str):
            return valor.strip().lower()
        return valor


class RestablecimientoSolicitud(BaseModel):
    """Token de recuperacion y nueva contrasena."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False,
    )

    token: str = Field(
        min_length=1,
        max_length=2048,
        repr=False,
    )

    nueva_contrasena: str = Field(
        min_length=LONGITUD_MINIMA_PASSWORD,
        max_length=LONGITUD_MAXIMA_PASSWORD,
        repr=False,
    )


class MensajeAutenticacionRespuesta(BaseModel):
    """Respuesta publica de una operacion de autenticacion."""

    mensaje: str

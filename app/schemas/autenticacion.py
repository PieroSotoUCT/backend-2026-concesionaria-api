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


class ClienteRegistrar(ClienteCrear):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False,
    )

    contrasena: str = Field(
        min_length=12,
        max_length=128,
    )

    @field_validator("correo", mode="before")
    @classmethod
    def normalizar_correo(cls, valor):
        if isinstance(valor, str):
            return valor.strip().lower()
        return valor


class CredencialesCliente(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=False,
    )

    correo: EmailStr

    contrasena: str = Field(
        min_length=1,
        max_length=128,
    )

    @field_validator("correo", mode="before")
    @classmethod
    def normalizar_correo(cls, valor):
        if isinstance(valor, str):
            return valor.strip().lower()
        return valor


class RefreshSolicitud(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(
        min_length=20,
        max_length=256,
    )


class RegistroClienteRespuesta(BaseModel):
    cliente: ClienteRespuesta
    access_token: str
    token_type: str
    expires_in: int
    refresh_token: str | None = None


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

"""Esquemas de entrada y salida de autenticacion."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.clientes import ClienteCrear, ClienteRespuesta


class ClienteRegistrar(ClienteCrear):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    contrasena: str = Field(min_length=12, max_length=128)


class CredencialesCliente(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    rut: str = Field(min_length=3, max_length=20)
    contrasena: str = Field(min_length=1, max_length=128)


class RefreshSolicitud(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=20, max_length=256)


class RegistroClienteRespuesta(BaseModel):
    cliente: ClienteRespuesta
    access_token: str
    token_type: str
    expires_in: int
    refresh_token: str | None = None

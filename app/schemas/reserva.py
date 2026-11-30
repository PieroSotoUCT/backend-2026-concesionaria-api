"""Datos de entrada y salida del modulo de reservas (Pydantic v2)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.reserva import EstadoReserva


class ReservaCrear(BaseModel):
    """El servidor obtiene el cliente de la sesion y calcula las fechas."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "vehiculo_id": 3,
                "monto_reserva": 1250000,
            }
        },
    )

    vehiculo_id: int = Field(gt=0, strict=True, description="ID de un vehiculo disponible")
    monto_reserva: int = Field(
        gt=0,
        strict=True,
        description="Monto en pesos chilenos; minimo 10 % del precio actual, redondeado hacia arriba",
    )


class ReservaPresencialCrear(ReservaCrear):
    """El personal identifica la ficha comercial que reserva en sucursal."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {"cliente_id": 1, "vehiculo_id": 3, "monto_reserva": 1250000}
        },
    )

    cliente_id: int = Field(gt=0, strict=True, description="ID de una ficha comercial existente")


class ReservaActualizar(BaseModel):
    """PATCH solo acepta cancelar: {"estado": "cancelada"}."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"example": {"estado": "cancelada"}},
    )

    estado: Literal["cancelada"]


class ReservaRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cliente_id: int
    vehiculo_id: int
    fecha_reserva: date
    fecha_vencimiento: date
    monto_reserva: int
    estado: EstadoReserva

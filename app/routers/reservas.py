"""Contrato HTTP de reservas; las reglas se delegan al servicio."""

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path

from app.dependencies import get_current_principal, require_permissions
from app.errores import ErrorAplicacion
from app.schemas.error import ErrorRespuesta
from app.schemas.reserva import (
    ReservaActualizar,
    ReservaCrear,
    ReservaPresencialCrear,
    ReservaRespuesta,
)
from app.security import Principal
from app.services import reservas as servicio

router = APIRouter(prefix="/reservas", tags=["Reservas"])

HOY = date.today()
EJEMPLO_RESERVA = {
    "id": 1,
    "cliente_id": 1,
    "vehiculo_id": 3,
    "fecha_reserva": HOY.isoformat(),
    "fecha_vencimiento": (HOY + timedelta(days=7)).isoformat(),
    "monto_reserva": 500000,
    "estado": "activa",
}


def _error(descripcion: str, codigo: str, mensaje: str, detalles: list | None = None) -> dict:
    return {
        "model": ErrorRespuesta,
        "description": descripcion,
        "content": {
            "application/json": {
                "example": {
                    "error": {
                        "code": codigo,
                        "message": mensaje,
                        "details": detalles or [],
                    }
                }
            }
        },
    }


ERROR_404 = _error(
    "La reserva, el cliente o el vehiculo no existe", "RESOURCE_NOT_FOUND", "La reserva no existe"
)
ERROR_422 = _error(
    "Datos, campos adicionales o ID invalidos",
    "VALIDATION_ERROR",
    "Datos o parametros invalidos",
    [{"campo": "body.monto_reserva", "mensaje": "Input should be greater than 0"}],
)
ERROR_401 = _error(
    "Falta una identidad valida",
    "AUTHENTICATION_REQUIRED",
    "Se requiere una sesion valida",
)
ERROR_403 = _error(
    "La identidad no tiene permisos",
    "INSUFFICIENT_PERMISSIONS",
    "No tienes permiso para esta operacion",
)


@router.post(
    "",
    status_code=201,
    response_model=ReservaRespuesta,
    summary="Reservar un vehiculo",
    description="Crea una reserva activa para un cliente y un vehiculo existentes. "
    "El vehiculo debe estar disponible y no tener otra reserva activa. "
    "Pasa a reservado en la misma transaccion que crea la reserva. El servidor "
    "asigna id, fecha_reserva (hoy), fecha_vencimiento (hoy mas 7 dias) y estado; "
    "se rechazan en la entrada. El monto minimo es 500000 pesos para precios menores a "
    "15000000, o 1000000 pesos desde 15000000. El monto no implica un cobro. Si falla una regla de "
    "negocio, tambien se revierten los vencimientos procesados en esta operacion.",
    responses={
        201: {
            "description": "Reserva creada",
            "content": {"application/json": {"example": EJEMPLO_RESERVA}},
        },
        401: ERROR_401,
        403: ERROR_403,
        400: _error(
            "El monto no alcanza el minimo del tramo de precio",
            "RESERVATION_AMOUNT_TOO_LOW",
            "El monto de reserva debe ser al menos 500000 pesos segun el precio del vehiculo",
            [{"campo": "body.monto_reserva", "monto_minimo": "500000"}],
        ),
        404: ERROR_404,
        409: _error(
            "El vehiculo esta reservado, vendido o ya tiene una reserva activa",
            "VEHICLE_NOT_AVAILABLE",
            "Solo se puede reservar un vehiculo disponible y sin otra reserva activa",
        ),
        422: ERROR_422,
    },
)
def crear_reserva(
    entrada: ReservaCrear,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> dict[str, object]:
    if principal.tipo != "cliente":
        raise ErrorAplicacion(
            403, "INSUFFICIENT_PERMISSIONS", "Solo clientes pueden crear reservas"
        )
    return servicio.crear_reserva(entrada, principal.id)


@router.post(
    "/presenciales",
    status_code=201,
    response_model=ReservaRespuesta,
    summary="Registrar una reserva presencial para un cliente",
    description="Requiere personal con permiso reservas:escribir. Indica el cliente_id de "
    "una ficha comercial existente, aunque no tenga cuenta para iniciar sesion. "
    "Aplica las mismas reglas de disponibilidad, minimo de 500000 pesos para precios menores "
    "a 15000000 o 1000000 pesos desde 15000000, y vigencia de siete dias "
    "que la reserva online. El monto declarado no acredita un pago ni realiza un cobro.",
    dependencies=[Depends(require_permissions("reservas:escribir"))],
    responses={
        201: {
            "description": "Reserva creada",
            "content": {"application/json": {"example": EJEMPLO_RESERVA}},
        },
        401: ERROR_401,
        403: ERROR_403,
        400: _error(
            "El monto no alcanza el minimo del tramo de precio",
            "RESERVATION_AMOUNT_TOO_LOW",
            "El monto de reserva debe ser al menos 500000 pesos segun el precio del vehiculo",
            [{"campo": "body.monto_reserva", "monto_minimo": "500000"}],
        ),
        404: ERROR_404,
        409: _error(
            "El vehiculo esta reservado, vendido o ya tiene una reserva activa",
            "VEHICLE_NOT_AVAILABLE",
            "Solo se puede reservar un vehiculo disponible y sin otra reserva activa",
        ),
        422: ERROR_422,
    },
)
def crear_reserva_presencial(entrada: ReservaPresencialCrear) -> dict[str, object]:
    datos = ReservaCrear(vehiculo_id=entrada.vehiculo_id, monto_reserva=entrada.monto_reserva)
    return servicio.crear_reserva(datos, entrada.cliente_id)


@router.get(
    "",
    response_model=list[ReservaRespuesta],
    summary="Listar mis reservas",
    description="Devuelve solo las reservas del cliente autenticado, incluidas canceladas "
    "y vencidas, por ID ascendente. El procesamiento de vencimientos y la "
    "consulta comparten una transaccion.",
    responses={
        200: {
            "description": "Lista de reservas (vacia si no hay ninguna)",
            "content": {"application/json": {"example": [EJEMPLO_RESERVA]}},
        },
        401: ERROR_401,
        403: ERROR_403,
    },
)
def listar_reservas(
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> list[dict[str, object]]:
    if principal.tipo != "cliente":
        raise ErrorAplicacion(
            403, "INSUFFICIENT_PERMISSIONS", "Solo clientes pueden consultar reservas"
        )
    return servicio.listar_reservas(principal.id)


@router.get(
    "/todas",
    response_model=list[ReservaRespuesta],
    summary="Listar todas las reservas - personal",
    description="Requiere personal con permiso reservas:leer. Devuelve las reservas "
    "de todos los clientes, online y presenciales, incluidas activas, canceladas y "
    "vencidas, por ID ascendente. Procesa los vencimientos en la misma transaccion.",
    dependencies=[Depends(require_permissions("reservas:leer"))],
    responses={
        200: {
            "description": "Todas las reservas (lista vacia si no hay ninguna)",
            "content": {"application/json": {"example": [EJEMPLO_RESERVA]}},
        },
        401: ERROR_401,
        403: ERROR_403,
    },
)
def listar_todas_reservas() -> list[dict[str, object]]:
    return servicio.listar_todas_reservas()


@router.get(
    "/{id}",
    response_model=ReservaRespuesta,
    summary="Consultar una reserva",
    description="Obtiene la reserva identificada por un ID positivo, con su estado "
    "actualizado tras procesar vencimientos. El procesamiento y la consulta "
    "comparten transaccion; si la reserva no existe, ambos cambios se revierten.",
    responses={
        200: {
            "description": "Reserva encontrada",
            "content": {"application/json": {"example": EJEMPLO_RESERVA}},
        },
        401: ERROR_401,
        403: ERROR_403,
        404: ERROR_404,
        422: ERROR_422,
    },
)
def obtener_reserva(
    principal: Annotated[Principal, Depends(get_current_principal)],
    id: int = Path(gt=0, description="ID de la reserva", examples=[1]),
) -> dict[str, object]:
    if principal.tipo != "cliente":
        raise ErrorAplicacion(
            403, "INSUFFICIENT_PERMISSIONS", "Solo clientes pueden consultar reservas"
        )
    return servicio.obtener_reserva(id, principal.id)


@router.patch(
    "/{id}",
    response_model=ReservaRespuesta,
    summary="Cancelar una reserva",
    description='Solo acepta {"estado": "cancelada"}. Cancela una reserva activa y '
    "libera su vehiculo cuando no conserva otra reserva activa. El cambio de "
    "estado de reserva y vehiculo se confirma en una misma transaccion. Una "
    "reserva ya cancelada o vencida no puede cancelarse. Si falla una regla, "
    "tambien se revierten los vencimientos procesados en esta operacion.",
    responses={
        200: {
            "description": "Reserva cancelada",
            "content": {
                "application/json": {"example": {**EJEMPLO_RESERVA, "estado": "cancelada"}}
            },
        },
        401: ERROR_401,
        403: ERROR_403,
        404: ERROR_404,
        409: _error(
            "La reserva no esta activa",
            "STATE_CONFLICT",
            "Solo se puede cancelar una reserva activa; esta cancelada",
        ),
        422: ERROR_422,
    },
)
def cancelar_reserva(
    principal: Annotated[Principal, Depends(get_current_principal)],
    id: int = Path(gt=0, description="ID de la reserva", examples=[1]),
    _: ReservaActualizar = Body(
        openapi_examples={
            "cancelar": {"summary": "Cancelar la reserva", "value": {"estado": "cancelada"}},
        }
    ),
) -> dict[str, object]:
    # El DTO solo admite "cancelada"; cualquier otro estado ya fallo con 422.
    if principal.tipo != "cliente":
        raise ErrorAplicacion(
            403, "INSUFFICIENT_PERMISSIONS", "Solo clientes pueden cancelar reservas"
        )
    return servicio.cancelar_reserva(id, principal.id)

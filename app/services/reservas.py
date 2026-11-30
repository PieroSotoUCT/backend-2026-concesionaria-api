"""Operaciones transaccionales del modulo de reservas."""

from datetime import date, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import SessionLocal, initialize_database
from app.domain.reserva import EstadoReserva
from app.errores import ErrorAplicacion
from app.models import Reserva
from app.repositories import reservas as repositorio
from app.schemas.reserva import ReservaCrear

initialize_database()

VIGENCIA_RESERVA = timedelta(days=7)


def _registro(reserva: Reserva) -> dict[str, object]:
    return {
        "id": reserva.id,
        "cliente_id": reserva.cliente_id,
        "vehiculo_id": reserva.vehiculo_id,
        "fecha_reserva": reserva.fecha_reserva,
        "fecha_vencimiento": reserva.fecha_vencimiento,
        "monto_reserva": reserva.monto_reserva,
        "estado": reserva.estado,
    }


def procesar_vencimientos_en_sesion(session: Session, hoy: date | None = None) -> int:
    """Actualiza vencimientos en la transaccion que confirma el llamador."""
    hoy = hoy or date.today()
    vencidas = repositorio.listar_vencidas(session, hoy)
    for reserva in vencidas:
        reserva.estado = EstadoReserva.VENCIDA.value
    session.flush()
    for reserva in vencidas:
        _liberar_vehiculo(session, reserva)
    return len(vencidas)


def procesar_vencimientos(hoy: date | None = None) -> int:
    """Procesa vencimientos y confirma una transaccion independiente."""
    with SessionLocal.begin() as session:
        return procesar_vencimientos_en_sesion(session, hoy)


def _liberar_vehiculo(session, reserva: Reserva) -> None:
    vehiculo = repositorio.obtener_vehiculo(session, reserva.vehiculo_id)
    if vehiculo is None or vehiculo.estado != "reservado":
        return
    if not repositorio.tiene_otra_reserva_activa(session, vehiculo.id, reserva.id):
        vehiculo.estado = "disponible"


def _conflicto_reserva_activa(error: IntegrityError) -> bool:
    restriccion = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    mensaje = str(error.orig)
    return (
        restriccion == "uq_reserva_activa_vehiculo"
        or "uq_reserva_activa_vehiculo" in mensaje
        or "UNIQUE constraint failed: reservas.vehiculo_id" in mensaje
    )


def crear_reserva(entrada: ReservaCrear, cliente_id: int) -> dict[str, object]:
    try:
        with SessionLocal.begin() as session:
            procesar_vencimientos_en_sesion(session)
            if not repositorio.cliente_existe(session, cliente_id):
                raise ErrorAplicacion(404, "RESOURCE_NOT_FOUND", "El cliente no existe")
            vehiculo = repositorio.obtener_vehiculo(session, entrada.vehiculo_id, bloquear=True)
            if vehiculo is None:
                raise ErrorAplicacion(404, "RESOURCE_NOT_FOUND", "El vehiculo no existe")
            hoy = date.today()
            if vehiculo.estado != "disponible" or repositorio.tiene_reserva_activa(
                session, vehiculo.id
            ):
                raise ErrorAplicacion(
                    409,
                    "VEHICLE_NOT_AVAILABLE",
                    "Solo se puede reservar un vehiculo disponible y sin otra reserva activa",
                )
            minimo = 500000 if vehiculo.precio < 15000000 else 1000000
            if entrada.monto_reserva < minimo:
                raise ErrorAplicacion(
                    400,
                    "RESERVATION_AMOUNT_TOO_LOW",
                    f"El monto de reserva debe ser al menos {minimo} pesos segun el precio del vehiculo",
                    [{"campo": "body.monto_reserva", "monto_minimo": str(minimo)}],
                )
            reserva = Reserva(
                cliente_id=cliente_id,
                vehiculo_id=entrada.vehiculo_id,
                fecha_reserva=hoy,
                fecha_vencimiento=hoy + VIGENCIA_RESERVA,
                monto_reserva=entrada.monto_reserva,
                estado=EstadoReserva.ACTIVA.value,
            )
            session.add(reserva)
            vehiculo.estado = "reservado"
            session.flush()
            return _registro(reserva)
    except IntegrityError as error:
        if _conflicto_reserva_activa(error):
            raise ErrorAplicacion(
                409,
                "VEHICLE_NOT_AVAILABLE",
                "Solo se puede reservar un vehiculo disponible y sin otra reserva activa",
            ) from error
        raise


def listar_reservas(cliente_id: int) -> list[dict[str, object]]:
    with SessionLocal.begin() as session:
        procesar_vencimientos_en_sesion(session)
        reservas = repositorio.listar_de_cliente(session, cliente_id)
        return [_registro(reserva) for reserva in reservas]


def listar_todas_reservas() -> list[dict[str, object]]:
    with SessionLocal.begin() as session:
        procesar_vencimientos_en_sesion(session)
        return [_registro(reserva) for reserva in repositorio.listar(session)]


def obtener_reserva(id: int, cliente_id: int) -> dict[str, object]:
    with SessionLocal.begin() as session:
        procesar_vencimientos_en_sesion(session)
        reserva = repositorio.obtener(session, id)
        if reserva is None:
            raise ErrorAplicacion(404, "RESOURCE_NOT_FOUND", "La reserva no existe")
        if reserva.cliente_id != cliente_id:
            raise ErrorAplicacion(
                403, "INSUFFICIENT_PERMISSIONS", "No tienes permiso para consultar esta reserva"
            )
        return _registro(reserva)


def cancelar_reserva(id: int, cliente_id: int) -> dict[str, object]:
    with SessionLocal.begin() as session:
        procesar_vencimientos_en_sesion(session)
        reserva = repositorio.obtener(session, id)
        if reserva is None:
            raise ErrorAplicacion(404, "RESOURCE_NOT_FOUND", "La reserva no existe")
        if reserva.cliente_id != cliente_id:
            raise ErrorAplicacion(
                403, "INSUFFICIENT_PERMISSIONS", "No tienes permiso para modificar esta reserva"
            )
        if reserva.estado != EstadoReserva.ACTIVA.value:
            raise ErrorAplicacion(
                409,
                "STATE_CONFLICT",
                f"Solo se puede cancelar una reserva activa; esta {reserva.estado}",
            )
        reserva.estado = EstadoReserva.CANCELADA.value
        _liberar_vehiculo(session, reserva)
        session.flush()
        return _registro(reserva)

"""Operaciones transaccionales y reglas de negocio de clientes."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import SessionLocal, initialize_database
from app.errores import ErrorAplicacion
from app.models import AuthPrincipal, Cliente
from app.repositories import clientes as repositorio_clientes
from app.schemas.clientes import ClienteCrear

initialize_database()


def _registro(cliente: Cliente) -> dict[str, object]:
    """Convierte un modelo ORM en un diccionario de respuesta."""
    return {
        campo: getattr(cliente, campo)
        for campo in (
            "id",
            "rut",
            "nombre",
            "correo",
            "telefono",
            "direccion",
        )
    }


def _normalizar_rut(rut: str) -> str:
    """Elimina puntos y espacios, y convierte el RUT a mayúsculas."""
    return rut.replace(".", "").replace(" ", "").upper()


def _es_rut_duplicado(error: IntegrityError) -> bool:
    """Identifica conflictos de unicidad de RUT en SQLite y PostgreSQL."""
    mensaje = str(error.orig).lower()

    if "unique constraint failed" in mensaje and "clientes.rut" in mensaje:
        return True

    codigo = getattr(error.orig, "sqlstate", None)
    diagnostico = getattr(error.orig, "diag", None)
    restriccion = getattr(diagnostico, "constraint_name", None)

    return codigo == "23505" and restriccion in {
        "clientes_rut_key",
        "uq_clientes_rut",
    }


def _error_rut_duplicado(rut: str) -> ErrorAplicacion:
    """Construye el error común para un RUT duplicado."""
    return ErrorAplicacion(
        409,
        "DUPLICATE_RESOURCE",
        f"Ya existe un cliente registrado con el RUT {rut}.",
    )


def crear_cliente_en_sesion(
    session: Session,
    entrada: ClienteCrear,
    *,
    contrasena_hash: str | None = None,
) -> Cliente:
    """Registra un cliente dentro de una transacción externa."""
    rut = _normalizar_rut(entrada.rut)

    if not rut:
        raise ErrorAplicacion(
            400,
            "BUSINESS_RULE_VIOLATION",
            "El RUT del cliente no puede estar vacío.",
        )

    cliente_existente = repositorio_clientes.buscar_por_rut(
        session,
        rut,
    )

    if cliente_existente is not None:
        raise _error_rut_duplicado(rut)

    cliente = Cliente(
        rut=rut,
        nombre=entrada.nombre,
        correo=str(entrada.correo),
        telefono=entrada.telefono,
        direccion=entrada.direccion,
        contrasena_hash=contrasena_hash,
    )

    repositorio_clientes.guardar(session, cliente)

    try:
        session.flush()

    except IntegrityError as error:
        if not _es_rut_duplicado(error):
            raise

        raise _error_rut_duplicado(rut) from error

    return cliente


def crear_cliente(
    entrada: ClienteCrear,
    *,
    contrasena_hash: str | None = None,
) -> dict[str, object]:
    """Valida las reglas de negocio y registra un cliente."""
    with SessionLocal.begin() as session:
        cliente = crear_cliente_en_sesion(
            session,
            entrada,
            contrasena_hash=contrasena_hash,
        )

        if contrasena_hash is not None:
            session.add(
                AuthPrincipal(
                    tipo="cliente",
                    principal_id=cliente.id,
                )
            )

        return _registro(cliente)


def listar_clientes() -> list[dict[str, object]]:
    """Devuelve todos los clientes registrados."""
    with SessionLocal() as session:
        clientes = repositorio_clientes.listar(session)
        return [_registro(cliente) for cliente in clientes]


def obtener_cliente(cliente_id: int) -> dict[str, object]:
    """Busca un cliente por su identificador."""
    with SessionLocal() as session:
        cliente = repositorio_clientes.obtener(session, cliente_id)

        if cliente is None:
            raise ErrorAplicacion(
                404,
                "RESOURCE_NOT_FOUND",
                f"No existe un cliente con ID {cliente_id}.",
            )

        return _registro(cliente)

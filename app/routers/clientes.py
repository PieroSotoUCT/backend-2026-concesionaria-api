"""Rutas HTTP de clientes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.dependencies import get_current_principal, require_permissions
from app.errores import ErrorAplicacion
from app.schemas.clientes import ClienteCrear, ClienteRespuesta
from app.schemas.error import ErrorRespuesta
from app.security import Principal
from app.services import clientes as servicio

router = APIRouter(prefix="/clientes", tags=["Clientes"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ClienteRespuesta,
    summary="Registrar un cliente",
    description=(
        "Crea un registro comercial de cliente. "
        "El ID lo asigna el servidor. "
        "No crea una cuenta de autenticacion. "
        "Requiere personal con permiso clientes:escribir."
    ),
    dependencies=[Depends(require_permissions("clientes:escribir"))],
    responses={
        201: {
            "description": "Cliente creado correctamente.",
        },
        401: {
            "model": ErrorRespuesta,
            "description": "Se requiere una sesion valida.",
        },
        403: {
            "model": ErrorRespuesta,
            "description": "Permisos insuficientes.",
        },
        409: {
            "model": ErrorRespuesta,
            "description": "Ya existe un cliente con ese RUT.",
        },
        422: {
            "model": ErrorRespuesta,
            "description": "Los datos enviados no son validos.",
        },
    },
)
def crear_cliente(entrada: ClienteCrear) -> dict[str, object]:
    """Registra un cliente nuevo."""
    return servicio.crear_cliente(entrada)


@router.get(
    "",
    response_model=list[ClienteRespuesta],
    summary="Listar clientes",
    description=(
        "Devuelve todos los clientes registrados. Requiere personal con permiso clientes:leer."
    ),
    dependencies=[Depends(require_permissions("clientes:leer"))],
    responses={
        200: {
            "description": "Lista de clientes.",
        },
        401: {
            "model": ErrorRespuesta,
            "description": "Se requiere una sesion valida.",
        },
        403: {
            "model": ErrorRespuesta,
            "description": "Permisos insuficientes.",
        },
    },
)
def listar_clientes() -> list[dict[str, object]]:
    """Lista todos los clientes."""
    return servicio.listar_clientes()


@router.get(
    "/{id}",
    response_model=ClienteRespuesta,
    summary="Obtener cliente por ID",
    description=(
        "Permite al cliente autenticado consultar su propio perfil "
        "o al personal consultar clientes con el permiso clientes:leer."
    ),
    responses={
        200: {
            "description": "Cliente encontrado.",
        },
        401: {
            "model": ErrorRespuesta,
            "description": "Se requiere una sesion valida.",
        },
        403: {
            "model": ErrorRespuesta,
            "description": "No tienes permiso para consultar este cliente.",
        },
        404: {
            "model": ErrorRespuesta,
            "description": "No existe un cliente con ese ID.",
        },
        422: {
            "model": ErrorRespuesta,
            "description": "El ID debe ser un entero positivo.",
        },
    },
)
def obtener_cliente(
    principal: Annotated[Principal, Depends(get_current_principal)],
    id: int = Path(gt=0, description="ID positivo del cliente"),
) -> dict[str, object]:
    """Obtiene un cliente si la identidad tiene acceso al recurso."""
    es_propietario = principal.tipo == "cliente" and principal.id == id

    es_personal_autorizado = principal.tipo == "personal" and "clientes:leer" in principal.permisos

    if not es_propietario and not es_personal_autorizado:
        raise ErrorAplicacion(
            403,
            "INSUFFICIENT_PERMISSIONS",
            "No tienes permiso para esta operacion",
        )

    return servicio.obtener_cliente(id)

"""Configuracion de FastAPI y manejo comun de errores."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.documentacion import documentacion_swagger
from app.errores import ErrorAplicacion, cuerpo_error
from app.routers.autenticacion import router as router_autenticacion
from app.routers.clientes import router as router_clientes
from app.routers.reservas import router as router_reservas
from app.routers.sucursales import router as router_sucursales
from app.routers.vehiculos import router as router_vehiculos


CAMPOS_AUTENTICACION = frozenset(
    {
        "rut",
        "nombre",
        "correo",
        "telefono",
        "direccion",
        "contrasena",
        "nueva_contrasena",
        "token",
        "refresh_token",
    }
)


def _es_ruta_autenticacion(ruta: str) -> bool:
    return ruta == "/auth" or ruta.startswith("/auth/")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("CONCESIONARIA_DATOS_DEMO") == "1":
        from app.datos_demo import cargar_datos_demo

        cargar_datos_demo()
    yield


app = FastAPI(
    title="API de concesionaria",
    description="Proyecto academico con persistencia SQLAlchemy y migraciones Alembic.",
    version="1.0.0",
    docs_url=None,
    lifespan=lifespan,
)

_origenes_cors = [
    origen.strip().rstrip("/")
    for origen in os.getenv("CONCESIONARIA_CORS_ORIGINS", "").split(",")
    if origen.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origenes_cors,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    expose_headers=["X-TOTP-Desafio", "X-TOTP-Vence-En"],
)


@app.middleware("http")
async def proteger_respuestas_autenticacion(
    solicitud: Request,
    call_next,
):
    """Impide almacenar respuestas de autenticacion en cache."""

    respuesta = await call_next(solicitud)

    if _es_ruta_autenticacion(solicitud.url.path):
        respuesta.headers["Cache-Control"] = "no-store"

    return respuesta


@app.exception_handler(ErrorAplicacion)
def manejar_error_aplicacion(
    solicitud: Request,
    error: ErrorAplicacion,
) -> JSONResponse:
    return JSONResponse(
        status_code=error.estado_http,
        content=cuerpo_error(
            error.codigo,
            error.mensaje,
            error.detalles,
        ),
    )


@app.exception_handler(RequestValidationError)
def manejar_validacion(
    solicitud: Request,
    error: RequestValidationError,
) -> JSONResponse:
    if _es_ruta_autenticacion(solicitud.url.path):
        detalles = []

        for fallo in error.errors():
            ubicacion = fallo["loc"]

            campo = "body"

            if (
                len(ubicacion) == 2
                and ubicacion[0] == "body"
                and isinstance(ubicacion[1], str)
                and ubicacion[1] in CAMPOS_AUTENTICACION
            ):
                campo = f"body.{ubicacion[1]}"

            detalles.append(
                {
                    "campo": campo,
                    "mensaje": "Valor o campo invalido",
                }
            )

    else:
        detalles = [
            {
                "campo": ".".join(str(parte) for parte in fallo["loc"]),
                "mensaje": fallo["msg"],
            }
            for fallo in error.errors()
        ]

    return JSONResponse(
        status_code=422,
        content=cuerpo_error(
            "VALIDATION_ERROR",
            "Datos o parametros invalidos",
            detalles,
        ),
    )


@app.exception_handler(StarletteHTTPException)
def manejar_http(
    _solicitud: Request,
    error: StarletteHTTPException,
) -> JSONResponse:
    if error.status_code == 404:
        codigo, mensaje = (
            "RESOURCE_NOT_FOUND",
            "Ruta no encontrada",
        )
    elif error.status_code == 405:
        codigo, mensaje = (
            "METHOD_NOT_ALLOWED",
            "Metodo no permitido",
        )
    else:
        codigo, mensaje = "HTTP_ERROR", str(error.detail)

    return JSONResponse(
        status_code=error.status_code,
        content=cuerpo_error(codigo, mensaje),
        headers=error.headers,
    )


app.include_router(router_vehiculos)
app.include_router(router_reservas)
app.include_router(router_autenticacion)
app.include_router(router_clientes)
app.include_router(router_sucursales)


@app.get(
    "/health",
    summary="Comprobar que la API esta activa",
    description="Devuelve el estado del proceso. No cuenta como endpoint de negocio.",
    response_description="Estado de la aplicacion",
)
def consultar_salud() -> dict[str, str]:
    return {"estado": "ok"}


@app.get("/docs", include_in_schema=False)
def consultar_documentacion():
    return documentacion_swagger(app.openapi_url)

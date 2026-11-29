"""Pruebas aisladas del módulo de sucursales."""

import os
import secrets
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# La aplicación comparte la URL temporal con las pruebas de reservas.
TEST_DATABASE_PATH = Path(tempfile.gettempdir()) / f"concesionaria-tests-{os.getpid()}.db"
os.environ["CONCESIONARIA_DATABASE_URL"] = f"sqlite:///{TEST_DATABASE_PATH.as_posix()}"

from app.db import Base
from app.models import (
    AuthPrincipal,
    Sucursal,
    RefreshSession,
    Usuario,
)
from app.services.autenticacion import emitir_sesion_personal_tras_mfa
from tests.soporte_personal import crear_personal_prueba

motor_pruebas = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

SesionPruebas = sessionmaker(
    bind=motor_pruebas,
    autoflush=False,
    expire_on_commit=False,
)

# Importa la aplicación después de configurar el entorno.
from app.main import app

cliente_http = TestClient(app)


class PruebasSucursales(unittest.TestCase):
    """Pruebas de servicio y endpoints de sucursales."""

    @classmethod
    def tearDownClass(cls) -> None:
        """Cierra las conexiones de la base de datos de prueba."""
        cliente_http.close()
        motor_pruebas.dispose()

    def setUp(self) -> None:
        Base.metadata.create_all(bind=motor_pruebas)

        self.parche_sucursales = patch(
            "app.services.sucursales.SessionLocal",
            SesionPruebas,
        )
        self.parche_clientes = patch(
            "app.services.clientes.SessionLocal",
            SesionPruebas,
        )

        self.parche_sucursales.start()
        self.parche_clientes.start()

        self.addCleanup(self.parche_sucursales.stop)
        self.addCleanup(self.parche_clientes.stop)

        with SesionPruebas.begin() as session:
            session.execute(delete(RefreshSession))
            session.execute(delete(AuthPrincipal))
            session.execute(delete(Usuario))
            session.execute(delete(Sucursal))

        parche_jwt = patch.dict(
            os.environ,
            {"CONCESIONARIA_JWT_SECRET": secrets.token_urlsafe(32)},
        )
        parche_jwt.start()
        self.addCleanup(parche_jwt.stop)

        parche_auth = patch(
            "app.services.autenticacion.SessionLocal",
            SesionPruebas,
        )
        parche_auth.start()
        self.addCleanup(parche_auth.stop)

        parche_dependencias = patch(
            "app.dependencies.SessionLocal",
            SesionPruebas,
        )
        parche_dependencias.start()
        self.addCleanup(parche_dependencias.stop)

        personal_id = crear_personal_prueba(
            fabrica_sesiones=SesionPruebas,
        )

        tokens = emitir_sesion_personal_tras_mfa(
            personal_id,
            {"sucursales:escribir"},
        )

        self.client = TestClient(
            app,
            headers={"Authorization": f"Bearer {tokens.access_token}"},
        )
        self.addCleanup(self.client.close)

    def tearDown(self) -> None:
        with SesionPruebas.begin() as session:
            session.execute(delete(RefreshSession))
            session.execute(delete(AuthPrincipal))
            session.execute(delete(Usuario))
            session.execute(delete(Sucursal))

    def datos_sucursal(self, **cambios: str) -> dict[str, str]:
        """Construye datos válidos para registrar una sucursal."""
        base = {
            "nombre": "Sucursal Centro",
            "direccion": "Av. Alemania 123",
            "ciudad": "Temuco",
            "telefono": "452123456",
            "horario_atencion": "Lunes a viernes de 09:00 a 18:00",
        }
        return {**base, **cambios}

    def assert_error(
        self,
        respuesta,
        estado: int,
        codigo: str,
    ) -> None:
        """Comprueba la estructura común de los errores HTTP."""
        self.assertEqual(respuesta.status_code, estado)

        cuerpo = respuesta.json()
        self.assertEqual(set(cuerpo), {"error"})
        self.assertEqual(cuerpo["error"]["code"], codigo)
        self.assertIsInstance(cuerpo["error"]["details"], list)

    def test_crear_sucursal_asigna_id(self) -> None:
        respuesta = self.client.post(
            "/sucursales",
            json=self.datos_sucursal(),
        )

        self.assertEqual(respuesta.status_code, 201)
        sucursal = respuesta.json()

        self.assertGreater(sucursal["id"], 0)
        self.assertEqual(sucursal["nombre"], "Sucursal Centro")
        self.assertEqual(sucursal["ciudad"], "Temuco")

    def test_listar_sucursales(self) -> None:
        creada = self.client.post(
            "/sucursales",
            json=self.datos_sucursal(),
        )
        self.assertEqual(creada.status_code, 201)

        respuesta = self.client.get("/sucursales")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.json()), 1)
        self.assertEqual(
            respuesta.json()[0]["nombre"],
            "Sucursal Centro",
        )

    def test_obtener_sucursal_existente(self) -> None:
        creada = self.client.post(
            "/sucursales",
            json=self.datos_sucursal(),
        )
        sucursal = creada.json()

        respuesta = self.client.get(f"/sucursales/{sucursal['id']}")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), sucursal)

    def test_obtener_sucursal_inexistente_da_404(self) -> None:
        respuesta = self.client.get("/sucursales/999999")

        self.assert_error(
            respuesta,
            404,
            "RESOURCE_NOT_FOUND",
        )

    def test_datos_invalidos_dan_422(self) -> None:
        datos = self.datos_sucursal()
        datos.pop("ciudad")

        respuesta = self.client.post(
            "/sucursales",
            json=datos,
        )

        self.assert_error(
            respuesta,
            422,
            "VALIDATION_ERROR",
        )

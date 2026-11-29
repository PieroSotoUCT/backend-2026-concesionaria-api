"""Pruebas de integracion de identidad, sesiones y autorizacion."""

import unittest

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.models import Cliente, Sucursal, Usuario
from app.services.autenticacion import emitir_sesion_personal_tras_mfa
from tests.soporte_bd import base_orm_temporal
from tests.soporte_personal import crear_personal_prueba


class PruebasAutorizacion(unittest.TestCase):
    """Comprueba los permisos mediante usuarios y sesiones reales."""

    def setUp(self) -> None:
        self.sesiones = self.enterContext(base_orm_temporal())

        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    @staticmethod
    def datos_cliente(**cambios: str) -> dict[str, str]:
        """Construye datos comerciales validos."""
        base = {
            "rut": "12345678-K",
            "nombre": "Cliente de prueba",
            "correo": "cliente@example.com",
            "telefono": "912345678",
            "direccion": "Temuco",
        }
        return {**base, **cambios}

    @staticmethod
    def datos_sucursal() -> dict[str, str]:
        """Construye datos validos para una sucursal."""
        return {
            "nombre": "Sucursal Centro",
            "direccion": "Av. Alemania 123",
            "ciudad": "Temuco",
            "telefono": "452123456",
            "horario_atencion": "09:00 a 18:00",
        }

    @staticmethod
    def headers(token: str) -> dict[str, str]:
        """Construye la cabecera de autenticacion Bearer."""
        return {"Authorization": f"Bearer {token}"}

    def registrar_cliente(self, **cambios: str) -> dict:
        """Registra una cuenta mediante el endpoint publico."""
        datos = self.datos_cliente(**cambios)
        datos["contrasena"] = "ContrasenaSegura2026!"

        respuesta = self.client.post(
            "/auth/registro",
            json=datos,
        )

        self.assertEqual(
            respuesta.status_code,
            201,
            respuesta.text,
        )

        return respuesta.json()

    def crear_personal(self, permisos: set[str]) -> tuple[int, str]:
        """Crea una cuenta de personal y emite su sesion."""
        personal_id = crear_personal_prueba(
            fabrica_sesiones=self.sesiones,
        )

        tokens = emitir_sesion_personal_tras_mfa(
            personal_id,
            permisos,
        )

        return personal_id, tokens.access_token

    def assert_error(
        self,
        respuesta,
        estado: int,
        codigo: str | None = None,
    ) -> None:
        """Comprueba el formato comun de errores."""
        self.assertEqual(
            respuesta.status_code,
            estado,
            respuesta.text,
        )

        cuerpo = respuesta.json()

        self.assertEqual(set(cuerpo), {"error"})
        self.assertIsInstance(cuerpo["error"]["details"], list)

        if codigo is not None:
            self.assertEqual(cuerpo["error"]["code"], codigo)

    def contar_registros(self, modelo) -> int:
        """Cuenta registros para detectar escrituras no autorizadas."""
        with self.sesiones() as session:
            return session.scalar(select(func.count()).select_from(modelo))

    def test_usuario_actual_sin_token_da_401(self):
        respuesta = self.client.get("/auth/me")

        self.assert_error(respuesta, 401)

    def test_usuario_actual_token_invalido_da_401(self):
        respuesta = self.client.get(
            "/auth/me",
            headers=self.headers("token-invalido"),
        )

        self.assert_error(respuesta, 401)

    def test_usuario_actual_cliente(self):
        registro = self.registrar_cliente()

        respuesta = self.client.get(
            "/auth/me",
            headers=self.headers(registro["access_token"]),
        )

        self.assertEqual(respuesta.status_code, 200)

        with self.sesiones() as session:
            usuario = session.scalar(
                select(Usuario).where(Usuario.cliente_id == registro["cliente"]["id"])
            )

            self.assertIsNotNone(usuario)
            usuario_id = usuario.id

        self.assertEqual(
            respuesta.json(),
            {
                "id": usuario_id,
                "cliente_id": registro["cliente"]["id"],
                "correo": "cliente@example.com",
                "rol": "cliente",
                "estado": "activo",
                "permisos": [],
            },
        )

        self.assertEqual(
            respuesta.headers.get("Cache-Control"),
            "no-store",
        )

    def test_usuario_actual_personal(self):
        personal_id, token = self.crear_personal({"inventario:leer", "clientes:leer"})

        respuesta = self.client.get(
            "/auth/me",
            headers=self.headers(token),
        )

        self.assertEqual(respuesta.status_code, 200)

        cuerpo = respuesta.json()

        self.assertEqual(cuerpo["id"], personal_id)
        self.assertIsNone(cuerpo["cliente_id"])
        self.assertEqual(cuerpo["rol"], "personal")
        self.assertEqual(cuerpo["estado"], "activo")

        self.assertEqual(
            cuerpo["permisos"],
            ["clientes:leer", "inventario:leer"],
        )

    def test_usuario_actual_no_expone_campos_sensibles(self):
        registro = self.registrar_cliente()

        respuesta = self.client.get(
            "/auth/me",
            headers=self.headers(registro["access_token"]),
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            set(respuesta.json()),
            {
                "id",
                "cliente_id",
                "correo",
                "rol",
                "estado",
                "permisos",
            },
        )

    def test_cuenta_inactiva_rechaza_access_token(self):
        registro = self.registrar_cliente()

        with self.sesiones.begin() as session:
            usuario = session.scalar(
                select(Usuario).where(Usuario.cliente_id == registro["cliente"]["id"])
            )
            usuario.estado = "inactivo"

        respuesta = self.client.get(
            "/auth/me",
            headers=self.headers(registro["access_token"]),
        )

        self.assert_error(respuesta, 401)

    def test_sesion_revocada_rechaza_access_token(self):
        registro = self.registrar_cliente()

        cierre = self.client.post(
            "/auth/logout",
            json={"refresh_token": registro["refresh_token"]},
        )

        self.assertEqual(cierre.status_code, 204)

        respuesta = self.client.get(
            "/auth/me",
            headers=self.headers(registro["access_token"]),
        )

        self.assert_error(respuesta, 401)

    def test_cliente_puede_consultar_su_perfil(self):
        registro = self.registrar_cliente()
        cliente_id = registro["cliente"]["id"]

        respuesta = self.client.get(
            f"/clientes/{cliente_id}",
            headers=self.headers(registro["access_token"]),
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), registro["cliente"])

    def test_cliente_no_puede_consultar_perfil_ajeno(self):
        primero = self.registrar_cliente()

        segundo = self.registrar_cliente(
            rut="9876543-2",
            correo="otro@example.com",
        )

        respuesta = self.client.get(
            f"/clientes/{segundo['cliente']['id']}",
            headers=self.headers(primero["access_token"]),
        )

        self.assert_error(
            respuesta,
            403,
            "INSUFFICIENT_PERMISSIONS",
        )

    def test_cliente_no_puede_listar_clientes(self):
        registro = self.registrar_cliente()

        respuesta = self.client.get(
            "/clientes",
            headers=self.headers(registro["access_token"]),
        )

        self.assert_error(
            respuesta,
            403,
            "INSUFFICIENT_PERMISSIONS",
        )

    def test_cliente_no_puede_crear_clientes(self):
        registro = self.registrar_cliente()
        cantidad = self.contar_registros(Cliente)

        respuesta = self.client.post(
            "/clientes",
            headers=self.headers(registro["access_token"]),
            json=self.datos_cliente(
                rut="9876543-2",
                correo="otro@example.com",
            ),
        )

        self.assert_error(
            respuesta,
            403,
            "INSUFFICIENT_PERMISSIONS",
        )

        self.assertEqual(
            self.contar_registros(Cliente),
            cantidad,
        )

    def test_personal_con_permiso_puede_listar_clientes(self):
        registro = self.registrar_cliente()
        _, token = self.crear_personal({"clientes:leer"})

        respuesta = self.client.get(
            "/clientes",
            headers=self.headers(token),
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(registro["cliente"], respuesta.json())

    def test_personal_sin_permiso_no_puede_listar_clientes(self):
        _, token = self.crear_personal({"inventario:leer"})

        respuesta = self.client.get(
            "/clientes",
            headers=self.headers(token),
        )

        self.assert_error(
            respuesta,
            403,
            "INSUFFICIENT_PERMISSIONS",
        )

    def test_personal_con_permiso_puede_consultar_cliente(self):
        registro = self.registrar_cliente()
        _, token = self.crear_personal({"clientes:leer"})

        respuesta = self.client.get(
            f"/clientes/{registro['cliente']['id']}",
            headers=self.headers(token),
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), registro["cliente"])

    def test_personal_con_permiso_puede_crear_cliente(self):
        _, token = self.crear_personal({"clientes:escribir"})

        respuesta = self.client.post(
            "/clientes",
            headers=self.headers(token),
            json=self.datos_cliente(),
        )

        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(self.contar_registros(Cliente), 1)

        # Crear un cliente comercial no crea credenciales.
        with self.sesiones() as session:
            usuario = session.scalar(
                select(Usuario).where(Usuario.cliente_id == respuesta.json()["id"])
            )

            self.assertIsNone(usuario)

    def test_personal_sin_permiso_no_puede_crear_cliente(self):
        _, token = self.crear_personal({"clientes:leer"})

        respuesta = self.client.post(
            "/clientes",
            headers=self.headers(token),
            json=self.datos_cliente(),
        )

        self.assert_error(
            respuesta,
            403,
            "INSUFFICIENT_PERMISSIONS",
        )

        self.assertEqual(self.contar_registros(Cliente), 0)

    def test_crear_sucursal_sin_autenticacion_da_401(self):
        respuesta = self.client.post(
            "/sucursales",
            json=self.datos_sucursal(),
        )

        self.assert_error(respuesta, 401)
        self.assertEqual(self.contar_registros(Sucursal), 0)

    def test_consultar_sucursales_es_publico(self):
        _, token = self.crear_personal({"sucursales:escribir"})

        creada = self.client.post(
            "/sucursales",
            headers=self.headers(token),
            json=self.datos_sucursal(),
        )

        self.assertEqual(creada.status_code, 201)

        listado = self.client.get("/sucursales")

        self.assertEqual(listado.status_code, 200)
        self.assertIn(creada.json(), listado.json())

        detalle = self.client.get(f"/sucursales/{creada.json()['id']}")

        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.json(), creada.json())

    def test_personal_con_permiso_puede_crear_sucursal(self):
        _, token = self.crear_personal({"sucursales:escribir"})

        respuesta = self.client.post(
            "/sucursales",
            headers=self.headers(token),
            json=self.datos_sucursal(),
        )

        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(self.contar_registros(Sucursal), 1)

    def test_personal_sin_permiso_no_puede_crear_sucursal(self):
        _, token = self.crear_personal({"clientes:escribir"})

        respuesta = self.client.post(
            "/sucursales",
            headers=self.headers(token),
            json=self.datos_sucursal(),
        )

        self.assert_error(
            respuesta,
            403,
            "INSUFFICIENT_PERMISSIONS",
        )

        self.assertEqual(self.contar_registros(Sucursal), 0)

    def test_cliente_no_puede_crear_sucursal(self):
        registro = self.registrar_cliente()

        respuesta = self.client.post(
            "/sucursales",
            headers=self.headers(registro["access_token"]),
            json=self.datos_sucursal(),
        )

        self.assert_error(
            respuesta,
            403,
            "INSUFFICIENT_PERMISSIONS",
        )

        self.assertEqual(self.contar_registros(Sucursal), 0)

    def test_listar_clientes_sin_autenticacion_da_401(self):
        respuesta = self.client.get("/clientes")

        self.assert_error(respuesta, 401)

    def test_personal_autorizado_cliente_inexistente_da_404(self):
        _, token = self.crear_personal({"clientes:leer"})

        respuesta = self.client.get(
            "/clientes/999999",
            headers=self.headers(token),
        )

        self.assert_error(
            respuesta,
            404,
            "RESOURCE_NOT_FOUND",
        )


if __name__ == "__main__":
    unittest.main()

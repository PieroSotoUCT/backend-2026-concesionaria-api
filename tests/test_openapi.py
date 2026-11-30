"""Pruebas del contrato OpenAPI generado por FastAPI."""

import unittest

from app.main import app


class PruebasOpenAPI(unittest.TestCase):
    """Comprueba la documentacion HTTP de la API."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.openapi = app.openapi()
        cls.rutas = cls.openapi["paths"]

    def _operacion(self, ruta: str, metodo: str) -> dict:
        return self.rutas[ruta][metodo]

    def _comprobar_modelo(
        self,
        ruta: str,
        metodo: str,
        codigo: int,
        modelo: str,
    ) -> None:
        respuesta = self._operacion(ruta, metodo)["responses"][str(codigo)]

        esquema = respuesta["content"]["application/json"]["schema"]

        self.assertEqual(
            esquema.get("$ref"),
            f"#/components/schemas/{modelo}",
        )

    def _comprobar_errores(self, operaciones: list) -> None:
        for ruta, metodo, codigos in operaciones:
            for codigo in codigos:
                with self.subTest(
                    ruta=ruta,
                    metodo=metodo,
                    codigo=codigo,
                ):
                    self._comprobar_modelo(
                        ruta,
                        metodo,
                        codigo,
                        "ErrorRespuesta",
                    )

    def _tiene_bearer(self, ruta: str, metodo: str) -> bool:
        seguridad = self._operacion(ruta, metodo).get("security", [])

        return any("HTTPBearer" in requisito for requisito in seguridad)

    def test_cantidad_minima_operaciones_de_negocio(self) -> None:
        metodos_http = {
            "get",
            "post",
            "put",
            "patch",
            "delete",
            "head",
            "options",
            "trace",
        }

        operaciones = sum(
            1
            for ruta, contenido in self.rutas.items()
            if ruta.split("/")[1] in {"clientes", "sucursales", "vehiculos", "reservas"}
            for metodo in contenido
            if metodo in metodos_http
        )

        self.assertGreaterEqual(operaciones, 15)

    def test_errores_clientes(self) -> None:
        self._comprobar_errores(
            [
                ("/clientes", "post", [401, 403, 409, 422]),
                ("/clientes", "get", [401, 403]),
                ("/clientes/{id}", "get", [401, 403, 404, 422]),
            ]
        )

    def test_errores_sucursales(self) -> None:
        self._comprobar_errores(
            [
                ("/sucursales", "post", [401, 403, 422]),
                ("/sucursales/{id}", "get", [404, 422]),
            ]
        )

    def test_errores_vehiculos(self) -> None:
        self._comprobar_errores(
            [
                ("/vehiculos", "get", [422]),
                ("/vehiculos", "post", [401, 403, 404, 422]),
                ("/vehiculos/{id}", "get", [404, 422]),
                (
                    "/vehiculos/{id}",
                    "patch",
                    [400, 401, 403, 404, 409, 422],
                ),
                (
                    "/vehiculos/{id}",
                    "delete",
                    [401, 403, 404, 409, 422],
                ),
            ]
        )

    def test_errores_reservas(self) -> None:
        self._comprobar_errores(
            [
                ("/reservas", "get", [401, 403]),
                (
                    "/reservas",
                    "post",
                    [400, 401, 403, 404, 409, 422],
                ),
                ("/reservas/{id}", "get", [401, 403, 404, 422]),
                (
                    "/reservas/{id}",
                    "patch",
                    [401, 403, 404, 409, 422],
                ),
            ]
        )

    def test_creacion_reserva_solo_acepta_vehiculo_y_monto(self) -> None:
        esquema = self.openapi["components"]["schemas"]["ReservaCrear"]
        self.assertEqual(set(esquema["properties"]), {"vehiculo_id", "monto_reserva"})
        self.assertEqual(set(esquema["required"]), {"vehiculo_id", "monto_reserva"})
        self.assertFalse(esquema["additionalProperties"])
        respuesta = self.openapi["components"]["schemas"]["ReservaRespuesta"]
        self.assertIn("fecha_vencimiento", respuesta["properties"])

    def test_reserva_presencial_contrato_y_seguridad(self) -> None:
        ruta = "/reservas/presenciales"
        self.assertTrue(self._tiene_bearer(ruta, "post"))
        self._comprobar_errores([(ruta, "post", [400, 401, 403, 404, 409, 422])])
        self._comprobar_modelo(ruta, "post", 201, "ReservaRespuesta")
        esquema = self.openapi["components"]["schemas"]["ReservaPresencialCrear"]
        self.assertEqual(set(esquema["required"]), {"cliente_id", "vehiculo_id", "monto_reserva"})
        self.assertEqual(set(esquema["properties"]), set(esquema["required"]))
        self.assertFalse(esquema["additionalProperties"])

    def test_listado_general_reservas_contrato_y_seguridad(self) -> None:
        ruta = "/reservas/todas"
        self.assertTrue(self._tiene_bearer(ruta, "get"))
        self._comprobar_errores([(ruta, "get", [401, 403])])
        esquema = self._operacion(ruta, "get")["responses"]["200"]["content"]["application/json"][
            "schema"
        ]
        self.assertEqual(esquema["type"], "array")
        self.assertEqual(esquema["items"]["$ref"], "#/components/schemas/ReservaRespuesta")

    def test_errores_autenticacion(self) -> None:
        self._comprobar_errores(
            [
                ("/auth/registro", "post", [403, 409, 422]),
                ("/auth/login", "post", [401, 403, 422]),
                ("/auth/personal/login", "post", [401, 403, 409, 422, 503]),
                ("/auth/personal/totp/verificar", "post", [401, 403, 409, 422, 429, 503]),
                ("/auth/personal/totp/activar", "post", [401, 403, 409, 422, 503]),
                ("/auth/personal/totp/confirmar", "post", [401, 403, 409, 422, 429, 503]),
                ("/auth/me", "get", [401]),
                ("/auth/refresh", "post", [401, 403, 422]),
                ("/auth/logout", "post", [401, 403, 422]),
                ("/auth/forgot-password", "post", [403, 429, 422]),
                ("/auth/reset-password", "post", [400, 403, 422]),
            ]
        )

    def test_modelos_exitosos_autenticacion(self) -> None:
        operaciones = [
            ("/auth/registro", "post", 201, "RegistroClienteRespuesta"),
            ("/auth/login", "post", 200, "SesionRespuesta"),
            ("/auth/personal/login", "post", 200, "DesafioPersonalRespuesta"),
            ("/auth/personal/totp/verificar", "post", 200, "SesionRespuesta"),
            ("/auth/personal/totp/confirmar", "post", 200, "MensajeAutenticacionRespuesta"),
            ("/auth/refresh", "post", 200, "SesionRespuesta"),
            ("/auth/me", "get", 200, "UsuarioActualRespuesta"),
            (
                "/auth/forgot-password",
                "post",
                200,
                "MensajeAutenticacionRespuesta",
            ),
            (
                "/auth/reset-password",
                "post",
                200,
                "MensajeAutenticacionRespuesta",
            ),
        ]

        for ruta, metodo, codigo, modelo in operaciones:
            with self.subTest(ruta=ruta, modelo=modelo):
                self._comprobar_modelo(
                    ruta,
                    metodo,
                    codigo,
                    modelo,
                )

    def test_qr_documenta_png_y_desafio_en_cabeceras(self) -> None:
        respuesta = self._operacion("/auth/personal/totp/activar", "post")["responses"]["200"]
        self.assertIn("image/png", respuesta["content"])
        self.assertEqual(respuesta["headers"]["X-TOTP-Desafio"]["schema"]["type"], "string")
        self.assertEqual(respuesta["headers"]["X-TOTP-Vence-En"]["schema"]["type"], "integer")

    def test_esquema_bearer(self) -> None:
        esquema = self.openapi["components"]["securitySchemes"]["HTTPBearer"]

        self.assertEqual(esquema["type"], "http")
        self.assertEqual(esquema["scheme"], "bearer")

    def test_operaciones_protegidas_documentan_bearer(self) -> None:
        operaciones = [
            ("/clientes", "post"),
            ("/clientes", "get"),
            ("/clientes/{id}", "get"),
            ("/sucursales", "post"),
            ("/vehiculos", "post"),
            ("/vehiculos/{id}", "patch"),
            ("/vehiculos/{id}", "delete"),
            ("/reservas", "get"),
            ("/reservas", "post"),
            ("/reservas/{id}", "get"),
            ("/reservas/{id}", "patch"),
            ("/auth/me", "get"),
        ]

        for ruta, metodo in operaciones:
            with self.subTest(ruta=ruta, metodo=metodo):
                self.assertTrue(self._tiene_bearer(ruta, metodo))

    def test_operaciones_publicas_no_exigen_bearer(self) -> None:
        operaciones = [
            ("/vehiculos", "get"),
            ("/vehiculos/{id}", "get"),
            ("/health", "get"),
            ("/sucursales", "get"),
            ("/sucursales/{id}", "get"),
            ("/auth/registro", "post"),
            ("/auth/login", "post"),
            ("/auth/personal/login", "post"),
            ("/auth/personal/totp/verificar", "post"),
            ("/auth/personal/totp/activar", "post"),
            ("/auth/personal/totp/confirmar", "post"),
            ("/auth/forgot-password", "post"),
            ("/auth/reset-password", "post"),
        ]

        for ruta, metodo in operaciones:
            with self.subTest(ruta=ruta, metodo=metodo):
                self.assertFalse(self._tiene_bearer(ruta, metodo))

    def test_refresh_y_logout_no_exigen_access_token(self) -> None:
        for ruta in ("/auth/refresh", "/auth/logout"):
            with self.subTest(ruta=ruta):
                self.assertFalse(self._tiene_bearer(ruta, "post"))

    def test_respuestas_204_sin_cuerpo(self) -> None:
        operaciones = [
            ("/auth/logout", "post"),
            ("/vehiculos/{id}", "delete"),
        ]

        for ruta, metodo in operaciones:
            with self.subTest(ruta=ruta, metodo=metodo):
                respuesta = self._operacion(ruta, metodo)["responses"]["204"]

                self.assertFalse(respuesta.get("content"))

    def test_retry_after_recuperacion(self) -> None:
        respuesta = self._operacion(
            "/auth/forgot-password",
            "post",
        )["responses"]["429"]

        esquema = respuesta["headers"]["Retry-After"]["schema"]

        self.assertEqual(esquema["type"], "integer")
        self.assertEqual(esquema["minimum"], 1)

    def test_sesion_refresh_token_opcional(self) -> None:
        esquema = self.openapi["components"]["schemas"]["SesionRespuesta"]

        self.assertEqual(
            set(esquema["required"]),
            {"access_token", "token_type", "expires_in"},
        )

        self.assertIn("refresh_token", esquema["properties"])
        self.assertNotIn("refresh_token", esquema["required"])

    def test_error_respuesta_estructura_comun(self) -> None:
        esquemas = self.openapi["components"]["schemas"]

        error = esquemas["ErrorRespuesta"]
        contenido = esquemas["ContenidoError"]

        self.assertEqual(set(error["required"]), {"error"})

        self.assertEqual(
            error["properties"]["error"]["$ref"],
            "#/components/schemas/ContenidoError",
        )

        self.assertEqual(
            set(contenido["properties"]),
            {"code", "message", "details"},
        )

        self.assertEqual(
            set(contenido["required"]),
            {"code", "message"},
        )


if __name__ == "__main__":
    unittest.main()

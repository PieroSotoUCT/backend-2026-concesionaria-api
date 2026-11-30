"""Pruebas ORM y HTTP del modulo de reservas sobre una SQLite temporal."""

import json
import os
import socket
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from threading import Barrier
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sqlalchemy import select

from app.db import SessionLocal
from app.errores import ErrorAplicacion
from app.models import Cliente, Reserva, Sucursal, Vehiculo
from app.repositories.datos import limpiar_base
from app.schemas.reserva import ReservaCrear
from app.services import reservas as servicio
from app.services.autenticacion import (
    emitir_sesion_personal_tras_mfa,
    iniciar_sesion_cliente,
)
from tests.soporte_bd import base_orm_temporal

PROJECT_ROOT = Path(__file__).resolve().parents[1]


SEMBRADO = """
import sys
from datetime import date, timedelta
import uvicorn
from app.db import SessionLocal
from app.main import app
from app.models import AuthPrincipal, Cliente, Reserva, Sucursal, Usuario, Vehiculo
from app.security import hash_password

with SessionLocal.begin() as session:
    sucursal = Sucursal(nombre="Centro", direccion="A", ciudad="Temuco",
                        telefono="1", horario_atencion="9-18")
    cliente = Cliente(
        rut="1-9", nombre="Ana", correo="ana@example.com",
        telefono="1", direccion="A",
    )
    session.add_all([sucursal, cliente])
    session.flush()
    session.add(
        Usuario(
            cliente_id=cliente.id,
            correo=cliente.correo,
            contrasena_hash=hash_password("contrasena-demo-segura"),
            rol="cliente",
            estado="activo",
        )
    )
    session.add(AuthPrincipal(tipo="cliente", principal_id=cliente.id))
    vehiculos = []
    for estado in ("disponible", "disponible", "reservado", "vendido"):
        vehiculo = Vehiculo(
            marca="Toyota", modelo="Yaris", anio=2022, precio=10000000,
            kilometraje=1, transmision="manual", condicion="usado",
            estado=estado, sucursal_id=sucursal.id,
        )
        session.add(vehiculo)
        vehiculos.append(vehiculo)
    session.flush()
    session.add(Reserva(
        cliente_id=cliente.id, vehiculo_id=vehiculos[2].id,
        fecha_reserva=date.today() - timedelta(days=10),
        fecha_vencimiento=date.today() - timedelta(days=1),
        monto_reserva=100000, estado="activa",
    ))

uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
"""


def sembrar_servicio() -> tuple[int, list[int]]:
    limpiar_base()
    with SessionLocal.begin() as session:
        sucursal = Sucursal(
            nombre="Centro", direccion="A", ciudad="Temuco", telefono="1", horario_atencion="9-18"
        )
        cliente = Cliente(
            rut="1-9", nombre="Ana", correo="ana@example.com", telefono="1", direccion="A"
        )
        session.add_all([sucursal, cliente])
        session.flush()
        vehiculos = [
            Vehiculo(
                marca="Toyota",
                modelo="Yaris",
                anio=2022,
                precio=10000000,
                kilometraje=1,
                transmision="manual",
                condicion="usado",
                estado=estado,
                sucursal_id=sucursal.id,
            )
            for estado in ("disponible", "disponible", "reservado", "vendido")
        ]
        session.add_all(vehiculos)
        session.flush()
        return cliente.id, [vehiculo.id for vehiculo in vehiculos]


def entrada(_cliente_id: int, vehiculo_id: int, **cambios: object) -> ReservaCrear:
    base = {
        "vehiculo_id": vehiculo_id,
        "monto_reserva": 1000000,
    }
    return ReservaCrear(**{**base, **cambios})


def insertar_reserva(
    cliente_id: int,
    vehiculo_id: int,
    fecha_vencimiento: date,
    fecha_reserva: date | None = None,
) -> int:
    with SessionLocal.begin() as session:
        reserva = Reserva(
            cliente_id=cliente_id,
            vehiculo_id=vehiculo_id,
            fecha_reserva=fecha_reserva or date.today(),
            fecha_vencimiento=fecha_vencimiento,
            monto_reserva=500000,
            estado="activa",
        )
        session.add(reserva)
        session.flush()
        return reserva.id


class PruebasServicioReservas(unittest.TestCase):
    def setUp(self):
        self.enterContext(base_orm_temporal())
        self.cliente_id, self.vehiculo_ids = sembrar_servicio()

    def _estado_vehiculo(self, vehiculo_id: int) -> str:
        with SessionLocal() as session:
            return session.get(Vehiculo, vehiculo_id).estado

    def _estado_reserva(self, reserva_id: int) -> str:
        with SessionLocal() as session:
            return session.get(Reserva, reserva_id).estado

    def _crear(self, datos: ReservaCrear, cliente_id: int | None = None):
        return servicio.crear_reserva(datos, self.cliente_id if cliente_id is None else cliente_id)

    def _cancelar(self, reserva_id: int):
        return servicio.cancelar_reserva(reserva_id, self.cliente_id)

    def test_listado_general_incluye_clientes_estados_y_procesa_vencimientos(self):
        self.assertEqual(servicio.listar_todas_reservas(), [])
        with SessionLocal.begin() as session:
            otro = Cliente(
                rut="2-7", nombre="Otro", correo="otro@example.com", telefono="1", direccion="A"
            )
            session.add(otro)
            session.flush()
            otro_id = otro.id
        activa = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        cancelada = self._crear(entrada(otro_id, self.vehiculo_ids[1]), otro_id)
        servicio.cancelar_reserva(cancelada["id"], otro_id)
        vencida_id = insertar_reserva(
            otro_id, self.vehiculo_ids[2], date.today() - timedelta(days=1)
        )
        todas = servicio.listar_todas_reservas()
        self.assertEqual([r["id"] for r in todas], [activa["id"], cancelada["id"], vencida_id])
        self.assertEqual([r["estado"] for r in todas], ["activa", "cancelada", "vencida"])
        self.assertEqual({r["cliente_id"] for r in todas}, {self.cliente_id, otro_id})
        self.assertEqual(self._estado_reserva(vencida_id), "vencida")
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[2]), "disponible")
        self.assertEqual(
            [r["id"] for r in servicio.listar_reservas(self.cliente_id)], [activa["id"]]
        )

    def test_crear_reserva_marca_vehiculo_reservado(self):
        reserva = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        self.assertEqual(reserva["estado"], "activa")
        self.assertEqual(reserva["fecha_reserva"], date.today())
        self.assertEqual(reserva["fecha_vencimiento"], date.today() + timedelta(days=7))
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[0]), "reservado")

    def test_dos_reservas_simultaneas_solo_crean_una(self):
        barrera = Barrier(2, timeout=5)

        def reservar():
            barrera.wait()
            try:
                return self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
            except ErrorAplicacion as error:
                return error.estado_http

        with ThreadPoolExecutor(max_workers=2) as pool:
            resultados = list(pool.map(lambda _: reservar(), range(2)))

        self.assertEqual(
            sum(isinstance(resultado, dict) for resultado in resultados),
            1,
        )
        self.assertIn(409, resultados)
        with SessionLocal() as session:
            self.assertEqual(
                session.scalar(
                    select(Reserva.id).where(
                        Reserva.vehiculo_id == self.vehiculo_ids[0],
                        Reserva.estado == "activa",
                    )
                ),
                next(resultado["id"] for resultado in resultados if isinstance(resultado, dict)),
            )

    def test_monto_superior_al_minimo_es_valido(self):
        reserva = self._crear(
            entrada(
                self.cliente_id,
                self.vehiculo_ids[0],
                monto_reserva=1500000,
            )
        )
        self.assertEqual(reserva["estado"], "activa")
        self.assertEqual(reserva["monto_reserva"], 1500000)

    def test_cliente_o_vehiculo_inexistente_da_404_sin_efectos(self):
        with self.assertRaises(ErrorAplicacion) as contexto:
            self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]), 999)
        self.assertEqual(contexto.exception.estado_http, 404)
        with self.assertRaises(ErrorAplicacion) as contexto:
            self._crear(entrada(self.cliente_id, 999))
        self.assertEqual(contexto.exception.estado_http, 404)
        with SessionLocal() as session:
            self.assertEqual(session.scalar(select(Reserva.id)), None)
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[0]), "disponible")

    def test_monto_inferior_al_tramo_da_400_sin_efectos(self):
        with self.assertRaises(ErrorAplicacion) as contexto:
            self._crear(
                entrada(
                    self.cliente_id,
                    self.vehiculo_ids[0],
                    monto_reserva=499999,
                )
            )
        self.assertEqual(contexto.exception.estado_http, 400)
        self.assertEqual(contexto.exception.codigo, "RESERVATION_AMOUNT_TOO_LOW")
        self.assertEqual(contexto.exception.detalles[0]["monto_minimo"], "500000")
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[0]), "disponible")
        with SessionLocal() as session:
            self.assertIsNone(session.scalar(select(Reserva.id)))

    def test_minimo_por_tramos_incluye_limite_y_vehiculos_premium(self):
        for precio, minimo in (
            (14999999, 500000),
            (15000000, 1000000),
            (15000001, 1000000),
            (50000000, 1000000),
        ):
            with self.subTest(precio=precio, minimo=minimo):
                with SessionLocal.begin() as session:
                    session.get(Vehiculo, self.vehiculo_ids[0]).precio = precio
                with self.assertRaises(ErrorAplicacion) as contexto:
                    self._crear(
                        entrada(self.cliente_id, self.vehiculo_ids[0], monto_reserva=minimo - 1)
                    )
                self.assertEqual(contexto.exception.detalles[0]["monto_minimo"], str(minimo))
                reserva = self._crear(
                    entrada(self.cliente_id, self.vehiculo_ids[0], monto_reserva=minimo)
                )
                self.assertEqual(reserva["monto_reserva"], minimo)
                self._cancelar(reserva["id"])

    def test_monto_insuficiente_revierte_vencimientos_de_la_operacion(self):
        with SessionLocal.begin() as session:
            session.get(Vehiculo, self.vehiculo_ids[1]).estado = "reservado"
        vencida_id = insertar_reserva(
            self.cliente_id, self.vehiculo_ids[1], date.today() - timedelta(days=1)
        )
        with self.assertRaises(ErrorAplicacion):
            self._crear(entrada(self.cliente_id, self.vehiculo_ids[0], monto_reserva=1))
        self.assertEqual(self._estado_reserva(vencida_id), "activa")
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[1]), "reservado")

    def test_vehiculo_reservado_o_vendido_da_409(self):
        self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        for vehiculo_id in (self.vehiculo_ids[0], self.vehiculo_ids[3]):
            with self.assertRaises(ErrorAplicacion) as contexto:
                self._crear(entrada(self.cliente_id, vehiculo_id))
            self.assertEqual(contexto.exception.estado_http, 409)
            self.assertEqual(contexto.exception.codigo, "VEHICLE_NOT_AVAILABLE")
        with SessionLocal() as session:
            activas = session.scalars(
                select(Reserva).where(
                    Reserva.vehiculo_id == self.vehiculo_ids[0],
                    Reserva.estado == "activa",
                )
            ).all()
            self.assertEqual(len(activas), 1)
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[0]), "reservado")

    def test_reserva_activa_impide_duplicado_aunque_vehiculo_diga_disponible(self):
        insertar_reserva(
            self.cliente_id,
            self.vehiculo_ids[0],
            date.today() + timedelta(days=1),
        )
        with self.assertRaises(ErrorAplicacion) as contexto:
            self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        self.assertEqual(contexto.exception.estado_http, 409)
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[0]), "disponible")

    def test_cancelar_libera_vehiculo(self):
        reserva = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        cancelada = self._cancelar(reserva["id"])
        self.assertEqual(cancelada["estado"], "cancelada")
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[0]), "disponible")

    def test_cancelar_dos_veces_da_409_y_no_existente_404(self):
        reserva = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        self._cancelar(reserva["id"])
        with self.assertRaises(ErrorAplicacion) as contexto:
            self._cancelar(reserva["id"])
        self.assertEqual(contexto.exception.estado_http, 409)
        with self.assertRaises(ErrorAplicacion) as contexto:
            self._cancelar(999)
        self.assertEqual(contexto.exception.estado_http, 404)

    def test_vencimiento_libera_vehiculo_y_es_idempotente(self):
        reserva = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        self.assertEqual(servicio.procesar_vencimientos(date.today() + timedelta(days=7)), 0)
        self.assertEqual(self._estado_reserva(reserva["id"]), "activa")
        limite_superado = date.today() + timedelta(days=8)
        self.assertEqual(servicio.procesar_vencimientos(limite_superado), 1)
        self.assertEqual(self._estado_reserva(reserva["id"]), "vencida")
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[0]), "disponible")
        self.assertEqual(servicio.procesar_vencimientos(limite_superado), 0)

    def test_vencimiento_no_toca_canceladas_ni_vehiculos_vendidos(self):
        reserva = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        self._cancelar(reserva["id"])
        reserva_vendida_id = insertar_reserva(
            self.cliente_id,
            self.vehiculo_ids[3],
            date.today() - timedelta(days=1),
        )
        self.assertEqual(servicio.procesar_vencimientos(date.today()), 1)
        self.assertEqual(self._estado_reserva(reserva["id"]), "cancelada")
        self.assertEqual(self._estado_reserva(reserva_vendida_id), "vencida")
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[3]), "vendido")

    def test_vencimiento_permite_reservar_de_nuevo_el_vehiculo(self):
        vehiculo_id = self.vehiculo_ids[1]
        with SessionLocal.begin() as session:
            session.get(Vehiculo, vehiculo_id).estado = "reservado"
        vencida_id = insertar_reserva(
            self.cliente_id,
            vehiculo_id,
            date.today() - timedelta(days=1),
        )
        self.assertEqual(servicio.procesar_vencimientos(date.today()), 1)
        nueva = self._crear(entrada(self.cliente_id, vehiculo_id))
        self.assertEqual(self._estado_reserva(vencida_id), "vencida")
        self.assertEqual(self._estado_reserva(nueva["id"]), "activa")
        self.assertEqual(self._estado_vehiculo(vehiculo_id), "reservado")

    def test_error_al_cancelar_revierte_vencimientos_de_la_operacion(self):
        vehiculo_id = self.vehiculo_ids[0]
        with SessionLocal.begin() as session:
            session.get(Vehiculo, vehiculo_id).estado = "reservado"
        reserva_id = insertar_reserva(
            self.cliente_id,
            vehiculo_id,
            date.today() - timedelta(days=1),
        )
        with self.assertRaises(ErrorAplicacion) as contexto:
            self._cancelar(reserva_id)
        self.assertEqual(contexto.exception.estado_http, 409)
        self.assertEqual(self._estado_reserva(reserva_id), "activa")
        self.assertEqual(self._estado_vehiculo(vehiculo_id), "reservado")
        self.assertEqual(servicio.procesar_vencimientos(date.today()), 1)
        self.assertEqual(self._estado_reserva(reserva_id), "vencida")
        self.assertEqual(self._estado_vehiculo(vehiculo_id), "disponible")

    def test_listar_ordena_por_id_y_procesa_vencimientos(self):
        primera = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        segunda = self._crear(entrada(self.cliente_id, self.vehiculo_ids[1]))
        with SessionLocal.begin() as session:
            session.get(Reserva, primera["id"]).fecha_vencimiento = date.today() - timedelta(days=1)
        lista = servicio.listar_reservas(self.cliente_id)
        self.assertEqual(
            [reserva["id"] for reserva in lista],
            sorted((primera["id"], segunda["id"])),
        )
        estados = {reserva["id"]: reserva["estado"] for reserva in lista}
        self.assertEqual(estados[primera["id"]], "vencida")
        self.assertEqual(estados[segunda["id"]], "activa")

    def test_vehiculo_liberado_puede_reservarse_de_nuevo(self):
        primera = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        self._cancelar(primera["id"])
        nueva = self._crear(entrada(self.cliente_id, self.vehiculo_ids[0]))
        self.assertNotEqual(nueva["id"], primera["id"])
        self.assertEqual(self._estado_vehiculo(self.vehiculo_ids[0]), "reservado")


class PruebasReservasHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(base_orm_temporal())
        limpiar_base()
        with socket.socket() as conexion:
            conexion.bind(("127.0.0.1", 0))
            puerto = conexion.getsockname()[1]
        cls.url = f"http://127.0.0.1:{puerto}"
        cls.proceso = subprocess.Popen(
            [sys.executable, "-c", SEMBRADO, str(puerto)],
            cwd=PROJECT_ROOT,
            env=os.environ.copy(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
        cls.addClassCleanup(limpiar_base)
        cls.addClassCleanup(cls.detener_servidor)
        for _ in range(100):
            try:
                with urlopen(cls.url + "/health", timeout=1) as respuesta:
                    if respuesta.status == 200:
                        break
            except (URLError, TimeoutError):
                if cls.proceso.poll() is not None:
                    raise RuntimeError("El servidor de pruebas termino antes de iniciar")
                time.sleep(0.1)
        else:
            raise RuntimeError("El servidor de pruebas no inicio a tiempo")
        cls.token_cliente = iniciar_sesion_cliente(
            "ana@example.com", "contrasena-demo-segura"
        ).access_token
        from tests.soporte_personal import crear_personal_prueba

        personal_id = crear_personal_prueba()
        cls.token_personal = emitir_sesion_personal_tras_mfa(
            personal_id,
            {
                "inventario:leer",
                "inventario:escribir",
                "clientes:leer",
                "clientes:escribir",
                "reservas:escribir",
                "reservas:leer",
            },
        ).access_token
        cls.token_personal_solo_lectura = emitir_sesion_personal_tras_mfa(
            personal_id, {"reservas:leer"}
        ).access_token
        cls.token_personal_sin_reservas = emitir_sesion_personal_tras_mfa(
            personal_id, {"clientes:escribir"}
        ).access_token

    @classmethod
    def detener_servidor(cls):
        if cls.proceso.poll() is None:
            cls.proceso.terminate()
            cls.proceso.wait(timeout=10)

    def solicitar(self, metodo, ruta, cuerpo=None, *, token=None):
        contenido = json.dumps(cuerpo).encode() if cuerpo is not None else None
        requiere_personal = (
            ruta.startswith("/vehiculos")
            or (ruta == "/clientes")
            or (ruta == "/reservas/presenciales")
        )

        if token is None:
            token = self.token_personal if requiere_personal else self.token_cliente
        solicitud = Request(
            self.url + ruta,
            data=contenido,
            method=metodo,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        try:
            respuesta = urlopen(solicitud, timeout=5)
        except HTTPError as error:
            respuesta = error
        with respuesta:
            cuerpo_respuesta = respuesta.read()
            return (
                respuesta.status,
                json.loads(cuerpo_respuesta) if cuerpo_respuesta else None,
            )

    def vehiculos(self):
        status, respuesta = self.solicitar("GET", "/vehiculos")
        self.assertEqual(status, 200)
        return respuesta["items"]

    def vehiculo_id(self, estado):
        return next(v["id"] for v in self.vehiculos() if v["estado"] == estado)

    def cuerpo(self, **cambios):
        status, _clientes = self.solicitar("GET", "/clientes")
        self.assertEqual(status, 200)
        base = {
            "vehiculo_id": self.vehiculo_id("disponible"),
            "monto_reserva": 1000000,
        }
        return {**base, **cambios}

    def assertError(self, resultado, estado, codigo):
        status, cuerpo = resultado
        self.assertEqual(status, estado)
        self.assertEqual(set(cuerpo), {"error"})
        self.assertEqual(cuerpo["error"]["code"], codigo)
        self.assertIsInstance(cuerpo["error"]["details"], list)

    def test_reserva_presencial_permisos_ficha_sin_cuenta_y_reglas(self):
        status, cliente = self.solicitar(
            "POST",
            "/clientes",
            {
                "rut": "90000002-7",
                "nombre": "Cliente presencial",
                "correo": "presencial@example.com",
                "telefono": "911111111",
                "direccion": "Sucursal Centro",
            },
        )
        self.assertEqual(status, 201)
        with SessionLocal() as session:
            from app.models import Usuario

            self.assertIsNone(
                session.scalar(select(Usuario).where(Usuario.cliente_id == cliente["id"]))
            )
        datos = {**self.cuerpo(), "cliente_id": cliente["id"]}
        ruta = "/reservas/presenciales"
        for token, estado, codigo in (
            ("", 401, "AUTHENTICATION_REQUIRED"),
            (self.token_cliente, 403, "INSUFFICIENT_PERMISSIONS"),
            (self.token_personal_sin_reservas, 403, "INSUFFICIENT_PERMISSIONS"),
        ):
            with self.subTest(estado=estado, token_tipo=codigo):
                self.assertError(self.solicitar("POST", ruta, datos, token=token), estado, codigo)
        for campos in (
            {"cliente_id": 0},
            {"cliente_id": "1"},
            {"fecha_vencimiento": "2099-01-01"},
            {"estado": "activa"},
        ):
            with self.subTest(campos=campos):
                self.assertError(
                    self.solicitar("POST", ruta, {**datos, **campos}), 422, "VALIDATION_ERROR"
                )
        self.assertError(
            self.solicitar("POST", ruta, {**datos, "cliente_id": 999999}), 404, "RESOURCE_NOT_FOUND"
        )
        self.assertError(
            self.solicitar("POST", ruta, {**datos, "vehiculo_id": 999999}),
            404,
            "RESOURCE_NOT_FOUND",
        )
        self.assertError(
            self.solicitar("POST", ruta, {**datos, "monto_reserva": 499999}),
            400,
            "RESERVATION_AMOUNT_TOO_LOW",
        )
        status, reserva = self.solicitar("POST", ruta, datos)
        self.assertEqual(status, 201)
        self.assertEqual(reserva["cliente_id"], cliente["id"])
        self.assertEqual(
            date.fromisoformat(reserva["fecha_vencimiento"]),
            date.fromisoformat(reserva["fecha_reserva"]) + timedelta(days=7),
        )
        self.assertEqual(
            next(v for v in self.vehiculos() if v["id"] == datos["vehiculo_id"])["estado"],
            "reservado",
        )
        # La reserva presencial y la online comparten la exclusividad del vehiculo.
        self.assertError(
            self.solicitar(
                "POST", "/reservas", {k: v for k, v in datos.items() if k != "cliente_id"}
            ),
            409,
            "VEHICLE_NOT_AVAILABLE",
        )
        self.assertError(self.solicitar("POST", ruta, datos), 409, "VEHICLE_NOT_AVAILABLE")
        # Otro cliente no adquiere acceso a la reserva por conocer su ID.
        self.assertError(
            self.solicitar("PATCH", f"/reservas/{reserva['id']}", {"estado": "cancelada"}),
            403,
            "INSUFFICIENT_PERMISSIONS",
        )
        servicio.cancelar_reserva(reserva["id"], cliente["id"])

    def test_listado_general_exclusivo_personal_y_privacidad_cliente(self):
        ruta = "/reservas/todas"
        for token, estado, codigo in (
            ("", 401, "AUTHENTICATION_REQUIRED"),
            (self.token_cliente, 403, "INSUFFICIENT_PERMISSIONS"),
            (self.token_personal_sin_reservas, 403, "INSUFFICIENT_PERMISSIONS"),
        ):
            with self.subTest(estado=estado, codigo=codigo):
                self.assertError(self.solicitar("GET", ruta, token=token), estado, codigo)
        # Una reserva online y una presencial para otra ficha quedan en el listado general.
        status, online = self.solicitar("POST", "/reservas", self.cuerpo())
        self.assertEqual(status, 201)
        status, ficha = self.solicitar(
            "POST",
            "/clientes",
            {
                "rut": "90000003-5",
                "nombre": "Otro presencial",
                "correo": "otro.presencial@example.com",
                "telefono": "911111111",
                "direccion": "Centro",
            },
        )
        self.assertEqual(status, 201)
        status, presencial = self.solicitar(
            "POST", "/reservas/presenciales", {**self.cuerpo(), "cliente_id": ficha["id"]}
        )
        self.assertEqual(status, 201)
        status, todas = self.solicitar("GET", ruta, token=self.token_personal_solo_lectura)
        self.assertEqual(status, 200)
        ids = [r["id"] for r in todas]
        self.assertEqual(ids, sorted(ids))
        self.assertTrue({online["id"], presencial["id"]}.issubset(ids))
        status, propias = self.solicitar("GET", "/reservas")
        self.assertEqual(status, 200)
        self.assertIn(online["id"], [r["id"] for r in propias])
        self.assertNotIn(presencial["id"], [r["id"] for r in propias])
        self.assertError(
            self.solicitar("GET", "/reservas", token=self.token_personal),
            403,
            "INSUFFICIENT_PERMISSIONS",
        )
        # Leer el listado no otorga permisos para modificar reservas.
        self.assertError(
            self.solicitar(
                "PATCH",
                f"/reservas/{presencial['id']}",
                {"estado": "cancelada"},
                token=self.token_personal,
            ),
            403,
            "INSUFFICIENT_PERMISSIONS",
        )
        servicio.cancelar_reserva(online["id"], online["cliente_id"])
        servicio.cancelar_reserva(presencial["id"], presencial["cliente_id"])

    def test_flujo_completo_y_formato_de_errores(self):
        status, reservas = self.solicitar("GET", "/reservas")
        self.assertEqual(status, 200)
        vencida = next(reserva for reserva in reservas if reserva["estado"] == "vencida")
        status, detalle = self.solicitar("GET", f"/reservas/{vencida['id']}")
        self.assertEqual((status, detalle["estado"]), (200, "vencida"))

        cuerpo = self.cuerpo()
        status, creada = self.solicitar("POST", "/reservas", cuerpo)
        self.assertEqual(status, 201)
        self.assertEqual(creada["estado"], "activa")
        self.assertEqual(creada["fecha_reserva"], date.today().isoformat())
        self.assertEqual(
            creada["fecha_vencimiento"], (date.today() + timedelta(days=7)).isoformat()
        )
        self.assertEqual(creada["monto_reserva"], 1000000)
        self.assertEqual(
            self.solicitar("GET", f"/reservas/{creada['id']}")[1],
            creada,
        )

        self.assertError(
            self.solicitar("POST", "/reservas", cuerpo),
            409,
            "VEHICLE_NOT_AVAILABLE",
        )
        status, lista = self.solicitar("GET", "/reservas")
        self.assertEqual(status, 200)
        self.assertEqual([r["id"] for r in lista], sorted(r["id"] for r in lista))

        status, cancelada = self.solicitar(
            "PATCH",
            f"/reservas/{creada['id']}",
            {"estado": "cancelada"},
        )
        self.assertEqual((status, cancelada["estado"]), (200, "cancelada"))
        self.assertError(
            self.solicitar("PATCH", f"/reservas/{creada['id']}", {"estado": "cancelada"}),
            409,
            "STATE_CONFLICT",
        )
        self.assertEqual(self.solicitar("POST", "/reservas", cuerpo)[0], 201)

    def test_errores_de_negocio(self):
        self.assertError(
            self.solicitar("POST", "/reservas", self.cuerpo(cliente_id=999)),
            422,
            "VALIDATION_ERROR",
        )
        self.assertError(
            self.solicitar("POST", "/reservas", self.cuerpo(vehiculo_id=999)),
            404,
            "RESOURCE_NOT_FOUND",
        )
        self.assertError(
            self.solicitar(
                "POST",
                "/reservas",
                self.cuerpo(monto_reserva=499999),
            ),
            400,
            "RESERVATION_AMOUNT_TOO_LOW",
        )
        self.assertError(
            self.solicitar(
                "POST",
                "/reservas",
                self.cuerpo(vehiculo_id=self.vehiculo_id("vendido")),
            ),
            409,
            "VEHICLE_NOT_AVAILABLE",
        )
        self.assertError(
            self.solicitar("GET", "/reservas/999"),
            404,
            "RESOURCE_NOT_FOUND",
        )
        self.assertError(
            self.solicitar("PATCH", "/reservas/999", {"estado": "cancelada"}),
            404,
            "RESOURCE_NOT_FOUND",
        )

    def test_validaciones_422(self):
        casos = [
            self.cuerpo(monto_reserva=0),
            self.cuerpo(monto_reserva="500"),
            self.cuerpo(cliente_id=0),
            self.cuerpo(vehiculo_id="1"),
            self.cuerpo(fecha_vencimiento="manana"),
            self.cuerpo(fecha_vencimiento=(date.today() + timedelta(days=100)).isoformat()),
            self.cuerpo(precio=1),
            self.cuerpo(id=7),
            self.cuerpo(estado="activa"),
            self.cuerpo(fecha_reserva="2026-01-01"),
        ]
        sin_campo = self.cuerpo()
        del sin_campo["monto_reserva"]
        casos.append(sin_campo)
        for caso in casos:
            self.assertError(
                self.solicitar("POST", "/reservas", caso),
                422,
                "VALIDATION_ERROR",
            )
        for ruta in ("/reservas/0", "/reservas/abc"):
            self.assertError(
                self.solicitar("GET", ruta),
                422,
                "VALIDATION_ERROR",
            )
        for cuerpo in (
            {"estado": "activa"},
            {"estado": "vencida"},
            {"estado": None},
            {},
            {"estado": "cancelada", "monto_reserva": 1},
        ):
            self.assertError(
                self.solicitar("PATCH", "/reservas/999", cuerpo),
                422,
                "VALIDATION_ERROR",
            )


if __name__ == "__main__":
    unittest.main()

"""Recorrido HTTP de autenticacion, reservas, refresh y permisos."""

import json
import socket
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta
from http.cookies import SimpleCookie
from pathlib import Path
from threading import Barrier
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from tests.soporte_bd import entorno_base_temporal

RAIZ = Path(__file__).resolve().parents[1]
ORIGEN_WEB = "http://localhost:3000"


def solicitar(
    url: str,
    metodo: str,
    ruta: str,
    cuerpo: dict | None = None,
    *,
    token: str | None = None,
    origen: str | None = None,
    cookies: dict[str, str] | None = None,
    csrf: str | None = None,
):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if origen:
        headers["Origin"] = origen
    if cookies:
        headers["Cookie"] = "; ".join(f"{nombre}={valor}" for nombre, valor in cookies.items())
    if csrf:
        headers["X-CSRF-Token"] = csrf
    payload = json.dumps(cuerpo).encode() if cuerpo is not None else None
    request = Request(url + ruta, data=payload, method=metodo, headers=headers)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        body = response.read()
        return (
            response.status,
            json.loads(body) if body else None,
            response.headers,
        )


def cookies_de_respuesta(headers) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for valor in headers.get_all("Set-Cookie", []):
        parsed = SimpleCookie()
        parsed.load(valor)
        cookies.update({name: morsel.value for name, morsel in parsed.items()})
    return cookies


class PruebasAutenticacionHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entorno_temporal = entorno_base_temporal()
        cls.entorno, _ = cls.entorno_temporal.__enter__()
        cls.entorno["CONCESIONARIA_CORS_ORIGINS"] = ORIGEN_WEB
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=RAIZ,
            env=cls.entorno,
            check=True,
            capture_output=True,
            text=True,
        )
        sembrar = """
from app.db import SessionLocal
from app.models import Sucursal, Vehiculo
with SessionLocal.begin() as session:
    sucursal = Sucursal(nombre='Centro', direccion='A', ciudad='Temuco',
                        telefono='1', horario_atencion='9-18')
    session.add(sucursal)
    session.flush()
    session.add(Vehiculo(marca='Prueba', modelo='Auto', anio=2024,
        precio=1000000, kilometraje=0, transmision='manual',
        condicion='usado', estado='disponible', sucursal_id=sucursal.id))
"""
        subprocess.run(
            [sys.executable, "-c", sembrar],
            cwd=RAIZ,
            env=cls.entorno,
            check=True,
            capture_output=True,
            text=True,
        )
        with socket.socket() as connection:
            connection.bind(("127.0.0.1", 0))
            port = connection.getsockname()[1]
        cls.url = f"http://127.0.0.1:{port}"
        cls.proceso = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=RAIZ,
            env=cls.entorno,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
        cls.addClassCleanup(cls.entorno_temporal.__exit__, None, None, None)
        cls.addClassCleanup(cls.detener_servidor)
        for _ in range(100):
            try:
                status, _, _ = solicitar(cls.url, "GET", "/health")
                if status == 200:
                    break
            except (URLError, TimeoutError):
                if cls.proceso.poll() is not None:
                    raise RuntimeError("La API termino antes de iniciar")
                time.sleep(0.1)
        else:
            raise RuntimeError("La API no inicio a tiempo")

    @classmethod
    def detener_servidor(cls):
        if cls.proceso.poll() is None:
            cls.proceso.terminate()
            cls.proceso.wait(timeout=10)

    def registrar(self, rut: str, nombre: str, *, origen: str | None = None):
        return solicitar(
            self.url,
            "POST",
            "/auth/registro",
            {
                "rut": rut,
                "nombre": nombre,
                "correo": f"{rut.replace('-', '')}@example.com",
                "telefono": "1",
                "direccion": "A",
                "contrasena": "contrasena-segura-123",
            },
            origen=origen,
        )

    def test_dos_renovaciones_simultaneas_restringen_la_familia(self):
        status, registro, _ = self.registrar("300-3", "Cliente Concurrente")
        self.assertEqual(status, 201)
        refresh = registro["refresh_token"]
        barrera = Barrier(2, timeout=5)

        def renovar():
            barrera.wait()
            return solicitar(
                self.url,
                "POST",
                "/auth/refresh",
                {"refresh_token": refresh},
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            respuestas = list(pool.map(lambda _: renovar(), range(2)))

        estados = [respuesta[0] for respuesta in respuestas]
        self.assertCountEqual(estados, [200, 401])
        exitosa = next(cuerpo for status, cuerpo, _ in respuestas if status == 200)
        estado, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/refresh",
            {"refresh_token": exitosa["refresh_token"]},
        )
        self.assertEqual(estado, 401)

    def test_ciclo_de_sesion_in_process(self):
        from app import dependencies
        from app.main import app
        from app.services import autenticacion, clientes, reservas, vehiculos

        motor = create_engine(
            self.entorno["CONCESIONARIA_DATABASE_URL"],
            connect_args={"check_same_thread": False},
        )
        sesiones = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)
        self.addCleanup(motor.dispose)
        with ExitStack() as parches:
            parches.enter_context(
                patch.dict(
                    "os.environ",
                    {
                        "CONCESIONARIA_JWT_SECRET": self.entorno["CONCESIONARIA_JWT_SECRET"],
                        "CONCESIONARIA_CORS_ORIGINS": ORIGEN_WEB,
                    },
                )
            )
            for modulo in (autenticacion, clientes, reservas, vehiculos, dependencies):
                parches.enter_context(patch.object(modulo, "SessionLocal", sesiones))
            http = TestClient(app)
            respuesta = http.post(
                "/auth/registro",
                json={
                    "rut": "400-4",
                    "nombre": "Cliente Local",
                    "correo": "400@example.com",
                    "telefono": "1",
                    "direccion": "A",
                    "contrasena": "contrasena-segura-123",
                },
            )
            self.assertEqual(respuesta.status_code, 201)
            access = respuesta.json()["access_token"]
            self.assertEqual(
                http.get(
                    "/reservas",
                    headers={"Authorization": f"Bearer {access}"},
                ).status_code,
                200,
            )

            respuesta = http.post(
                "/auth/login",
                headers={"Origin": ORIGEN_WEB},
                json={"correo": "400@example.com", "contrasena": "contrasena-segura-123"},
            )
            self.assertEqual(respuesta.status_code, 200)
            access_navegador = respuesta.json()["access_token"]
            csrf = http.cookies["csrf_token"]
            self.assertEqual(
                http.post("/auth/refresh", headers={"Origin": ORIGEN_WEB}).status_code,
                403,
            )
            respuesta = http.post(
                "/auth/refresh",
                headers={"Origin": ORIGEN_WEB, "X-CSRF-Token": csrf},
            )
            self.assertEqual(respuesta.status_code, 200)
            csrf = http.cookies["csrf_token"]
            self.assertEqual(
                http.post(
                    "/auth/logout",
                    headers={"Origin": ORIGEN_WEB, "X-CSRF-Token": csrf},
                ).status_code,
                204,
            )
            self.assertEqual(
                http.get(
                    "/reservas",
                    headers={"Authorization": f"Bearer {access_navegador}"},
                ).status_code,
                401,
            )
            self.assertEqual(
                http.post(
                    "/auth/refresh",
                    headers={"Origin": ORIGEN_WEB, "X-CSRF-Token": csrf},
                ).status_code,
                401,
            )

    def test_recorrido_completo_y_revocacion(self):
        status, _, _ = solicitar(self.url, "GET", "/reservas")
        self.assertEqual(status, 401)
        status, _, _ = solicitar(
            self.url,
            "GET",
            "/reservas",
            token="eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.invalid",
        )
        self.assertEqual(status, 401)

        status, registro, _ = self.registrar("100-1", "Cliente Uno")
        self.assertEqual(status, 201)
        cliente_id = registro["cliente"]["id"]
        refresh_inicial = registro["refresh_token"]
        token_inicial = registro["access_token"]

        status, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/login",
            {"correo": "1001@example.com", "contrasena": "incorrecta"},
        )
        self.assertEqual(status, 401)
        status, login, _ = solicitar(
            self.url,
            "POST",
            "/auth/login",
            {"correo": "1001@example.com", "contrasena": "contrasena-segura-123"},
        )
        self.assertEqual(status, 200)
        access = login["access_token"]
        refresh = login["refresh_token"]

        status, _, _ = solicitar(
            self.url,
            "POST",
            "/reservas",
            {
                "vehiculo_id": 1,
                "fecha_vencimiento": (
                    datetime.now().astimezone().date() + timedelta(days=2)
                ).isoformat(),
                "monto_reserva": 100000,
                "cliente_id": 999,
            },
            token=access,
        )
        self.assertEqual(status, 422)
        status, reserva, _ = solicitar(
            self.url,
            "POST",
            "/reservas",
            {
                "vehiculo_id": 1,
                "fecha_vencimiento": (
                    datetime.now().astimezone().date() + timedelta(days=2)
                ).isoformat(),
                "monto_reserva": 100000,
            },
            token=access,
        )
        self.assertEqual(status, 201)
        self.assertEqual(reserva["cliente_id"], cliente_id)
        status, lista, _ = solicitar(self.url, "GET", "/reservas", token=access)
        self.assertEqual((status, [item["id"] for item in lista]), (200, [reserva["id"]]))

        status, otro, _ = self.registrar("200-2", "Cliente Dos")
        self.assertEqual(status, 201)
        otro_token = otro["access_token"]
        status, _, _ = solicitar(self.url, "GET", f"/reservas/{reserva['id']}", token=otro_token)
        self.assertEqual(status, 403)
        status, _, _ = solicitar(
            self.url,
            "PATCH",
            f"/reservas/{reserva['id']}",
            {"estado": "cancelada"},
            token=otro_token,
        )
        self.assertEqual(status, 403)
        status, otras_reservas, _ = solicitar(self.url, "GET", "/reservas", token=otro_token)
        self.assertEqual((status, otras_reservas), (200, []))
        status, _, _ = solicitar(
            self.url,
            "POST",
            "/reservas",
            {
                "vehiculo_id": 1,
                "fecha_vencimiento": (
                    datetime.now().astimezone().date() + timedelta(days=2)
                ).isoformat(),
                "monto_reserva": 100000,
            },
            token=otro_token,
        )
        self.assertEqual(status, 409)

        for token_catalogo in (None, access):
            status, catalogo, _ = solicitar(self.url, "GET", "/vehiculos", token=token_catalogo)
            self.assertEqual(status, 200)
            self.assertGreater(catalogo["total"], 0)
            vehiculo_id = catalogo["items"][0]["id"]
            status, detalle, _ = solicitar(
                self.url, "GET", f"/vehiculos/{vehiculo_id}", token=token_catalogo
            )
            self.assertEqual(status, 200)
            self.assertEqual(detalle["id"], vehiculo_id)
        status, _, _ = solicitar(self.url, "POST", "/vehiculos", {})
        self.assertEqual(status, 401)
        status, _, _ = solicitar(self.url, "POST", "/vehiculos", {}, token=access)
        self.assertEqual(status, 403)
        emitir_solo_lectura = """
import json
from app.services.autenticacion import emitir_sesion_personal_tras_mfa
from tests.soporte_personal import crear_personal_prueba
personal_id = crear_personal_prueba()
tokens = emitir_sesion_personal_tras_mfa(personal_id, {'inventario:leer'})
print(json.dumps({'access': tokens.access_token}))
"""
        solo_lectura = json.loads(
            subprocess.run(
                [sys.executable, "-c", emitir_solo_lectura],
                cwd=RAIZ,
                env=self.entorno,
                check=True,
                capture_output=True,
                text=True,
            ).stdout
        )["access"]
        status, _, _ = solicitar(self.url, "GET", "/vehiculos", token=solo_lectura)
        self.assertEqual(status, 200)
        status, _, _ = solicitar(
            self.url,
            "POST",
            "/vehiculos",
            {
                "marca": "Prueba",
                "modelo": "No autorizado",
                "anio": 2024,
                "precio": 1,
                "kilometraje": 0,
                "transmision": "manual",
                "condicion": "usado",
                "sucursal_id": 1,
            },
            token=solo_lectura,
        )
        self.assertEqual(status, 403)
        emitir_personal = """
import json
from app.services.autenticacion import emitir_sesion_personal_tras_mfa
from tests.soporte_personal import crear_personal_prueba
personal_id = crear_personal_prueba()
tokens = emitir_sesion_personal_tras_mfa(personal_id, {'inventario:leer', 'inventario:escribir'})
print(json.dumps({'access': tokens.access_token}))
"""
        personal = json.loads(
            subprocess.run(
                [sys.executable, "-c", emitir_personal],
                cwd=RAIZ,
                env=self.entorno,
                check=True,
                capture_output=True,
                text=True,
            ).stdout
        )["access"]
        status, _, _ = solicitar(self.url, "GET", "/vehiculos", token=personal)
        self.assertEqual(status, 200)

        status, browser_login, headers = solicitar(
            self.url,
            "POST",
            "/auth/login",
            {"correo": "1001@example.com", "contrasena": "contrasena-segura-123"},
            origen=ORIGEN_WEB,
        )
        self.assertEqual(status, 200)
        status, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/login",
            {"correo": "1001@example.com", "contrasena": "contrasena-segura-123"},
            origen="https://sitio-no-autorizado.example",
        )
        self.assertEqual(status, 403)
        self.assertNotIn("refresh_token", browser_login)
        session_cookies = cookies_de_respuesta(headers)
        self.assertEqual(set(session_cookies), {"refresh_token", "csrf_token"})
        cookies_headers = headers.get_all("Set-Cookie")
        self.assertTrue(
            any("HttpOnly" in value and "SameSite=lax" in value for value in cookies_headers)
        )
        status, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/refresh",
            origen=ORIGEN_WEB,
            cookies=session_cookies,
        )
        self.assertEqual(status, 403)
        status, browser_refresh, headers = solicitar(
            self.url,
            "POST",
            "/auth/refresh",
            origen=ORIGEN_WEB,
            cookies=session_cookies,
            csrf=session_cookies["csrf_token"],
        )
        self.assertEqual(status, 200)
        rotated_cookies = cookies_de_respuesta(headers)
        status, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/logout",
            origen=ORIGEN_WEB,
            cookies=rotated_cookies,
            csrf=rotated_cookies["csrf_token"],
        )
        self.assertEqual(status, 204)
        status, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/refresh",
            origen=ORIGEN_WEB,
            cookies=rotated_cookies,
            csrf=rotated_cookies["csrf_token"],
        )
        self.assertEqual(status, 401)

        status, refresh_nuevo, _ = solicitar(
            self.url, "POST", "/auth/refresh", {"refresh_token": refresh}
        )
        self.assertEqual(status, 200)
        status, _, _ = solicitar(self.url, "POST", "/auth/refresh", {"refresh_token": refresh})
        self.assertEqual(status, 401)
        status, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/refresh",
            {"refresh_token": refresh_nuevo["refresh_token"]},
        )
        self.assertEqual(status, 401)
        status, _, _ = solicitar(self.url, "GET", "/reservas", token=refresh_nuevo["access_token"])
        self.assertEqual(status, 401)
        verificar_familia = """
import json
import os
from sqlalchemy import select
from app.db import SessionLocal
from app.models import RefreshSession
from app.security import hash_token
with SessionLocal() as session:
    viejo = session.scalar(select(RefreshSession).where(
        RefreshSession.token_hash == hash_token(os.environ['TEST_REFRESH'])
    ))
    familia = session.scalars(select(RefreshSession).where(
        RefreshSession.family_id == viejo.family_id
    )).all()
    print(json.dumps({
        'cantidad': len(familia),
        'revocadas': sum(registro.revoked_at is not None for registro in familia),
    }))
"""
        entorno_verificacion = self.entorno.copy()
        entorno_verificacion["TEST_REFRESH"] = refresh
        familia = json.loads(
            subprocess.run(
                [sys.executable, "-c", verificar_familia],
                cwd=RAIZ,
                env=entorno_verificacion,
                check=True,
                capture_output=True,
                text=True,
            ).stdout
        )
        self.assertEqual(familia["cantidad"], 2)
        self.assertEqual(familia["revocadas"], familia["cantidad"])

        status, sesion_reset, _ = solicitar(
            self.url,
            "POST",
            "/auth/login",
            {"correo": "1001@example.com", "contrasena": "contrasena-segura-123"},
        )
        self.assertEqual(status, 200)
        resetear = f"""
from app.services.autenticacion import restablecer_contrasena_cliente
restablecer_contrasena_cliente({cliente_id}, 'nueva-contrasena-segura-123')
"""
        subprocess.run(
            [sys.executable, "-c", resetear],
            cwd=RAIZ,
            env=self.entorno,
            check=True,
            capture_output=True,
            text=True,
        )
        status, _, _ = solicitar(self.url, "GET", "/reservas", token=sesion_reset["access_token"])
        self.assertEqual(status, 401)
        status, _, _ = solicitar(
            self.url,
            "POST",
            "/auth/refresh",
            {"refresh_token": sesion_reset["refresh_token"]},
        )
        self.assertEqual(status, 401)
        status, _, _ = solicitar(self.url, "GET", "/reservas", token=token_inicial)
        self.assertEqual(status, 401)
        self.assertIsNotNone(refresh_inicial)
        self.assertNotEqual(browser_refresh["access_token"], "")


if __name__ == "__main__":
    unittest.main()

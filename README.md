# API de concesionaria

Proyecto academico de Desarrollo de Backend. La API registra sucursales,
clientes, vehiculos y reservas para consultar disponibilidad. Los datos
persisten mediante SQLAlchemy en SQLite local o PostgreSQL con Docker. Alembic prepara el esquema.

## Estado y requisitos

La API integrada tiene los 15 endpoints de negocio acordados, rutas de
autenticacion y `GET /health`.
Las cuatro entidades se guardan mediante ORM; los campos, estados y errores
estan en [CONTRATO.md](CONTRATO.md).

## Instalacion y configuracion en PowerShell

Desde la raiz del repositorio, con Python 3.10 o posterior:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

API y Alembic usan por defecto `sqlite:///./concesionaria.db`. Para iniciar
normalmente, incluso si ya hay datos, desactiva primero la carga demo. Si
quieres otra base, cambia la URL **antes** de migrar e iniciar:

```powershell
$env:CONCESIONARIA_DATABASE_URL = "sqlite:///./concesionaria.db"
$env:CONCESIONARIA_JWT_SECRET = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
Remove-Item Env:CONCESIONARIA_DATOS_DEMO -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`.env.example` muestra la variable sin secretos; la aplicacion no carga
archivos `.env` automaticamente. `CONCESIONARIA_JWT_SECRET` debe ser estable
entre reinicios y tener al menos 32 bytes. `CONCESIONARIA_CORS_ORIGINS` es una
lista separada por comas de origenes exactos, sin comodines. Importar `app.main` no crea tablas. Para
preparar una copia limpia, ejecuta siempre `alembic upgrade head` antes de
iniciar. La revision nueva actualiza tambien una base de la revision anterior
sin borrar registros.

En otra ventana, `Invoke-RestMethod http://127.0.0.1:8000/health` responde
`{"estado":"ok"}`. Swagger esta en <http://127.0.0.1:8000/docs> y el JSON
OpenAPI en <http://127.0.0.1:8000/openapi.json>.

## Datos iniciales opcionales

Para practicar con ejemplos sin alterar `concesionaria.db`, detiene Uvicorn y
crea una SQLite temporal nueva. Ejecuta todo en la misma terminal PowerShell:

```powershell
$rutaDemo = Join-Path $env:TEMP ("concesionaria-demo-" + [guid]::NewGuid().ToString("N") + ".db")
$env:CONCESIONARIA_DATABASE_URL = "sqlite:///$($rutaDemo.Replace('\', '/'))"
.\.venv\Scripts\python.exe -m alembic upgrade head
$env:CONCESIONARIA_DATOS_DEMO = "1"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Se crean dos sucursales, dos clientes, once vehiculos y dos reservas. Una
reserva esta cancelada y otra activa. La carga exige una base completamente
vacia y no borra datos. Si `CONCESIONARIA_DATOS_DEMO` queda en `1`, un segundo
inicio sobre esa misma base falla porque los ejemplos ya existen. Para
comprobar persistencia, detiene Uvicorn, quita la variable y vuelve a iniciarlo
sin cambiar `CONCESIONARIA_DATABASE_URL`:

```powershell
Remove-Item Env:CONCESIONARIA_DATOS_DEMO
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Los ejemplos cumplen el minimo de dos registros por entidad y no sustituyen
las fixtures de pruebas.

## Endpoints

| Modulo | Rutas | Responsable |
| --- | --- | --- |
| Vehiculos | `POST /vehiculos`, `GET /vehiculos`, `GET /vehiculos/{id}`, `PATCH /vehiculos/{id}`, `DELETE /vehiculos/{id}` | Piero |
| Sucursales | `POST /sucursales`, `GET /sucursales`, `GET /sucursales/{id}` | Gabriel |
| Clientes | `POST /clientes`, `GET /clientes`, `GET /clientes/{id}` | Gabriel |
| Reservas | `POST /reservas`, `GET /reservas`, `GET /reservas/{id}`, `PATCH /reservas/{id}` | Roberto |

`GET /health` no cuenta como endpoint de negocio. `POST` responde 201;
consultas y `PATCH`, 200; `DELETE /vehiculos/{id}` y `/auth/logout`, 204 sin cuerpo. Los
errores controlados siguen
`{"error":{"code":"...","message":"...","details":[]}}`: 400 para
reglas, 401 para identidad ausente/invalida, 403 para permisos/origen/CSRF
insuficientes, 404 para ausentes, 409 para conflictos y 422 para datos invalidos.

La autenticacion esta en `POST /auth/registro`, `/auth/login`, `/auth/refresh`
y `/auth/logout`. El access JWT dura cinco minutos; el refresh opaco rota y
se guarda solo como hash. Las reservas exigen `Authorization: Bearer ...`;
su cliente se toma del token, nunca del cuerpo. Para navegador, configura los
origenes exactos y usa las cookies HttpOnly/SameSite=Lax y la proteccion CSRF
descritas en [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md).
La app debe ejecutarse tras aplicar `alembic upgrade head`.

`GET /vehiculos` filtra por `marca`, `estado`, `sucursal_id`, `precio_min` y
`precio_max`; ordena por `precio`, `anio` o `kilometraje`; y pagina con
`pagina` y `limite`. El total se calcula despues de filtrar y antes de
paginar. Con la base demo nueva, esta consulta devuelve el vehiculo 1,
`total=1` y `total_paginas=1`:

```http
GET /vehiculos?marca=toyota&estado=disponible&sucursal_id=1&ordenar_por=precio&direccion=desc&pagina=1&limite=1
```

Para CRUD y errores manuales, sigue las 33 solicitudes de
[tests_manual/vehiculos.http](tests_manual/vehiculos.http) sobre la SQLite de
prueba nueva indicada en ese archivo.

## Capas y persistencia

Una solicitud de vehiculos recorre `app/routers/vehiculos.py` (HTTP),
`app/schemas/vehiculo.py` (DTO), `app/services/vehiculos.py` (reglas),
`app/repositories/vehiculos.py` (consultas ORM) y `app/models.py` con
`app/db.py` (persistencia). `_registro` en el servicio convierte el modelo
ORM a respuesta. `app/domain/vehiculo.py` define valores permitidos.
Reservas guarda la reserva y el estado del vehiculo en una transaccion propia.

Los servicios de clientes y sucursales delegan sus consultas ORM a sus
repositorios. Vehiculos llama a `procesar_vencimientos_en_sesion(session)`
antes de consultar o modificar disponibilidad; el vencimiento y la operacion
comparten la transaccion, de modo que un error revierte ambos cambios.

Las relaciones son sucursal 1:N vehiculos, cliente 1:N reservas y vehiculo
1:N reservas historicas. SQLite comprueba claves foraneas por conexion. La
nueva migracion impide reutilizar IDs eliminados desde que se aplica; una
base antigua no conserva informacion sobre IDs borrados antes de migrarla.

## Pruebas y evidencias

Las pruebas preparan SQLite temporal, aplican Alembic, crean fixtures ORM y
pasan la misma URL a sus procesos HTTP. Para ejecutar la suite completa:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Cubren CRUD, validaciones, reglas, filtros, orden, paginacion, vencimientos,
claves foraneas, migracion, no reutilizacion de IDs y persistencia tras
reiniciar Uvicorn. `limpiar_base()` se usa solo sobre bases temporales de
prueba; no lo ejecutes sobre `concesionaria.db` ni sobre una API en uso.
El recorrido HTTP de autenticacion y permisos se ejecuta con
`.\.venv\Scripts\python.exe -m unittest tests.test_autenticacion_http -v`.
Los diagramas estan en [docs/diagramas.md](docs/diagramas.md) y los casos
reproducibles en [docs/evidencias-pruebas.md](docs/evidencias-pruebas.md).
El servicio interno TOTP para el personal y su integración pendiente se
describen en [docs/totp.md](docs/totp.md).
La presentacion del proyecto es el 2 de noviembre de 2026 a las 10:05.

## Docker y PostgreSQL

Desde la raíz, con Docker Compose y una copia limpia, copia `.env.example` a `.env`. Asigna a `POSTGRES_PASSWORD` una clave hexadecimal generada para este entorno. Puedes generarla con `python -c "import secrets; print(secrets.token_hex(32))"`. Conserva el archivo local. Para probar el segundo factor configura también la clave Fernet indicada en [docs/totp.md](docs/totp.md).
Configura además `CONCESIONARIA_JWT_SECRET` con al menos 32 bytes aleatorios
estables entre recreaciones. Compose valida su presencia antes de arrancar;
si se usa un navegador, define `CONCESIONARIA_CORS_ORIGINS` con sus orígenes
exactos y separados por comas.

```powershell
docker compose build api
docker compose up -d --wait
docker compose ps -a
docker compose logs migrar api
Invoke-RestMethod http://127.0.0.1:8000/health
```

Compose levanta PostgreSQL 17, espera su disponibilidad, ejecuta Alembic y arranca la API. Construye la conexión interna con el host `db`, el usuario y la base `concesionaria` y la contraseña de Compose. El puerto interno de la API es 8000. Puedes cambiar los puertos locales con `API_PORT` y `VISOR_PORT`. Adminer escucha en <http://127.0.0.1:8080> con el sistema PostgreSQL y servidor `db`. Los dos puertos publicados quedan ligados al equipo local.
Las variables de sesión y CORS se inyectan tanto en el servicio migrador
como en la API.

En una base de demostración vacía, ejecuta una vez `docker compose exec api python -m app.datos_demo`. Para verificar persistencia:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/vehiculos/1
docker compose up -d --no-deps --force-recreate --wait api
Invoke-RestMethod http://127.0.0.1:8000/vehiculos/1
docker compose down
```

El volumen `datos` conserva la base al detener Compose. Al actualizar, reconstruye la imagen y ejecuta `docker compose up -d --wait` para aplicar la migración antes de atender solicitudes. Las versiones de los paquetes de la imagen Linux y CI están en `requirements-linux.lock`.

## Verificación antes de integrar

Para reproducir la medición de CI, usa Linux con Python 3.13 y un entorno virtual activo. En Windows puedes ejecutar la suite con unittest; la terminación de servidores hijos puede reducir la cobertura que registra ese sistema.

```text
python -m pip install -c requirements-linux.lock -r requirements-dev.txt
ruff check app alembic tests
ruff format --check app alembic tests
python -m coverage erase
python -m coverage run -m unittest discover -s tests -v
python -m coverage combine
python -m coverage report
python -m coverage xml
```

El workflow `verificar.yml` ejecuta los controles en PR y en main. Mide las líneas de `app`, incluidos los subprocesos instrumentados, exige un 85 % y guarda `coverage.xml`. En un entorno limpio también construye la imagen, migra PostgreSQL, carga datos ficticios y compara el mismo vehículo antes y después de recrear la API. Los E2E de autenticación, recuperación y permisos se incorporarán al integrar cuentas y sesiones.

## Preparación de Kubero UCT

Tras autorizar la publicación, identifica la imagen validada en GHCR por el SHA del commit y registra su digest. En el entorno Production asignado, crea la aplicación desde esa revisión, configura HTTPS y el puerto interno 8000. Conecta el complemento PostgreSQL mediante el secreto `CONCESIONARIA_DATABASE_URL` con esquema `postgresql+psycopg://`; toma del panel el host interno, usuario y base. Configura la clave TOTP y los secretos de los módulos integrados en el entorno.

Ejecuta `python -m alembic upgrade head` con la imagen de la revisión antes de promoverla. Comprueba `/health`, una consulta al catálogo y la persistencia tras reiniciar. Registra URL, revisión y ejecución de Actions. Para revertir, verifica primero que el esquema activo sea compatible con la imagen previa; si requiere recuperar datos, prepara y comprueba el respaldo antes de cambiar de versión. La promoción institucional y la publicación en GHCR requieren autorización del equipo.

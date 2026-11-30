# API de concesionaria

Proyecto académico de Desarrollo de Backend — Universidad Católica de Temuco.

API REST para la gestión de clientes, sucursales, vehículos y reservas de una concesionaria, desarrollada con FastAPI, SQLAlchemy y Alembic.

El sistema incorpora persistencia relacional, autenticación mediante JWT, autorización por roles y permisos, recuperación segura de contraseñas, gestión de sesiones y pruebas automatizadas.

## Estado del proyecto

La version final usa 17 operaciones de negocio y conserva cuatro entidades
principales. La evidencia de CI del PR #22 corresponde a 320 pruebas aprobadas y
93,11 % de cobertura. Los resultados por nivel que aparecen mas abajo son
mediciones historicas, no el conteo de la version final. La nueva verificacion de
Swagger se acredita en el PR de cierre y su workflow.

- [CI de recuperacion para ambos perfiles](https://github.com/PieroSotoUCT/backend-2026-concesionaria-api/actions/runs/46397196430).
- [Publicacion de imagen de esa revision](https://github.com/PieroSotoUCT/backend-2026-concesionaria-api/actions/runs/46398073585).
- URL institucional: https://concesionaria.inf.uct.cl/docs.


## Integrantes y responsabilidades

| Integrante       | Responsabilidades                                                                                                                      |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Piero Soto       | Base compartida, vehículos, inventario, TOTP, contenedores, CI/CD y despliegue.                                                        |
| Gabriel Rivas    | Clientes, sucursales, identidad de usuario, credenciales, registro, autorización, recuperación de contraseña y documentación asociada. |
| Roberto Gonzalez | Reservas, JWT de acceso, renovación y revocación de sesiones, cierre de sesión y autorización de reservas.                             |

La distribución de responsabilidades y los avances históricos se encuentran en [PROGRESO.md](PROGRESO.md).

## Tecnologías

- Python 3.13 como versión de referencia para desarrollo y CI.
- FastAPI y Uvicorn para la API REST.
- Pydantic para DTO y validación de datos.
- SQLAlchemy para persistencia mediante ORM.
- Alembic para migraciones versionadas.
- SQLite para desarrollo y pruebas locales.
- PostgreSQL 17 para persistencia en contenedores.
- Argon2id para almacenamiento seguro de contraseñas.
- PyJWT para emisión y validación de tokens.
- PyOTP y Fernet para el servicio de segundo factor TOTP.
- SMTP con TLS para recuperación de contraseñas.
- Mailpit para pruebas de correo reales en entornos aislados.
- unittest, Coverage y Ruff para calidad del código.
- Docker y Docker Compose para ejecución reproducible.
- GitHub Actions para verificación automatizada.

## Arquitectura

La aplicación separa las responsabilidades en capas:

```mermaid
flowchart TD
    A[Cliente HTTP] --> B[FastAPI / Routers]
    B --> C[DTO / Schemas]
    B --> D[Autenticación y permisos]
    C --> E[Servicios]
    D --> E
    E --> F[Repositorios]
    F --> G[SQLAlchemy ORM]
    G --> H[(SQLite / PostgreSQL)]
    E --> I[Servicio SMTP]
```

| Componente            | Responsabilidad                                    |
| --------------------- | -------------------------------------------------- |
| `app/routers/`        | Rutas HTTP y códigos de respuesta.                 |
| `app/schemas/`        | DTO, validaciones y contratos de entrada y salida. |
| `app/services/`       | Reglas de negocio, seguridad y transacciones.      |
| `app/repositories/`   | Consultas y operaciones de persistencia.           |
| `app/domain/`         | Entidades y valores del dominio.                   |
| `app/models.py`       | Modelos y relaciones ORM.                          |
| `app/db.py`           | Motor y sesiones de base de datos.                 |
| `app/security.py`     | Hashing de contraseñas y operaciones JWT.          |
| `app/dependencies.py` | Identidad autenticada y autorización.              |
| `app/errores.py`      | Errores controlados de la aplicación.              |
| `alembic/`            | Migraciones de base de datos.                      |
| `tests/`              | Pruebas automatizadas.                             |
| `tests_manual/`       | Solicitudes HTTP de demostración.                  |
| `docs/`               | Documentación técnica y evidencias.                |

Los servicios administran las transacciones. Los repositorios reciben la sesión ORM correspondiente y no confirman transacciones de manera independiente.

Esto permite que operaciones relacionadas se confirmen juntas o se reviertan completamente cuando ocurre un error.

Por ejemplo:

- Crear una reserva y actualizar el estado del vehículo.
- Calcular su vigencia de siete días y exigir un monto mínimo de $500.000 para vehículos menores a $15.000.000 o $1.000.000 desde ese precio.
- Procesar vencimientos y modificar la disponibilidad.
- Registrar un cliente, su usuario y su sesión.
- Restablecer una contraseña, consumir el token y revocar sesiones.

## Instalación local

### Requisitos

- Git.
- Python 3.13.
- Docker con Docker Compose para las pruebas E2E de recuperación y
  la ejecución con PostgreSQL.
- OpenSSL disponible desde la terminal para las pruebas SMTP con TLS.

La aplicación puede ejecutarse localmente con SQLite sin levantar PostgreSQL ni Mailpit. El conjunto completo de pruebas E2E requiere Docker.

### Clonar el repositorio

```bash
git clone https://github.com/PieroSotoUCT/backend-2026-concesionaria-api.git
cd backend-2026-concesionaria-api
```

Para reproducir una revisión específica, utilizar la rama o el commit correspondiente antes de instalar las dependencias.

### macOS y Linux

Desde la raíz del repositorio:

```bash
python3.13 -m venv .venv
source .venv/bin/activate

python -m pip install -r requirements.txt
```

Para instalar también las herramientas de desarrollo:

```bash
python -m pip install \
  -c requirements-linux.lock \
  -r requirements-dev.txt
```

El archivo de restricciones corresponde al entorno Linux de CI. La instalación con estas restricciones también fue validada localmente en macOS con Python 3.13.

### Windows — PowerShell

```powershell
py -3.13 -m venv .venv

.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

Si la política de ejecución impide activar el entorno virtual, se puede utilizar directamente su intérprete:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Los comandos siguientes suponen que el entorno virtual está activo.

## Configuración

La aplicación y Alembic utilizan las variables de entorno del proceso.

El archivo `.env.example` contiene una referencia de configuración sin secretos reales. La aplicación no carga automáticamente archivos `.env`.

Docker Compose sí utiliza su archivo `.env` para la configuración del entorno de contenedores.

### Variables de entorno

| Variable                      | Propósito                                         |
| ----------------------------- | ------------------------------------------------- |
| `CONCESIONARIA_DATABASE_URL`  | URL de conexión a la base de datos.               |
| `CONCESIONARIA_JWT_SECRET`    | Secreto utilizado para firmar y validar JWT.      |
| `CONCESIONARIA_CORS_ORIGINS`  | Orígenes exactos permitidos, separados por comas. |
| `CONCESIONARIA_TOTP_KEY`      | Clave Fernet independiente para secretos TOTP.    |
| `CONCESIONARIA_DATOS_DEMO`    | Activación opcional de datos ficticios.           |
| `CONCESIONARIA_SMTP_HOST`     | Servidor SMTP.                                    |
| `CONCESIONARIA_SMTP_PORT`     | Puerto SMTP.                                      |
| `CONCESIONARIA_SMTP_FROM`     | Dirección remitente.                              |
| `CONCESIONARIA_SMTP_USER`     | Usuario SMTP, cuando corresponda.                 |
| `CONCESIONARIA_SMTP_PASSWORD` | Contraseña SMTP, cuando corresponda.              |
| `CONCESIONARIA_SMTP_SECURITY` | Transporte `starttls` o `ssl`.                    |
| `POSTGRES_PASSWORD`           | Contraseña de PostgreSQL en Compose.              |
| `API_PORT`                    | Puerto local publicado por la API.                |
| `VISOR_PORT`                  | Puerto local publicado por Adminer.               |

El secreto JWT debe tener al menos 32 bytes y mantenerse estable entre reinicios y réplicas de una misma instalación.

No se deben almacenar secretos, contraseñas, tokens, certificados privados ni archivos `.env` reales en Git.

### Configuración local en macOS y Linux

```bash
export CONCESIONARIA_DATABASE_URL="sqlite:///./concesionaria.db"

export CONCESIONARIA_JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"

unset CONCESIONARIA_DATOS_DEMO
```

### Configuración local en PowerShell

```powershell
$env:CONCESIONARIA_DATABASE_URL = "sqlite:///./concesionaria.db"

$env:CONCESIONARIA_JWT_SECRET = & python -c "import secrets; print(secrets.token_urlsafe(32))"

Remove-Item Env:CONCESIONARIA_DATOS_DEMO -ErrorAction SilentlyContinue
```

La generación del secreto anterior es apropiada para preparar un entorno local nuevo. Para conservar sesiones entre reinicios, reutilizar el secreto de ese entorno mediante un mecanismo seguro.

No generar un secreto diferente en cada inicio de producción.

## Migraciones y ejecución

Antes de iniciar la API, preparar el esquema:

```bash
python -m alembic upgrade head
python -m alembic current
python -m alembic check
```

Importar `app.main` no crea automáticamente las tablas.

Las migraciones permiten preparar una base nueva o actualizar una instalación existente. Antes de migrar una base con información real, realizar un respaldo y verificar la compatibilidad de la revisión.

Iniciar Uvicorn:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Comprobar disponibilidad

macOS y Linux:

```bash
curl -fsS http://127.0.0.1:8000/health
```

PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Respuesta esperada:

```json
{
  "estado": "ok"
}
```

Documentación interactiva:

- Swagger UI: <http://127.0.0.1:8000/docs>
- OpenAPI JSON: <http://127.0.0.1:8000/openapi.json>
- ReDoc: <http://127.0.0.1:8000/redoc>

## Datos iniciales opcionales

Los datos demo permiten practicar las operaciones de negocio sin utilizar información real.

El seeder crea:

| Entidad    | Registros |
| ---------- | --------: |
| Sucursales |         2 |
| Clientes   |         2 |
| Vehículos  |        11 |
| Reservas   |         2 |

Una reserva se encuentra cancelada y otra activa.

La carga exige que las tablas de negocio estén vacías y no elimina registros existentes.

Los clientes comerciales de demostración no deben confundirse con usuarios que poseen credenciales de autenticación.

### Base de demostración en macOS y Linux

Detener previamente Uvicorn.

```bash
DEMO_DIR="$(mktemp -d)"

export CONCESIONARIA_DATABASE_URL="sqlite:///$DEMO_DIR/concesionaria-demo.db"

python -m alembic upgrade head

python -m app.datos_demo

unset CONCESIONARIA_DATOS_DEMO

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Base de demostración en PowerShell

```powershell
$rutaDemo = Join-Path $env:TEMP ("concesionaria-demo-" + [guid]::NewGuid().ToString("N") + ".db")

$env:CONCESIONARIA_DATABASE_URL = "sqlite:///$($rutaDemo.Replace('\', '/'))"

python -m alembic upgrade head

python -m app.datos_demo

Remove-Item Env:CONCESIONARIA_DATOS_DEMO -ErrorAction SilentlyContinue

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

También se puede ejecutar la carga inicial mediante `CONCESIONARIA_DATOS_DEMO=1` al iniciar la API.

Si esta variable permanece activa después de cargar los datos, un segundo inicio sobre la misma base falla porque los ejemplos ya existen.

Para verificar persistencia, detener y reiniciar Uvicorn conservando la URL de la base y desactivando la carga demo.

Los datos de demostración no sustituyen las fixtures de testing.

## Modelo de datos y persistencia

Consultar [docs/diagramas.md](docs/diagramas.md) para la especificación y las evidencias correspondientes.

## Endpoints de negocio

Consultar [CONTRATO.md](CONTRATO.md) para la especificación y las evidencias correspondientes.

## Autenticación y autorización

Consultar [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## Recuperación segura de contraseña

Consultar [docs/recuperacion-contrasena.md](docs/recuperacion-contrasena.md) para la especificación y las evidencias correspondientes.

## Respuestas y errores

Consultar [CONTRATO.md](CONTRATO.md) para la especificación y las evidencias correspondientes.

## Testing automatizado

Las pruebas se ejecutan con unittest y se clasifican en tres niveles:

| Nivel       | Características                                                                 | Pruebas |
| ----------- | ------------------------------------------------------------------------------- | ------: |
| Unitarias   | Componentes aislados, hashing, JWT y transporte SMTP simulado.                  |      66 |
| Integración | Servicios, repositorios, ORM, migraciones y TestClient.                         |     205 |
| E2E         | Servidores HTTP reales, procesos independientes y SMTP real cuando corresponde. |      23 |
| **Total**   |                                                                                 | **294** |

Las pruebas utilizan bases de datos temporales y datos ficticios.

Los módulos más recientes aplican migraciones reales de Alembic. Algunos módulos históricos utilizan la creación de esquema mediante SQLAlchemy.

No ejecutar `limpiar_base()` sobre la base de desarrollo habitual ni sobre una instalación con información real.

### Preparación

Activar el entorno virtual e instalar las dependencias de desarrollo.

```bash
python -m pip install -c requirements-linux.lock -r requirements-dev.txt
```

Para las pruebas E2E de recuperación, comprobar también:

```bash
docker info
openssl version
```

Docker debe estar en funcionamiento.

Las pruebas SMTP automatizadas utilizan una imagen Mailpit fijada por digest, puertos dinámicos locales y certificados TLS temporales.

No requieren un contenedor Mailpit iniciado manualmente.

### Pruebas unitarias

```bash
python -m unittest -v tests.test_correo tests.test_password_reset_jwt tests.test_passwords tests.test_security tests.test_openapi
```

Resultado local verificado:

```text
51 pruebas unitarias originales: OK (0.531s, medición anterior).
15 pruebas de contrato OpenAPI: OK (0.028s, medición posterior).
Total del nivel: 66; sin medición conjunta independiente.
```

### Pruebas de integración

Comando para macOS y Linux:

```bash
python -m unittest -v \
  tests.test_autenticacion_http.PruebasAutenticacionHTTP.test_ciclo_de_sesion_in_process \
  tests.test_autorizacion \
  tests.test_base_piero.PruebasBasePiero.test_migracion_de_base_existente_conserva_datos_e_ids \
  tests.test_clientes \
  tests.test_credenciales_migracion \
  tests.test_orm_integracion \
  tests.test_password_reset_http \
  tests.test_password_reset_orm \
  tests.test_password_reset_repository \
  tests.test_password_reset_service \
  tests.test_rate_limit \
  tests.test_rate_limit_http \
  tests.test_reservas.PruebasServicioReservas \
  tests.test_seguridad_respuestas_auth \
  tests.test_sucursales \
  tests.test_totp \
  tests.test_usuarios_autenticacion \
  tests.test_usuarios_orm \
  tests.test_vehiculos.PruebasReglasConORM \
  tests.test_vehiculos_orm.PruebasVehiculosORM.test_error_vehiculo_revierte_vencimiento
```

En PowerShell, ejecutar los mismos argumentos en una sola línea o sustituir los caracteres de continuación por acentos graves.

```text
Ran 205 tests in 48.497s

OK
```

### Pruebas End-to-End

```bash
python -m unittest -v \
  tests.test_autenticacion_http.PruebasAutenticacionHTTP.test_dos_renovaciones_simultaneas_restringen_la_familia \
  tests.test_autenticacion_http.PruebasAutenticacionHTTP.test_recorrido_completo_y_revocacion \
  tests.test_autorizacion_e2e \
  tests.test_base_piero.PruebasBasePiero.test_migracion_integridad_y_http \
  tests.test_password_reset_e2e \
  tests.test_reservas.PruebasReservasHTTP \
  tests.test_vehiculos.PruebasVehiculosHTTP \
  tests.test_vehiculos_orm.PruebasVehiculosORM.test_crud_consulta_reglas_y_vencimiento
```

```text
Ran 23 tests in 13.269s

OK
```

### Suite completa

```bash
python -m unittest discover -s tests -v
```

Resultado esperado para la revisión documentada:

```text
Ran 294 tests

OK
```

Los tiempos de ejecución dependen del equipo y del entorno.

### Escenarios críticos

Las pruebas comprueban, entre otros comportamientos:

- Registro e inicio de sesión.
- Contraseñas correctas e incorrectas.
- Bloqueo temporal por intentos fallidos.
- JWT alterados, expirados o de propósito incorrecto.
- Autorización mediante roles y permisos.
- Respuestas HTTP 401 y 403.
- Rotación y reutilización de refresh tokens.
- Cierre de sesión y revocación.
- Recuperación mediante correo SMTP real.
- Rechazo de tokens de recuperación reutilizados.
- Invalidación de contraseñas y sesiones anteriores.
- Transacciones y rollback.
- Concurrencia y restricciones de unicidad.
- CRUD, filtros, orden y paginación.
- Persistencia tras reiniciar procesos.
- Migraciones y relaciones ORM.

## Cobertura y calidad

Ejecutar:

```bash
python -m ruff check .
python -m ruff format --check .

python -m coverage erase
python -m coverage run -m unittest discover -s tests -v
python -m coverage combine
python -m coverage report
python -m coverage xml
python -m coverage html
```

Resultados locales de referencia:

| Indicador               | Resultado |
| ----------------------- | --------: |
| Sentencias medidas      |      1703 |
| Sentencias cubiertas    |      1574 |
| Sentencias no cubiertas |       129 |
| Cobertura global        |   92,43 % |
| Umbral mínimo           |      85 % |
| Pruebas aprobadas       |       294 |
| Errores de Ruff         |         0 |

Coverage mide las sentencias del código de aplicación e incluye los subprocesos instrumentados.

La cobertura obtenida supera el umbral exigido en 7,43 puntos porcentuales.

Para reproducir la medición de CI se recomienda Linux con Python 3.13. En Windows, la terminación de procesos hijos puede afectar la cobertura registrada.

Los informes generados son:

- `coverage.xml`.
- `htmlcov/index.html`.

Estos informes pueden utilizarse como evidencia local sin incorporar archivos temporales o secretos al repositorio.

## Docker y PostgreSQL

Docker Compose permite ejecutar:

- API FastAPI.
- PostgreSQL 17.
- Servicio de migraciones Alembic.
- Adminer como visor de base de datos.

### Preparar configuración

macOS y Linux:

```bash
cp .env.example .env
```

PowerShell:

```powershell
Copy-Item .env.example .env
```

Completar localmente `POSTGRES_PASSWORD` y `CONCESIONARIA_JWT_SECRET` con valores aleatorios independientes.

Una clave hexadecimal se puede generar mediante:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Si se utiliza TOTP, configurar también una clave Fernet independiente:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

No publicar los valores generados.

### Construcción y ejecución

```bash
docker compose build api
docker compose up -d --wait
docker compose ps -a
docker compose logs migrar api
```

Comprobar disponibilidad:

```bash
curl -fsS http://127.0.0.1:8000/health
```

Compose espera la disponibilidad de PostgreSQL, ejecuta Alembic y posteriormente inicia la API.

La conexión interna utiliza el host `db`, el usuario y la base `concesionaria`, y la contraseña configurada.

El puerto interno de la API es 8000.

Los puertos locales pueden configurarse mediante `API_PORT` y `VISOR_PORT`.

Adminer está disponible por defecto en:

<http://127.0.0.1:8080>

Utilizar el sistema PostgreSQL y el servidor `db`.

Los puertos publicados permanecen ligados al equipo local.

### Comprobar persistencia

Sobre una base de demostración vacía:

```bash
docker compose exec api python -m app.datos_demo
```

Consultar una sucursal pública antes de recrear la API:

```bash
curl -fsS http://127.0.0.1:8000/sucursales/1
```

Recrear únicamente el contenedor de la API:

```bash
docker compose up -d --no-deps --force-recreate --wait api
```

Consultar nuevamente la misma sucursal:

```bash
curl -fsS http://127.0.0.1:8000/sucursales/1
```

El registro debe conservar sus datos e identificador.

El listado y el detalle de vehículos son públicos. La comprobación de persistencia puede consultar el mismo vehículo sin sesión antes y después de recrear la API. Crear, modificar y eliminar vehículos requiere personal con permiso inventario:escribir y MFA.

Verificar el esquema:

```bash
docker compose exec api python -m alembic check
```

Detener los servicios:

```bash
docker compose down
```

El volumen `datos` conserva la información al detener Compose.

No utilizar `docker compose down --volumes` sobre una instalación cuya información deba conservarse.

### Validación adicional en PostgreSQL

La implementación de identidad y recuperación fue comprobada en una instancia temporal de PostgreSQL 17.12.

Se verificaron:

- Aplicación de las nueve migraciones.
- Consistencia entre el esquema y los modelos ORM.
- Registro y almacenamiento Argon2id.
- Creación de sesiones independientes.
- Recuperación y revocación de sesiones.
- Consumo concurrente de tokens de recuperación.
- Límites concurrentes de solicitudes.
- Rollback ante fallos de revocación.

Estas comprobaciones complementan la suite automatizada, que utiliza principalmente SQLite temporal.

No representan todavía una validación del despliegue institucional.

## Integración continua

El workflow `.github/workflows/verificar.yml` está configurado para ejecutarse en Pull Requests y cambios de `main`.

Incluye:

1. Preparación de Python 3.13.
2. Instalación de dependencias restringidas.
3. Análisis estático mediante Ruff.
4. Comprobación de formato.
5. Ejecución de pruebas automatizadas.
6. Medición y publicación de cobertura.
7. Construcción de la imagen Docker.
8. Migración de PostgreSQL.
9. Comprobación de persistencia tras recrear la API.

La cobertura mínima configurada es del 85 %.

### Estado de integración

La suite local de la revisión documentada se encuentra aprobada.

La integracion y publicacion de main estan verificadas en los workflows enlazados al inicio. Cada cambio posterior debe acreditar su propio CI y etiqueta.

El paso de persistencia consulta `/vehiculos/1` sin autenticación, de acuerdo con el catálogo público. El resultado remoto se comprueba en GitHub Actions.

Después de aprobar el trabajo `verificar`, el trabajo `publicar` construye y publica la imagen en GHCR únicamente desde `main` (por push o ejecución manual). Los Pull Requests ejecutan las comprobaciones sin publicar imágenes. La publicación utiliza `GITHUB_TOKEN` con permiso `packages: write` limitado a ese trabajo; no requiere agregar un token personal.

La imagen se identifica como `ghcr.io/pierosotouct/backend-2026-concesionaria-api:sha-<SHA_COMPLETO>`. El resumen de la ejecución incluye su referencia por digest, que debe copiarse a Kubero para desplegar una revisión exacta. La publicación efectiva se confirma cuando ese trabajo finaliza correctamente. Antes del despliegue, comprueba que Kubero pueda descargar el paquete: su visibilidad y acceso se administran en GitHub Packages.

## Preparación de Kubero UCT

El despliegue institucional debe utilizar una imagen validada y una revisión identificable.

Procedimiento previsto:

1. Identificar la imagen validada en GHCR.
2. Registrar el SHA del commit y el digest de la imagen.
3. Configurar la aplicación en el entorno institucional asignado.
4. Configurar HTTPS y el puerto interno 8000.
5. Conectar PostgreSQL mediante `CONCESIONARIA_DATABASE_URL`.
6. Inyectar los secretos JWT, TOTP y SMTP correspondientes.
7. Configurar los orígenes CORS y los proxies confiables.
8. Ejecutar las migraciones antes de promover la revisión.
9. Comprobar `/health`, autorización y persistencia.
10. Registrar la URL, revisión, logs y ejecución de CI.

La URL de PostgreSQL debe utilizar el esquema `postgresql+psycopg://` y los datos de conexión proporcionados por el entorno institucional.

Los servicios SMTP de pruebas no deben quedar expuestos públicamente.

Antes de revertir una versión, verificar que el esquema activo sea compatible con la imagen anterior. Cuando corresponda, preparar y comprobar los respaldos antes de modificar el esquema.

El despliegue, la publicación definitiva de la imagen y el procedimiento de rollback institucional están pendientes de evidencia.

## Documentación complementaria

| Documento                                                  | Contenido                               |
| ---------------------------------------------------------- | --------------------------------------- |
| [CONTRATO.md](CONTRATO.md)                                 | Contrato de la API y reglas de negocio. |
| [PROGRESO.md](PROGRESO.md)                                 | Historial de entregas y avances.        |
| [Diagramas](docs/diagramas.md)                             | Modelo de datos y arquitectura.         |
| [Autenticación y sesiones](docs/autenticacion-sesiones.md) | JWT, refresh, cookies y autorización.   |
| [Clientes y sucursales](docs/clientes-sucursales.md)       | Validaciones y operaciones.             |
| [Reservas](docs/reservas.md)                               | Reglas y operaciones de reservas.       |
| [TOTP](docs/totp.md)                                       | Segundo factor de autenticación.        |
| [Evidencias de pruebas](docs/evidencias-pruebas.md)        | Casos reproducibles y resultados.       |
| [Avance de Piero](docs/avance-piero.md)                    | Contribución individual.                |
| [Avance de Gabriel](docs/avance-gabriel.md)                | Contribución individual.                |
| [Avance de Roberto](docs/avance-roberto.md)                | Contribución individual.                |

Las solicitudes HTTP de demostración se encuentran en `tests_manual/`.

## Referencias y asistencia técnica

- [FastAPI](https://fastapi.tiangolo.com/)
- [SQLAlchemy](https://docs.sqlalchemy.org/)
- [Alembic](https://alembic.sqlalchemy.org/)
- [Pydantic](https://docs.pydantic.dev/)
- [Argon2-cffi](https://argon2-cffi.readthedocs.io/)
- [PyJWT](https://pyjwt.readthedocs.io/)
- [PyOTP](https://pyauth.github.io/pyotp/)
- [Fernet](https://cryptography.io/en/latest/fernet/)
- [Mailpit](https://mailpit.axllent.org/)
- [Coverage](https://coverage.readthedocs.io/)
- [Ruff](https://docs.astral.sh/ruff/)
- [Docker](https://docs.docker.com/)

Durante el desarrollo de la contribución de Gabriel se utilizó asistencia de ChatGPT para planificación, explicación técnica, propuestas de implementación, revisión de seguridad, diseño de pruebas y preparación de documentación.

Los cambios se sometieron a revisión y ejecución local antes de incorporarse mediante commits descriptivos.

Cada integrante es responsable de comprender, verificar y defender las decisiones técnicas correspondientes a su contribución.

## Recuperación de contraseña

Consultar [la guía de recuperación](docs/recuperacion-contrasena.md).

### Actualización de evidencia OpenAPI — 29/11/2026

La validación local posterior al sexto commit incorpora 15 pruebas estáticas de contrato en `tests/test_openapi.py`, incluidas en el nivel unitario (51 anteriores + 15 de contrato). La suite completa registró 294 pruebas aprobadas en 84.060 segundos, sin fallos ni errores, con 92,43 % de cobertura (1703 sentencias, 1574 cubiertas y 129 sin cubrir). Se verificaron 23 operaciones (15 de negocio, 7 de autenticación y health), esquemas comunes de error, seguridad Bearer, respuestas 204 sin cuerpo, modelos de sesión y Retry-After. Ruff confirmó 101 archivos formateados. La medición anterior de 279 pruebas y 92,39 % se conserva como referencia histórica del sexto commit. Estos resultados son locales; no acreditan CI remoto ni despliegue.

## Cuentas del equipo y Google Authenticator

La creación administrativa de cuentas y vinculación de los tres teléfonos se describe en [docs/personal.md](docs/personal.md). El personal usa POST /auth/personal/login y POST /auth/personal/totp/verificar. La sesión se emite después de comprobar contraseña y TOTP. Los clientes conservan POST /auth/login.

La vinculación inicial también está disponible desde Swagger con POST /auth/personal/totp/activar (PNG y desafío en las cabeceras) y POST /auth/personal/totp/confirmar (primer código del teléfono). Las instrucciones para la URL institucional y el entorno local están en [docs/personal.md](docs/personal.md).

### Reservas presenciales

El personal puede registrar una ficha en `POST /clientes` y reservar un vehiculo
para ella con `POST /reservas/presenciales`, enviando `cliente_id`, `vehiculo_id`
y `monto_reserva`. No requiere que esa ficha tenga cuenta. La sesion de personal
debe incluir `reservas:escribir`; despues de actualizar la API se debe iniciar
sesion de nuevo para obtener ese permiso. Se conservan el minimo segun tramo de precio, la
vigencia de siete dias y una sola reserva activa por vehiculo entre ambos canales.
El cliente online sigue reservando con `POST /reservas` para si mismo.

La API no procesa cobros, creditos, documentacion ni el cierre de la venta.
El monto de reserva declarado no confirma dinero recibido. Se eligio este
alcance para concentrar la entrega en inventario, autenticacion y reservas.
Ver [el recorrido presencial](docs/reservas.md#reserva-presencial).

### Consulta general de reservas

El personal con `reservas:leer` usa `GET /reservas/todas` para consultar reservas
online y presenciales de todos los clientes, incluidas canceladas y vencidas.
El listado muestra IDs de cliente y vehiculo, monto, fechas y estado. El cliente
conserva `GET /reservas` para ver solo sus propias reservas. Iniciar sesion de
personal nuevamente despues de actualizar la API para recibir el permiso nuevo.
Consultar no otorga permiso de cancelacion.

Los minimos de reserva son $500.000 para vehiculos de precio menor a $15.000.000
y $1.000.000 desde $15.000.000, incluido el limite. Se reemplaza el porcentaje
para evitar montos excesivos en vehiculos caros; ambas rutas aplican la regla.
Las reservas existentes conservan sus montos y fechas.

### Recuperacion de contrasena para ambos perfiles

`POST /auth/forgot-password` y `POST /auth/reset-password` admiten cuentas activas
de clientes y personal. El JWT de recuperacion dura quince minutos y solo puede
usarse una vez. El cambio invalida sesiones anteriores y otros tokens pendientes.
En personal conserva el secreto de Google Authenticator y revoca desafios previos;
el siguiente login requiere la nueva contrasena y TOTP, sin escanear otro QR.
No permite recuperar un telefono perdido. El correo registrado debe ser accesible
y SMTP estar configurado; no se cambian direcciones ni secretos del despliegue.

### Refresh y logout desde Swagger

Tras actualizar Kubero, recargar `/docs` e iniciar sesion de nuevo. Swagger envia
cookies con credenciales y agrega X-CSRF-Token automaticamente para refresh y
logout del mismo origen. Basta ejecutar POST /auth/refresh o POST /auth/logout;
cuando existe cookie CSRF, el interceptor usa cuerpo null en lugar del ejemplo.
No hace falta abrir DevTools. Copiar el access_token nuevo en Authorize despues
de renovar; tras logout la sesion queda revocada en el servidor.

El refresh sigue siendo HttpOnly, limitado a /auth, Secure en HTTPS. La cookie
CSRF, que no autentica por si sola, usa / para que /docs pueda leerla. Se elimina
la antigua cookie CSRF limitada a /auth al iniciar o renovar. Otros clientes
HTTP conservan el contrato manual y deben aportar su propio encabezado CSRF
cuando utilizan cookies. El backend sigue rechazando CSRF ausente o incorrecto.

El access permanece en cinco horas por decision de demostracion; la pauta pide
expiracion corta. Debe acordarse y ajustarse ese valor para uso real.

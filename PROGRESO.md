# Progreso del equipo

## Estado de la integración

Las cuatro entidades (sucursales, clientes, vehículos y reservas) persisten
mediante SQLAlchemy en SQLite. Alembic crea el esquema y conserva las
relaciones. La API publica 15 operaciones de negocio y `GET /health`.

La suite conjunta ejecuta 66 pruebas en bases temporales y pasó sin fallos;
la cobertura local integrada alcanzó 85,30 %.
En una base nueva, Alembic y el seeder generaron 2 clientes, 2 sucursales,
11 vehículos y 2 reservas. Se verificaron OpenAPI, 16 solicitudes HTTP de
los cuatro módulos y un reinicio real de Uvicorn sin recargar el seeder;
el dato actualizado siguió disponible. Los casos reproducibles están en
[docs/evidencias-pruebas.md](docs/evidencias-pruebas.md).

## Aportes por integrante

- **Piero Soto:** conexión y migraciones, contrato y errores compartidos,
  repositorio y cinco rutas de vehículos, pruebas aisladas e integración
  final. Vehículos procesa vencimientos en la misma sesión y transacción.
  Los detalles de cada etapa están en [docs/avance-piero.md](docs/avance-piero.md).
- **Gabriel Rivas:** clientes, sucursales, seeder de cuatro entidades,
  diagramas y pruebas ORM de sus módulos. Su avance está en
  [docs/avance-gabriel.md](docs/avance-gabriel.md) y los diagramas en
  [docs/diagramas.md](docs/diagramas.md).
- **Roberto González:** reservas, vencimientos, pruebas de integración ORM
  y evidencia. Su avance está en [docs/avance-roberto.md](docs/avance-roberto.md).
  Sus commits antiguos con autor `Dev Reservas` están atribuidos en ese archivo.

El historial Git conserva al menos cinco commits significativos por
integrante, ramas individuales y los PR de trabajo. No se alteraron autores,
fechas ni commits anteriores.

## Entrega III

La rama local de Piero parte de `main` en `7cb4bb8`. Las cuatro entidades,
sus relaciones 1:N, las validaciones de los DTO y las 15 operaciones de
negocio ya están integradas. Vehículos conserva el CRUD y el listado con
filtros, orden y paginación.

| Responsable | Trabajo pendiente |
| --- | --- |
| Gabriel Rivas | Cuenta vinculada al cliente, registro público de clientes, validación de contraseña y estado, usuario actual, recuperación y su E2E. |
| Roberto González | Emisión y validación de sesiones, access JWT, rotación y revocación de refresh, logout y E2E de acceso y reservas. |
| Piero Soto | Integrar el servicio TOTP con cuentas y sesiones, permisos de escritura de vehículos, E2E de permisos, contenedores, CI/CD, preparación de Kubero y material de defensa. |

Puntos de integración por acordar: la comprobación de credenciales entrega el
ID de la cuenta, el estado y el rol persistido. El cliente puede continuar a
sesión directamente. Para el personal, la emisión de sesión requiere un desafío
TOTP completado. El desafío por sí solo no autoriza operaciones. El catálogo
sigue público y las escrituras de vehículos deben devolver `401` sin sesión
válida o `403` con sesión de cliente. Cada revisión de Alembic debe coordinarse
antes de integrar los cambios de autenticación.

El servicio interno de activación y desafío TOTP está implementado. Su
configuración, pruebas y puntos de conexión están en [docs/totp.md](docs/totp.md).

### Contenedores y calidad (Piero Soto)

La rama incluye la imagen de la API, Compose con PostgreSQL 17 y Adminer, y el workflow de verificación para PR y main. Se comprobó el arranque desde un volumen vacío, las migraciones, la consulta HTTP y la persistencia después de recrear la API. Las 62 pruebas pasaron en Linux, con 91,37 % de cobertura de líneas sobre app. En Windows pasaron las 62 pruebas y la medición fue de 80,39 %. El reporte de referencia del pipeline se genera en Linux.

Quedan por integrar la publicación de la imagen en GHCR, la promoción a
Kubero y la evidencia institucional.

## Sesiones y autorización

Se agregó la migración `20261127_auth_sessions`, registro e inicio de sesión
de clientes, access JWT de cinco minutos, refresh opaco rotativo con detección
de reutilización, logout y revocación por cambio de clave. Las rutas de
reservas derivan el cliente de la identidad y filtran por propietario; las
escrituras de inventario requieren permisos explícitos de personal. El catálogo se mantiene público. El contrato de
integración MFA de Piero, restablecimiento para Gabriel, cookies, CSRF y CORS
está en [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md).

La suite actual ejecutó **66 pruebas aprobadas**, incluido un E2E HTTP contra
Uvicorn/SQLite migrada para registro, login, reservas, logout, rotación,
reutilización y revocación de familia, JWT inválido, reserva ajena, vehículo
ocupado y permisos de inventario. Además comprueba dos renovaciones
simultáneas del mismo refresh y dos reservas simultáneas del mismo vehículo.
La revisión `20261128_reserva_activa_unica` mantiene como único índice parcial
de negocio una reserva activa por vehículo.

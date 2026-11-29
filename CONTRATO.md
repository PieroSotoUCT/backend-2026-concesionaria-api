# Contrato compartido de la API

Este documento coordina el trabajo de los tres integrantes. La entrega final
del grupo tiene 15 endpoints de negocio. Cada modulo sigue a cargo de su
responsable y Piero coordina la base comun.

## Reparto

| Responsable | Modulo | Seguimiento principal |
| --- | --- | --- |
| Piero Soto | Base compartida y vehiculos | Coordinacion, API e integracion |
| Gabriel Rivas | Clientes y sucursales | Dominio, datos y documentacion |
| Roberto Gonzalez | Reservas | Calidad y pruebas del conjunto |

La autorizacion docente para un grupo de tres esta pendiente. La guia
describe grupos de cuatro o cinco.

## Almacenamiento y campos

Las cuatro entidades se persisten mediante modelos SQLAlchemy en una base
configurable con `CONCESIONARIA_DATABASE_URL` (por defecto, SQLite local).
Las relaciones se declaran con claves foraneas y los IDs son asignados por la
base de datos; no se mantienen colecciones de negocio en memoria.
Los IDs eliminados no se reutilizan despues de la revision
`20261101_ids_sin_reuso` de SQLite. Las fechas se guardan como `date` de
Python, los montos como enteros en pesos chilenos y los estados como texto.
Se usa la fecha local de la maquina que ejecuta la API (`date.today()`) en
todas las operaciones que dependen de hoy. La demostracion debe ejecutarse
con el reloj y la zona horaria local configurados correctamente.

| Coleccion | Campos del registro |
| --- | --- |
| `sucursales` | `id`, `nombre`, `direccion`, `ciudad`, `telefono`, `horario_atencion` |
| `vehiculos` | `id`, `marca`, `modelo`, `anio`, `precio`, `kilometraje`, `transmision`, `condicion`, `estado`, `sucursal_id` |
| `clientes` | `id`, `rut`, `nombre`, `correo`, `telefono`, `direccion` |
| `reservas` | `id`, `cliente_id`, `vehiculo_id`, `fecha_reserva`, `fecha_vencimiento`, `monto_reserva`, `estado` |

Estados: vehiculo `disponible`, `reservado`, `vendido`; reserva `activa`,
`cancelada`, `vencida`; condicion `nuevo`, `usado`; transmision `manual`,
`automatica`. Sucursal 1:N vehiculos; cliente 1:N reservas; vehiculo 1:N
reservas historicas. Las funciones de cada repositorio usan la misma sesion
ORM: no hay copias por modulo. Las migraciones versionadas viven en
`alembic/`.

Los ejemplos opcionales de `app/datos_demo.py` usan el mismo ORM.
Con `CONCESIONARIA_DATOS_DEMO=1` al iniciar la API, o al ejecutar
`python -m app.datos_demo` después de migrar, se cargan dos sucursales, dos
clientes ficticios, once vehículos y dos reservas (Tucson cancelada y Rio
activa). La carga exige que las cuatro tablas estén vacías. Los registros
persisten al reiniciar la API con la carga demo desactivada.

## Sesiones, transacciones y migracion

La URL unica de la API y Alembic es `CONCESIONARIA_DATABASE_URL`, leida en
`app/db.py`; sin esa variable se usa `sqlite:///./concesionaria.db`. El archivo
`.env.example` es una referencia, no se carga automaticamente. En PowerShell
se establece `$env:CONCESIONARIA_DATABASE_URL` antes de migrar o iniciar.
`alembic upgrade head` prepara el esquema. Importar modulos no crea tablas;
`initialize_database()` permanece temporalmente como funcion publica de
compatibilidad, sin efecto de creacion.

Cada servicio abre y cierra la sesion ORM por operacion. Para escrituras usa
`with SessionLocal.begin() as session`, que confirma al salir sin error y
revierte si hay excepcion. Para lecturas usa `with SessionLocal() as session`.
Los repositorios reciben esa misma `session` como primer argumento: por
ejemplo, `repositorio.obtener(session, id)` y
`repositorio.tiene_historial_reservas(session, id)`. No abren sesiones ni
confirman transacciones. Asi, una reserva y el cambio de estado del vehiculo
pueden confirmarse juntos. `procesar_vencimientos_en_sesion(session)` recibe
la sesión del servicio que lo llama y deja el commit o rollback al llamador.

SQLite activa `PRAGMA foreign_keys=ON` en cada conexion de la API. Las pruebas
se ejecutan sobre una SQLite temporal: `tests/soporte_bd.py` proporciona
`entorno_base_temporal()`, que entrega un diccionario de entorno y la ruta de
la base. Ese mismo entorno se pasa a Alembic, procesos de fixtures ORM y
servidor HTTP; el contexto elimina la base al terminar. No se usa
`limpiar_base()` sobre `concesionaria.db`.

### Autenticacion y permisos

Las revisiones `20261125_factores_totp`, `20261127_auth_sessions` y
`20261128_reserva_activa_unica` forman una cadena lineal. La primera agrega
TOTP, la segunda agrega el hash de clave del cliente, versiones de principal
y familias de refresh, y la tercera agrega el índice parcial que impide dos
reservas activas del mismo vehículo. El registro con credenciales y el inicio
de sesion se exponen bajo `/auth`; los detalles HTTP, cookies y coordinacion
para personal estan en
[`docs/autenticacion-sesiones.md`](docs/autenticacion-sesiones.md).

`/reservas` requiere un access JWT valido y opera solo con el ID del cliente
autenticado. `cliente_id` no es un campo aceptado al crear la reserva; los
listados se filtran por propietario y el acceso a una reserva ajena responde
403. La ausencia o invalidez de identidad responde 401.
La restricción persistida convierte una carrera entre dos creaciones en un
conflicto 409: a lo más una transacción puede dejar una reserva activa.

Las rutas de inventario requieren un principal personal validado con MFA:
`GET /vehiculos` y `GET /vehiculos/{id}` requieren `inventario:leer`; las
escrituras requieren `inventario:escribir`. Piero debe invocar
`emitir_sesion_personal_tras_mfa(personal_id, permisos)` solo despues de
verificar el segundo factor. La operacion de restablecimiento para clientes
es `restablecer_contrasena_cliente(cliente_id, nueva_contrasena)` y solo debe
invocarse despues de comprobar el mecanismo de recuperacion; invalida
versiones de access y todas las sesiones refresh existentes.

## Rutas acordadas

| Responsable | Metodo y ruta | Proposito |
| --- | --- | --- |
| Vehiculos | `POST /vehiculos` | Crear un vehiculo en una sucursal existente |
| Vehiculos | `GET /vehiculos` | Listar con filtros, orden y paginacion |
| Vehiculos | `GET /vehiculos/{id}` | Obtener uno |
| Vehiculos | `PATCH /vehiculos/{id}` | Actualizar campos enviados |
| Vehiculos | `DELETE /vehiculos/{id}` | Eliminar si no tiene reservas historicas |
| Sucursales | `POST /sucursales` | Crear |
| Sucursales | `GET /sucursales` | Listar |
| Sucursales | `GET /sucursales/{id}` | Obtener una |
| Clientes | `POST /clientes` | Crear, con RUT normalizado unico |
| Clientes | `GET /clientes` | Listar |
| Clientes | `GET /clientes/{id}` | Obtener uno |
| Reservas | `POST /reservas` | Reservar vehiculo disponible |
| Reservas | `GET /reservas` | Listar |
| Reservas | `GET /reservas/{id}` | Obtener una |
| Reservas | `PATCH /reservas/{id}` | Aceptar solo `{"estado":"cancelada"}` |

`POST` responde 201; consultas y `PATCH`, 200; `DELETE`, 204 sin cuerpo.
Los DTO de creacion no aceptan IDs ni estados asignados por el servidor.
`PATCH` solo cambia campos presentes y rechaza `null` para campos obligatorios.
En vehiculos, el estado `reservado` pertenece al servicio de reservas; la
unica transicion manual permitida es de `disponible` a `vendido`. `vendido`
es final. Crear o modificar un vehiculo exige `sucursal_id` existente.
Eliminarlo exige que no haya ninguna reserva que lo mencione.

## Consulta de vehiculos

`GET /vehiculos` admite `marca`, `estado`, `sucursal_id`, `precio_min`,
`precio_max`; `ordenar_por=precio|anio|kilometraje` y
`direccion=asc|desc`; `pagina` desde 1 y `limite` entre 1 y 100.
Por defecto: `pagina=1`, `limite=10`; sin `ordenar_por`, ID ascendente.
La marca se compara sin distinguir mayusculas y despues de quitar espacios
de los extremos. Se aplican filtros, luego orden y finalmente paginacion.
`precio_min` no puede superar `precio_max`; ambos son enteros desde 0 y
los limites son inclusivos. Los empates se resuelven por ID ascendente.
Los parametros desconocidos o invalidos se rechazan con 422.

La respuesta tiene `items`, `total`, `pagina`, `limite`, `total_paginas`.
`total` se calcula antes de paginar. Sin resultados, `items=[]` y
`total_paginas=0`; una pagina superior al final tambien devuelve `items=[]`
sin alterar los totales.

## Errores y validaciones

Todos los errores controlados usan este formato, incluida la validacion 422:

```json
{"error":{"code":"RESOURCE_NOT_FOUND","message":"Descripcion clara","details":[]}}
```

Se usa 400 para reglas de negocio, 404 para recursos inexistentes, 409 para
duplicados o conflictos de estado, y 422 para datos o parametros invalidos.
El modulo compartido `app/errores.py` define `ErrorAplicacion` para las
operaciones de negocio. Los errores inesperados conservan el manejo normal
de FastAPI; no se disfrazan como 400.

Las validaciones de datos incluyen longitudes, rangos numericos, valores
enumerados y formatos. Las reglas de negocio incluyen sucursal existente,
ausencia de reservas antes de eliminar, transiciones de estado, cliente y
vehiculo existentes al reservar, y RUT unico. Cada equipo documentara sus
ejemplos y pruebas. La normalizacion del RUT quita puntos y espacios y pasa
letras a mayusculas; no incluye comprobacion del digito verificador.

## Conexion de modulos

La API registra los cuatro routers. Vehiculos consulta sucursales, reservas y
vehiculos mediante `app/repositories/vehiculos.py`; el servicio aplica las
reglas y convierte el modelo ORM a respuesta con `_registro`. Reservas
procesa vencimientos cuando `fecha_vencimiento < date.today()`. Vehículos
procesa vencimientos al listar, consultar, actualizar y eliminar, dentro de
la misma transacción que la operación principal. Los servicios de clientes y
sucursales delegan sus operaciones ORM a sus respectivos repositorios.

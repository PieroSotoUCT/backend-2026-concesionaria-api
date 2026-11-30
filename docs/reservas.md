# Modulo de reservas

Este modulo implementa las rutas de reservas sobre SQLAlchemy. Las reglas de
negocio se coordinan en el [servicio](../app/services/reservas.py) y las
consultas ORM viven en el [repositorio](../app/repositories/reservas.py).
El contrato compartido esta en [CONTRATO.md](../CONTRATO.md).

## Rutas y datos

| Metodo y ruta | Exito | Funcion |
| --- | --- | --- |
| `POST /reservas` | 201 | Cliente: crear una reserva propia |
| `POST /reservas/presenciales` | 201 | Personal: reservar para una ficha comercial |
| `GET /reservas` | 200 | Cliente: listar sus reservas por ID ascendente |
| `GET /reservas/todas` | 200 | Personal: listar todas las reservas |
| `GET /reservas/{id}` | 200 | Consultar una reserva |
| `PATCH /reservas/{id}` | 200 | Cancelar una reserva activa |

El cuerpo de creacion online acepta unicamente `vehiculo_id` y `monto_reserva`.
El servidor obtiene `cliente_id` de la sesion autenticada y asigna `id`,
`fecha_reserva`, `fecha_vencimiento` (fecha de reserva mas siete dias) y
`estado=activa`. El DTO rechaza campos adicionales, valores nulos, IDs y
montos no enteros o no positivos. Enviar fechas o cliente_id produce 422.


### Reserva presencial

El personal inicia sesion con contrasena y TOTP, coloca su access_token en
Authorize, registra la ficha en `POST /clientes` y copia su `id`. Luego usa
`POST /reservas/presenciales` con permiso `reservas:escribir`:

```json
{
  "cliente_id": 1,
  "vehiculo_id": 1,
  "monto_reserva": 500000
}
```

El ejemplo supone un vehiculo disponible de 10000000 pesos. Se deben usar los
IDs reales devueltos por la API. La ficha puede existir sin cuenta de acceso;
no se crean credenciales ni se permite iniciar sesion por conocer su ID.
Un cliente no puede usar esta ruta ni enviar cliente_id en la ruta online.
Ambas rutas usan el mismo servicio y la misma restriccion de reserva activa;
no permiten reservar dos veces un vehiculo entre canales.

El nuevo permiso se entrega al completar un nuevo login de personal. Una
sesion anterior conserva sus permisos hasta que se vuelva a iniciar sesion.
La consulta individual y cancelacion existentes siguen siendo exclusivas del
cliente propietario autenticado. El personal consulta el listado general mediante
`GET /reservas/todas` con permiso `reservas:leer`.


### Consulta general del personal

Tras iniciar sesion con contrasena y TOTP, usar el token de personal en Authorize
y ejecutar `GET /reservas/todas`. Requiere `reservas:leer` y devuelve todos los
clientes y ambos canales, con cliente_id, vehiculo_id, monto, fechas y estado.
Incluye reservas activas, canceladas y vencidas, ordenadas por ID ascendente;
si no hay reservas responde 200 y `[]`. Procesa vencimientos y libera los
vehiculos correspondientes dentro de la misma transaccion.

Un visitante recibe 401; clientes y personal sin el permiso reciben 403.
`GET /reservas` conserva el filtro de propietario para clientes. El nuevo
listado no concede facultades de consulta individual ni cancelacion al personal.
Iniciar sesion de nuevo tras actualizar la API para recibir el permiso nuevo.

Los pagos, tramites documentales, creditos y registro del cierre de una venta
quedan fuera del alcance. El monto declarado no acredita un abono recibido.
El estado vendido sigue siendo una actualizacion de inventario por personal.

El monto minimo depende del precio persistido del vehiculo:

| Precio del vehiculo | Monto minimo de reserva |
| --- | --- |
| Menor a 15000000 pesos | 500000 pesos |
| Desde 15000000 pesos, incluido ese valor | 1000000 pesos |

Un monto inferior produce 400 (`RESERVATION_AMOUNT_TOO_LOW`) e informa el
minimo en el mensaje y `details[].monto_minimo` como texto, conforme al esquema
comun de errores. La regla se aplica igual a reservas online y presenciales.
Se reemplazo el porcentaje para evitar reservas excesivas en vehiculos caros.
Se permiten montos superiores. Registrar el monto no realiza un cobro.
Las reservas existentes conservan sus fechas y montos originales.

Ejemplo para un vehiculo de 10000000 de pesos:

```json
{
  "vehiculo_id": 1,
  "monto_reserva": 500000
}
```

PATCH solo acepta `{"estado":"cancelada"}`. No se pueden establecer
manualmente los estados `activa` o `vencida`.

Estados:

- Reserva: `activa`, `cancelada`, `vencida`.
- Vehiculo: `disponible`, `reservado`, `vendido`; el servicio de reservas
  gestiona reservar y liberar. Los vehiculos vendidos no se liberan.

## Reglas y errores

- Cliente y vehiculo deben existir; si no, se responde 404.
- El vehiculo debe estar disponible y sin otra reserva activa; el conflicto
  responde 409 (`VEHICLE_NOT_AVAILABLE`).
- Solo se cancela una reserva activa. Cancelar cambia la reserva a
  `cancelada` y libera el vehiculo si no queda otra reserva activa.
- Una reserva vence cuando `fecha_vencimiento < date.today()`. La fecha igual
  a hoy sigue activa. Vencerla actualiza reserva y disponibilidad; un vehiculo
  vendido u ocupado por otra reserva activa valida no se libera.
- Al vencer o cancelar, el vehiculo puede reservarse nuevamente si queda
  disponible.
- Los errores controlados usan
  `{"error":{"code":"...","message":"...","details":[]}}`: 400 para reglas de
  negocio, 404 para recursos inexistentes, 409 para conflictos de estado y
  422 para DTO o parametros invalidos.

## Vencimientos y transacciones

`procesar_vencimientos_en_sesion(session, hoy=None)` permite que otro caso de
uso procese vencimientos dentro de su sesion SQLAlchemy. Devuelve la cantidad
de reservas vencidas y no hace commit ni abre otra sesion. El llamador es
responsable de confirmar o revertir la transaccion.

Ejemplo para integrar desde el servicio de vehiculos, antes de consultar o
cambiar disponibilidad:

```python
from app.db import SessionLocal
from app.services.reservas import procesar_vencimientos_en_sesion

with SessionLocal.begin() as session:
    procesar_vencimientos_en_sesion(session)
    # Consultar o modificar vehiculos usando esta misma session.
```

El contexto `SessionLocal.begin()` confirma al salir correctamente y revierte
si ocurre una excepcion. No se debe llamar a
`procesar_vencimientos(hoy=None)` desde una transaccion ya abierta: ese
adaptador de conveniencia abre y confirma su propia sesion.

`POST /reservas`, `GET /reservas`, `GET /reservas/{id}` y
`PATCH /reservas/{id}` procesan vencimientos antes de continuar. La creacion,
el cambio de estado de reserva y la actualizacion del vehiculo usan una sola
sesion y transaccion. Si una regla posterior falla, tambien se revierten los
cambios de vencimientos hechos por esa operacion. Por ejemplo, un intento de
crear con cliente inexistente devuelve 404 y deja sin cambios una reserva que
se habia procesado como vencida dentro de esa misma transaccion. Un GET de
lista exitoso confirma los vencimientos; un GET por ID inexistente devuelve
404 y revierte el procesamiento de esa llamada.

## Ejecucion y pruebas

Desde PowerShell, en la raiz del proyecto:

```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Las pruebas propias crean una SQLite temporal con fixtures ORM, migran antes
de insertar y pasan la misma URL al servidor de prueba:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_orm_integracion tests.test_reservas
```

Para requests manuales aislados, iniciar una base desechable y cargar los
datos demo opcionales:

```powershell
$env:CONCESIONARIA_DATABASE_URL = "sqlite:///./reservas-manual.db"
.\.venv\Scripts\alembic.exe upgrade head
$env:CONCESIONARIA_DATOS_DEMO = "1"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

El archivo [reservas.http](../tests_manual/reservas.http) usa el cliente registrado y
el vehiculo disponible 1 de esos datos demo. Las fechas las calcula el servidor;
el ID de la reserva debe copiarse de la respuesta POST si
no es el indicado en el archivo. Detener la API antes de eliminar
`reservas-manual.db`. No usar este procedimiento sobre una base con datos que
se quieran conservar.

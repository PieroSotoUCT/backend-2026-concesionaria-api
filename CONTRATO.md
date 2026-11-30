# Contrato compartido de la API

Proyecto académico de Desarrollo de Backend — Universidad Católica de Temuco.

Este documento establece los contratos técnicos compartidos por los integrantes del equipo, las reglas de negocio, los mecanismos de persistencia, la autenticación, la autorización y las responsabilidades de integración.

La API mantiene las 15 operaciones de negocio acordadas e incorpora siete operaciones de autenticación y una operación de disponibilidad.

El contrato describe la implementación integrada localmente al 29 de noviembre de 2026, incluyendo el commit `6c579c8` de la rama `feat/entrega-iii-gabriel`.

## 1. Reparto de responsabilidades

| Responsable      | Módulos de negocio          | Responsabilidades de la Entrega III                                                                                       |
| ---------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Piero Soto       | Base compartida y vehículos | Inventario, TOTP, contenedores, CI/CD, publicación de imágenes y despliegue.                                              |
| Gabriel Rivas    | Clientes y sucursales       | Usuario, credenciales, registro, estado de cuenta, usuario actual, recuperación, permisos de sus módulos y documentación. |
| Roberto González | Reservas                    | Access JWT, refresh tokens, rotación, revocación, logout y autorización de reservas.                                      |

Los cambios en modelos compartidos, dependencias, migraciones y contratos de autenticación deben coordinarse entre los integrantes.

Cada integrante trabaja mediante una rama individual y commits descriptivos. La integración definitiva se realiza mediante Pull Request.

La autorización docente para un grupo de tres integrantes permanece pendiente de confirmación. La guía describe grupos de cuatro o cinco.

## 2. Almacenamiento y campos

Las entidades se persisten mediante modelos SQLAlchemy en una base configurable con `CONCESIONARIA_DATABASE_URL`.

Por defecto:

```text
sqlite:///./concesionaria.db
```

También se admite PostgreSQL mediante el controlador psycopg.

Las relaciones se declaran mediante claves foráneas cuando corresponde. Los identificadores de negocio son asignados por la base de datos.

No se mantienen colecciones de negocio independientes en memoria.

Los montos se representan mediante enteros en pesos chilenos. Las fechas de negocio utilizan el tipo `date` de Python.

Las operaciones que dependen del día actual utilizan `date.today()` en la máquina que ejecuta la API.

Los tiempos de autenticación y recuperación se gestionan mediante referencias UTC.

## 3. Entidades principales del negocio

### 3.1. Sucursal

| Campo              | Propósito                                    |
| ------------------ | -------------------------------------------- |
| `id`               | Identificador asignado por la base de datos. |
| `nombre`           | Nombre de la sucursal.                       |
| `direccion`        | Dirección física.                            |
| `ciudad`           | Ciudad de ubicación.                         |
| `telefono`         | Teléfono de contacto.                        |
| `horario_atencion` | Horario de atención.                         |

Una sucursal puede contener múltiples vehículos.

### 3.2. Cliente

| Campo       | Propósito                                    |
| ----------- | -------------------------------------------- |
| `id`        | Identificador asignado por la base de datos. |
| `rut`       | Identificador comercial normalizado y único. |
| `nombre`    | Nombre del cliente.                          |
| `correo`    | Correo de contacto.                          |
| `telefono`  | Teléfono de contacto.                        |
| `direccion` | Dirección del cliente.                       |

Cliente representa una entidad comercial.

No almacena directamente credenciales de autenticación.

Un cliente puede existir sin una cuenta Usuario asociada.

### 3.3. Vehículo

| Campo         | Propósito                                    |
| ------------- | -------------------------------------------- |
| `id`          | Identificador asignado por la base de datos. |
| `marca`       | Marca del vehículo.                          |
| `modelo`      | Modelo del vehículo.                         |
| `anio`        | Año del vehículo.                            |
| `precio`      | Precio en pesos chilenos.                    |
| `kilometraje` | Kilometraje registrado.                      |
| `transmision` | Tipo de transmisión.                         |
| `condicion`   | Condición del vehículo.                      |
| `estado`      | Disponibilidad comercial.                    |
| `sucursal_id` | Sucursal a la que pertenece.                 |

Valores admitidos:

- Estado: `disponible`, `reservado`, `vendido`.
- Condición: `nuevo`, `usado`.
- Transmisión: `manual`, `automatica`.

### 3.4. Reserva

| Campo               | Propósito                                    |
| ------------------- | -------------------------------------------- |
| `id`                | Identificador asignado por la base de datos. |
| `cliente_id`        | Cliente propietario de la reserva.           |
| `vehiculo_id`       | Vehículo reservado.                          |
| `fecha_reserva`     | Fecha de creación de la reserva.             |
| `fecha_vencimiento` | Fecha límite de vigencia.                    |
| `monto_reserva`     | Monto de la reserva.                         |
| `estado`            | Estado actual de la reserva.                 |

Estados admitidos:

- `activa`.
- `cancelada`.
- `vencida`.

## 4. Identidad y entidades de seguridad

### 4.1. Usuario

Usuario representa la identidad utilizada para autenticación.

Es independiente de la entidad comercial Cliente.

| Campo               | Propósito                                       |
| ------------------- | ----------------------------------------------- |
| `id`                | Identificador propio de la cuenta.              |
| `cliente_id`        | Referencia opcional y única a Cliente.          |
| `correo`            | Correo de autenticación normalizado y único.    |
| `contrasena_hash`   | Hash de la contraseña.                          |
| `rol`               | `cliente` o `personal`.                         |
| `estado`            | `activo` o `inactivo`.                          |
| `intentos_fallidos` | Contador de intentos de autenticación fallidos. |
| `bloqueado_hasta`   | Límite temporal del bloqueo de autenticación.   |
| `creado_en`         | Fecha y hora de creación.                       |

Restricciones:

- El correo de autenticación es único.
- El correo se normaliza antes de buscar o registrar la cuenta.
- El contador de intentos fallidos no puede ser negativo.
- Un usuario con rol `cliente` debe estar vinculado a un Cliente.
- Un usuario con rol `personal` no debe estar vinculado a un Cliente.
- Un Cliente puede tener como máximo un Usuario asociado.
- Las contraseñas se almacenan únicamente mediante hashes.
- Los hashes no se exponen mediante DTO de respuesta.

El correo comercial de Cliente y el correo de autenticación de Usuario cumplen responsabilidades diferentes.

La creación comercial mediante `POST /clientes` no implica la creación automática de credenciales.

El registro público mediante `POST /auth/registro` crea el cliente comercial y su cuenta de autenticación dentro del flujo transaccional correspondiente.

### 4.2. Principal de autenticación

`AuthPrincipal` representa el principal asociado a una identidad y mantiene su versión de autenticación.

La combinación del tipo de principal y su identificador es única.

Para principales de cliente, el identificador corresponde al ID comercial de Cliente.

Para principales de personal, el identificador corresponde al ID de Usuario.

Esta distinción permite mantener el contrato de propiedad de reservas sin confundir el identificador comercial con el identificador de cuenta.

La versión de autenticación permite invalidar access tokens emitidos antes de un cambio de credenciales.

### 4.3. Sesiones refresh

`RefreshSession` mantiene el estado persistido de las sesiones.

Los refresh tokens son opacos y se almacenan mediante hashes.

Las sesiones permiten:

- Identificar familias de renovación.
- Rotar refresh tokens.
- Detectar reutilización.
- Revocar una familia.
- Revocar todas las sesiones de un principal.
- Comprobar vigencia y versión de autenticación.

El token original no debe almacenarse en texto plano.

### 4.4. Segundo factor TOTP

El servicio TOTP mantiene factores y desafíos de autenticación.

Los secretos TOTP se almacenan cifrados mediante Fernet.

Los desafíos se almacenan mediante hashes y tienen vigencia limitada.

El identificador `cuenta_id` corresponde conceptualmente al Usuario de personal.

La asociación física mediante clave foránea y el ciclo completo de integración HTTP permanecen pendientes de coordinación.

Un desafío TOTP no equivale a un access token y no autoriza por sí solo operaciones protegidas.

### 4.5. Token de recuperación

`PasswordResetToken` representa el estado persistido de una solicitud de recuperación.

| Campo        | Propósito                                       |
| ------------ | ----------------------------------------------- |
| `id`         | Identificador del registro.                     |
| `usuario_id` | Usuario asociado al token.                      |
| `token_hash` | Huella SHA-256 única del JWT de recuperación.   |
| `created_at` | Fecha y hora de creación.                       |
| `expires_at` | Fecha y hora de expiración.                     |
| `used_at`    | Fecha y hora de consumo, cuando corresponda.    |
| `revoked_at` | Fecha y hora de revocación, cuando corresponda. |

El token debe expirar después de su creación.

La relación con Usuario se establece mediante una clave foránea.

El JWT original no se almacena en la base de datos.

### 4.6. Límite de recuperación por IP

`LimiteRecuperacionIP` mantiene el estado de limitación de solicitudes de recuperación por dirección IP.

| Campo            | Propósito                                             |
| ---------------- | ----------------------------------------------------- |
| `ip_hash`        | Identificador derivado de la IP mediante HMAC-SHA256. |
| `solicitudes`    | Cantidad de solicitudes de la ventana.                |
| `ventana_inicio` | Inicio de la ventana de limitación.                   |
| `ventana_fin`    | Finalización de la ventana de limitación.             |

El mecanismo utiliza almacenamiento compartido en la base de datos.

La actualización del contador debe ser atómica para evitar que solicitudes concurrentes superen el límite establecido.

La dirección IP original no se utiliza como identificador persistido en texto plano.

## 5. Relaciones del modelo

| Relación                       | Cardinalidad      | Tipo                               |
| ------------------------------ | ----------------- | ---------------------------------- |
| Sucursal — Vehículo            | 1:N               | Clave foránea.                     |
| Cliente — Reserva              | 1:N               | Clave foránea.                     |
| Vehículo — Reserva             | 1:N histórica     | Clave foránea.                     |
| Cliente — Usuario              | 1:0..1            | Clave foránea única.               |
| Usuario — PasswordResetToken   | 1:N               | Clave foránea.                     |
| Identidad — AuthPrincipal      | Asociación lógica | Tipo e identificador de principal. |
| Principal — Sesiones refresh   | 1:N lógica        | Identidad y familia de sesiones.   |
| Usuario personal — Factor TOTP | Asociación lógica | Identificador de cuenta.           |

No se debe representar una asociación lógica como clave foránea física si esa restricción todavía no existe en el esquema.

Un vehículo puede tener varias reservas históricas, pero como máximo una reserva activa simultáneamente.

## 6. Sesiones ORM y transacciones

La configuración de la base de datos se centraliza en `app/db.py`.

La API y Alembic utilizan la misma variable:

```text
CONCESIONARIA_DATABASE_URL
```

El archivo `.env.example` es una referencia de configuración. La aplicación no carga automáticamente archivos `.env`.

Importar módulos no crea tablas automáticamente.

`initialize_database()` permanece como función de compatibilidad, sin responsabilidad de creación del esquema.

### 6.1. Escrituras

Los servicios administran las transacciones de escritura.

Patrón de referencia:

```python
with SessionLocal.begin() as session:
    # Operaciones relacionadas.
    ...
```

Si la operación termina correctamente, se confirma la transacción.

Si ocurre una excepción, se revierten los cambios correspondientes.

### 6.2. Lecturas

```python
with SessionLocal() as session:
    # Consultas.
    ...
```

Los repositorios reciben la sesión del servicio.

Por ejemplo:

```python
repositorio.obtener(session, identificador)
```

Los repositorios no deben confirmar transacciones de manera independiente cuando forman parte de una operación compartida.

### 6.3. Operaciones atómicas

Deben conservar atomicidad las siguientes operaciones:

- Creación de reserva y cambio de estado del vehículo.
- Procesamiento de vencimientos y operación principal de inventario.
- Registro de Cliente, Usuario, principal y sesión inicial.
- Rotación de refresh tokens.
- Consumo del token de recuperación.
- Actualización de contraseña y versión de autenticación.
- Revocación de sesiones y tokens de recuperación pendientes.

La función `procesar_vencimientos_en_sesion(session)` utiliza la sesión del servicio que la invoca.

El commit o rollback corresponde al llamador.

### 6.4. Concurrencia

SQLite activa `PRAGMA foreign_keys=ON` en cada conexión de la API.

Las operaciones críticas de autenticación y recuperación utilizan serialización de escrituras en SQLite cuando corresponde.

En PostgreSQL se utilizan bloqueos de filas y operaciones condicionales para proteger las transacciones concurrentes.

La reserva activa única se protege adicionalmente mediante un índice parcial de unicidad.

El consumo de un token de recuperación debe comprobar de manera atómica que el token no esté usado, revocado ni expirado.

## 7. Migraciones

Consultar [docs/diagramas.md](docs/diagramas.md) para la especificación y las evidencias correspondientes.

## 8. Datos iniciales

El módulo `app/datos_demo.py` utiliza el mismo ORM de la aplicación.

Puede ejecutarse después de migrar:

```bash
python -m app.datos_demo
```

También puede activarse mediante `CONCESIONARIA_DATOS_DEMO=1` al iniciar la API.

La carga genera:

- Dos sucursales.
- Dos clientes comerciales ficticios.
- Once vehículos.
- Dos reservas.

La reserva de Tucson está cancelada y la reserva de Rio está activa.

La carga exige que las cuatro tablas de negocio estén vacías.

No elimina registros existentes.

Los registros persisten al reiniciar la API con la carga demo desactivada y la misma URL de conexión.

Los clientes demo no deben considerarse automáticamente cuentas habilitadas para autenticación.

Las fixtures de testing son independientes de estos datos.

## 9. Rutas de negocio acordadas

La API conserva 15 operaciones de negocio.

| Módulo     | Método y ruta            | Propósito                           | Autorización                                |
| ---------- | ------------------------ | ----------------------------------- | ------------------------------------------- |
| Vehículos  | `POST /vehiculos`        | Crear vehículo.                     | Personal, `inventario:escribir`, MFA.       |
| Vehículos  | `GET /vehiculos`         | Listar, filtrar, ordenar y paginar. | Público, sin sesión. |
| Vehículos  | `GET /vehiculos/{id}`    | Consultar vehículo.                 | Público, sin sesión. |
| Vehículos  | `PATCH /vehiculos/{id}`  | Actualizar vehículo.                | Personal, `inventario:escribir`, MFA.       |
| Vehículos  | `DELETE /vehiculos/{id}` | Eliminar vehículo sin historial.    | Personal, `inventario:escribir`, MFA.       |
| Sucursales | `POST /sucursales`       | Crear sucursal.                     | Personal, `sucursales:escribir`.            |
| Sucursales | `GET /sucursales`        | Listar sucursales.                  | Pública.                                    |
| Sucursales | `GET /sucursales/{id}`   | Consultar sucursal.                 | Pública.                                    |
| Clientes   | `POST /clientes`         | Crear cliente comercial.            | Personal, `clientes:escribir`.              |
| Clientes   | `GET /clientes`          | Listar clientes.                    | Personal, `clientes:leer`.                  |
| Clientes   | `GET /clientes/{id}`     | Consultar cliente.                  | Propietario o personal con `clientes:leer`. |
| Reservas   | `POST /reservas/presenciales` | Reservar para una ficha comercial. | Personal, `reservas:escribir`. |
| Reservas   | `POST /reservas`         | Reservar vehículo disponible.       | Cliente autenticado.                        |
| Reservas | `GET /reservas/todas` | Listar todas las reservas. | Personal, `reservas:leer`. |
| Reservas   | `GET /reservas`          | Listar reservas propias.            | Cliente autenticado.                        |
| Reservas   | `GET /reservas/{id}`     | Consultar reserva propia.           | Cliente propietario.                        |
| Reservas   | `PATCH /reservas/{id}`   | Cancelar reserva propia.            | Cliente propietario.                        |

Las creaciones de recursos de negocio responden HTTP 201.

Las consultas y modificaciones correctas responden HTTP 200.

La eliminación correcta de un vehículo responde HTTP 204 sin cuerpo.

Los DTO de creación no aceptan identificadores ni estados asignados exclusivamente por el servidor.

Las operaciones PATCH modifican solamente los campos presentes.

No se admite `null` en campos obligatorios.

## 10. Reglas de clientes y sucursales

### 10.1. Clientes

El RUT debe ser único.

Su normalización:

1. Elimina puntos.
2. Elimina espacios.
3. Convierte letras a mayúsculas.

La normalización no comprueba matemáticamente el dígito verificador.

Validaciones de `ClienteCrear`:

| Campo       | Restricción                        |
| ----------- | ---------------------------------- |
| `rut`       | Entre 3 y 20 caracteres.           |
| `nombre`    | Entre 2 y 100 caracteres.          |
| `correo`    | Correo válido mediante `EmailStr`. |
| `telefono`  | Entre 1 y 30 caracteres.           |
| `direccion` | Entre 1 y 200 caracteres.          |

Los DTO rechazan campos adicionales.

Los espacios exteriores de los campos comerciales se eliminan según la configuración del esquema.

La creación comprueba previamente el RUT y conserva la restricción de unicidad en la base de datos.

Un RUT duplicado responde HTTP 409.

La consulta de un cliente requiere autorización antes de exponer sus datos.

### 10.2. Sucursales

La creación utiliza el DTO correspondiente y valida sus campos obligatorios.

Las consultas de sucursales permanecen públicas.

La creación exige un principal de personal con el permiso `sucursales:escribir`.

La información detallada de los DTO se encuentra en [docs/clientes-sucursales.md](docs/clientes-sucursales.md) y en los esquemas de la aplicación.

## 11. Reglas de vehículos

Crear o modificar un vehículo exige una sucursal existente.

La disponibilidad de los vehículos se administra mediante los estados:

- `disponible`.
- `reservado`.
- `vendido`.

El estado `reservado` pertenece al servicio de reservas.

La única transición manual de estado permitida es:

```text
disponible -> vendido
```

El estado `vendido` es final.

La eliminación exige que no exista ninguna reserva histórica que referencie al vehículo.

Los vencimientos se procesan al listar, consultar, actualizar y eliminar vehículos.

El procesamiento de vencimientos comparte la transacción de la operación principal.

Si la operación principal falla, los cambios relacionados también deben revertirse.

### 11.1. Consulta de vehículos

`GET /vehiculos` admite los siguientes parámetros:

| Parámetro     | Restricción                                                      |
| ------------- | ---------------------------------------------------------------- |
| `marca`       | Comparación sin distinguir mayúsculas y sin espacios exteriores. |
| `estado`      | Estado válido del vehículo.                                      |
| `sucursal_id` | Identificador de sucursal.                                       |
| `precio_min`  | Entero mayor o igual a cero.                                     |
| `precio_max`  | Entero mayor o igual a cero.                                     |
| `ordenar_por` | `precio`, `anio` o `kilometraje`.                                |
| `direccion`   | `asc` o `desc`.                                                  |
| `pagina`      | Entero desde 1.                                                  |
| `limite`      | Entero entre 1 y 100.                                            |

Valores predeterminados:

- `pagina=1`.
- `limite=10`.
- Sin `ordenar_por`, orden por ID ascendente.

Los límites de precio son inclusivos.

`precio_min` no puede superar `precio_max`.

Los empates de ordenamiento se resuelven mediante ID ascendente.

Los parámetros desconocidos o inválidos se rechazan con HTTP 422.

Orden de procesamiento:

1. Aplicar filtros.
2. Calcular el total.
3. Aplicar ordenamiento.
4. Aplicar paginación.

Estructura de respuesta:

```json
{
  "items": [],
  "total": 0,
  "pagina": 1,
  "limite": 10,
  "total_paginas": 0
}
```

Cuando no existen resultados, `items` es una lista vacía y `total_paginas` es cero.

Una página superior al final también devuelve una lista vacía, sin modificar los totales calculados.

El listado y el detalle del catálogo son públicos. Las escrituras requieren autorización de personal con MFA.

## 12. Reglas de reservas

Las operaciones online de reservas requieren un principal autenticado de tipo cliente.

La excepcion es `POST /reservas/presenciales`: requiere personal con permiso `reservas:escribir` y recibe `cliente_id`, `vehiculo_id` y `monto_reserva`. La ficha comercial debe existir, pero no necesita cuenta de acceso. Usa el mismo servicio, minimo segun tramo de precio, vigencia de siete dias y exclusividad por vehiculo que la reserva online. No permite al personal consultar ni cancelar reservas con las rutas exclusivas del cliente. El listado general `GET /reservas/todas` requiere personal con `reservas:leer` y devuelve las reservas de todos los clientes, por ID ascendente, incluidas activas, canceladas y vencidas. Procesa vencimientos dentro de la misma transaccion.

El identificador del cliente se obtiene de la identidad autenticada.

No se acepta `cliente_id` en `POST /reservas`; solo el personal autorizado lo indica en `POST /reservas/presenciales`.

`GET /reservas` se filtra por el cliente propietario; `GET /reservas/todas` es exclusivo de personal autorizado.

El acceso a una reserva ajena responde HTTP 403.

La ausencia o invalidez de identidad responde HTTP 401.

Para crear una reserva:

- El cliente debe existir.
- El vehículo debe existir.
- El vehículo debe estar disponible.
- No debe existir otra reserva activa del mismo vehículo.
- El monto minimo es $500.000 si el precio persistido del vehiculo es menor a $15.000.000, o $1.000.000 desde $15.000.000, incluido ese valor; si no, se responde 400 `RESERVATION_AMOUNT_TOO_LOW`.

El cuerpo de creación acepta únicamente `vehiculo_id` y `monto_reserva`. El servidor asigna la fecha de reserva y calcula `fecha_vencimiento` sumando siete días. Enviar una fecha de vencimiento desde el cliente produce 422. Registrar el monto no realiza un cobro. Las reservas anteriores conservan sus condiciones originales.

La restricción persistida de reserva activa única protege contra solicitudes concurrentes.

Cuando dos transacciones intentan reservar el mismo vehículo, como máximo una puede dejar una reserva activa.

El conflicto correspondiente responde HTTP 409.

Las reservas vencen cuando:

```python
fecha_vencimiento < date.today()
```

La cancelación mediante PATCH acepta únicamente:

```json
{
  "estado": "cancelada"
}
```

La creación, cancelación y vencimiento coordinan el estado de la reserva con el estado del vehículo.

Consultar [docs/reservas.md](docs/reservas.md) para los detalles específicos del módulo.

## 13. Contrato de autenticación

Consultar [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 14. Contrato de access JWT

Consultar [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 15. Contrato de refresh y logout

Consultar [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 16. Usuario actual

Consultar [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 17. Autorización

La autenticación comprueba quién realiza una solicitud.

La autorización determina si esa identidad puede realizar la operación solicitada.

### 17.1. Roles

| Rol        | Responsabilidad                                    |
| ---------- | -------------------------------------------------- |
| `cliente`  | Acceso a sus datos comerciales y reservas propias. |
| `personal` | Operaciones administrativas según permisos.        |

El rol de personal no implica acceso automático a todas las operaciones administrativas.

### 17.2. Catálogo de permisos

| Permiso               | Operación autorizada                   |
| --------------------- | -------------------------------------- |
| `clientes:leer`       | Consultar clientes.                    |
| `clientes:escribir`   | Crear clientes.                        |
| `reservas:leer` | Consultar el listado general de reservas. |
| `reservas:escribir` | Registrar reservas presenciales. |
| `sucursales:escribir` | Crear sucursales.                      |
| `inventario:leer`     | Consultar vehículos.                   |
| `inventario:escribir` | Crear, modificar o eliminar vehículos. |

Las sesiones de cliente no reciben permisos administrativos.

Las sesiones de personal deben utilizar permisos pertenecientes al catálogo permitido.

### 17.3. Dependencias compartidas

La autenticación y autorización se centralizan en `app/dependencies.py`.

Responsabilidades principales:

- `get_current_principal`: resolver y validar el principal.
- `get_current_user`: obtener el Usuario autenticado.
- `require_permissions`: comprobar los permisos requeridos.

Los routers deben aplicar las dependencias correspondientes.

La lógica de autorización no debe depender exclusivamente de validaciones realizadas por el frontend.

### 17.4. Diferencia entre 401 y 403

HTTP 401:

- No existe identidad autenticada.
- El access token es inválido.
- El access token está expirado.
- La sesión fue revocada.
- La cuenta no está habilitada.

HTTP 403:

- Existe una identidad válida, pero carece de autorización.
- El cliente intenta acceder a un recurso ajeno.
- El principal no pertenece al perfil requerido.
- Faltan permisos o condiciones adicionales de seguridad.

Ejemplo:

| Solicitud                                               | Resultado |
| ------------------------------------------------------- | --------- |
| Crear sucursal sin access token.                        | 401       |
| Crear sucursal con sesión de cliente.                   | 403       |
| Crear sucursal con personal sin `sucursales:escribir`.  | 403       |
| Crear sucursal con personal autorizado y datos válidos. | 201       |

Este escenario está cubierto mediante una prueba E2E con HTTP real.

## 18. Integración del personal y TOTP

Consultar [docs/totp.md](docs/totp.md) para la especificación y las evidencias correspondientes.

## 19. Recuperación de contraseña

Consultar [docs/recuperacion-contrasena.md](docs/recuperacion-contrasena.md) para la especificación y las evidencias correspondientes.

## 20. Seguridad HTTP y configuración

### 20.1. Cookies y CSRF

El flujo de navegador utiliza cookies HttpOnly para refresh tokens y protección CSRF.

La política SameSite utilizada es `Lax`.

En producción se requiere HTTPS y la configuración Secure correspondiente.

Los detalles del transporte de sesiones se encuentran en [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md).

### 20.2. CORS

Los orígenes permitidos se configuran mediante:

```text
CONCESIONARIA_CORS_ORIGINS
```

Se utilizan orígenes exactos separados por comas.

No se deben utilizar comodines incompatibles con el manejo seguro de credenciales.

Las operaciones sensibles verifican las condiciones de origen y CSRF cuando corresponde.

### 20.3. Caché y datos sensibles

Las respuestas de autenticación incluyen:

```http
Cache-Control: no-store
```

Los errores de validación no deben exponer:

- Contraseñas.
- Tokens.
- Secretos.
- Valores sensibles de campos adicionales.

### 20.4. Secretos

El secreto JWT debe tener al menos 32 bytes.

Debe mantenerse estable entre réplicas y reinicios del mismo entorno.

La clave TOTP debe ser independiente del secreto JWT.

Las credenciales SMTP y de PostgreSQL deben inyectarse mediante configuración segura.

No se deben versionar secretos reales ni certificados privados.

## 21. Errores y validaciones

Los errores controlados utilizan una estructura uniforme:

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "Descripcion clara",
    "details": []
  }
}
```

El módulo `app/errores.py` define `ErrorAplicacion` para representar errores controlados.

Los errores inesperados conservan el tratamiento normal de FastAPI y no deben disfrazarse como errores de negocio.

### 21.1. Códigos HTTP

| Código | Contrato                                  |
| ------ | ----------------------------------------- |
| 200    | Consulta u operación correcta.            |
| 201    | Creación correcta de recurso.             |
| 204    | Operación correcta sin cuerpo.            |
| 400    | Regla de negocio o recuperación inválida. |
| 401    | Identidad ausente, inválida o revocada.   |
| 403    | Identidad sin autorización suficiente.    |
| 404    | Recurso inexistente.                      |
| 409    | Duplicado o conflicto de estado.          |
| 422    | Datos o parámetros inválidos.             |
| 429    | Límite de solicitudes alcanzado.          |

### 21.2. Errores de recuperación

| Código HTTP | Código de aplicación           | Condición                                   |
| ----------- | ------------------------------ | ------------------------------------------- |
| 400         | `INVALID_PASSWORD_RESET_TOKEN` | Token inválido, expirado, usado o revocado. |
| 429         | `RECOVERY_RATE_LIMIT`          | Límite de recuperación por IP alcanzado.    |

Los límites individuales por cuenta y los fallos SMTP mantienen la respuesta pública genérica cuando corresponde.

### 21.3. Validaciones compartidas

Las validaciones incluyen:

- Longitudes mínimas y máximas.
- Campos obligatorios.
- Formatos de correo.
- Rangos numéricos.
- Valores enumerados.
- Rechazo de campos adicionales.
- Restricciones de unicidad.
- Existencia de relaciones.
- Transiciones de estado.
- Autorización y propiedad de recursos.

Los DTO validan la estructura de los datos.

Los servicios aplican las reglas de negocio.

La base de datos conserva las restricciones de integridad.

Ninguna de estas capas sustituye completamente a las demás.

## 22. Conexión entre módulos

La API registra los routers de clientes, sucursales, vehículos, reservas y autenticación.

El endpoint `GET /health` permite comprobar disponibilidad.

Vehículos utiliza sus repositorios para consultar sucursales, reservas y vehículos.

El servicio aplica las reglas y convierte el modelo ORM en respuestas mediante `_registro`.

Reservas procesa vencimientos utilizando la sesión correspondiente.

Los servicios de clientes y sucursales delegan sus operaciones de persistencia a sus respectivos repositorios.

Autenticación utiliza Usuario, Cliente, principales y sesiones.

Recuperación utiliza Usuario, tokens persistidos, límites de solicitudes y el servicio SMTP.

Las dependencias de seguridad deben compartirse entre routers para evitar implementaciones incompatibles de autenticación.

## 23. Contrato de testing

Consultar [docs/evidencias-pruebas.md](docs/evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 24. Integración y despliegue

La integración final debe preservar:

- Las 15 operaciones de negocio.
- Los contratos de identidad y autorización.
- La cadena de migraciones.
- Las restricciones de integridad.
- La cobertura mínima.
- La ejecución reproducible de pruebas.
- La configuración segura de secretos.
- La persistencia de datos.

El workflow de GitHub Actions debe verificar código, formato, testing, cobertura, imagen y persistencia.

La consulta de inventario sin autenticación del workflow verifica la persistencia del catálogo público.

La publicación en GHCR y el despliegue en Kubero deben utilizar una revisión validada e identificable.

No se considera confirmada la integración definitiva hasta disponer de evidencia de Pull Request, CI y despliegue.

## 25. Documentación relacionada

- [README.md](README.md).
- [PROGRESO.md](PROGRESO.md).
- [Autenticación y sesiones](docs/autenticacion-sesiones.md).
- [Clientes y sucursales](docs/clientes-sucursales.md).
- [Reservas](docs/reservas.md).
- [Diagramas](docs/diagramas.md).
- [TOTP](docs/totp.md).
- [Evidencias de pruebas](docs/evidencias-pruebas.md).

El código, los esquemas Pydantic, las migraciones y las pruebas automatizadas constituyen la referencia ejecutable del contrato.

Cualquier modificación de comportamiento debe acompañarse de la actualización de los contratos y pruebas correspondientes.

## Acceso HTTP del personal con TOTP

POST /auth/personal/login comprueba correo y contraseña de una cuenta activa de personal y devuelve un desafío de 180 segundos. POST /auth/personal/totp/verificar recibe correo, contraseña actual, desafío y código de seis dígitos. Emite SesionRespuesta únicamente después de comprobar que el desafío pertenece a la cuenta y consumir el código. No recibe permisos ni un ID objetivo del cliente HTTP. Los errores y esquemas se publican en OpenAPI. La provisión administrativa y el QR se describen en [docs/personal.md](docs/personal.md).

POST /auth/personal/totp/activar valida las credenciales de personal y devuelve image/png con X-TOTP-Desafio y X-TOTP-Vence-En. POST /auth/personal/totp/confirmar vuelve a validar las credenciales y consume el desafío de activación correspondiente con su primer código válido. Un factor activo conserva su secreto y rechaza nueva activación con 409. El registro público mantiene el rol cliente.

### Recuperacion de contrasena para ambos perfiles

`POST /auth/forgot-password` y `POST /auth/reset-password` admiten cuentas activas
de clientes y personal. El JWT de recuperacion dura quince minutos y solo puede
usarse una vez. El cambio invalida sesiones anteriores y otros tokens pendientes.
En personal conserva el secreto de Google Authenticator y revoca desafios previos;
el siguiente login requiere la nueva contrasena y TOTP, sin escanear otro QR.
No permite recuperar un telefono perdido. El correo registrado debe ser accesible
y SMTP estar configurado; no se cambian direcciones ni secretos del despliegue.

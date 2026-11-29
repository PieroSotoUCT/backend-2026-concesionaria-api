# Evidencias de pruebas

## Comprobación local de la base de Entrega III

En la rama `feat/entrega-iii-piero`, sobre la base `7cb4bb8`, la primera ejecución falló al importar los módulos de integración ORM y reservas porque `alembic.exe` devolvió código 1 en el entorno local. Ambos módulos ahora ejecutan Alembic con el mismo intérprete de la suite mediante `sys.executable -m alembic upgrade head`.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Resultado tras la corrección: 53 pruebas aprobadas, incluida la migración de una base existente y la persistencia tras reiniciar Uvicorn. Una comprobación independiente sobre SQLite temporal recién migrada confirmó 2 sucursales, 2 clientes, 11 vehículos y 2 reservas con el seeder, y 15 operaciones de negocio más `GET /health` en OpenAPI.

## Entorno y comandos ejecutados

Las pruebas de reservas, clientes y sucursales usan una SQLite en la carpeta temporal del sistema, con un nombre que incluye el PID del proceso. Configuran `CONCESIONARIA_DATABASE_URL` antes de importar `app.db`, ejecutan `alembic upgrade head` antes de insertar fixtures y heredan la misma URL en los servidores Uvicorn de prueba. Al salir, eliminan solo el archivo temporal creado por ese proceso y sus archivos auxiliares.

Comandos ejecutados desde la raiz del proyecto:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_orm_integracion tests.test_reservas
.\.venv\Scripts\python.exe -m unittest tests.test_reservas
.\.venv\Scripts\python.exe -m unittest tests.test_orm_integracion
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Resultados reales:

- Ambos modulos juntos: 20 pruebas, correcto.
- `test_reservas`: 17 pruebas, correcto.
- `test_orm_integracion`: 3 pruebas, correcto.
- Suite completa de integracion: 53 pruebas aprobadas en SQLite temporal.
- `compileall` para `app` y `tests`, y `git diff --check`: correctos en la
  revision individual anterior.

## Casos ejecutados

### RSV-CRUD-01 — Crear, consultar y cancelar una reserva

- **Requisito:** Crear devuelve 201; consultar y listar devuelven 200; PATCH
  cancela una reserva activa y libera el vehiculo.
- **Preparacion:** Migracion Alembic en SQLite temporal y fixture ORM con
  sucursal, cliente y vehiculos relacionados.
- **Entrada/comando:** Flujo HTTP probado por
  `PruebasReservasHTTP.test_flujo_completo_y_formato_de_errores`: POST,
  GET por ID, GET de lista y PATCH `{"estado":"cancelada"}`.
- **Esperado:** La reserva se crea activa, se puede recuperar, queda cancelada
  y el vehiculo puede reservarse nuevamente.
- **Obtenido:** Las respuestas y estados persistidos cumplieron las
  expectativas del test.
- **Estado:** Aprobado en pruebas propias. El contrato de reservas no define
  DELETE; el CRUD completo de vehiculos se comprueba en VEH-CRUD-01.

### RSV-INVALID-01 — Datos de entrada invalidos

- **Requisito:** Datos nulos, incompatibles, mal formados o campos adicionales
  producen 422 con el formato de error comun.
- **Preparacion:** Servidor de prueba con la misma SQLite temporal y cliente y
  vehiculos validos.
- **Entrada/comando:** Montos cero o como texto, IDs incompatibles, fecha mal
  formada, campos extra o nulos y estados PATCH no permitidos.
- **Esperado:** HTTP 422 y cuerpo `error.code=VALIDATION_ERROR`.
- **Obtenido:** Todos los casos ejercitados devolvieron 422 y el esquema
  esperado.
- **Estado:** Aprobado en `test_reservas`.

### RSV-404-01 — Referencias y reserva inexistentes

- **Requisito:** Cliente, vehiculo o reserva inexistente produce 404 sin
  escrituras parciales.
- **Preparacion:** Base temporal migrada con fixtures ORM completos; se usan
  IDs no existentes.
- **Entrada/comando:** Crear con cliente o vehiculo inexistente; consultar
  `/reservas/999` y PATCH de `/reservas/999`.
- **Esperado:** HTTP 404 y `error.code=RESOURCE_NOT_FOUND`.
- **Obtenido:** Los casos devolvieron 404; las pruebas de servicio verificaron
  que no se insertara una reserva al faltar una referencia.
- **Estado:** Aprobado en pruebas propias.

### RSV-RULE-01 — Doble reserva y segunda reserva tras liberar

- **Requisito:** Una reserva activa impide otra reserva del mismo vehiculo.
  Cancelar la reserva activa libera el vehiculo cuando corresponde.
- **Preparacion:** Vehiculo disponible, cliente valido y base temporal aislada.
- **Entrada/comando:** Crear dos veces para el mismo vehiculo; cancelar la
  primera y volver a crear.
- **Esperado:** El segundo intento simultaneo en secuencia responde 409; tras
  cancelar, una nueva reserva responde 201.
- **Obtenido:** Se verifico el conflicto, una sola reserva activa en otra
  sesion y la posibilidad de reservar nuevamente despues de cancelar.
- **Estado:** Aprobado en pruebas propias.

### RSV-EXP-01 — Limite, idempotencia y disponibilidad al vencer

- **Requisito:** La fecha igual a hoy sigue activa; una fecha anterior vence.
  No se libera un vehiculo vendido ni uno con otra reserva activa valida.
- **Preparacion:** Fixtures ORM con fechas relativas y vehiculos disponibles,
  reservados y vendidos.
- **Entrada/comando:** Procesar vencimientos para hoy y para el dia posterior
  al vencimiento; repetir el procesamiento.
- **Esperado:** Solo vencen reservas con `fecha_vencimiento < hoy`; el segundo
  procesamiento no repite cambios.
- **Obtenido:** El conteo fue 0 en el limite, 1 al vencer y 0 al repetir.
  Las comprobaciones ORM confirmaron que un vehiculo vendido se mantuvo
  vendido y que otro con reserva activa valida siguio reservado.
- **Estado:** Aprobado en pruebas propias.

### RSV-ROLLBACK-01 — Rollback despues de procesar vencimientos

- **Requisito:** Un error posterior a una escritura dentro de la transaccion
  no debe persistir cambios parciales.
- **Preparacion:** Reserva vencida aun activa y vehiculo reservado. La prueba
  usa una segunda sesion para observar el estado persistido.
- **Entrada/comando:** Intentar crear otra reserva con cliente inexistente.
  El servicio procesa y hace flush del vencimiento antes de validar el
  cliente; la validacion devuelve 404.
- **Esperado:** El error revierte el cambio de la reserva y del vehiculo.
- **Obtenido:** Tras el 404, otra sesion observo la reserva activa y el
  vehiculo reservado originales. Procesar vencimientos en una transaccion
  exitosa posterior si guardo la reserva vencida y libero el vehiculo.
- **Estado:** Aprobado en `test_error_despues_de_escrituras_revierten_la_transaccion`.

### RSV-PERSIST-01 — Persistencia tras reiniciar la API

- **Requisito:** Un proceso nuevo recupera datos confirmados sin seeder.
- **Preparacion:** SQLite temporal migrada y fixtures ORM; el entorno del
  proceso Uvicorn apunta a esa misma base y `CONCESIONARIA_DATOS_DEMO` esta
  desactivado.
- **Entrada/comando:** POST `/reservas`; detener Uvicorn; iniciar otro proceso
  con la misma URL y consultar GET `/reservas/{id}`.
- **Esperado:** El proceso nuevo recupera la misma reserva y el vehiculo
  permanece reservado.
- **Obtenido:** POST respondio 201; tras reiniciar, GET devolvio la reserva
  creada y una sesion independiente confirmo el estado reservado.
- **Estado:** Aprobado en `test_persistencia_tras_reiniciar_proceso_sin_seeder`.

## Casos de integracion comprobados

### VEH-CRUD-01 — CRUD completo de vehiculos

- **Requisito:** Crear, consultar, actualizar y eliminar segun las reglas del
  contrato.
- **Preparacion:** SQLite temporal migrada y fixtures ORM del modulo.
- **Entrada/comando:** `tests.test_vehiculos` y `tests.test_vehiculos_orm`:
  POST, GET, PATCH y DELETE `/vehiculos` con IDs obtenidos de las respuestas.
- **Esperado:** 201 al crear, 200 al consultar y actualizar, 204 al eliminar;
  no se reutiliza el ID eliminado.
- **Obtenido:** Las respuestas, estados y el ID nuevo cumplieron lo esperado.
- **Responsable/estado:** Piero; aprobado en la suite completa.

### VEH-QUERY-01 — Filtros, orden y paginacion

- **Requisito:** Verificar filtros, orden, desempate por ID, limites y
  metadatos de paginacion.
- **Preparacion:** SQLite temporal migrada con vehiculos de distintas marcas,
  sucursales, precios y estados.
- **Entrada/comando:** `GET /vehiculos` con marca, estado, sucursal, rango de
  precio, orden descendente, pagina y limite en `tests.test_vehiculos_orm`.
- **Esperado:** Filtrar, ordenar y paginar en ese orden; `total` anterior a la
  paginacion y desempate por ID.
- **Obtenido:** Los IDs y metadatos de ambas paginas coincidieron con lo
  esperado.
- **Responsable/estado:** Piero; aprobado en la suite completa.

### INT-CLIENTES-SUCURSALES-01 — Persistencia y reglas de clientes y sucursales

- **Requisito:** Verificar altas, consultas, referencias y validaciones de los
  modulos integrados.
- **Preparacion:** Motores SQLite temporales y fixtures ORM de cada modulo.
- **Entrada/comando:** `tests.test_clientes` y `tests.test_sucursales`:
  creacion, listado, consulta, datos invalidos, 404 y RUT duplicado.
- **Esperado:** Rutas y persistencia coherentes con el contrato.
- **Obtenido:** Sus 14 pruebas pasaron dentro de la suite completa.
- **Responsable/estado:** Gabriel; aprobado en la suite completa.

## Auditoria global

Se aplico Alembic desde una SQLite vacia y el seeder creo 2 clientes, 2 sucursales, 11 vehiculos y 2 reservas. OpenAPI expuso las 15 operaciones de negocio; 16 solicitudes HTTP de los cuatro modulos respondieron segun lo esperado. Tras detener e iniciar Uvicorn con la misma base y sin repetir el seeder, `GET /vehiculos/{id}` devolvio el precio actualizado en el primer proceso. La suite completa aprobo 53 pruebas, incluido el rollback conjunto del vencimiento y una actualizacion fallida de vehiculo.

---

## Evidencias consolidadas de Entrega III

Fecha de validación: 29 de noviembre de 2026.

Rama de integración local: `feat/entrega-iii-gabriel`.

Revisión de referencia: `6c579c8`.

Las evidencias anteriores conservan los resultados históricos de las entregas previas. Los resultados siguientes corresponden a la implementación integrada de identidad, sesiones, autorización, recuperación de contraseña y pruebas SMTP reales.

### 1. Entorno de validación

| Componente | Entorno |
| --- | --- |
| Sistema operativo | macOS |
| Python | 3.13.18 |
| Framework HTTP | FastAPI |
| Servidor HTTP | Uvicorn |
| Persistencia | SQLAlchemy ORM |
| Migraciones | Alembic |
| Base automatizada | SQLite temporal |
| Base complementaria | PostgreSQL 17.12 |
| Framework de pruebas | unittest |
| Cobertura | coverage.py |
| Análisis estático | Ruff |
| Servidor SMTP de pruebas | Mailpit mediante Docker |
| Seguridad SMTP | STARTTLS con certificados temporales |

Las pruebas utilizan cuentas ficticias, bases temporales y secretos de prueba. No requieren credenciales institucionales ni datos reales.

### 2. Resultados consolidados

| Nivel | Ejecutadas | Aprobadas | Fallidas |
| --- | ---: | ---: | ---: |
| Unitarias | 66 | 66 | 0 |
| Integración | 205 | 205 | 0 |
| E2E | 23 | 23 | 0 |
| Total | 294 | 294 | 0 |

La cobertura global obtenida fue de 92,43 %.

El mínimo exigido de 85 % se supera en 7,43 puntos porcentuales.

### 3. Clasificación de las pruebas

Las pruebas unitarias verifican componentes aislados sin depender de una base de datos ni de un servidor HTTP externo.

Las pruebas de integración verifican servicios, repositorios, persistencia ORM, migraciones y operaciones HTTP internas mediante TestClient.

Las pruebas E2E utilizan solicitudes HTTP reales contra procesos Uvicorn independientes.

La clasificación considera la infraestructura utilizada por cada caso y no solamente el nombre del archivo.

Las pruebas de recuperación E2E utilizan adicionalmente un servidor SMTP real de pruebas.

### 4. Distribución por módulo

| Módulo | Unitarias | Integración | E2E |
| --- | ---: | ---: | ---: |
| test_autenticacion_http | 0 | 1 | 2 |
| test_autorizacion | 0 | 23 | 0 |
| test_autorizacion_e2e | 0 | 0 | 1 |
| test_base_piero | 0 | 1 | 1 |
| test_clientes | 0 | 9 | 0 |
| test_correo | 17 | 0 | 0 |
| test_credenciales_migracion | 0 | 8 | 0 |
| test_orm_integracion | 0 | 3 | 0 |
| test_password_reset_e2e | 0 | 0 | 3 |
| test_password_reset_http | 0 | 18 | 0 |
| test_password_reset_jwt | 17 | 0 | 0 |
| test_password_reset_orm | 0 | 10 | 0 |
| test_password_reset_repository | 0 | 18 | 0 |
| test_password_reset_service | 0 | 25 | 0 |
| test_passwords | 11 | 0 | 0 |
| test_rate_limit | 0 | 6 | 0 |
| test_rate_limit_http | 0 | 2 | 0 |
| test_reservas | 0 | 15 | 3 |
| test_security | 6 | 0 | 0 |
| test_openapi | 15 | 0 | 0 |
| test_seguridad_respuestas_auth | 0 | 16 | 0 |
| test_sucursales | 0 | 5 | 0 |
| test_totp | 0 | 9 | 0 |
| test_usuarios_autenticacion | 0 | 18 | 0 |
| test_usuarios_orm | 0 | 14 | 0 |
| test_vehiculos | 0 | 3 | 12 |
| test_vehiculos_orm | 0 | 1 | 1 |
| Total | 66 | 205 | 23 |

Los módulos históricos de clientes y sucursales incluyen preparación directa del esquema ORM. Los módulos de migraciones y los nuevos flujos de seguridad utilizan bases temporales migradas.

### 5. Requisitos de ejecución

Desde la raíz del repositorio, con Python 3.13 y el entorno virtual activo:

```bash
python -m pip install -c requirements-linux.lock -r requirements-dev.txt
```

Las pruebas SMTP E2E requieren adicionalmente:

- Docker disponible y con el daemon iniciado.
- OpenSSL disponible en PATH.
- Acceso a la imagen Mailpit fijada en `tests/soporte_smtp.py`.

Los requisitos de infraestructura no se omiten silenciosamente cuando no están disponibles.

### 6. Ejecución de pruebas unitarias

```bash
python -m unittest -v \
  tests.test_correo \
  tests.test_password_reset_jwt \
  tests.test_passwords \
  tests.test_security \
  tests.test_openapi
```

Resultado obtenido:

```text
51 pruebas unitarias originales: OK (0.531s, medición anterior).
15 pruebas de contrato OpenAPI: OK (0.028s, medición posterior).
Total del nivel: 66; sin medición conjunta independiente.
```

Estas pruebas verifican hashing de contraseñas, compatibilidad con credenciales heredadas, validación de tokens y comportamiento del servicio de correo mediante dobles controlados.

### 7. Ejecución de pruebas de integración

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

```text
Ran 205 tests in 48.497s

OK
```

### 8. Ejecución de pruebas E2E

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

### 9. Ejecución completa y cobertura

```bash
python -m coverage erase
python -m coverage run -m unittest discover -s tests -v
python -m coverage combine
python -m coverage report
python -m coverage xml
python -m coverage html
```

Resultado de la ejecución completa con cobertura:

```text
Ran 294 tests in 84.060s

OK
```

| Indicador | Resultado |
| --- | ---: |
| Sentencias contabilizadas | 1703 |
| Sentencias cubiertas | 1574 |
| Sentencias sin cubrir | 129 |
| Cobertura global | 92,43 % |
| Umbral configurado | 85 % |

Los informes XML y HTML se generan localmente.

La configuración de cobertura contempla los subprocesos utilizados por las pruebas HTTP externas.

Los tiempos de ejecución son orientativos y dependen del equipo, la infraestructura y el estado de las imágenes Docker.

### 10. Cobertura de componentes de seguridad

| Componente | Cobertura |
| --- | ---: |
| Router de autenticación | 100 % |
| Router de clientes | 100 % |
| Router de sucursales | 100 % |
| Repositorio de usuarios | 100 % |
| Repositorio de recuperación | 100 % |
| Servicio SMTP | 100 % |
| Servicio de sucursales | 100 % |
| Servicio de recuperación | 98,48 % |
| Servicio de rate limit | 96,97 % |
| Servicio de clientes | 96,15 % |
| DTO de autenticación | 94,55 % |
| Módulo de seguridad | 91,41 % |
| Dependencias de autenticación | 91,07 % |
| Repositorio de rate limit | 86,36 % |
| Servicio de autenticación | 83,25 % |

El umbral de cobertura se aplica globalmente al proyecto.

Una cobertura inferior al 85 % en un módulo individual no implica que el umbral global haya fallado.

La cobertura tampoco demuestra por sí sola la ausencia de defectos o vulnerabilidades.

### 11. Evidencias de casos críticos

#### AUTH-REG-01 — Registro e identidad independiente

- Preparación: base temporal migrada.
- Entrada: datos comerciales válidos, correo y contraseña.
- Esperado: creación de Cliente y Usuario asociados.
- Obtenido: asociación persistida y credenciales protegidas.
- Estado: aprobado.
- Referencia: `tests/test_usuarios_autenticacion.py`.

#### AUTH-ROLE-01 — Prevención de escalamiento de privilegios

- Entrada: registro público con campos adicionales de rol o permisos.
- Esperado: rechazo de campos no permitidos.
- Obtenido: HTTP 422.
- Estado: aprobado.
- Referencia: `tests/test_usuarios_autenticacion.py`.

#### AUTH-PASS-01 — Política de contraseñas

- Entrada: contraseña inferior a doce caracteres.
- Esperado: rechazo de la contraseña.
- Obtenido: validación aplicada en los flujos correspondientes.
- Estado: aprobado.
- Referencias: `tests/test_passwords.py`,
  `tests/test_usuarios_autenticacion.py` y
  `tests/test_password_reset_http.py`.

#### AUTH-LOGIN-01 — Credenciales incorrectas

- Entrada: correo o contraseña incorrectos.
- Esperado: HTTP 401 sin revelar la existencia de la cuenta.
- Obtenido: respuesta genérica de autenticación.
- Estado: aprobado.
- Referencia: `tests/test_usuarios_autenticacion.py`.

#### AUTH-LOCK-01 — Limitación de intentos

- Entrada: intentos fallidos repetidos sobre una cuenta.
- Esperado: bloqueo temporal y persistencia del contador.
- Obtenido: límite aplicado y recuperación posterior del acceso.
- Estado: aprobado.
- Referencia: `tests/test_usuarios_autenticacion.py`.

#### AUTH-JWT-01 — Validación de tokens

- Entrada: tokens inválidos, expirados, manipulados o de propósito
  incompatible.
- Esperado: rechazo por el mecanismo de validación correspondiente.
- Obtenido: rechazo de los tokens inválidos.
- Estado: aprobado.
- Referencias: `tests/test_security.py` y
  `tests/test_password_reset_jwt.py`.

#### AUTH-ME-01 — Identidad autenticada

- Entrada: access token válido.
- Esperado: respuesta con identidad y permisos, sin credenciales.
- Obtenido: DTO de identidad autenticada.
- Estado: aprobado.
- Referencia: `tests/test_autorizacion.py`.

#### AUTH-OWNER-01 — Propiedad de recursos

- Entrada: un cliente solicita información de otro cliente.
- Esperado: HTTP 403.
- Obtenido: acceso rechazado.
- Estado: aprobado.
- Referencia: `tests/test_autorizacion.py`.

#### AUTH-REFRESH-01 — Rotación y reutilización

- Entrada: renovación de sesión y reutilización del refresh anterior.
- Esperado: rechazo de la reutilización y revocación de la familia.
- Obtenido: familia restringida y tokens anteriores rechazados.
- Estado: aprobado.
- Referencia: `tests/test_autenticacion_http.py`.

#### AUTH-LOGOUT-01 — Cierre de sesión

- Entrada: cierre de una sesión autenticada.
- Esperado: invalidación de la sesión y rechazo de renovaciones.
- Obtenido: sesión revocada.
- Estado: aprobado.
- Referencia: `tests/test_autenticacion_http.py`.

#### RESET-GENERIC-01 — Prevención de enumeración

- Entrada: solicitudes de recuperación para correos existentes
  e inexistentes.
- Esperado: respuesta genérica equivalente.
- Obtenido: respuesta genérica sin confirmar la existencia de cuentas.
- Estado: aprobado.
- Referencia: `tests/test_password_reset_http.py`.

#### RESET-ONCE-01 — Consumo único

- Entrada: utilizar dos veces el mismo token de recuperación.
- Esperado: primer restablecimiento exitoso y segundo rechazado.
- Obtenido: HTTP 200 seguido de HTTP 400.
- Estado: aprobado.
- Referencia: `tests/test_password_reset_e2e.py`.

#### RESET-REVOKE-01 — Revocación de sesiones anteriores

- Preparación: cuenta con dos sesiones activas.
- Entrada: restablecimiento válido de contraseña.
- Esperado: invalidación de access y refresh tokens anteriores.
- Obtenido: sesiones anteriores rechazadas y nuevo login permitido.
- Estado: aprobado.
- Referencia: `tests/test_password_reset_e2e.py`.

#### RESET-ROLLBACK-01 — Atomicidad

- Entrada: fallo controlado durante la transacción de recuperación.
- Esperado: reversión del consumo, cambio de credenciales y revocación.
- Obtenido: estado anterior conservado y posibilidad de reintentar.
- Estado: aprobado.
- Referencia: `tests/test_password_reset_service.py`.

#### RESET-RATE-01 — Limitación por IP

- Entrada: solicitudes que superan el límite permitido por IP.
- Esperado: HTTP 429 y encabezado Retry-After.
- Obtenido: límite aplicado.
- Estado: aprobado.
- Referencias: `tests/test_rate_limit_http.py` y
  `tests/test_password_reset_e2e.py`.

### 12. Recorridos E2E principales

#### E2E-01 — Ciclo de autenticación y sesión

Archivo: `tests/test_autenticacion_http.py`.

El recorrido verifica:

1. Registro de cuentas de cliente.
2. Rechazo de credenciales incorrectas.
3. Inicio de sesión válido.
4. Operaciones protegidas de reservas.
5. Control de propiedad.
6. Renovación de sesión.
7. Cierre de sesión.
8. Rechazo de refresh tokens revocados.
9. Detección de reutilización.

El módulo contiene dos pruebas HTTP externas y una prueba de integración interna mediante TestClient.

Resultado: aprobado.

#### E2E-02 — Recuperación mediante correo real

Archivo: `tests/test_password_reset_e2e.py`.

1. Preparación de una cuenta ficticia.
2. Inicio de sesión.
3. Solicitud HTTP de recuperación.
4. Recepción del correo en Mailpit.
5. Obtención del token desde el correo recibido.
6. Restablecimiento de contraseña.
7. Rechazo de reutilización del token.
8. Rechazo de la contraseña anterior.
9. Inicio de sesión con la nueva contraseña.
10. Invalidación de sesiones anteriores.

Los escenarios se distribuyen en tres pruebas E2E.

Resultado: tres pruebas aprobadas.

El servicio SMTP de producción de la aplicación no se sustituye por un doble durante estos recorridos.

#### E2E-03 — Autorización administrativa

Archivo: `tests/test_autorizacion_e2e.py`.

Operación protegida: `POST /sucursales`.

| Entrada | Esperado | Obtenido |
| --- | ---: | ---: |
| Sin access token | 401 | 401 |
| Cliente autenticado | 403 | 403 |
| Personal sin permiso de sucursales | 403 | 403 |
| Personal con sucursales:escribir | 201 | 201 |

Se comprueba que los intentos rechazados no crean registros.

La solicitud autorizada crea una sucursal que posteriormente puede consultarse mediante las rutas públicas correspondientes.

Después del cierre de sesión, el access token anterior es rechazado.

Las cuentas de personal se preparan mediante fixtures y el emisor interno real de sesiones posterior a MFA.

Este recorrido demuestra autorización HTTP real, pero no constituye una prueba completa del inicio de sesión HTTP mediante TOTP.

### 13. Infraestructura SMTP de pruebas

Archivos:

- `tests/soporte_smtp.py`.
- `tests/test_password_reset_e2e.py`.

La infraestructura automatizada prepara:

- Autoridad certificadora temporal.
- Certificado de servidor con SAN y extensiones requeridas.
- Contenedor Mailpit.
- Puertos dinámicos publicados en loopback.
- SMTP con STARTTLS obligatorio.
- Confianza TLS mediante la CA temporal.
- Recuperación de mensajes mediante la API HTTP de Mailpit.
- Limpieza de contenedores y archivos temporales.

Imagen utilizada:

```text
axllent/mailpit@sha256:23a2ef85bc50853ab3093645d1d64679afd8887e89da5e48a88940c172591a4e
```

La imagen se fija mediante digest para evitar cambios inesperados asociados a etiquetas variables.

La validación manual previa comprobó una conexión TLS 1.3 con verificación del certificado y del nombre del servidor.

También comprobó que el servidor rechazaba el envío sin STARTTLS mediante una respuesta SMTP 530.

La API HTTP de Mailpit se utiliza exclusivamente en el entorno aislado de pruebas. No debe exponerse públicamente sin controles de acceso.

### 14. Ejecución independiente de recuperación SMTP

```bash
python -m unittest -v tests.test_password_reset_e2e
```

```text
Ran 3 tests in 5.387s

OK
```

Ejecución conjunta de autenticación, autorización y recuperación:

```bash
python -m unittest -v \
  tests.test_autenticacion_http \
  tests.test_autorizacion_e2e \
  tests.test_password_reset_e2e
```

```text
Ran 7 tests in 8.719s

OK
```

La ejecución conjunta contiene seis pruebas HTTP externas y una prueba de integración mediante TestClient.

### 15. Validación complementaria en PostgreSQL

Motor utilizado: PostgreSQL 17.12.

La comprobación se realizó mediante un contenedor temporal independiente del entorno institucional.

Revisión Alembic aplicada:

```text
20261129_rate_limit (head)
```

Se verificaron las nueve migraciones y las diez tablas de aplicación, además de `alembic_version`.

`alembic check` no detectó nuevas operaciones de actualización.

#### PG-AUTH-01 — Registro y recuperación

- Registro de Usuario y Cliente.
- Persistencia de credenciales Argon2id.
- Creación de dos sesiones.
- Solicitud y consumo de token de recuperación.
- Invalidación de las sesiones anteriores.
- Autenticación con la nueva contraseña.

El envío de correo se simuló en esta comprobación complementaria. El SMTP real se verificó separadamente mediante las pruebas E2E.

#### PG-RESET-01 — Consumo concurrente

Se enviaron dos solicitudes concurrentes de restablecimiento utilizando el mismo token.

Resultados obtenidos:

```text
HTTP 200
HTTP 400
```

Solo una solicitud pudo completar el restablecimiento.

#### PG-RATE-01 — Límite concurrente por IP

Se realizaron veinte solicitudes concurrentes desde el mismo origen de prueba.

| Respuesta | Cantidad |
| --- | ---: |
| Solicitudes admitidas | 10 |
| Solicitudes limitadas | 10 |

#### PG-ROLLBACK-01 — Reversión transaccional

Se provocó un fallo controlado durante la revocación de sesiones.

Se comprobó que la contraseña, la versión de autenticación, las sesiones y el estado del token conservaron sus valores anteriores al fallo.

Un reintento posterior completó correctamente el restablecimiento.

Estas comprobaciones complementarias no se suman a las 294 pruebas automatizadas ni a su porcentaje de cobertura.

### 16. Calidad estática y formato

Comandos ejecutados:

```bash
python -m ruff check .
python -m ruff format --check .
git diff --check
```

Resultados:

- Análisis estático aprobado.
- Formato aprobado.
- Sin errores de espacios reportados por Git.

Durante la validación de la suite se corrigieron los formatos de los archivos nuevos correspondientes a las pruebas SMTP.

No se conservaron modificaciones incidentales de formato en archivos ajenos al conjunto de cambios.

### 17. Aislamiento y limpieza

Las pruebas emplean bases de datos temporales y procesos independientes.

Las pruebas SMTP crean sus propios recursos y los eliminan al finalizar.

Se verificó que no permanecieran contenedores SMTP creados por las pruebas automatizadas.

Los contenedores ajenos a la ejecución no se eliminan.

Las variables de entorno utilizadas en las comprobaciones manuales se restauraron antes de ejecutar la suite completa.

No deben incorporarse al repositorio:

- Bases de datos temporales.
- Certificados privados de prueba.
- Archivos de entorno con secretos.
- Tokens de autenticación.
- Tokens de recuperación.
- Contraseñas.
- Informes generados innecesariamente.

### 18. Relación con los requisitos de calidad

| Requisito | Evidencia local |
| --- | --- |
| Mínimo de seis pruebas unitarias | 66 aprobadas (15 de contrato OpenAPI) |
| Mínimo de seis pruebas de integración | 205 aprobadas |
| Mínimo de tres pruebas E2E | 23 aprobadas |
| Cobertura global mínima de 85 % | 92,43 % |
| Validación de credenciales | Aprobada |
| Validación de JWT | Aprobada |
| Diferenciación HTTP 401 y 403 | Aprobada |
| Rotación y revocación de sesiones | Aprobada |
| Recuperación de uso único | Aprobada |
| Revocación tras restablecimiento | Aprobada |
| Persistencia y transacciones | Aprobadas |
| SMTP real de pruebas | Aprobado |
| Lint y formato | Aprobados localmente |

### 19. Limitaciones y verificaciones pendientes

Los resultados corresponden a la revisión local documentada.

La ejecución completa de la suite se realizó principalmente sobre SQLite temporal.

PostgreSQL se verificó mediante comprobaciones complementarias, pero no mediante la ejecución de toda la suite automatizada sobre dicho motor.

El flujo HTTP completo de autenticación multifactor de personal permanece pendiente.

La comprobación de persistencia del workflow debe coordinarse con la protección actual de las rutas de inventario.

La suite local aprobada no acredita automáticamente que GitHub Actions, GHCR o Kubero hayan validado esta misma revisión.

La integración remota, el pipeline y el despliegue institucional requieren evidencias independientes.

### 20. Referencias

- [README](../README.md).
- [Contrato compartido](../CONTRATO.md).
- [Progreso del equipo](../PROGRESO.md).
- [Diagramas](diagramas.md).
- [Autenticación y sesiones](autenticacion-sesiones.md).
- [Recuperación de contraseña](recuperacion-contrasena.md).
- [Segundo factor TOTP](totp.md).
- [Suite de pruebas](../tests/).
- [Configuración de cobertura](../.coveragerc).

### Actualización de evidencia OpenAPI — 29/11/2026

La validación local posterior al sexto commit incorpora 15 pruebas estáticas de contrato en `tests/test_openapi.py`, incluidas en el nivel unitario (51 anteriores + 15 de contrato). La suite completa registró 294 pruebas aprobadas en 84.060 segundos, sin fallos ni errores, con 92,43 % de cobertura (1703 sentencias, 1574 cubiertas y 129 sin cubrir). Se verificaron 23 operaciones (15 de negocio, 7 de autenticación y health), esquemas comunes de error, seguridad Bearer, respuestas 204 sin cuerpo, modelos de sesión y Retry-After. Ruff confirmó 101 archivos formateados. La medición anterior de 279 pruebas y 92,39 % se conserva como referencia histórica del sexto commit. Estos resultados son locales; no acreditan CI remoto ni despliegue.

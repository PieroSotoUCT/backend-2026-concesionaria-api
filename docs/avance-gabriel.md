# Avance de Gabriel — Parte 2

## Responsabilidades

Implementación de los módulos de clientes y sucursales, carga de datos ficticios mediante ORM, documentación y pruebas asociadas.

Este documento registra el avance individual de Gabriel. La integración general del proyecto corresponde al equipo.

## Estado general

- [x] Implementación de entidades, DTO, repositorios, servicios y rutas de clientes.
- [x] Implementación de entidades, DTO, repositorios, servicios y rutas de sucursales.
- [x] Implementación de las seis rutas HTTP asignadas.
- [x] Normalización del RUT y detección de duplicados.
- [x] Validación de formato de correo electrónico mediante `EmailStr`.
- [x] Rechazo de campos compuestos únicamente por espacios.
- [x] Manejo verificado de errores de integridad y rollback.
- [x] Unificación definitiva de los DTO de clientes.
- [x] Verificación de las respuestas HTTP documentadas en OpenAPI.
- [x] Seeder ORM con al menos dos registros por entidad.
- [x] Seeder con suficientes vehículos para demostrar paginación.
- [x] Prueba de relaciones ORM del seeder.
- [x] Prueba de rechazo de segunda ejecución del seeder.
- [ ] Verificación del seeder después de aplicar migraciones Alembic.
- [x] Archivo de pruebas HTTP manuales implementado y ampliado.
- [x] Pruebas automatizadas de clientes y sucursales.
- [x] Ampliación de pruebas para cubrir validaciones y conflictos de integridad.
- [ ] Prueba de persistencia después de reiniciar un proceso.
- [x] Documentos de módulos y diagramas actualizados.
- [x] Revisión de documentación y diagramas.
- [x] Verificación de Ruff en los archivos de responsabilidad individual.
- [x] Revisión de Git, commits y publicación de la rama.
- [ ] Verificación final de todos los criterios de entrega individual.

## Clientes

Endpoints implementados:

- `POST /clientes` — HTTP 201.
- `GET /clientes` — HTTP 200.
- `GET /clientes/{id}` — HTTP 200.

El servidor asigna automáticamente el ID.

Se utiliza SQLAlchemy ORM para registrar y consultar clientes.

El esquema `ClienteCrear` utiliza Pydantic para validar los datos de entrada.

Las validaciones incluyen:

- RUT de entre 3 y 20 caracteres.
- Nombre de entre 2 y 100 caracteres.
- Correo electrónico válido mediante `EmailStr`.
- Teléfono de entre 1 y 30 caracteres.
- Dirección de entre 1 y 200 caracteres.
- Rechazo de campos adicionales.
- Eliminación de espacios exteriores mediante `str_strip_whitespace=True`.

### Normalización y duplicidad del RUT

El RUT se normaliza mediante:

1. Eliminación de puntos.
2. Eliminación de espacios.
3. Conversión de letras a mayúsculas.

Se implementó una consulta previa para detectar RUT duplicados y una restricción UNIQUE en la base de datos.

Cuando se produce un conflicto de unicidad, el servicio devuelve:

- HTTP 409.
- Código `DUPLICATE_RESOURCE`.

También se implementó `_es_rut_duplicado()` para distinguir específicamente los conflictos de RUT de otros errores de integridad.

### Manejo transaccional

Se verificó que una violación real de unicidad produce un rollback completo.

La prueba comprobó que no quedaran inserciones parciales después del conflicto.

Se incorporaron pruebas automatizadas para verificar tanto la detección del error como su respuesta controlada.

## Sucursales

Endpoints implementados:

- `POST /sucursales` — HTTP 201.
- `GET /sucursales` — HTTP 200.
- `GET /sucursales/{id}` — HTTP 200.

El servidor asigna automáticamente el ID.

Se utiliza SQLAlchemy ORM para registrar, listar y consultar sucursales.

Las validaciones del DTO incluyen:

- Nombre de entre 2 y 100 caracteres.
- Dirección de entre 1 y 200 caracteres.
- Ciudad de entre 2 y 100 caracteres.
- Teléfono de entre 1 y 30 caracteres.
- Horario de atención de entre 1 y 120 caracteres.
- Rechazo de campos adicionales.
- Eliminación de espacios exteriores.
- Rechazo de valores compuestos únicamente por espacios.

Se realizaron comprobaciones de validación para los campos de sucursal y se incorporaron pruebas automatizadas para el módulo.

## Datos de demostración

Archivo: `app/datos_demo.py`

Comando de ejecución:

```bash
python -m app.datos_demo
```

El seeder carga datos ficticios mediante SQLAlchemy ORM y establece las relaciones entre las cuatro entidades.

### Registros comprobados

| Entidad | Cantidad |
|---|---:|
| Clientes | 2 |
| Sucursales | 2 |
| Vehículos | 11 |
| Reservas | 2 |
| **Total** | **17** |

### Prueba aislada del seeder

Se realizó una prueba utilizando SQLite en memoria mediante la variable de entorno:

`CONCESIONARIA_DATABASE_URL=sqlite://`

Resultados:

1. Inicialización de tablas ORM: correcta.
2. Primera ejecución del seeder: correcta.
3. Clientes registrados: 2.
4. Sucursales registradas: 2.
5. Vehículos registrados: 11.
6. Reservas registradas: 2.
7. Vehículos con sucursal válida: 11 de 11.
8. Reservas con cliente y vehículo válidos: 2 de 2.

Resultado:

```text
Clientes, sucursales, vehiculos, reservas: [2, 2, 11, 2]
Vehiculos con sucursal valida: 11 / 11
Reservas con relaciones validas: 2 / 2
RESULTADO: CORRECTO
```

### Paginación de vehículos

Se verificó el funcionamiento del servicio de paginación:

| Consulta | Resultado |
|---|---:|
| Primera página | 10 vehículos |
| Segunda página | 1 vehículo |
| Total | 11 vehículos |
| Total de páginas | 2 |

### Protección contra duplicaciones

El seeder verifica que las cuatro tablas estén vacías antes de insertar los datos.

Si encuentra registros existentes, rechaza la operación mediante:

`RuntimeError: Los datos demo requieren una base de datos completamente vacía.`

También se verificó que una segunda ejecución no modificara los registros existentes.

En una comprobación sobre la base SQLite temporal se conservaron los siguientes conteos:

```text
Clientes, sucursales, vehiculos, reservas: [3, 3, 11, 2]
CORRECTO: registros conservados
```

### Pendientes del seeder

- Verificar su ejecución después de aplicar migraciones Alembic en una base temporal.
- Coordinar con Piero cualquier integración opcional de la carga de datos desde `app/main.py`.

## Pruebas de clientes y sucursales

Se implementaron pruebas aisladas utilizando:

- `unittest`.
- `FastAPI TestClient`.
- SQLAlchemy.
- SQLite en memoria.
- `unittest.mock.patch` para aislar las sesiones de prueba.

Comando ejecutado:

```bash
python -m unittest tests.test_clientes tests.test_sucursales -v
```

### Resultado final

**14 pruebas automatizadas aprobadas.**

| Módulo | Pruebas aprobadas |
|---|---:|
| Clientes | 9 |
| Sucursales | 5 |
| **Total** | **14** |

### Casos comprobados de clientes

- Creación de clientes.
- Normalización del RUT.
- Listado de clientes.
- Consulta de clientes existentes.
- Respuesta 404 para clientes inexistentes.
- Respuesta 409 para RUT duplicados.
- Validación de correo electrónico.
- Respuesta 422 para datos faltantes.
- Distinción entre errores de unicidad y otros errores de integridad.
- Conflicto real de unicidad y rollback.

### Casos comprobados de sucursales

- Creación y asignación automática de ID.
- Validación de datos incorrectos.
- Listado de sucursales.
- Consulta de sucursales existentes.
- Respuesta 404 para sucursales inexistentes.

### Comprobaciones adicionales

Se realizaron comprobaciones directas con Pydantic para verificar el rechazo de campos compuestos únicamente por espacios, tanto en clientes como en sucursales.

También se comprobó el rechazo de correos inválidos y campos adicionales.

### Pruebas HTTP manuales

Archivo:

`tests_manual/clientes_sucursales.http`

Se preparó y amplió el archivo de solicitudes para REST Client de Visual Studio Code.

Incluye operaciones de creación, listado y consulta, además de solicitudes para comprobar errores de validación, recursos inexistentes y RUT duplicados.

Las solicitudes adicionales preparadas no se consideran automáticamente pruebas manuales ejecutadas.

### Pendiente de pruebas

- Comprobar persistencia después de reiniciar un proceso de aplicación.
- Completar el registro de ejecución individual de todas las solicitudes HTTP manuales.

## Documentación

Se actualizaron los siguientes archivos:

- `docs/clientes-sucursales.md`: descripción de los módulos, endpoints, validaciones y errores.
- `docs/diagramas.md`: diagramas de clases y datos, atributos, claves y relaciones.
- `docs/avance-gabriel.md`: registro actualizado del trabajo individual y sus evidencias.

Se revisaron las relaciones entre clientes, sucursales, vehículos y reservas, además de las claves primarias, foráneas y la restricción UNIQUE del RUT.

## Calidad del código

Se ejecutó Ruff sobre los archivos correspondientes a clientes, sucursales, seeder y pruebas.

Resultado:

```text
All checks passed!
```

También se ejecutó Ruff sobre el proyecto completo.

En esa revisión se encontraron nueve observaciones en archivos compartidos y módulos de vehículos y reservas. Estas observaciones no corresponden a los archivos de mi responsabilidad que fueron verificados individualmente.

Se ejecutó:

```bash
git diff --check
```

Resultado: sin observaciones.

## Calidad y Git

Rama de trabajo:

`feat/parte-2-clientes-sucursales`

Se registraron ocho commits en el historial de trabajo de la rama.

### Commit final

`28598f6`

Mensaje:

`feat(clientes-sucursales): completar validaciones, seeder y documentación`

El commit incluye:

- Validaciones adicionales.
- Manejo de conflictos de integridad.
- Ampliación del seeder.
- Actualización de esquemas.
- Ampliación de pruebas.
- Documentación y diagramas.

Se publicó correctamente la rama en GitHub.

### Pull Request

Pull Request: [#5 — backend-2026-concesionaria-api](https://github.com/PieroSotoUCT/backend-2026-concesionaria-api/pull/5)

Rama de origen:

Rama de destino:

`main`

El commit `28598f6` aparece en el Pull Request.

Estado: abierto, pendiente de revisión e integración por parte del equipo.

## Estado de entrega

La implementación individual de los módulos de clientes y sucursales se encuentra completada y publicada para revisión.

Se verificaron las operaciones HTTP asignadas, las validaciones, la normalización del RUT, la restricción de unicidad, el manejo transaccional y las relaciones ORM.

Se obtuvieron 14 pruebas automatizadas aprobadas y Ruff pasó correctamente en los archivos correspondientes a mi responsabilidad.

El seeder fue probado en SQLite en memoria, generando 17 registros relacionados y permitiendo demostrar la paginación de vehículos.

La documentación de módulos y diagramas fue actualizada y el trabajo se publicó mediante el Pull Request #5.

### Verificaciones que permanecen pendientes

- Ejecución del seeder después de aplicar migraciones Alembic en una base temporal.
- Prueba de persistencia después de reiniciar un proceso.
- Revisión e integración del Pull Request por parte del equipo.

La responsabilidad individual de implementación de Gabriel está completada. Las verificaciones pendientes y la integración general deben distinguirse de las actividades de desarrollo ya finalizadas.

La implementación de vehículos, reservas y componentes compartidos corresponde a sus respectivos responsables.

## Integracion de autenticacion

Contrato vigente: `/auth/registro` incorpora credenciales del cliente y
`/auth/login` emite una sesion solo tras validar RUT y contrasena. Para el
proceso de recuperacion de cliente, el servicio compartido ofrece
`restablecer_contrasena_cliente(cliente_id, nueva_contrasena)`: debe llamarse
solo despues de validar el mecanismo de recuperacion; invalida versiones de
access y todas las familias refresh del cliente. El contrato completo esta en
[`autenticacion-sesiones.md`](autenticacion-sesiones.md).
---

# Avance de Gabriel — Entrega III

## 1. Identificación

- Integrante: Gabriel Rivas Sánchez.
- Proyecto: backend-2026-concesionaria-api.
- Rama: `feat/entrega-iii-gabriel`.
- Fecha de validación local: 29 de noviembre de 2026.
- Revisión de implementación: `6c579c8`.

## 2. Continuidad de las entregas

### Entrega I

Responsabilidades principales:

- Implementación del módulo de clientes.
- Implementación del módulo de sucursales.
- Entidades del dominio.
- DTO de entrada y salida.
- Repositorios.
- Servicios y validaciones.
- Endpoints HTTP.
- Pruebas de comportamiento.

### Entrega II

- Adaptación de clientes y sucursales a SQLAlchemy ORM.
- Integración con la persistencia compartida.
- Conservación de los contratos HTTP.
- Validación de restricciones de integridad.
- Pruebas con bases de datos temporales.
- Documentación de entidades y relaciones.

### Entrega III

- Identidad de autenticación independiente.
- Entidad Usuario y migraciones.
- Registro público mediante correo electrónico.
- Protección de contraseñas mediante Argon2id.
- Estado de cuenta y limitación de intentos.
- Consulta de identidad autenticada.
- Autorización de clientes y sucursales.
- Recuperación segura de contraseña.
- Revocación de sesiones tras restablecimiento.
- Integración SMTP.
- Pruebas unitarias, de integración y E2E.
- Actualización de documentación técnica.

## 3. Integración con el equipo

La rama de trabajo se creó desde main después de incorporar la contribución de Piero correspondiente al PR número 10.

Revisión de main utilizada como base:

`43d64ad59c7ffff2bb466f567c0a5df994024519`

Posteriormente se integró localmente la rama:

`origin/feat/entrega-iii-roberto`

Commit de integración:

`00c94c0`

La integración permitió trabajar sobre los contratos compartidos de autenticación, sesiones y persistencia sin duplicar las responsabilidades de los demás integrantes.

El commit de integración no se contabiliza como uno de los seis commits individuales de implementación.

## 4. Distribución de responsabilidades

| Integrante | Responsabilidades principales |
| --- | --- |
| Gabriel Rivas | Identidad, credenciales, clientes, sucursales y recuperación de contraseña. |
| Roberto González | JWT de acceso, refresh tokens, sesiones, rotación, revocación y reservas. |
| Piero Soto | TOTP, autorización de inventario, contenedores, CI/CD e infraestructura. |

Las responsabilidades compartidas requieren coordinación mediante contratos de servicios, modelos y migraciones.

## 5. Commits individuales de Entrega III

### Commit 1

`ab1bc92`

`feat(auth): implementar hashing Argon2id y compatibilidad PBKDF2`

Contribuciones:

- Incorporación de Argon2id.
- Política de contraseñas entre 12 y 128 caracteres.
- Verificación de credenciales.
- Compatibilidad con hashes PBKDF2 heredados.
- Detección de hashes que requieren actualización.
- Once pruebas específicas de contraseñas.

Resultado acumulado: 83 pruebas aprobadas.

### Commit 2

`fbf54da`

`feat(usuarios): incorporar entidad Usuario y migracion ORM`

- Identidad independiente de Cliente.
- Correo de autenticación único.
- Asociación opcional y única con Cliente.
- Restricciones de rol y estado.
- Contadores de intentos fallidos.
- Bloqueo temporal.
- Migración de cuentas existentes.
- Catorce pruebas ORM específicas.

Resultado acumulado: 97 pruebas aprobadas.

### Commit 3

`e5ed8ea`

`feat(auth): implementar registro por correo y seguridad de credenciales`

- Registro público mediante correo.
- Asignación del rol cliente desde el servidor.
- Normalización del correo de autenticación.
- Creación transaccional de Cliente y Usuario.
- Inicio de sesión mediante correo y contraseña.
- Respuesta genérica ante credenciales incorrectas.
- Limitación de intentos de autenticación.
- Actualización de hashes heredados.
- Integración con sesiones y revocación.
- Dieciocho pruebas de autenticación de usuarios.

Resultado acumulado: 115 pruebas aprobadas.

### Commit 4

`4a227d4`

`feat(auth): implementar usuario actual y autorizacion por permisos`

- Endpoint GET /auth/me.
- Validación del estado persistido de Usuario.
- Verificación de vigencia de sesiones.
- Autorización mediante permisos.
- Control de propiedad de clientes.
- Protección de creación de sucursales.
- Integración con permisos de inventario.
- Diferenciación entre HTTP 401 y HTTP 403.
- Veintitrés pruebas de autorización.

Resultado acumulado: 138 pruebas aprobadas.

### Commit 5

`a65e144`

`feat(auth): implementar recuperacion segura de contrasena y revocacion de sesiones`

- Consolidación de credenciales en Usuario.
- Eliminación de la contraseña heredada de Cliente.
- Persistencia de tokens de recuperación.
- JWT con propósito y audiencia específicos.
- Vigencia de quince minutos.
- Almacenamiento de huellas SHA-256.
- Consumo único y transaccional.
- Actualización de contraseña mediante Argon2id.
- Revocación de sesiones anteriores.
- Invalidación de otros tokens de recuperación.
- Servicio SMTP con STARTTLS o TLS implícito.
- Limitación persistida de solicitudes por IP.
- Respuestas genéricas de recuperación.
- Protección de información sensible en respuestas.
- Pruebas de concurrencia y rollback.

Resultado acumulado: 278 pruebas aprobadas.

### Commit 6

`6c579c8`

`test(e2e): validar recuperacion SMTP real y autorizacion HTTP`

- Infraestructura SMTP automatizada mediante Mailpit.
- Imagen Docker fijada mediante digest.
- Certificados temporales para STARTTLS.
- Recepción y lectura real de correos.
- Sustitución del doble de correo en recuperación E2E.
- Verificación del rechazo de tokens reutilizados.
- Verificación del rechazo de contraseñas anteriores.
- Invalidación de sesiones previas.
- Prueba HTTP externa de autorización administrativa.
- Limpieza de recursos temporales.

Resultado acumulado: 279 pruebas aprobadas.

## 6. Cumplimiento del requisito de commits

| Indicador | Resultado |
| --- | ---: |
| Mínimo individual exigido | 5 |
| Commits individuales realizados | 6 |
| Commits adicionales sobre el mínimo | 1 |

Los seis commits contienen cambios funcionales o pruebas significativas de Entrega III.

La actualización documental constituye un conjunto de cambios posterior, todavía pendiente de confirmar al redactar este apartado.

La integración remota de la rama y su Pull Request requieren verificación independiente.

## 7. Decisiones técnicas

### 7.1. Separación entre Cliente y Usuario

Cliente representa la información comercial.

Usuario representa la identidad de autenticación.

Esta separación permite administrar clientes sin credenciales y cuentas de personal sin asociación comercial.

Las restricciones ORM protegen la coherencia entre el rol y la asociación con Cliente.

### 7.2. Protección de contraseñas

Se utiliza Argon2id para las contraseñas nuevas.

Las credenciales heredadas pueden verificarse mediante PBKDF2 y actualizarse después de una autenticación exitosa.

Las contraseñas no se almacenan en texto plano.

### 7.3. Limitación de intentos

El inicio de sesión incorpora un máximo de cinco intentos fallidos y un bloqueo temporal de quince minutos.

Las respuestas de autenticación no distinguen públicamente entre una cuenta inexistente y una contraseña incorrecta.

La recuperación utiliza límites independientes para evitar que sus solicitudes bloqueen directamente el inicio de sesión.

### 7.4. Autorización

La autenticación verifica identidad y vigencia de sesión.

La autorización comprueba permisos y propiedad de recursos.

Las dependencias compartidas permiten aplicar estos controles sin duplicarlos en cada servicio de negocio.

### 7.5. Recuperación de contraseña

El token de recuperación utiliza una audiencia y un propósito diferentes de los access tokens.

La base de datos almacena su huella y su estado de consumo.

El JWT firmado por sí solo no garantiza el uso único.

Por ello, el consumo se verifica y actualiza mediante persistencia transaccional.

### 7.6. Atomicidad y revocación

El restablecimiento coordina dentro de una transacción:

1. Consumo del token.
2. Actualización del hash de contraseña.
3. Incremento de la versión de autenticación.
4. Revocación de refresh tokens anteriores.
5. Invalidación de otros tokens de recuperación.

Si una operación falla, se revierten los cambios asociados.

La comprobación de la versión persistida permite rechazar access tokens emitidos antes del restablecimiento.

### 7.7. Limitación de solicitudes de recuperación

Se aplican dos controles independientes:

- Tres solicitudes por cuenta en quince minutos.
- Diez solicitudes por IP en quince minutos.

La dirección IP se representa mediante una huella HMAC-SHA256.

El contador por IP se actualiza mediante operaciones atómicas compatibles con SQLite y PostgreSQL.

La configuración de proxies confiables debe verificarse en el entorno institucional.

### 7.8. SMTP real en pruebas E2E

Las pruebas unitarias utilizan dobles controlados cuando corresponde aislar el comportamiento del servicio.

Las pruebas E2E de recuperación utilizan el servicio SMTP real de la aplicación y un contenedor Mailpit.

Esto permite verificar el recorrido completo desde la solicitud HTTP hasta la recepción y utilización del token.

## 8. Migraciones aportadas

Consultar [diagramas.md](diagramas.md) para la especificación y las evidencias correspondientes.

## 9. Endpoints de responsabilidad directa

Consultar [autenticacion-sesiones.md](autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 10. Matriz de autorización

Consultar [../CONTRATO.md](../CONTRATO.md) para la especificación y las evidencias correspondientes.

## 11. Resultados de validación

### Suite integrada

| Nivel | Pruebas aprobadas |
| --- | ---: |
| Unitarias | 66 |
| Integración | 205 |
| E2E | 23 |
| Total | 294 |

Cobertura global: 92,43 %.

Umbral exigido: 85 %.

Diferencia favorable: 7,43 puntos porcentuales.

Estos resultados corresponden a la suite integrada del equipo, no exclusivamente a pruebas de autoría individual.

### Evolución durante la implementación

| Etapa | Pruebas aprobadas |
| --- | ---: |
| Base de Piero | 62 |
| Integración local de Roberto | 72 |
| Commit individual 1 | 83 |
| Commit individual 2 | 97 |
| Commit individual 3 | 115 |
| Commit individual 4 | 138 |
| Commit individual 5 | 278 |
| Commit individual 6 | 279 |
| Commit individual 7 (`90fd884`) — Contrato OpenAPI | 294 |

### Calidad estática

- Ruff check: aprobado.
- Ruff format check: aprobado.
- Cobertura global: aprobada.
- Pruebas completas: aprobadas.
- Limpieza de infraestructura SMTP: comprobada.

## 12. Validación complementaria en PostgreSQL

Consultar [evidencias-pruebas.md](evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 13. Retroalimentación y continuidad

Se conservaron los contratos comerciales y las responsabilidades desarrolladas durante las entregas anteriores.

Se incorporaron mejoras de persistencia, seguridad, autorización, transacciones y pruebas automatizadas.

No se atribuyen estas mejoras a comentarios específicos del docente sin disponer de un registro verificable de dichos comentarios.

La retroalimentación formal deberá incorporarse cuando exista evidencia disponible.

## 14. Limitaciones y coordinación pendiente

- Integración remota de la rama mediante Pull Request.
- Validación de GitHub Actions sobre la revisión integrada.
- Coordinación de las comprobaciones HTTP protegidas del pipeline.
- Integración HTTP completa del login de personal mediante TOTP.
- Clave foránea física entre FactorTotp y Usuario.
- Configuración institucional de secretos y proxies.
- Validación del despliegue en Kubero.
- Verificación de persistencia y recuperación institucional.

Los resultados locales no sustituyen las evidencias de integración y despliegue remoto.

## 15. Uso de herramientas de asistencia

Se utilizó ChatGPT como herramienta de asistencia para:

- Planificación de la implementación.
- Explicación de conceptos y comandos.
- Propuestas de código y documentación.
- Diagnóstico de errores.
- Diseño y revisión de pruebas.
- Análisis de resultados.
- Preparación de la defensa técnica.

Las propuestas fueron incorporadas al entorno local, ejecutadas y verificadas mediante las herramientas del proyecto.

Las contribuciones de otros integrantes se mantienen diferenciadas de las responsabilidades individuales.

El uso de asistencia no sustituye la comprensión del código ni la responsabilidad sobre su implementación y defensa.

## 16. Referencias

- [README](../README.md).
- [Contrato compartido](../CONTRATO.md).
- [Progreso del equipo](../PROGRESO.md).
- [Clientes y sucursales](clientes-sucursales.md).
- [Autenticación y sesiones](autenticacion-sesiones.md).
- [Recuperación de contraseña](recuperacion-contrasena.md).
- [Segundo factor TOTP](totp.md).
- [Diagramas](diagramas.md).
- [Evidencias de pruebas](evidencias-pruebas.md).

### Actualización de evidencia OpenAPI — 29/11/2026

La validación local posterior al sexto commit incorpora 15 pruebas estáticas de contrato en `tests/test_openapi.py`, incluidas en el nivel unitario (51 anteriores + 15 de contrato). La suite completa registró 294 pruebas aprobadas en 84.060 segundos, sin fallos ni errores, con 92,43 % de cobertura (1703 sentencias, 1574 cubiertas y 129 sin cubrir). Se verificaron 23 operaciones (15 de negocio, 7 de autenticación y health), esquemas comunes de error, seguridad Bearer, respuestas 204 sin cuerpo, modelos de sesión y Retry-After. Ruff confirmó 101 archivos formateados. La medición anterior de 279 pruebas y 92,39 % se conserva como referencia histórica del sexto commit. Estos resultados son locales; no acreditan CI remoto ni despliegue.

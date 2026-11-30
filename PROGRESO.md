# Progreso del equipo

Proyecto de Desarrollo de Backend — Universidad Católica de Temuco.

Este documento registra la evolución del proyecto, las contribuciones individuales, las evidencias de implementación y las actividades pendientes de integración.

Última actualización: 29 de noviembre de 2026.

## 1. Integrantes

| Integrante       | Responsabilidad principal                                      |
| ---------------- | -------------------------------------------------------------- |
| Piero Soto       | Base compartida, vehículos, infraestructura e integración.     |
| Gabriel Rivas    | Clientes, sucursales, identidad, recuperación y documentación. |
| Roberto González | Reservas, sesiones de autenticación y pruebas.                 |

El equipo está compuesto por tres integrantes.

La autorización docente respecto del tamaño del grupo permanece pendiente de confirmación, considerando que la guía describe grupos de cuatro o cinco integrantes.

## 2. Evolución del proyecto

### 2.1. Entrega I — API y lógica de negocio

La primera etapa estableció los módulos principales de la concesionaria, sus responsabilidades y las reglas de negocio compartidas.

Se definieron:

- Clientes.
- Sucursales.
- Vehículos.
- Reservas.
- DTO de entrada y salida.
- Repositorios.
- Servicios.
- Routers.
- Manejo compartido de errores.
- Contratos de comunicación entre módulos.

La organización del proyecto permitió distribuir responsabilidades mediante ramas individuales y Pull Requests.

Las reglas de negocio establecidas en esta etapa se conservaron durante las entregas posteriores.

### 2.2. Entrega II — Persistencia mediante ORM

Las cuatro entidades de negocio fueron trasladadas a SQLAlchemy ORM.

Alembic administra el esquema y sus migraciones.

Se incorporaron:

- Persistencia relacional.
- Claves primarias y foráneas.
- Relaciones uno a muchos.
- Restricciones de integridad.
- Transacciones compartidas.
- Repositorios basados en sesiones ORM.
- Carga de datos ficticios.
- Diagramas de entidades y arquitectura.
- Pruebas de persistencia e integración.

La API mantuvo las 15 operaciones de negocio y el endpoint `GET /health`.

#### Evidencias históricas

En una base nueva, Alembic y el seeder generaron:

| Entidad    | Registros |
| ---------- | --------: |
| Clientes   |         2 |
| Sucursales |         2 |
| Vehículos  |        11 |
| Reservas   |         2 |

Se verificaron OpenAPI, 16 solicitudes HTTP de los cuatro módulos y un reinicio real de Uvicorn sin volver a ejecutar el seeder.

El dato actualizado permaneció disponible después del reinicio.

El documento de progreso anterior registró 66 pruebas aprobadas y una cobertura local integrada de 85,30 %.

Estas cifras se conservan como antecedentes históricos y no representan la medición actual de la Entrega III.

Los procedimientos reproducibles se documentan en [docs/evidencias-pruebas.md](docs/evidencias-pruebas.md).

### 2.3. Entrega III — Seguridad, testing e infraestructura

La tercera etapa amplía el proyecto mediante mecanismos de autenticación, autorización, recuperación de credenciales, testing e infraestructura.

La implementación conserva las entidades comerciales, las relaciones ORM y las reglas de negocio anteriores.

La seguridad se incorpora de manera transversal, evitando duplicar mecanismos de autenticación entre módulos.

## 3. Aportes históricos por integrante

### 3.1. Piero Soto

Responsabilidades desarrolladas durante las entregas anteriores:

- Conexión y configuración de la base de datos.
- Migraciones iniciales.
- Contrato y errores compartidos.
- Repositorio de vehículos.
- Cinco operaciones HTTP de vehículos.
- CRUD completo de vehículos.
- Filtros, ordenamiento y paginación.
- Pruebas aisladas.
- Integración de módulos.

El módulo de vehículos procesa vencimientos dentro de la misma sesión y transacción de la operación principal.

El historial individual se encuentra en [docs/avance-piero.md](docs/avance-piero.md).

### 3.2. Gabriel Rivas

- Entidades de clientes y sucursales.
- DTO de entrada y salida.
- Repositorios ORM.
- Servicios y reglas de negocio.
- Seis operaciones HTTP.
- Normalización del RUT.
- Restricciones de unicidad.
- Validación de correos.
- Manejo de errores de integridad.
- Seeder ORM de las cuatro entidades.
- Diagramas.
- Pruebas automatizadas.
- Documentación técnica.

El historial individual se encuentra en [docs/avance-gabriel.md](docs/avance-gabriel.md).

Los diagramas se mantienen en [docs/diagramas.md](docs/diagramas.md).

### 3.3. Roberto González

- Entidad Reserva.
- Repositorio de reservas.
- Servicios y operaciones HTTP.
- Reglas de disponibilidad.
- Cancelación de reservas.
- Procesamiento de vencimientos.
- Coordinación del estado de vehículos.
- Pruebas de integración ORM.
- Evidencias de funcionamiento.

Los commits históricos con autor `Dev Reservas` se encuentran atribuidos en su documento individual.

Consultar [docs/avance-roberto.md](docs/avance-roberto.md).

Los autores, fechas y commits históricos se conservan sin reescribir el historial de trabajo.

## 4. Estado de integración de la Entrega III

### 4.1. Base de integración

La rama individual de Gabriel se creó desde `main` después de incorporar los cambios correspondientes al Pull Request número 10 de Piero.

Referencia de main utilizada:

`43d64ad`

Rama individual:

`feat/entrega-iii-gabriel`

Posteriormente se incorporó localmente la rama de Roberto:

`origin/feat/entrega-iii-roberto`

Commit de integración local:

`00c94c0`

La incorporación permitió trabajar sobre los mecanismos de sesiones y autorización desarrollados por Roberto, evitando implementar sistemas de autenticación incompatibles.

### 4.2. Referencias remotas

| Referencia                        | Estado comprobado                                                    |
| --------------------------------- | -------------------------------------------------------------------- |
| `origin/main`                     | Incorporada en la rama local.                                        |
| `origin/feat/entrega-iii-piero`   | Sin commits adicionales pendientes de incorporar.                    |
| `origin/feat/entrega-iii-roberto` | Sin commits adicionales pendientes de incorporar.                    |
| Pull Request 10                   | Integrado en main.                                                   |
| Pull Request 11                   | Incorporado localmente; integración remota definitiva por confirmar. |

La comprobación de las referencias se realizó mediante Git después de actualizar la información remota.

La ausencia de commits en las comparaciones indica que la rama local contiene las revisiones remotas consultadas en ese momento.

No implica que la rama individual ya esté publicada ni que sus cambios estén incorporados definitivamente en main.

## 5. Entrega III — Responsabilidades y estado

### 5.1. Gabriel Rivas — Identidad y recuperación

- [x] Entidad Usuario independiente de Cliente.
- [x] Relación opcional y única entre Usuario y Cliente.
- [x] Roles de cliente y personal.
- [x] Estado persistido de la cuenta.
- [x] Registro público mediante correo electrónico.
- [x] Asignación del rol desde el servidor.
- [x] Hash de contraseñas mediante Argon2id.
- [x] Política de contraseñas de 12 a 128 caracteres.
- [x] Compatibilidad con hashes PBKDF2 heredados.
- [x] Actualización de hashes heredados.
- [x] Migración de credenciales desde Cliente hacia Usuario.
- [x] Inicio de sesión mediante correo electrónico.
- [x] Control persistido de intentos fallidos.
- [x] Bloqueo temporal de autenticación.
- [x] Respuestas genéricas ante credenciales incorrectas.
- [x] Endpoint de usuario actual.
- [x] Autorización de clientes y sucursales.
- [x] Protección de datos comerciales de clientes.
- [x] Recuperación mediante JWT de propósito específico.
- [x] Expiración de tokens de recuperación.
- [x] Almacenamiento de huellas de tokens.
- [x] Consumo atómico de tokens de uso único.
- [x] Servicio SMTP con validación TLS.
- [x] Respuestas genéricas de recuperación.
- [x] Limitación de solicitudes por cuenta.
- [x] Limitación persistida de solicitudes por IP.
- [x] Revocación de access y refresh anteriores.
- [x] Revocación de otros tokens de recuperación pendientes.
- [x] Pruebas unitarias.
- [x] Pruebas de integración.
- [x] Pruebas E2E mediante HTTP real.
- [x] Pruebas E2E mediante SMTP real y Mailpit.
- [x] Verificación complementaria en PostgreSQL.
- [x] Cobertura local superior al mínimo exigido.
- [x] Seis commits individuales significativos.
- [ ] Auditoría documental final.
- [ ] Commit de documentación.
- [ ] Publicación de la rama individual.
- [ ] Pull Request individual.
- [ ] Integración definitiva en main.

### 5.2. Roberto González — Sesiones y reservas

La implementación incorporada localmente proporciona:

- [x] Access JWT.
- [x] Validación de firma y claims.
- [x] Refresh tokens opacos.
- [x] Almacenamiento de hashes de refresh.
- [x] Rotación de refresh tokens.
- [x] Detección de reutilización.
- [x] Revocación de familias de sesiones.
- [x] Logout.
- [x] Versiones de autenticación.
- [x] Transporte mediante cookies para navegador.
- [x] Protección CSRF.
- [x] Integración de autorización en reservas.
- [x] Derivación del cliente desde la identidad autenticada.
- [x] Listado de reservas propias.
- [x] Protección de reservas ajenas.
- [x] Restricción de reserva activa única.
- [x] Pruebas de sesiones y concurrencia.
- [ ] Confirmación de integración remota definitiva.

Los detalles de sesiones y coordinación se encuentran en [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md).

La atribución de sus cambios se conserva mediante su rama, sus commits y su Pull Request.

### 5.3. Piero Soto — Inventario e infraestructura

La base incorporada contiene:

- [x] Servicio interno de activación TOTP.
- [x] Servicio interno de desafíos TOTP.
- [x] Verificación de códigos de segundo factor.
- [x] Almacenamiento cifrado de secretos TOTP.
- [x] Pruebas del servicio TOTP.
- [x] Dockerfile.
- [x] Configuración Docker Compose.
- [x] PostgreSQL 17.
- [x] Adminer.
- [x] Workflow de verificación para PR y main.
- [x] Evidencia histórica de persistencia en contenedores.
- [ ] Integración HTTP completa del inicio de sesión de personal.
- [ ] Coordinación definitiva de cuentas y factores TOTP.
- [ ] Confirmar en CI remoto la persistencia del catálogo público.
- [ ] Verificación del pipeline con los cambios integrados.
- [ ] Publicación de imagen validada en GHCR.
- [ ] Despliegue institucional en Kubero.
- [ ] Evidencia de despliegue y revisión publicada.
- [ ] Verificación de persistencia y rollback institucional.

Las escrituras de inventario requieren permisos explícitos de personal y MFA. El listado y el detalle de vehículos son públicos.

La coordinación de emisión de sesiones de personal debe respetar los contratos de autenticación compartidos.

Consultar [docs/totp.md](docs/totp.md).

## 6. Arquitectura de seguridad integrada

Consultar [docs/autenticacion-sesiones.md](docs/autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 7. Estado de las operaciones HTTP

Consultar [CONTRATO.md](CONTRATO.md) para la especificación y las evidencias correspondientes.

## 8. Evolución de las migraciones

Consultar [docs/diagramas.md](docs/diagramas.md) para la especificación y las evidencias correspondientes.

## 9. Evidencias de testing

### 9.1. Resultados históricos

Los resultados siguientes corresponden a momentos diferentes del desarrollo y no deben interpretarse como mediciones de una misma revisión.

| Etapa o entorno                            | Pruebas aprobadas |           Cobertura |
| ------------------------------------------ | ----------------: | ------------------: |
| Registro histórico del proyecto integrado  |                66 |             85,30 % |
| Base de Piero en Linux                     |                62 |             91,37 % |
| Base de Piero en Windows                   |                62 |             80,39 % |
| Base local antes de incorporar a Roberto   |                62 |             91,37 % |
| Base local después de incorporar a Roberto |                72 | No registrada aquí. |
| Suite local anterior (commit 6) | 279 | 92,39 % |
| Implementación local actual                |               294 |             92,43 % |

Las cifras anteriores de Piero se conservan como evidencia de su trabajo de infraestructura.

La medición actual de 92,43 % corresponde a la ejecución local integrada realizada durante el desarrollo de Gabriel.

No corresponde todavía a una ejecución confirmada del pipeline remoto de GitHub Actions.

### 9.2. Clasificación de las pruebas actuales

| Nivel       | Cantidad | Descripción                                                  |
| ----------- | -------: | ------------------------------------------------------------ |
| Unitarias   |       66 | Funciones de seguridad, JWT, contraseñas y SMTP aislado.     |
| Integración |      205 | Servicios, repositorios, ORM, migraciones y HTTP en proceso. |
| E2E         |       23 | Solicitudes HTTP externas contra servidores reales.          |
| Total       |      294 | Suite completa.                                              |

La clasificación considera el alcance y las dependencias utilizadas por cada prueba.

Las pruebas con base de datos o servicios integrados no se clasifican como unitarias únicamente por utilizar unittest.

Las pruebas HTTP mediante TestClient se clasifican como integración cuando no utilizan un servidor externo.

Las pruebas E2E ejecutan solicitudes HTTP contra procesos reales de Uvicorn.

### 9.3. Cobertura global

| Indicador               | Resultado |
| ----------------------- | --------: |
| Pruebas ejecutadas      |       294 |
| Pruebas aprobadas       |       294 |
| Fallos                  |         0 |
| Errores                 |         0 |
| Sentencias medidas      |      1703 |
| Sentencias cubiertas    |      1574 |
| Sentencias no cubiertas |       129 |
| Cobertura global        |   92,43 % |
| Umbral mínimo           |   85,00 % |

La cobertura supera el umbral mínimo en 7,43 puntos porcentuales.

### 9.4. Cobertura de módulos relevantes

| Módulo                           | Cobertura |
| -------------------------------- | --------: |
| Router de autenticación          |  100,00 % |
| Router de clientes               |  100,00 % |
| Router de sucursales             |  100,00 % |
| Repositorio de usuarios          |  100,00 % |
| Repositorio de recuperación      |  100,00 % |
| Servicio SMTP                    |  100,00 % |
| Servicio de sucursales           |  100,00 % |
| Servicio de recuperación         |   98,48 % |
| Servicio de limitación por IP    |   96,97 % |
| Servicio de clientes             |   96,15 % |
| Esquemas de autenticación        |   94,55 % |
| Funciones de seguridad           |   91,41 % |
| Dependencias de autorización     |   91,07 % |
| Repositorio de limitación por IP |   86,36 % |
| Servicio de autenticación        |   83,25 % |

La cobertura global no significa que todos los módulos individuales superen el 85 %.

Tampoco demuestra por sí sola la ausencia de vulnerabilidades o errores de implementación.

Los resultados deben interpretarse junto con los escenarios funcionales y las pruebas de concurrencia.

### 9.5. Casos de seguridad comprobados

- Contraseña correcta e incorrecta.
- Longitud mínima y máxima.
- Hash Argon2id.
- Compatibilidad con PBKDF2.
- Correo de autenticación normalizado.
- Duplicidad de correo.
- Duplicidad de RUT.
- Rechazo de asignación pública de roles.
- Estado de cuenta inactivo.
- Intentos fallidos.
- Bloqueo temporal.
- JWT alterado.
- JWT expirado.
- Algoritmo no permitido.
- Audiencia incorrecta.
- Emisor incorrecto.
- Propósito incorrecto.
- Ausencia de access token.
- Permisos insuficientes.
- Acceso a recursos ajenos.
- Refresh reutilizado.
- Refresh revocado.
- Logout.
- Recuperación válida.
- Recuperación inválida.
- Reutilización de token de recuperación.
- Contraseña anterior rechazada.
- Nueva contraseña aceptada.
- Revocación de sesiones anteriores.
- Límites de recuperación.
- Consumo concurrente de tokens.
- Rollback ante fallos transaccionales.

## 10. Evidencias E2E

Consultar [docs/evidencias-pruebas.md](docs/evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 11. Validación complementaria en PostgreSQL

Consultar [docs/evidencias-pruebas.md](docs/evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 12. Calidad del código

Se utilizaron las siguientes herramientas:

- Ruff para análisis estático.
- Ruff para comprobación de formato.
- unittest para testing.
- coverage.py para medición de cobertura.
- Alembic para validación de migraciones.
- Git para comprobación de cambios.

Comandos principales:

```bash
python -m ruff check .
python -m ruff format --check .
python -m unittest discover -s tests -v
git diff --check
```

Las comprobaciones realizadas sobre la implementación de referencia finalizaron correctamente.

La medición de cobertura generó reportes XML y HTML.

Los archivos generados de cobertura, entornos virtuales, bases temporales y secretos no deben incorporarse al historial del repositorio.

## 13. Commits individuales de Gabriel

Los siguientes commits corresponden al desarrollo individual de la Entrega III.

| Commit    | Descripción                                                  |
| --------- | ------------------------------------------------------------ |
| `ab1bc92` | Implementar hashing Argon2id y compatibilidad PBKDF2.        |
| `fbf54da` | Incorporar entidad Usuario y migración ORM.                  |
| `e5ed8ea` | Implementar registro por correo y seguridad de credenciales. |
| `4a227d4` | Implementar usuario actual y autorización por permisos.      |
| `a65e144` | Implementar recuperación segura y revocación de sesiones.    |
| `6c579c8` | Validar recuperación SMTP real y autorización HTTP.          |

Cantidad de commits individuales significativos: 6.

Mínimo exigido: 5.

El commit de integración `00c94c0` no se contabiliza como una contribución individual de implementación.

La cantidad se comprobó mediante:

```bash
git rev-list --count --no-merges 00c94c0..HEAD
```

Resultado obtenido antes del commit documental:

```text
6
```

El detalle puede consultarse mediante:

```bash
git log --oneline --no-merges 00c94c0..HEAD
```

La documentación final se incorporará mediante un commit adicional después de su revisión.

## 14. Infraestructura y contenedores

La base de Piero incorpora:

- Imagen de la API.
- Docker Compose.
- PostgreSQL 17.
- Adminer.
- Variables de entorno.
- Migraciones.
- Persistencia mediante almacenamiento de contenedores.
- Workflow de verificación.

### 14.1. Evidencia histórica

Se comprobó el arranque desde un volumen vacío, la aplicación de migraciones, la consulta HTTP y la persistencia después de recrear la API.

En Linux se registraron 62 pruebas aprobadas y 91,37 % de cobertura.

En Windows se registraron 62 pruebas aprobadas y 80,39 % de cobertura.

Estas mediciones corresponden a la base de infraestructura anterior a la integración local actual.

### 14.2. Adaptación pendiente

El workflow existente contiene una comprobación de persistencia mediante una consulta de inventario sin autenticación.

El acuerdo de Piero del 29/11/2026 mantiene público el catálogo y exige permisos de personal y MFA para crear, modificar y eliminar vehículos.

La comprobación puede consultar el catálogo público antes y después de recrear la API. Las pruebas HTTP verifican el acceso de visitantes y clientes y el rechazo de escrituras sin autorización.

Piero confirmó el catálogo público el 29/11/2026. La rama fix/catalogo-publico-integracion actualiza las rutas, el contrato y sus pruebas; la ejecución remota queda pendiente.

### 14.3. Requisitos de testing E2E

Las pruebas automatizadas de recuperación requieren:

- Docker disponible.
- OpenSSL disponible.
- Capacidad para ejecutar Mailpit.
- Puertos locales disponibles.
- Validación TLS funcional.

Mailpit se ejecuta de manera aislada durante las pruebas.

La imagen utilizada por el soporte de testing se encuentra fijada mediante digest.

Los certificados y claves privadas de testing se generan temporalmente y se eliminan al finalizar.

La disponibilidad de estas herramientas debe verificarse también en el entorno de CI.

## 15. Estado de CI/CD y despliegue

| Actividad                                          | Estado                   |
| -------------------------------------------------- | ------------------------ |
| Workflow de verificación existente                 | Implementado en la base. |
| Validación local de código y formato               | Correcta.                |
| Suite local integrada                              | 294 pruebas aprobadas.   |
| Cobertura local                                    | 92,43 %.                 |
| Comprobación del catálogo público en CI remoto | Pendiente.               |
| Ejecución remota de CI con los cambios actuales    | Pendiente de confirmar.  |
| Publicación de imagen validada en GHCR             | Pendiente de confirmar.  |
| Despliegue en Kubero                               | Pendiente de confirmar.  |
| HTTPS institucional                                | Pendiente de verificar.  |
| Persistencia institucional                         | Pendiente de verificar.  |
| Evidencia de revisión desplegada                   | Pendiente.               |
| Rollback institucional                             | Pendiente de verificar.  |
| Tag final `v1.0`                                   | Pendiente.               |

Los resultados locales no deben presentarse como evidencia de una ejecución remota exitosa.

El despliegue final debe corresponder a una revisión identificable y validada.

## 16. Riesgos y decisiones de integración

| Aspecto                                | Estado o decisión                                        |
| -------------------------------------- | -------------------------------------------------------- |
| Identidad comercial y de autenticación | Separadas mediante Cliente y Usuario.                    |
| Identificador de principal cliente     | Utiliza el ID comercial de Cliente.                      |
| Identificador de principal personal    | Utiliza el ID de Usuario.                                |
| Credenciales heredadas                 | Compatibilidad y actualización a Argon2id.               |
| Inventario                             | Protegido mediante permisos y MFA.                       |
| TOTP                                   | Servicio interno disponible; integración HTTP pendiente. |
| Asociación TOTP con Usuario            | Asociación lógica; FK pendiente de coordinación.         |
| Correo de recuperación                 | SMTP con TLS y pruebas reales mediante Mailpit.          |
| Envío en segundo plano                 | BackgroundTasks; no es una cola persistente.             |
| Limitación por IP                      | Persistida; requiere configuración correcta de proxies.  |
| Clientes comerciales sin cuenta        | No adquieren credenciales automáticamente.               |
| Recuperación de personal               | No habilitada mediante el flujo público actual.          |
| PostgreSQL                             | Validación complementaria, no suite completa.            |
| Cobertura                              | Supera el mínimo global; existen ramas sin cubrir.       |
| Integración remota                     | Pendiente de publicación y Pull Request.                 |

Estas decisiones deben mantenerse visibles para evitar confundir funcionalidades implementadas con funcionalidades pendientes de coordinación o despliegue.

## 17. Continuidad y retroalimentación

Las entregas mantienen continuidad técnica:

1. API y reglas de negocio.
2. Persistencia relacional mediante ORM.
3. Autenticación, autorización, recuperación y calidad.

Los módulos comerciales no fueron sustituidos por un proyecto independiente durante la Entrega III.

Las migraciones permiten evolucionar el esquema existente.

Las pruebas de regresión comprueban que las funcionalidades anteriores continúan operativas.

La retroalimentación docente específica deberá registrarse a partir de observaciones reales y verificables.

No se incorporan comentarios docentes, aprobaciones ni correcciones que no hayan sido proporcionados.

## 18. Uso de herramientas de asistencia

Durante el desarrollo de Gabriel se utilizó ChatGPT como herramienta de apoyo para:

- Planificación de tareas.
- Explicación de conceptos.
- Propuestas de implementación.
- Generación y revisión de código.
- Diseño de pruebas.
- Diagnóstico de errores.
- Revisión de seguridad.
- Elaboración de documentación.

Las propuestas se incorporaron al entorno local y se contrastaron mediante ejecución de pruebas, análisis estático, migraciones y comprobaciones funcionales.

La asistencia no sustituye la responsabilidad del integrante sobre el código entregado ni la comprensión necesaria para su defensa.

Las bibliotecas externas utilizadas se declaran mediante los archivos de dependencias del proyecto.

## 19. Actividades pendientes para la entrega final

### 19.1. Responsabilidad individual de Gabriel

- [x] Implementación de identidad y credenciales.
- [x] Implementación de recuperación.
- [x] Integración de permisos de clientes y sucursales.
- [x] Testing automatizado.
- [x] Testing E2E con SMTP real.
- [x] Validación complementaria en PostgreSQL.
- [x] Cobertura superior al mínimo.
- [x] Mínimo de commits individuales.
- [ ] Finalizar documentación.
- [ ] Auditar consistencia entre documentación y código.
- [ ] Realizar commit documental.
- [ ] Publicar rama individual.
- [ ] Abrir Pull Request.
- [ ] Resolver observaciones de integración.
- [ ] Confirmar incorporación definitiva en main.
- [ ] Preparar defensa individual.

### 19.2. Responsabilidad conjunta

- [ ] Coordinar integración final de los tres integrantes.
- [ ] Confirmar los Pull Requests correspondientes.
- [ ] Resolver pendientes de autenticación de personal.
- [ ] Adaptar comprobaciones de CI al contrato de seguridad.
- [ ] Ejecutar validación integrada en GitHub Actions.
- [ ] Confirmar publicación de imagen.
- [ ] Confirmar despliegue institucional.
- [ ] Verificar HTTPS y persistencia.
- [ ] Registrar evidencia de revisión desplegada.
- [ ] Preparar procedimiento de rollback.
- [ ] Registrar retroalimentación docente disponible.
- [ ] Preparar presentación final.
- [ ] Preparar demostración de operaciones protegidas.
- [ ] Preparar demostración de recuperación de uso único.
- [ ] Confirmar tag final `v1.0`.

## 20. Documentación relacionada

- [README.md](README.md).
- [CONTRATO.md](CONTRATO.md).
- [Avance de Piero](docs/avance-piero.md).
- [Avance de Gabriel](docs/avance-gabriel.md).
- [Avance de Roberto](docs/avance-roberto.md).
- [Autenticación y sesiones](docs/autenticacion-sesiones.md).
- [Clientes y sucursales](docs/clientes-sucursales.md).
- [Diagramas](docs/diagramas.md).
- [Evidencias de pruebas](docs/evidencias-pruebas.md).
- [TOTP](docs/totp.md).

Este documento debe actualizarse cuando exista evidencia verificable de nuevos avances, integración remota o despliegue institucional.

Los estados pendientes no deben marcarse como completados sin la comprobación correspondiente.

### Actualización de evidencia OpenAPI — 29/11/2026

La validación local posterior al sexto commit incorpora 15 pruebas estáticas de contrato en `tests/test_openapi.py`, incluidas en el nivel unitario (51 anteriores + 15 de contrato). La suite completa registró 294 pruebas aprobadas en 84.060 segundos, sin fallos ni errores, con 92,43 % de cobertura (1703 sentencias, 1574 cubiertas y 129 sin cubrir). Se verificaron 23 operaciones (15 de negocio, 7 de autenticación y health), esquemas comunes de error, seguridad Bearer, respuestas 204 sin cuerpo, modelos de sesión y Retry-After. Ruff confirmó 101 archivos formateados. La medición anterior de 279 pruebas y 92,39 % se conserva como referencia histórica del sexto commit. Estos resultados son locales; no acreditan CI remoto ni despliegue.

### Catálogo público confirmado por Piero — 29/11/2026

La rama fix/catalogo-publico-integracion restaura GET /vehiculos y GET /vehiculos/{id} sin sesión. Las escrituras conservan permisos de personal y MFA. Se actualizaron el contrato OpenAPI y las aserciones del recorrido HTTP de visitantes y clientes. Ruff y formato aprobaron. En Linux aprobaron 291 casos; los tres E2E de recuperación necesitaron Docker y OpenSSL en el host y aprobaron después en Windows (3/3). Esta comprobación conjunta cubrió los 294 casos en dos entornos. El arranque PostgreSQL, alembic check y la comparación del vehículo antes y después de recrear la API aprobaron localmente. La comprobación remota de este cambio sigue pendiente.

### Integración HTTP de Google Authenticator — Piero Soto

La rama feat/personal-totp-http incorpora comandos de creación administrativa y vinculación por QR, las rutas de login del personal y pruebas HTTP. Los correos de demostración acordados son piero.soto@example.com, gabriel.rivas@example.com y roberto.gonzalez@example.com. La provisión efectiva requiere introducir las contraseñas y escanear cada teléfono en la base donde se hará la demo. El conjunto de permisos se determina en el servidor. El registro y login de clientes conservan su contrato. Las instrucciones están en [docs/personal.md](docs/personal.md). La publicación de esta rama y la verificación de los teléfonos siguen pendientes.

Validación local: 305 pruebas aprobadas en Windows, Ruff y formato aprobados. En PostgreSQL se verificaron las tres cuentas de prueba y el login TOTP por HTTP. En la base local de demostración ya existen las tres cuentas del equipo; Piero confirmó la vinculación y completó el login con su teléfono real. Gabriel y Roberto vincularán sus teléfonos cuando estén disponibles. Las claves y la configuración de esa base se conservan únicamente en .env local. La publicación y comprobación de CI de esta rama siguen pendientes.

### Activación del teléfono desde Swagger — Piero Soto

Se añadieron POST /auth/personal/totp/activar y POST /auth/personal/totp/confirmar para obtener el QR y confirmar la vinculación desde /docs, también en el futuro despliegue en Kubero. Ambas rutas comprueban las credenciales y el rol de personal. La activación dura diez minutos, utiliza un desafío de uso único y conserva los factores ya activos. Las instrucciones están en [docs/personal.md](docs/personal.md).

Validación de esta ampliación: 11 pruebas HTTP y 16 pruebas de contrato OpenAPI aprobadas, Ruff y formato aprobados. Se comprobó visualmente la respuesta PNG en Swagger contra PostgreSQL en un entorno temporal, eliminado tras la prueba. La API de demostración local se actualizó conservando su volumen. Las 305 pruebas completas corresponden a la integración anterior; esta ampliación se verificó con los 27 casos indicados. La publicación de la rama, su CI y el despliegue en Kubero siguen pendientes.

### Reglas de reservas — Piero Soto — 30/11/2026

La rama feat/reglas-reservas calcula el vencimiento de cada reserva nueva a siete días de su creación y exige como mínimo el 10 % del precio persistido del vehículo, redondeado hacia arriba al peso entero. El cliente envía únicamente vehiculo_id y monto_reserva. El servidor obtiene cliente_id de la sesión y rechaza fechas y campos adicionales. Un monto insuficiente responde 400 RESERVATION_AMOUNT_TOO_LOW e informa el mínimo requerido. Registrar el monto no realiza un cobro. Las reservas existentes conservan sus condiciones; no se necesita una migración del esquema.

Validación local: 43 pruebas dirigidas aprobadas. La suite completa ejecutó 312 casos: 309 aprobaron y tres E2E de correo fallaron al preparar certificados por OpenSSL ausente del PATH; los tres aprobaron al repetirlos con OpenSSL disponible. Después del ajuste final de ejemplos aprobaron las 17 pruebas OpenAPI. En PostgreSQL 17 aislado aprobaron mínimo, redondeo, rollback, siete días de vigencia, cancelación y concurrencia (una sola reserva activa). Ruff, formato y diff sin errores. Se actualizaron contrato, README, documentación de reservas y requests manuales. La publicación de esta rama y su despliegue en Kubero siguen pendientes.

### Reservas presenciales — Piero Soto — 30/11/2026

Se agrega POST /reservas/presenciales para personal con permiso reservas:escribir.
Recibe cliente_id de una ficha comercial existente, vehiculo_id y monto_reserva;
no requiere cuenta del cliente. Reutiliza el servicio de reservas y mantiene el
minimo del 10 %, siete dias de vigencia y exclusividad por vehiculo entre canales.
Los clientes siguen creando, consultando y cancelando solo sus propias reservas.
No se incorporan cobros, creditos, tramites documentales ni registro de ventas.
No cambia el esquema de datos ni requiere migracion. El personal debe iniciar
sesion de nuevo para obtener el nuevo permiso.

Validacion local: 39 pruebas de reservas y OpenAPI, mas seis de seguridad,
aprobadas. Incluyen ficha sin cuenta, autorizacion de personal y rechazo de
cliente, visitante y personal sin permiso; validacion de IDs y campos, minimo,
vigencia, conflicto entre canales y proteccion de reservas ajenas. Ruff, formato
y diff sin errores. La verificacion de CI y publicacion se acreditan en el PR.
Piero actualizara la etiqueta de imagen en Kubero; este cambio no acredita ese
despliegue.

### Listado general de reservas para personal — Piero Soto — 30/11/2026

Se agrega GET /reservas/todas, exclusivo de personal con reservas:leer. Muestra
reservas online y presenciales de todos los clientes, por ID ascendente, con
sus fechas, monto y estado. Incluye activas, canceladas y vencidas y procesa
vencimientos en la misma transaccion. GET /reservas mantiene el filtro del
cliente autenticado y se presenta como Listar mis reservas en Swagger. No se
amplian permisos de cancelacion ni consulta individual. El personal debe iniciar
sesion nuevamente para obtener el nuevo permiso. No requiere migraciones.

Validacion local: 48 pruebas de reservas, OpenAPI y seguridad aprobadas; despues
del ajuste para usar un token exclusivo de lectura se repitio y aprobo el caso
HTTP de listado general. Se verifican 401/403, consulta de ambos canales, filtro
del cliente, orden, estados, lista vacia, vencimientos y liberacion del vehiculo.
Ruff, formato y diff aprobados. CI y publicacion se acreditan en el PR. Piero
actualizara manualmente la imagen en Kubero; este cambio no acredita despliegue.

### Ajuste de montos minimos de reserva — Piero Soto — 30/11/2026

A peticion de Piero, se sustituye el minimo porcentual por tramos para reservas
nuevas: $500.000 para vehiculos de precio menor a $15.000.000 y $1.000.000 desde
$15.000.000, incluido ese precio exacto. El porcentaje generaba montos excesivos
en vehiculos de mayor valor. Se usa siempre el precio persistido y se aplica a
ambos canales. Se permiten montos superiores; el importe declarado no acredita
pago. Se mantienen vigencia y reservas anteriores sin migraciones. Se ajustaron
OpenAPI, ejemplos, pruebas y documentacion. Las pruebas de frontera verifican
$14.999.999, $15.000.000, $15.000.001 y un vehiculo de $50.000.000.

La suite completa de CI detecto datos anteriores al minimo fijo en los recorridos
HTTP de autenticacion y persistencia ORM. Se ajustaron sus montos a $500.000;
los seis casos de ambos modulos aprobaron localmente. La regla de negocio no se
relajo para admitir esos datos de prueba.

### Recuperacion de contrasena para personal — Piero Soto — 30/11/2026

Las rutas existentes de recuperacion admiten clientes y personal activos, con
respuesta generica, limites y JWT de quince minutos y uso unico. El cambio de
clave identifica el principal segun su tipo, revoca sesiones anteriores y otros
tokens pendientes. El personal conserva rol, secreto TOTP y ultimo paso consumido,
pero pierde los desafios anteriores; debe iniciar con nueva clave y codigo del
telefono ya vinculado. No cambia correos, claves ni factores del despliegue, no
requiere migracion y no sustituye un procedimiento de perdida del telefono.

Validacion local: 26 pruebas de servicio aprobadas; cuatro E2E con SMTP real de
prueba aprobadas, incluida recuperacion de personal y login con el mismo factor;
49 comprobaciones adicionales de HTTP, TOTP, OpenAPI y rollback aprobadas. Ruff,
formato y diff aprobados. CI y publicacion se acreditan en el PR. Piero actualizara
la imagen en Kubero. La configuracion efectiva de SMTP real queda pendiente.

### Cierre de Swagger y documentacion — Piero Soto — 30/11/2026

Swagger habilita withCredentials y agrega el CSRF automaticamente a refresh y
logout del mismo origen. La cookie CSRF usa / para ser legible desde /docs;
refresh conserva HttpOnly y /auth. Se retira la cookie CSRF antigua al emitir
sesion y se mantiene la validacion de CSRF en el backend. No requiere migracion.
La API identifica su version como 1.0.0. Se actualiza el estado del README y se
registra la observacion real del equipo en docs/retroalimentacion.md.

Validacion local: 35 pruebas dirigidas aprobadas; tras agregar aserciones de rutas
de cookies se repitieron tres casos de documentacion y ciclo de sesion, aprobados.
El interceptor se ejecuta con Node real y verifica alcance, lectura de cookie y
cuerpo null. Ruff, formato y diff aprobados. CI y publicacion se acreditan en el
PR. El despliegue y ensayo de Swagger en Kubero siguen pendientes de actualizar
la imagen. Se conserva el access de cinco horas; su adecuacion a la expiracion
corta de la pauta queda explicita como decision pendiente.

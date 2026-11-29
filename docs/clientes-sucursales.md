# Módulos de clientes y sucursales

Proyecto de Desarrollo de Backend — Universidad Católica de Temuco.

Responsable: Gabriel Rivas.

Este documento describe la implementación, evolución, reglas de negocio, persistencia, autorización y pruebas de los módulos de clientes y sucursales.

## 1. Alcance

Los módulos de clientes y sucursales contemplan tres operaciones HTTP cada uno:

- Creación de registros.
- Listado de registros.
- Consulta de registros por ID.

La implementación utiliza FastAPI, Pydantic y SQLAlchemy ORM.

Las migraciones del esquema se administran mediante Alembic.

No se incluyen operaciones de actualización ni eliminación para estos módulos.

El CRUD completo exigido al proyecto se encuentra implementado en el módulo de vehículos.

## 2. Evolución entre entregas

### 2.1. Entrega I

La primera entrega estableció:

- Entidades comerciales.
- DTO de entrada y salida.
- Repositorios.
- Servicios.
- Routers.
- Validaciones.
- Normalización del RUT.
- Manejo compartido de errores.
- Seis operaciones HTTP.

La separación de responsabilidades permitió implementar ambos módulos de manera independiente y posteriormente integrarlos con vehículos y reservas.

### 2.2. Entrega II

La segunda entrega incorporó:

- Persistencia mediante SQLAlchemy ORM.
- Migraciones Alembic.
- Restricciones de integridad.
- Transacciones.
- Relaciones entre entidades.
- Datos ficticios mediante seeder.
- Pruebas de persistencia.
- Diagramas de entidades.

Las operaciones HTTP y reglas de negocio anteriores se conservaron.

### 2.3. Entrega III

La tercera entrega incorpora:

- Identidad de autenticación independiente.
- Entidad Usuario.
- Registro público mediante correo electrónico.
- Contraseñas protegidas mediante Argon2id.
- Autenticación mediante access JWT.
- Autorización por permisos.
- Autorización por propiedad de recursos.
- Protección de información comercial.
- Recuperación de contraseña.
- Pruebas de seguridad.
- Pruebas E2E mediante HTTP real.

Los módulos comerciales conservan su estructura y comportamiento funcional, incorporando controles de seguridad antes de ejecutar las operaciones protegidas.

## 3. Arquitectura

Los módulos mantienen una separación por responsabilidades.

| Capa          | Responsabilidad                                              |
| ------------- | ------------------------------------------------------------ |
| Router        | Recibir solicitudes HTTP y devolver respuestas.              |
| Dependencias  | Autenticar y autorizar solicitudes protegidas.               |
| DTO           | Validar y estructurar los datos de entrada y salida.         |
| Servicio      | Ejecutar reglas de negocio y administrar transacciones.      |
| Repositorio   | Encapsular las operaciones de persistencia.                  |
| Modelo ORM    | Representar entidades y relaciones de la base de datos.      |
| Base de datos | Almacenar información y aplicar restricciones de integridad. |

### 3.1. Flujo de una solicitud protegida

```mermaid
flowchart TD
    A[Solicitud HTTP] --> B[Router FastAPI]
    B --> C[Dependencias de seguridad]
    C --> D{Identidad válida}
    D -->|No| E[HTTP 401]
    D -->|Sí| F{Permiso suficiente}
    F -->|No| G[HTTP 403]
    F -->|Sí| H[Servicio]
    H --> I[Repositorio]
    I --> J[SQLAlchemy ORM]
    J --> K[(Base de datos)]
    K --> J
    J --> I
    I --> H
    H --> L[DTO de respuesta]
    L --> M[Respuesta HTTP]
```

El diagrama representa el flujo conceptual de una operación protegida.

FastAPI administra la resolución de dependencias y la validación de los parámetros correspondientes.

### 3.2. Archivos principales

```text
app/
├── dependencies.py
├── models.py
├── errores.py
├── repositories/
│   ├── clientes.py
│   ├── sucursales.py
│   └── usuarios.py
├── routers/
│   ├── clientes.py
│   ├── sucursales.py
│   └── autenticacion.py
├── schemas/
│   ├── cliente.py
│   ├── sucursal.py
│   └── autenticacion.py
└── services/
    ├── clientes.py
    ├── sucursales.py
    ├── autenticacion.py
    └── recuperacion.py
```

La estructura anterior muestra los archivos relacionados directamente con los módulos y su integración de seguridad.

No representa la totalidad del proyecto.

## 4. Entidad Cliente

Cliente representa a una persona registrada comercialmente en la concesionaria.

### 4.1. Atributos

| Atributo    | Descripción                                  |
| ----------- | -------------------------------------------- |
| `id`        | Identificador asignado por el servidor.      |
| `rut`       | Identificador comercial normalizado y único. |
| `nombre`    | Nombre del cliente.                          |
| `correo`    | Correo electrónico comercial.                |
| `telefono`  | Teléfono de contacto.                        |
| `direccion` | Dirección del cliente.                       |

El cliente conserva sus relaciones con las reservas.

### 4.2. Separación de credenciales

Cliente no almacena directamente contraseñas.

La información de autenticación pertenece a Usuario.

Esta separación evita mezclar datos comerciales con credenciales y mecanismos de seguridad.

Un cliente comercial puede existir sin una cuenta de autenticación.

## 5. Entidad Sucursal

Sucursal representa una ubicación comercial de la concesionaria.

### 5.1. Atributos

| Atributo           | Descripción                             |
| ------------------ | --------------------------------------- |
| `id`               | Identificador asignado por el servidor. |
| `nombre`           | Nombre de la sucursal.                  |
| `direccion`        | Dirección física.                       |
| `ciudad`           | Ciudad donde opera.                     |
| `telefono`         | Teléfono de contacto.                   |
| `horario_atencion` | Horario de atención.                    |

Una sucursal puede estar asociada a múltiples vehículos.

## 6. Relaciones entre entidades

```mermaid
erDiagram
    CLIENTE ||--o{ RESERVA : realiza
    SUCURSAL ||--o{ VEHICULO : contiene
    VEHICULO ||--o{ RESERVA : participa
    CLIENTE o|--o| USUARIO : vincula
```

Las relaciones comerciales anteriores se mantienen.

La relación entre Cliente y Usuario es opcional y única.

Las cuentas de personal no requieren un Cliente asociado.

La entidad Usuario incorpora restricciones adicionales para garantizar la coherencia entre rol y asociación comercial.

Consultar [diagramas.md](diagramas.md) para conocer el modelo completo del proyecto.

## 7. Endpoints de clientes

| Método | Ruta             | Respuesta exitosa | Autorización                                        |
| ------ | ---------------- | ----------------- | --------------------------------------------------- |
| POST   | `/clientes`      | 201 Created       | Personal con `clientes:escribir`.                   |
| GET    | `/clientes`      | 200 OK            | Personal con `clientes:leer`.                       |
| GET    | `/clientes/{id}` | 200 OK            | Cliente propietario o personal con `clientes:leer`. |

### 7.1. Creación de clientes

`POST /clientes`

Crea un cliente comercial.

La operación no crea automáticamente una cuenta Usuario, contraseña ni sesión.

Requiere una sesión válida de personal con el permiso:

`clientes:escribir`

Ejemplo de cuerpo:

```json
{
  "rut": "12.345.678-5",
  "nombre": "Cliente Ejemplo",
  "correo": "cliente@example.com",
  "telefono": "452123456",
  "direccion": "Direccion de prueba"
}
```

El identificador se asigna desde el servidor.

El RUT se normaliza antes de almacenar el registro.

### 7.2. Listado de clientes

`GET /clientes`

Devuelve los clientes comerciales registrados.

Requiere una sesión de personal con el permiso:

`clientes:leer`

Una sesión de cliente no permite consultar el listado completo de clientes.

### 7.3. Consulta de cliente por ID

`GET /clientes/{id}`

Permite consultar un cliente comercial específico.

La operación admite:

- Personal con el permiso `clientes:leer`.
- Cliente autenticado cuyo identificador comercial
  coincide con el recurso solicitado.

El identificador de Usuario no debe confundirse con el identificador comercial de Cliente.

Un cliente que intenta consultar información de otro cliente recibe HTTP 403.

Un solicitante autorizado que consulta un recurso inexistente recibe HTTP 404.

## 8. Endpoints de sucursales

| Método | Ruta               | Respuesta exitosa | Autorización                        |
| ------ | ------------------ | ----------------- | ----------------------------------- |
| POST   | `/sucursales`      | 201 Created       | Personal con `sucursales:escribir`. |
| GET    | `/sucursales`      | 200 OK            | Pública.                            |
| GET    | `/sucursales/{id}` | 200 OK            | Pública.                            |

### 8.1. Creación de sucursales

`POST /sucursales`

Crea una nueva sucursal comercial.

Requiere una sesión de personal con el permiso:

`sucursales:escribir`

Ejemplo de cuerpo:

```json
{
  "nombre": "Sucursal Ejemplo",
  "direccion": "Av. Alemania 123",
  "ciudad": "Temuco",
  "telefono": "452123456",
  "horario_atencion": "09:00 a 18:00"
}
```

El identificador es asignado por el servidor.

La operación utiliza una transacción de escritura.

### 8.2. Listado de sucursales

`GET /sucursales`

Devuelve las sucursales registradas.

La consulta permanece pública porque contiene información comercial de atención al cliente.

No requiere un access token.

### 8.3. Consulta de sucursal por ID

`GET /sucursales/{id}`

Devuelve una sucursal específica.

La consulta permanece pública.

Si la sucursal no existe, responde HTTP 404.

## 9. DTO y validaciones de clientes

La creación de clientes utiliza el esquema `ClienteCrear`.

### 9.1. Campos obligatorios

| Campo       | Tipo  | Restricciones               |
| ----------- | ----- | --------------------------- |
| `rut`       | Texto | 3 a 20 caracteres.          |
| `nombre`    | Texto | 2 a 100 caracteres.         |
| `correo`    | Email | Dirección de correo válida. |
| `telefono`  | Texto | 1 a 30 caracteres.          |
| `direccion` | Texto | 1 a 200 caracteres.         |

### 9.2. Validaciones

- Todos los campos son obligatorios.
- No se aceptan campos adicionales.
- Se utiliza `extra="forbid"`.
- Los espacios exteriores de los campos de texto
  se eliminan mediante `str_strip_whitespace=True`.
- Los campos vacíos después de la normalización
  se rechazan según las restricciones de longitud.
- El correo se valida mediante `EmailStr`.
- El identificador se asigna desde el servidor.

El DTO comercial no permite establecer roles, permisos ni credenciales de autenticación.

### 9.3. Normalización del RUT

Antes de registrar un cliente, el servicio:

1. Elimina los puntos.
2. Elimina los espacios.
3. Convierte las letras a mayúsculas.

Ejemplo:

```text
Entrada: 12.345.678-k
Resultado: 12345678-K
```

La normalización evita que distintas representaciones del mismo RUT permitan crear registros duplicados.

La normalización no equivale por sí sola a verificar la identidad de una persona.

### 9.4. Unicidad del RUT

No se permite registrar dos clientes con el mismo RUT normalizado.

La unicidad se protege mediante:

- Consulta previa al repositorio.
- Restricción UNIQUE en la base de datos.
- Manejo de conflictos de integridad.

La consulta previa permite detectar duplicados existentes.

La restricción de base de datos protege también frente a solicitudes concurrentes.

Un conflicto de unicidad del RUT responde:

`409 DUPLICATE_RESOURCE`

La implementación distingue los conflictos específicos del RUT de otros errores de integridad.

Se contempla el tratamiento correspondiente para SQLite y PostgreSQL.

## 10. DTO y validaciones de sucursales

La creación de sucursales utiliza `SucursalCrear`.

### 10.1. Campos obligatorios

| Campo              | Tipo  | Restricciones       |
| ------------------ | ----- | ------------------- |
| `nombre`           | Texto | 2 a 100 caracteres. |
| `direccion`        | Texto | 1 a 200 caracteres. |
| `ciudad`           | Texto | 2 a 100 caracteres. |
| `telefono`         | Texto | 1 a 30 caracteres.  |
| `horario_atencion` | Texto | 1 a 120 caracteres. |

### 10.2. Validaciones

- Todos los campos son obligatorios.
- No se aceptan campos adicionales.
- Se utiliza `extra="forbid"`.
- Se eliminan los espacios exteriores de los campos.
- Los campos vacíos se rechazan.
- El identificador se asigna desde el servidor.

El esquema valida los datos estructurales de la solicitud.

El servicio administra la operación de negocio y su persistencia.

## 11. Integración con Usuario

Consultar [autenticacion-sesiones.md](autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 12. Autenticación y autorización

### 12.1. Autenticación

La autenticación permite identificar al solicitante.

Las operaciones protegidas requieren:

```http
Authorization: Bearer <ACCESS_TOKEN>
```

El access token debe ser válido y corresponder a una sesión vigente.

La aplicación comprueba también el estado persistido del Usuario.

### 12.2. Autorización

La autorización determina si el solicitante puede ejecutar una operación.

Los permisos correspondientes a estos módulos son:

- `clientes:leer`.
- `clientes:escribir`.
- `sucursales:escribir`.

Los permisos se asignan mediante mecanismos controlados por el servidor.

El registro público no permite adquirir permisos administrativos.

### 12.3. Matriz de acceso

| Operación                | Público | Cliente | Personal autorizado |
| ------------------------ | ------- | ------- | ------------------- |
| Crear cliente            | No      | No      | Sí                  |
| Listar clientes          | No      | No      | Sí                  |
| Consultar cliente propio | No      | Sí      | Sí                  |
| Consultar otro cliente   | No      | No      | Sí                  |
| Crear sucursal           | No      | No      | Sí                  |
| Listar sucursales        | Sí      | Sí      | Sí                  |
| Consultar sucursal       | Sí      | Sí      | Sí                  |

El acceso administrativo depende del permiso específico exigido por cada operación.

No basta con pertenecer al rol personal.

### 12.4. Propiedad de recursos

La consulta de información comercial propia utiliza el identificador Cliente asociado al principal autenticado.

El identificador no se obtiene de una declaración arbitraria enviada por el solicitante.

La aplicación compara la identidad autenticada con el recurso solicitado.

### 12.5. Diferencia entre HTTP 401 y 403

HTTP 401 indica que no existe una identidad autenticada válida para la operación.

HTTP 403 indica que la identidad es válida, pero no posee la autorización requerida.

Por ejemplo:

- Crear una sucursal sin token: HTTP 401.
- Crear una sucursal con una sesión de cliente: HTTP 403.
- Crear una sucursal con personal sin permiso: HTTP 403.
- Crear una sucursal con personal autorizado: HTTP 201.

## 13. Persistencia ORM

Los módulos utilizan SQLAlchemy ORM para almacenar y recuperar información.

Los repositorios encapsulan las consultas y escrituras correspondientes.

Los servicios administran las reglas de negocio y las transacciones.

Las migraciones Alembic permiten evolucionar el esquema sin sustituir la base de datos por almacenamiento en memoria.

### 13.1. Restricciones de integridad

La base de datos protege:

- Identificadores primarios.
- Unicidad del RUT.
- Relaciones entre entidades.
- Referencias de claves foráneas.
- Asociación única entre Cliente y Usuario.
- Unicidad del correo de autenticación.

Las restricciones de persistencia complementan las validaciones realizadas por los DTO.

### 13.2. Transacciones

Las operaciones de escritura utilizan transacciones administradas mediante SQLAlchemy.

Si una operación se completa correctamente, sus cambios pueden confirmarse.

Si ocurre un error, los cambios pendientes deben revertirse.

### 13.3. Creación de clientes en una sesión compartida

El servicio incorpora la función:

```python
crear_cliente_en_sesion(session, datos)
```

Este punto de integración permite crear un cliente utilizando una sesión administrada por otro servicio.

El registro público puede utilizar esta operación dentro de una transacción que incluye la creación de Usuario y sesión.

La finalidad es evitar confirmaciones independientes que puedan dejar información parcialmente creada.

La función que administra la transacción externa conserva la responsabilidad de confirmarla o revertirla.

### 13.4. Atomicidad del registro

```mermaid
flowchart TD
    A[Iniciar transacción] --> B[Crear Cliente]
    B --> C[Crear Usuario]
    C --> D[Crear principal]
    D --> E[Crear sesión]
    E --> F{Operaciones correctas}
    F -->|Sí| G[Commit]
    F -->|No| H[Rollback]
```

La creación comercial y la creación de credenciales deben permanecer consistentes.

Si falla la creación de Usuario, no debe quedar un Cliente parcialmente registrado por ese mismo flujo.

## 14. Manejo de errores HTTP

Los módulos utilizan el formato común de errores de la aplicación.

| HTTP | Situación                                           |
| ---- | --------------------------------------------------- |
| 401  | Autenticación ausente, inválida o revocada.         |
| 403  | Permiso insuficiente o acceso a recurso ajeno.      |
| 404  | Recurso inexistente para un solicitante autorizado. |
| 409  | Conflicto de unicidad del RUT.                      |
| 422  | Datos o parámetros que incumplen el esquema.        |

### 14.1. Recurso inexistente

Código de aplicación:

`RESOURCE_NOT_FOUND`

### 14.2. Recurso duplicado

`DUPLICATE_RESOURCE`

### 14.3. Error de validación

`VALIDATION_ERROR`

### 14.4. Formato compartido

Ejemplo ilustrativo:

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "El recurso no existe",
    "details": []
  }
}
```

Los mensajes concretos dependen de la operación y del error correspondiente.

Los routers utilizan el mecanismo común de excepciones de la aplicación.

Las comprobaciones de autorización evitan exponer información comercial protegida a solicitantes no autorizados.

## 15. Pruebas automatizadas de negocio

### 15.1. Clientes

Archivo:

`tests/test_clientes.py`

Contiene nueve pruebas relacionadas con:

- Creación de clientes.
- Normalización del RUT.
- Listado.
- Consulta por ID.
- Recursos inexistentes.
- RUT duplicados.
- Correos inválidos.
- Campos obligatorios.
- Distinción entre errores de integridad.

### 15.2. Sucursales

`tests/test_sucursales.py`

Contiene cinco pruebas relacionadas con:

- Creación.
- Listado.
- Consulta por ID.
- Recursos inexistentes.
- Validaciones de entrada.

### 15.3. Ejecución

```bash
python -m unittest -v \
  tests.test_clientes \
  tests.test_sucursales
```

Cantidad de pruebas: 14.

Estas pruebas se conservan como parte de la suite integrada.

Aunque utilizan unittest, su clasificación actual corresponde a integración debido a sus dependencias de persistencia y HTTP.

## 16. Pruebas de identidad y credenciales

Consultar [autenticacion-sesiones.md](autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 17. Pruebas de autorización

Consultar [evidencias-pruebas.md](evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 18. Prueba E2E de autorización

Consultar [evidencias-pruebas.md](evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 19. Resultados de la suite integrada

Consultar [evidencias-pruebas.md](evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 20. Pruebas HTTP manuales

El archivo:

`tests_manual/clientes_sucursales.http`

contiene solicitudes destinadas a verificar:

- Listado de clientes.
- Creación de clientes.
- Consulta de clientes existentes.
- Consulta de clientes inexistentes.
- RUT duplicados.
- Correos inválidos.
- Campos adicionales.
- Campos compuestos por espacios.
- Creación de sucursales.
- Listado de sucursales.
- Consulta de sucursales.
- Autenticación ausente.
- Permisos insuficientes.
- Acceso autorizado.

Las solicitudes pueden ejecutarse mediante la extensión REST Client de Visual Studio Code.

Los escenarios protegidos requieren tokens válidos correspondientes al perfil necesario.

Los tokens reales no deben guardarse en archivos versionados.

La preparación de sesiones de personal debe respetar el contrato interno de autenticación y MFA.

## 21. Calidad del código

Se utilizan Ruff y unittest para comprobar la calidad y funcionamiento del proyecto.

### 21.1. Análisis estático

```bash
python -m ruff check .
```

### 21.2. Comprobación de formato

```bash
python -m ruff format --check .
```

### 21.3. Verificación de migraciones

```bash
python -m alembic upgrade head
python -m alembic check
```

### 21.4. Verificación de cambios

```bash
git diff --check
```

Las comprobaciones deben ejecutarse sobre el entorno correspondiente antes de integrar modificaciones.

## 22. Decisiones técnicas

### 22.1. Separación de responsabilidades

Los routers no deben concentrar las reglas de negocio ni las consultas de persistencia.

Las dependencias centralizan los controles de autenticación y permisos.

Los servicios administran la lógica de negocio.

Los repositorios encapsulan el acceso a datos.

### 22.2. Restricciones en múltiples niveles

Las validaciones de DTO permiten rechazar solicitudes incorrectas.

Los servicios aplican reglas de negocio.

La base de datos protege la integridad persistente y las restricciones de unicidad.

Estos niveles son complementarios.

### 22.3. Protección de información comercial

Los datos de clientes contienen información personal y comercial.

Por esta razón, el listado general y la consulta de clientes ajenos requieren autorización administrativa.

### 22.4. Consultas públicas de sucursales

Las sucursales representan información comercial de atención al público.

Sus consultas permanecen públicas.

La creación requiere autorización para evitar modificaciones no autorizadas del catálogo comercial.

### 22.5. Identidad independiente

La separación entre Cliente y Usuario permite administrar credenciales sin modificar directamente las entidades comerciales.

También permite representar cuentas de personal sin crear clientes ficticios.

## 23. Limitaciones y coordinación pendiente

- Los módulos de clientes y sucursales
  no incluyen actualización ni eliminación.
- El CRUD completo del proyecto se
  encuentra en vehículos.
- El registro público no vincula
  automáticamente clientes comerciales
  existentes sin cuenta.
- La integración HTTP completa de
  autenticación de personal mediante
  TOTP permanece pendiente.
- Los resultados de testing corresponden
  a la implementación local integrada.
- La ejecución remota de CI debe
  confirmarse posteriormente.
- La configuración institucional de
  seguridad debe verificarse durante
  el despliegue.

Estas limitaciones no deben ocultarse ni confundirse con funcionalidades ya implementadas.

## 24. Referencias

- [README](../README.md).
- [Contrato compartido](../CONTRATO.md).
- [Progreso del equipo](../PROGRESO.md).
- [Autenticación y sesiones](autenticacion-sesiones.md).
- [Diagramas](diagramas.md).
- [Evidencias de pruebas](evidencias-pruebas.md).
- [Avance individual](avance-gabriel.md).
- [TOTP](totp.md).

La implementación, las migraciones y las pruebas automatizadas constituyen la referencia ejecutable de los módulos.

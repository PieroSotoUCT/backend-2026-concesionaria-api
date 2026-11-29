# Diagramas del sistema

Proyecto de Desarrollo de Backend — Universidad Católica de Temuco.

Entregas I, II y III.

## 1. Objetivo

Representar la arquitectura, las entidades del dominio, la persistencia ORM y los componentes de autenticación y seguridad del sistema de concesionaria.

Los diagramas distinguen las relaciones físicas implementadas mediante claves foráneas de las asociaciones lógicas administradas por los servicios.

La referencia ejecutable del modelo de datos es `app/models.py`, junto con las migraciones de Alembic.

## 2. Arquitectura general

El proyecto utiliza una arquitectura por capas para separar las responsabilidades de cada componente.

```mermaid
flowchart TD
    A[Cliente HTTP] --> B[FastAPI - Routers]
    B --> C[DTO y validaciones]
    B --> D[Dependencias de autenticacion]
    C --> E[Servicios]
    D --> E
    E --> F[Repositorios]
    F --> G[SQLAlchemy ORM]
    G --> H[(Base de datos)]
    E --> I[Seguridad]
    E --> J[Servicio SMTP]
    K[Alembic] --> H
```

| Capa         | Responsabilidad                                      |
| ------------ | ---------------------------------------------------- |
| Routers      | Exponer operaciones HTTP.                            |
| DTO          | Validar entradas y definir respuestas.               |
| Dependencias | Comprobar autenticación y autorización.              |
| Servicios    | Aplicar reglas de negocio y coordinar transacciones. |
| Repositorios | Administrar consultas y persistencia.                |
| ORM          | Representar entidades y relaciones.                  |
| Seguridad    | Proteger credenciales y validar tokens.              |
| Alembic      | Administrar la evolución del esquema.                |
| SMTP         | Entregar correos de recuperación.                    |

Esta separación permite probar componentes de forma aislada y verificar posteriormente su integración.

## 3. Diagrama de clases del dominio comercial

El siguiente diagrama conserva las cuatro entidades comerciales desarrolladas durante las entregas anteriores.

```mermaid
classDiagram
    class Cliente {
        +int id
        +str rut
        +str nombre
        +str correo
        +str telefono
        +str direccion
    }

    class Sucursal {
        +int id
        +str nombre
        +str direccion
        +str ciudad
        +str telefono
        +str horario_atencion
    }

    class Vehiculo {
        +int id
        +str marca
        +str modelo
        +int anio
        +int precio
        +int kilometraje
        +str transmision
        +str condicion
        +str estado
        +int sucursal_id
    }

    class Reserva {
        +int id
        +date fecha_reserva
        +date fecha_vencimiento
        +int monto_reserva
        +str estado
        +int cliente_id
        +int vehiculo_id
    }

    Sucursal "1" --> "0..*" Vehiculo : tiene
    Cliente "1" --> "0..*" Reserva : realiza
    Vehiculo "1" --> "0..*" Reserva : recibe
```

Las entidades comerciales mantienen sus responsabilidades originales.

La identidad de autenticación se representa separadamente mediante Usuario.

## 4. Diagrama de datos comercial

```mermaid
erDiagram
    SUCURSALES ||--o{ VEHICULOS : tiene
    CLIENTES ||--o{ RESERVAS : realiza
    VEHICULOS ||--o{ RESERVAS : recibe

    SUCURSALES {
        int id PK
        string nombre
        string direccion
        string ciudad
        string telefono
        string horario_atencion
    }

    CLIENTES {
        int id PK
        string rut UK
        string nombre
        string correo
        string telefono
        string direccion
    }

    VEHICULOS {
        int id PK
        string marca
        string modelo
        int anio
        int precio
        int kilometraje
        string transmision
        string condicion
        string estado
        int sucursal_id FK
    }

    RESERVAS {
        int id PK
        int cliente_id FK
        int vehiculo_id FK
        date fecha_reserva
        date fecha_vencimiento
        int monto_reserva
        string estado
    }
```

### 4.1. Relaciones comerciales

| Entidades           | Cardinalidad | Clave foránea         |
| ------------------- | ------------ | --------------------- |
| Sucursal y Vehiculo | 1 a 0..N     | vehiculos.sucursal_id |
| Cliente y Reserva   | 1 a 0..N     | reservas.cliente_id   |
| Vehiculo y Reserva  | 1 a 0..N     | reservas.vehiculo_id  |

Cada vehículo pertenece a una sucursal.

Cada reserva pertenece a un cliente y referencia un vehículo.

Un vehículo puede tener múltiples reservas históricas.

### 4.2. Restricción de reserva activa

La tabla reservas posee el índice único parcial:

`uq_reserva_activa_vehiculo`

El índice se aplica sobre `vehiculo_id` cuando:

```sql
estado = 'activa'
```

Esta restricción impide que existan simultáneamente dos reservas activas para el mismo vehículo.

La implementación contempla SQLite y PostgreSQL.

La cardinalidad histórica sigue siendo uno a muchos.

La restricción parcial complementa las reglas de negocio del servicio de reservas.

### 4.3. Unicidad del RUT

El atributo `clientes.rut` posee una restricción de unicidad.

El correo comercial de Cliente no posee una restricción de unicidad en el modelo ORM actual.

La unicidad del correo de autenticación se administra en Usuario.

## 5. Separación entre Cliente y Usuario

La Entrega III incorpora una entidad independiente para representar las cuentas de autenticación.

Cliente conserva los datos comerciales.

Usuario conserva las credenciales y el estado de autenticación.

```mermaid
classDiagram
    class Cliente {
        +int id
        +str rut
        +str nombre
        +str correo
        +str telefono
        +str direccion
    }

    class Usuario {
        +int id
        +int cliente_id
        +str correo
        +str contrasena_hash
        +str rol
        +str estado
        +int intentos_fallidos
        +datetime bloqueado_hasta
        +datetime creado_en
    }

    Cliente "0..1" -- "0..1" Usuario : identidad asociada
```

La relación es opcional en ambos extremos considerando todos los tipos de cuenta.

Las restricciones de rol determinan cuándo debe existir la asociación.

### 5.1. Perfiles

| Rol      | Relación con Cliente               |
| -------- | ---------------------------------- |
| cliente  | Debe tener un Cliente asociado.    |
| personal | No debe tener un Cliente asociado. |

Un Cliente comercial puede existir sin una cuenta de autenticación.

Un Cliente puede tener como máximo una cuenta Usuario asociada.

### 5.2. Credenciales

El atributo `contrasena_hash` pertenece exclusivamente a Usuario en el modelo actual.

La migración `20261129_credenciales_usuario` consolida las credenciales y elimina la columna de contraseña heredada de Cliente.

Las contraseñas nuevas se protegen mediante Argon2id.

El sistema conserva compatibilidad de verificación con hashes PBKDF2 heredados y permite su actualización durante una autenticación exitosa.

## 6. Diagrama de datos de identidad y recuperación

```mermaid
erDiagram
    CLIENTES o|--o| USUARIOS : cuenta_asociada
    USUARIOS ||--o{ PASSWORD_RESET_TOKENS : solicita

    CLIENTES {
        int id PK
        string rut UK
        string nombre
        string correo
        string telefono
        string direccion
    }

    USUARIOS {
        int id PK
        int cliente_id FK,UK
        string correo UK
        string contrasena_hash
        string rol
        string estado
        int intentos_fallidos
        datetime bloqueado_hasta
        datetime creado_en
    }

    PASSWORD_RESET_TOKENS {
        int id PK
        int usuario_id FK
        string token_hash UK
        datetime created_at
        datetime expires_at
        datetime used_at
        datetime revoked_at
    }
```

### 6.1. Restricciones de Usuario

| Restricción                   | Finalidad                                    |
| ----------------------------- | -------------------------------------------- |
| uq_usuarios_correo            | Correo de autenticación único.               |
| uq_usuarios_cliente_id        | Máximo una cuenta por Cliente.               |
| ck_usuarios_rol               | Roles cliente o personal.                    |
| ck_usuarios_estado            | Estados activo o inactivo.                   |
| ck_usuarios_intentos_fallidos | Contador mayor o igual a cero.               |
| ck_usuarios_rol_cliente       | Coherencia entre rol y asociación comercial. |

El atributo `cliente_id` admite valores nulos para las cuentas de personal.

El atributo `bloqueado_hasta` también admite valores nulos.

### 6.2. Restricciones de PasswordResetToken

| Restricción o índice                | Finalidad                           |
| ----------------------------------- | ----------------------------------- |
| uq_password_reset_token_hash        | Huella única por token.             |
| ck_reset_token_expiracion           | Expiración posterior a la creación. |
| ix_password_reset_tokens_usuario_id | Facilitar consultas por Usuario.    |

Cada registro de recuperación pertenece obligatoriamente a un Usuario.

Un Usuario puede tener múltiples registros históricos de recuperación.

Los atributos `used_at` y `revoked_at` admiten valores nulos.

La disponibilidad del token se determina mediante su vigencia y estado persistido.

## 7. Persistencia de sesiones

```mermaid
erDiagram
    AUTH_PRINCIPALS {
        int id PK
        string tipo
        int principal_id
        int token_version
    }

    REFRESH_SESSIONS {
        int id PK
        string token_hash UK
        string family_id
        string principal_type
        int principal_id
        int token_version
        string permissions_json
        datetime expires_at
        datetime used_at
        datetime revoked_at
        string csrf_hash
    }
```

### 7.1. AuthPrincipal

Representa el estado de versionado de autenticación de un principal.

La combinación de los atributos `tipo` y `principal_id` es única mediante:

`uq_auth_principal_tipo_id`

El identificador interno de AuthPrincipal no debe confundirse con `principal_id`.

El atributo `token_version` permite invalidar access tokens emitidos antes de un cambio de credenciales.

### 7.2. RefreshSession

Representa los registros persistidos de refresh tokens.

La huella del token es única.

El atributo `family_id` posee un índice para facilitar las consultas relacionadas con una familia de sesión.

Una familia puede contener varios registros históricos debido a la rotación de refresh tokens.

Los atributos `used_at`, `revoked_at` y `csrf_hash` admiten valores nulos.

### 7.3. Relaciones lógicas

AuthPrincipal y RefreshSession se asocian mediante el tipo y el identificador del principal.

No existe una clave foránea física entre ambas tablas.

Tampoco existe una clave foránea física desde `principal_id` hacia Cliente o Usuario.

El significado del identificador depende del tipo de principal.

| Tipo de principal | Identificador utilizado             |
| ----------------- | ----------------------------------- |
| Cliente           | Identificador comercial de Cliente. |
| Personal          | Identificador de Usuario.           |

Esta distinción debe mantenerse al emitir, renovar y validar sesiones.

## 8. Persistencia del segundo factor TOTP

```mermaid
erDiagram
    FACTORES_TOTP {
        int cuenta_id PK
        binary secreto_cifrado
        bigint ultimo_paso
        string desafio_hash UK
        bigint vence_en
        int intentos_fallidos
        bigint ventana_hasta
        int version
    }
```

El atributo `cuenta_id` constituye la clave primaria y no es autoincremental.

El secreto TOTP se almacena cifrado.

El atributo `desafio_hash` posee una restricción de unicidad.

Los atributos `ultimo_paso`, `desafio_hash` y `vence_en` admiten valores nulos.

La asociación entre FactorTotp y Usuario se realiza mediante el identificador de cuenta.

La incorporación de una clave foránea física hacia Usuario permanece pendiente.

La activación y verificación interna se encuentran implementadas.

La integración HTTP completa del login de personal mediante TOTP permanece pendiente.

Consultar [totp.md](totp.md).

## 9. Persistencia del límite de recuperación por IP

```mermaid
erDiagram
    LIMITES_RECUPERACION_IP {
        string ip_hash PK
        int solicitudes
        datetime ventana_inicio
        datetime ventana_fin
    }
```

Esta tabla mantiene los contadores de solicitudes de recuperación por origen de red.

El identificador se obtiene mediante HMAC-SHA256.

No se utiliza la dirección IP directamente como clave primaria.

### 9.1. Restricciones

| Restricción o índice     | Finalidad                                            |
| ------------------------ | ---------------------------------------------------- |
| ck_limite_ip_solicitudes | El contador debe ser mayor que cero.                 |
| ck_limite_ip_ventana     | El fin de la ventana debe ser posterior a su inicio. |
| ix_limite_ip_ventana_fin | Facilitar consultas y limpieza de ventanas.          |

La tabla no posee claves foráneas hacia Usuario.

El límite por IP es independiente del límite individual de recuperación por cuenta.

## 10. Modelo físico consolidado

El siguiente diagrama representa las diez tablas de aplicación definidas mediante SQLAlchemy ORM.

Solo se incluyen relaciones respaldadas por claves foráneas físicas.

```mermaid
erDiagram
    SUCURSALES ||--o{ VEHICULOS : tiene
    CLIENTES ||--o{ RESERVAS : realiza
    VEHICULOS ||--o{ RESERVAS : recibe
    CLIENTES o|--o| USUARIOS : cuenta_asociada
    USUARIOS ||--o{ PASSWORD_RESET_TOKENS : solicita

    SUCURSALES {
        int id PK
    }

    VEHICULOS {
        int id PK
        int sucursal_id FK
    }

    CLIENTES {
        int id PK
        string rut UK
    }

    RESERVAS {
        int id PK
        int cliente_id FK
        int vehiculo_id FK
    }

    USUARIOS {
        int id PK
        int cliente_id FK,UK
        string correo UK
    }

    PASSWORD_RESET_TOKENS {
        int id PK
        int usuario_id FK
        string token_hash UK
    }

    AUTH_PRINCIPALS {
        int id PK
        string tipo
        int principal_id
        int token_version
    }

    REFRESH_SESSIONS {
        int id PK
        string token_hash UK
        string family_id
        int principal_id
        string principal_type
    }

    FACTORES_TOTP {
        int cuenta_id PK
        string desafio_hash UK
    }

    LIMITES_RECUPERACION_IP {
        string ip_hash PK
    }
```

Este diagrama consolidado muestra únicamente atributos relevantes para identificar las tablas y sus relaciones.

Los diagramas anteriores contienen el detalle de sus atributos.

### 10.1. Claves foráneas físicas

| Tabla                 | Columna     | Referencia    |
| --------------------- | ----------- | ------------- |
| vehiculos             | sucursal_id | sucursales.id |
| reservas              | cliente_id  | clientes.id   |
| reservas              | vehiculo_id | vehiculos.id  |
| usuarios              | cliente_id  | clientes.id   |
| password_reset_tokens | usuario_id  | usuarios.id   |

Existen cinco claves foráneas declaradas en los modelos ORM actuales.

### 10.2. Tabla administrativa de Alembic

Alembic administra adicionalmente la tabla `alembic_version`.

Esta tabla registra la revisión aplicada a la base de datos.

No constituye una entidad comercial ni un modelo ORM de autenticación.

Por tanto, se distinguen:

- Cuatro tablas comerciales.
- Seis tablas de seguridad.
- Una tabla administrativa de Alembic.

Total esperado del esquema migrado: once tablas, sin considerar tablas internas del motor de base de datos.

## 11. Asociaciones lógicas de seguridad

```mermaid
flowchart TD
    C[Cliente]
    U[Usuario]
    A[AuthPrincipal]
    R[RefreshSession]
    T[FactorTotp]
    P[PasswordResetToken]
    L[LimiteRecuperacionIP]

    C ---|FK opcional y unica| U
    U ---|FK obligatoria| P

    C -.->|Principal cliente| A
    U -.->|Principal personal| A
    A -.->|Tipo e identificador| R
    U -.->|Identificador de cuenta| T

    L -.->|Control independiente por IP| S[Servicio de recuperacion]
    P -.-> S
```

Convenciones:

- Las líneas continuas representan relaciones físicas.
- Las líneas discontinuas representan asociaciones lógicas o dependencias funcionales.

Las asociaciones lógicas son administradas mediante los servicios de aplicación.

No deben interpretarse como restricciones de integridad referencial implementadas en la base de datos.

## 12. Flujo de autenticación de cliente

```mermaid
sequenceDiagram
    participant C as Cliente HTTP
    participant A as API
    participant U as Servicio de autenticacion
    participant D as Base de datos

    C->>A: POST /auth/login
    A->>U: Correo y contrasena
    U->>D: Consultar Usuario
    D-->>U: Credenciales y estado
    U->>U: Verificar hash y elegibilidad

    alt Credenciales validas
        U->>D: Crear registro de sesion
        U-->>A: Access JWT y refresh
        A-->>C: HTTP 200
    else Credenciales invalidas
        U-->>A: Error de autenticacion
        A-->>C: HTTP 401
    end
```

El diagrama representa el flujo general.

Los mecanismos de limitación de intentos, actualización de hashes heredados y transacciones se encuentran detallados en la documentación de autenticación.

## 13. Flujo de autorización

```mermaid
flowchart TD
    A[Solicitud protegida] --> B{Access JWT valido}
    B -->|No| X[HTTP 401]
    B -->|Si| C{Identidad y sesion vigentes}
    C -->|No| X
    C -->|Si| D{Permiso o propiedad suficiente}
    D -->|No| Y[HTTP 403]
    D -->|Si| E[Servicio de negocio]
    E --> F[Repositorio]
    F --> G[(Base de datos)]
    G --> H[Respuesta HTTP]
```

Autenticación y autorización constituyen controles diferentes.

La autenticación comprueba la identidad y la validez de la sesión.

La autorización comprueba si dicha identidad puede realizar la operación solicitada.

Las rutas públicas no requieren ejecutar este recorrido completo.

## 14. Flujo de recuperación de contraseña

```mermaid
sequenceDiagram
    participant C as Cliente HTTP
    participant A as API
    participant D as Base de datos
    participant M as Servidor SMTP

    C->>A: POST /auth/forgot-password
    A->>D: Comprobar limite por IP
    A-->>C: Respuesta generica
    A->>D: Comprobar Usuario y limite individual
    A->>D: Persistir huella del token
    A->>M: Enviar correo con JWT

    Note over C,M: El usuario obtiene el token del correo

    C->>A: POST /auth/reset-password
    A->>A: Validar JWT y generar hash

    rect rgb(230, 240, 250)
        Note over A,D: Transaccion de restablecimiento
        A->>D: Consumir token
        A->>D: Actualizar credenciales
        A->>D: Incrementar token_version
        A->>D: Revocar sesiones anteriores
        A->>D: Revocar otros tokens pendientes
    end

    A-->>C: HTTP 200
```

El flujo representa una recuperación exitosa.

Las solicitudes no elegibles conservan una respuesta genérica cuando no exceden el límite por IP.

Si falla la transacción de restablecimiento, los cambios correspondientes se revierten.

Consultar [recuperacion-contrasena.md](recuperacion-contrasena.md).

## 15. Evolución de las migraciones

El historial de Alembic conserva la evolución del esquema durante las entregas del proyecto.

```mermaid
flowchart TD
    A[20261028_orm] --> B[20261101_ids_sin_reuso]
    B --> C[20261125_factores_totp]
    C --> D[20261127_auth_sessions]
    D --> E[20261128_reserva_activa_unica]
    E --> F[20261128_usuarios]
    F --> G[20261129_credenciales_usuario]
    G --> H[20261129_password_reset]
    H --> I[20261129_rate_limit - HEAD]
```

| Revisión                      | Responsabilidad                                            |
| ----------------------------- | ---------------------------------------------------------- |
| 20261028_orm                  | Crear las tablas comerciales.                              |
| 20261101_ids_sin_reuso        | Evitar reutilización de identificadores en SQLite.         |
| 20261125_factores_totp        | Incorporar persistencia TOTP.                              |
| 20261127_auth_sessions        | Incorporar credenciales heredadas, principales y sesiones. |
| 20261128_reserva_activa_unica | Impedir reservas activas simultáneas por vehículo.         |
| 20261128_usuarios             | Incorporar cuentas independientes.                         |
| 20261129_credenciales_usuario | Consolidar credenciales en Usuario.                        |
| 20261129_password_reset       | Incorporar tokens de recuperación.                         |
| 20261129_rate_limit           | Incorporar contadores persistidos por IP.                  |

La revisión final documentada es:

`20261129_rate_limit`

### 15.1. Verificación

```bash
python -m alembic history
python -m alembic heads
python -m alembic current
python -m alembic check
```

El comando `heads` identifica las revisiones finales disponibles en el historial.

El comando `current` identifica la revisión aplicada a la base de datos configurada.

Ambos resultados deben distinguirse.

## 16. Infraestructura de pruebas E2E

```mermaid
flowchart LR
    T[Pruebas unittest] -->|HTTP real| A[Uvicorn]
    A --> D[(SQLite temporal migrada)]
    A -->|SMTP STARTTLS| M[Mailpit Docker]
    T -->|API HTTP| M
    C[CA temporal] -.->|Confianza TLS| A
    C -.->|Certificado firmado| M
```

Las pruebas E2E de recuperación utilizan el servicio SMTP real de la aplicación.

Mailpit actúa como servidor de correo de prueba.

La infraestructura utiliza certificados temporales, puertos locales y limpieza de recursos.

No constituye una representación del despliegue institucional de producción.

## 17. Evidencia de validación

Consultar [evidencias-pruebas.md](evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 18. Convenciones

| Término | Significado                           |
| ------- | ------------------------------------- |
| PK      | Primary Key o clave primaria.         |
| FK      | Foreign Key o clave foránea.          |
| UK      | Unique Key o restricción de unicidad. |
| ORM     | Object Relational Mapping.            |
| DTO     | Data Transfer Object.                 |
| JWT     | JSON Web Token.                       |
| TOTP    | Time-based One-Time Password.         |
| MFA     | Multi-Factor Authentication.          |
| SMTP    | Simple Mail Transfer Protocol.        |
| TLS     | Transport Layer Security.             |

Los diagramas de clases representan entidades y asociaciones conceptuales.

Los diagramas de datos representan estructuras persistidas.

Los diagramas de secuencia representan intercambios entre componentes.

Los diagramas de flujo representan decisiones y recorridos de ejecución.

## 19. Limitaciones y mantenimiento

Los diagramas deben actualizarse cuando cambien los modelos ORM, las migraciones o los contratos de integración.

La asociación física entre FactorTotp y Usuario permanece pendiente.

Las asociaciones polimórficas de AuthPrincipal y RefreshSession no poseen claves foráneas hacia las entidades de identidad.

El flujo HTTP completo de autenticación multifactor de personal permanece pendiente.

Los diagramas utilizan Mermaid y pueden visualizarse en GitHub o mediante herramientas compatibles.

No deben utilizarse los diagramas como sustituto de las restricciones efectivamente declaradas en el código y las migraciones.

## 20. Referencias internas

- [README](../README.md).
- [Contrato compartido](../CONTRATO.md).
- [Progreso del equipo](../PROGRESO.md).
- [Clientes y sucursales](clientes-sucursales.md).
- [Autenticación y sesiones](autenticacion-sesiones.md).
- [Recuperación de contraseña](recuperacion-contrasena.md).
- [Segundo factor TOTP](totp.md).
- [Evidencias de pruebas](evidencias-pruebas.md).
- [Modelos ORM](../app/models.py).
- [Migraciones](../alembic/versions/).

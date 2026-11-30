# Recuperación segura de contraseña

Proyecto de Desarrollo de Backend — Universidad Católica de Temuco.

Entrega III.

Responsable: Gabriel Rivas.

## 1. Objetivo

Implementar un mecanismo seguro de recuperación de contraseña que permita a clientes y personal restablecer sus credenciales mediante un token temporal enviado a su correo electrónico.

La implementación debe proteger la identidad del usuario, evitar la reutilización de tokens, mantener la integridad de la base de datos e invalidar las sesiones anteriores después de un cambio de contraseña.

El mecanismo se integra con la identidad Usuario y con el sistema compartido de autenticación y sesiones.

## 2. Requisitos implementados

- Solicitud de recuperación mediante correo electrónico.
- Respuesta genérica para evitar enumeración de cuentas.
- Limitación de solicitudes por cuenta.
- Limitación persistida de solicitudes por dirección IP.
- JWT con propósito específico de recuperación.
- Expiración de 15 minutos.
- Identificador único por token.
- Almacenamiento de la huella SHA-256 del token.
- Entrega mediante SMTP.
- Validación de certificados TLS.
- Consumo de uso único.
- Contraseña nueva de al menos 12 caracteres.
- Hash de contraseña mediante Argon2id.
- Restablecimiento transaccional.
- Revocación de sesiones anteriores.
- Revocación de otros tokens de recuperación pendientes.
- Protección frente a solicitudes concurrentes.
- Pruebas unitarias, de integración y E2E.

## 3. Arquitectura

La recuperación utiliza las capas existentes del proyecto.

| Componente                  | Responsabilidad                                 |
| --------------------------- | ----------------------------------------------- |
| Router                      | Recibir solicitudes y devolver respuestas HTTP. |
| DTO                         | Validar los datos de entrada y salida.          |
| Servicio de recuperación    | Coordinar solicitud y restablecimiento.         |
| Servicio de autenticación   | Actualizar credenciales y revocar sesiones.     |
| Servicio de correo          | Entregar el token mediante SMTP.                |
| Repositorio de recuperación | Persistir y consumir tokens.                    |
| Repositorio de usuarios     | Consultar la identidad de autenticación.        |
| Repositorio de rate limit   | Controlar solicitudes por IP.                   |
| Seguridad                   | Generar y validar JWT y hashes.                 |
| Modelos ORM                 | Representar los registros persistidos.          |
| Alembic                     | Administrar la evolución del esquema.           |

### 3.1. Archivos principales

```text
app/
├── security.py
├── models.py
├── dependencies.py
├── repositories/
│   ├── usuarios.py
│   ├── recuperacion.py
│   └── rate_limit.py
├── routers/
│   └── autenticacion.py
├── schemas/
│   └── autenticacion.py
└── services/
    ├── autenticacion.py
    ├── recuperacion.py
    ├── correo.py
    └── rate_limit.py
```

La recuperación reutiliza los mecanismos compartidos de autenticación.

No implementa un sistema independiente de sesiones.

## 4. Endpoints

| Método | Ruta                    | Resultado exitoso |
| ------ | ----------------------- | ----------------- |
| POST   | `/auth/forgot-password` | 200 OK            |
| POST   | `/auth/reset-password`  | 200 OK            |

Ambas operaciones son públicas porque el usuario puede haber perdido acceso a su cuenta.

No requieren un access token previo.

El restablecimiento requiere un token específico de recuperación válido.

## 5. Solicitud de recuperación

### 5.1. Solicitud HTTP

```http
POST /auth/forgot-password
Content-Type: application/json
```

Cuerpo de ejemplo:

```json
{
  "correo": "cliente@example.com"
}
```

El correo se valida y normaliza.

El DTO no admite campos adicionales.

### 5.2. Respuesta genérica

HTTP 200:

```json
{
  "mensaje": "Si existe una cuenta asociada al correo, recibiras instrucciones para recuperar tu contrasena."
}
```

La respuesta no confirma directamente:

- Si la cuenta existe.
- Si la cuenta está activa.
- Si el usuario posee credenciales.
- Si se alcanzó el límite individual de solicitudes.
- Si el correo pudo entregarse correctamente.

El token nunca se devuelve en esta respuesta.

### 5.3. Elegibilidad

La recuperación pública se encuentra disponible para cuentas de cliente activas.

Una cuenta inexistente, inactiva o no elegible no recibe un token de recuperación.

La respuesta pública permanece genérica.

La recuperación de cuentas de personal no forma parte del alcance actual.

### 5.4. Flujo interno

1. Validar el correo recibido.
2. Comprobar el límite por IP.
3. Programar el procesamiento de recuperación.
4. Buscar el Usuario correspondiente.
5. Comprobar su elegibilidad.
6. Comprobar el límite individual.
7. Generar el JWT de recuperación.
8. Calcular la huella SHA-256.
9. Persistir el registro correspondiente.
10. Confirmar la transacción.
11. Entregar el token mediante SMTP.

### 5.5. Procesamiento en segundo plano

El endpoint utiliza BackgroundTasks de FastAPI para procesar la solicitud de recuperación.

Esto permite separar la respuesta HTTP pública del procesamiento de la cuenta y del envío SMTP.

La finalidad es reducir diferencias observables entre solicitudes correspondientes a cuentas existentes e inexistentes.

Esta medida no garantiza tiempos de respuesta perfectamente idénticos.

BackgroundTasks tampoco constituye una cola persistente de mensajes.

Si el proceso se interrumpe antes de completar el trabajo, el envío puede perderse.

## 6. Prevención de enumeración de cuentas

La enumeración de cuentas ocurre cuando un solicitante puede determinar qué correos están registrados mediante las respuestas de la API.

Una implementación insegura podría responder:

- Usuario encontrado.
- Usuario inexistente.
- Cuenta deshabilitada.

Estas respuestas permitirían identificar cuentas registradas.

La implementación utiliza una respuesta genérica para las solicitudes válidas que no exceden el límite por IP.

Las diferencias de elegibilidad no se exponen directamente mediante el cuerpo de respuesta.

Los errores de validación estructural pueden responder HTTP 422.

El exceso de solicitudes por IP puede responder HTTP 429.

Estos controles no dependen de confirmar públicamente la existencia de una cuenta.

## 7. Limitación de solicitudes

La recuperación utiliza dos mecanismos complementarios de limitación.

| Ámbito       |         Máximo | Ventana    |
| ------------ | -------------: | ---------- |
| Cuenta       |  3 solicitudes | 15 minutos |
| Dirección IP | 10 solicitudes | 15 minutos |

### 7.1. Límite por cuenta

El servicio consulta los registros recientes de recuperación asociados al Usuario.

Cuando se alcanza el límite individual:

- No se genera otro token.
- No se envía otro correo.
- Se conserva la respuesta pública genérica.

Este mecanismo reduce el envío repetitivo de correos a una misma cuenta.

### 7.2. Límite por dirección IP

El límite por IP utiliza almacenamiento persistido en la base de datos.

No depende exclusivamente de variables en memoria del proceso FastAPI.

La implementación utiliza una ventana fija y operaciones atómicas compatibles con SQLite y PostgreSQL.

Cuando se alcanza el límite:

- La solicitud responde HTTP 429.
- Se utiliza el código RECOVERY_RATE_LIMIT.
- Se incluye la cabecera Retry-After.

### 7.3. Protección de direcciones IP

La dirección IP se normaliza antes de calcular su identificador.

El identificador persistido se obtiene mediante HMAC-SHA256.

La dirección IP no se almacena directamente como identificador en esta tabla.

La aplicación utiliza el valor de cliente proporcionado por el contexto de la solicitud.

No utiliza directamente una cabecera X-Forwarded-For arbitraria como identidad confiable.

La configuración de proxies confiables debe verificarse durante el despliegue.

### 7.4. Independencia del bloqueo de autenticación

El límite de recuperación es independiente del contador de intentos fallidos de login.

Solicitar recuperación repetidamente no debe bloquear por sí mismo el inicio de sesión del usuario afectado.

Esto evita que un tercero pueda provocar directamente un bloqueo de autenticación mediante solicitudes de recuperación.

### 7.5. Limitaciones

El límite por IP no constituye una defensa completa frente a ataques distribuidos.

Usuarios que comparten una misma dirección IP pueden compartir el límite correspondiente.

La rotación del secreto utilizado para derivar los identificadores modifica las huellas calculadas.

## 8. JWT de recuperación

### 8.1. Características

| Propiedad | Valor                        |
| --------- | ---------------------------- |
| Formato   | JWT                          |
| Algoritmo | HS256                        |
| Vigencia  | 15 minutos                   |
| Emisor    | concesionaria-api            |
| Audiencia | concesionaria-password-reset |
| Propósito | password_reset               |
| Uso       | Único                        |

### 8.2. Claims

| Claim     | Responsabilidad                           |
| --------- | ----------------------------------------- |
| `sub`     | Identificador de Usuario.                 |
| `purpose` | Identificar el propósito de recuperación. |
| `iss`     | Identificar el emisor.                    |
| `aud`     | Identificar la audiencia permitida.       |
| `iat`     | Registrar el instante de emisión.         |
| `exp`     | Establecer la expiración.                 |
| `jti`     | Identificar de manera única el token.     |

Representación conceptual del contenido:

```json
{
  "sub": "42",
  "purpose": "password_reset",
  "iss": "concesionaria-api",
  "aud": "concesionaria-password-reset",
  "iat": 1795910400,
  "exp": 1795911300,
  "jti": "identificador-aleatorio-ilustrativo"
}
```

El ejemplo anterior representa únicamente claims ficticios.

No constituye un JWT firmado ni utilizable.

### 8.3. Generación

La función correspondiente se encuentra en `app/security.py`:

```python
crear_password_reset_token(usuario_id)
```

La función genera un JWT firmado y su fecha de expiración.

El identificador del Usuario debe ser válido.

El claim jti permite distinguir tokens emitidos para una misma cuenta.

### 8.4. Validación

La función:

```python
validar_password_reset_token(token)
```

comprueba:

- Algoritmo permitido.
- Firma criptográfica.
- Emisor esperado.
- Audiencia específica.
- Claims requeridos.
- Propósito password_reset.
- Identificador de Usuario válido.
- Identificador único del token.
- Fechas de emisión y expiración.
- Vigencia máxima permitida.

La validación criptográfica constituye una primera etapa.

También debe comprobarse el estado persistido del token.

### 8.5. Separación respecto de access JWT

| Característica | Access JWT             | Password reset JWT           |
| -------------- | ---------------------- | ---------------------------- |
| Propósito      | access                 | password_reset               |
| Audiencia      | concesionaria-api      | concesionaria-password-reset |
| Vigencia       | 5 horas                | 15 minutos                   |
| Identidad      | Principal autenticado  | Usuario                      |
| Uso            | Solicitudes protegidas | Restablecimiento             |
| Consumo único  | No                     | Sí                           |

Un token de recuperación no puede utilizarse como access token.

Un access token tampoco puede utilizarse para restablecer una contraseña.

Aunque ambos utilizan JWT, sus contratos de validación son diferentes.

## 9. Almacenamiento de tokens

### 9.1. Modelo PasswordResetToken

El modelo representa el estado persistido de una solicitud de recuperación.

| Atributo     | Responsabilidad                      |
| ------------ | ------------------------------------ |
| `id`         | Identificador del registro.          |
| `usuario_id` | Referencia al Usuario.               |
| `token_hash` | Huella SHA-256 del JWT.              |
| `created_at` | Fecha de creación.                   |
| `expires_at` | Fecha de expiración.                 |
| `used_at`    | Fecha de consumo, si corresponde.    |
| `revoked_at` | Fecha de revocación, si corresponde. |

### 9.2. Relaciones

```mermaid
erDiagram
    USUARIO ||--o{ PASSWORD_RESET_TOKEN : solicita

    USUARIO {
        int id PK
        string correo UK
        string contrasena_hash
        string rol
        string estado
    }

    PASSWORD_RESET_TOKEN {
        int id PK
        int usuario_id FK
        string token_hash UK
        datetime created_at
        datetime expires_at
        datetime used_at
        datetime revoked_at
    }
```

Un Usuario puede tener múltiples registros históricos de recuperación.

Cada registro pertenece a un Usuario.

La huella del token es única.

### 9.3. Almacenamiento de la huella

El JWT original no se almacena directamente en la base de datos.

Se calcula su huella mediante SHA-256.

Conceptualmente:

```python
token_hash = sha256(token.encode()).hexdigest()
```

Cuando se presenta un token para restablecer la contraseña, se calcula nuevamente su huella y se consulta el registro.

El almacenamiento de una huella reduce la exposición directa de tokens utilizables ante una lectura indebida de la tabla.

### 9.4. Diferencia entre SHA-256 y Argon2id

SHA-256 se utiliza para identificar tokens generados con información aleatoria y protegidos mediante firma criptográfica.

Argon2id se utiliza para proteger contraseñas elegidas por personas.

Las contraseñas requieren un mecanismo deliberadamente costoso para dificultar ataques de fuerza bruta.

No se utiliza SHA-256 directamente como mecanismo de almacenamiento de contraseñas.

## 10. Ciclo de vida del token

Un token puede encontrarse:

- Disponible.
- Expirado.
- Consumido.
- Revocado.

La disponibilidad depende de su vigencia y de los campos persistidos.

```mermaid
stateDiagram-v2
    [*] --> Disponible: Emisión
    Disponible --> Consumido: Restablecimiento exitoso
    Disponible --> Expirado: Fin de vigencia
    Disponible --> Revocado: Otro cambio de contraseña
    Consumido --> [*]
    Expirado --> [*]
    Revocado --> [*]
```

El diagrama representa estados conceptuales.

No implica la existencia de una columna adicional denominada estado.

Un token consumido, expirado o revocado no debe volver a estar disponible.

## 11. Servicio de correo electrónico

### 11.1. Arquitectura

El servicio se encuentra en:

`app/services/correo.py`

La implementación separa el contrato de entrega de correo de su transporte concreto.

Componentes principales:

- ServicioCorreo.
- ConfiguracionSMTP.
- CorreoSMTP.
- ErrorCorreo.
- obtener_servicio_correo.

Esta separación permite probar componentes de forma aislada y utilizar SMTP real en pruebas E2E.

### 11.2. Contrato de entrega

El servicio expone la operación:

```python
enviar_recuperacion(destinatario, token)
```

El destinatario corresponde al correo de autenticación del Usuario.

El mensaje contiene el token y las instrucciones correspondientes.

### 11.3. Configuración

La configuración SMTP se obtiene mediante variables de entorno.

| Variable                      | Responsabilidad                  |
| ----------------------------- | -------------------------------- |
| `CONCESIONARIA_SMTP_HOST`     | Servidor SMTP.                   |
| `CONCESIONARIA_SMTP_PORT`     | Puerto SMTP.                     |
| `CONCESIONARIA_SMTP_FROM`     | Remitente.                       |
| `CONCESIONARIA_SMTP_USER`     | Usuario SMTP, si corresponde.    |
| `CONCESIONARIA_SMTP_PASSWORD` | Contraseña SMTP, si corresponde. |
| `CONCESIONARIA_SMTP_SECURITY` | Modo starttls o ssl.             |

Las credenciales reales no deben incorporarse al repositorio.

El archivo `.env.example` documenta las variables requeridas.

### 11.4. Seguridad del transporte

Se admiten dos mecanismos:

- STARTTLS.
- SMTP sobre SSL/TLS.

La implementación utiliza un contexto TLS que valida los certificados del servidor.

No se deshabilita la validación de certificados para facilitar las pruebas.

### 11.5. Contenido del correo

El correo informa:

- Que se solicitó recuperar una contraseña.
- El token correspondiente.
- Su vigencia de 15 minutos.
- Su condición de uso único.
- Que debe ignorarse si no fue solicitado.
- Que no debe compartirse.

La implementación actual entrega el JWT en el cuerpo del correo.

No requiere una interfaz gráfica ni una URL de recuperación para completar el flujo HTTP.

### 11.6. Fallos de entrega

Si el servidor SMTP no puede entregar el mensaje, el servicio gestiona el error sin devolver el token al cliente HTTP.

Los errores de transporte se registran de manera sanitizada.

El registro de recuperación se confirma antes del envío SMTP.

Esto evita mantener una transacción de base de datos abierta durante una operación de red.

Como consecuencia, un fallo de entrega puede dejar un token pendiente hasta su expiración o revocación.

El intento puede contabilizarse dentro del límite individual.

No existe actualmente una cola persistente con reintentos automáticos de entrega.

## 12. Restablecimiento de contraseña

### 12.1. Solicitud HTTP

```http
POST /auth/reset-password
Content-Type: application/json
```

Cuerpo de ejemplo:

```json
{
  "token": "<TOKEN_RECIBIDO_POR_CORREO>",
  "nueva_contrasena": "NuevaContrasenaEjemplo2026!"
}
```

El token debe tener entre 1 y 2048 caracteres.

La contraseña nueva debe tener entre 12 y 128 caracteres.

El DTO rechaza campos adicionales.

### 12.2. Identidad del usuario

El cuerpo no admite:

- usuario_id.
- cliente_id.
- correo adicional.
- rol.
- permisos.

La identidad se obtiene del JWT validado.

Posteriormente se comprueba su relación con el registro persistido.

Esto evita que el solicitante pueda utilizar un token válido de una cuenta para modificar arbitrariamente otra.

### 12.3. Respuesta exitosa

HTTP 200:

```json
{
  "mensaje": "La contrasena se ha restablecido correctamente."
}
```

El restablecimiento no devuelve automáticamente una nueva sesión.

El usuario debe autenticarse utilizando su contraseña nueva.

### 12.4. Token inválido

Los tokens inválidos, expirados, consumidos o revocados responden HTTP 400.

Código de aplicación:

`INVALID_PASSWORD_RESET_TOKEN`

La respuesta no necesita distinguir públicamente cada causa de invalidez.

## 13. Atomicidad del restablecimiento

El cambio de contraseña involucra múltiples operaciones relacionadas.

Estas operaciones deben confirmarse como una única unidad transaccional.

### 13.1. Operaciones

1. Validar el JWT de recuperación.
2. Calcular su huella.
3. Comprobar preliminarmente su disponibilidad.
4. Generar el hash Argon2id de la contraseña nueva.
5. Iniciar la transacción de escritura.
6. Bloquear y comprobar el Usuario correspondiente.
7. Comprobar nuevamente el registro del token.
8. Consumir el token mediante una operación condicional.
9. Actualizar el hash de contraseña.
10. Reiniciar los intentos fallidos y el bloqueo.
11. Incrementar la versión de autenticación.
12. Revocar las familias refresh anteriores.
13. Revocar otros tokens de recuperación pendientes.
14. Confirmar la transacción.

El cálculo costoso del hash se realiza antes de mantener abierta la transacción de escritura principal.

La disponibilidad del token se comprueba nuevamente dentro de la transacción.

### 13.2. Diagrama

```mermaid
flowchart TD
    A[Validar JWT] --> B[Consultar token]
    B --> C[Generar hash Argon2id]
    C --> D[Iniciar transacción]
    D --> E[Comprobar Usuario y token]
    E --> F[Consumir token]
    F --> G[Actualizar contraseña]
    G --> H[Incrementar token_version]
    H --> I[Revocar sesiones]
    I --> J[Revocar otros tokens]
    J --> K{Operación correcta}
    K -->|Sí| L[Commit]
    K -->|No| M[Rollback]
```

El diagrama resume el flujo exitoso y la reversión de la transacción.

Los errores de validación pueden interrumpir el flujo antes de iniciar la transacción.

### 13.3. Rollback

Si ocurre un error durante la transacción:

- La contraseña anterior permanece.
- El token no queda consumido por
  una operación incompleta.
- La versión de autenticación
  conserva su valor anterior.
- Las sesiones no quedan parcialmente
  revocadas.
- Los demás tokens conservan su estado.

La operación puede volver a intentarse si el token continúa siendo válido.

### 13.4. Integración con autenticación

El servicio utiliza:

```python
restablecer_contrasena_cliente_en_sesion(
    session,
    cliente_id,
    nuevo_hash,
)
```

Esta función permite reutilizar el mecanismo compartido de actualización de credenciales y revocación.

La función trabaja dentro de la transacción administrada por el servicio de recuperación.

No debe confirmar independientemente una parte del restablecimiento.

## 14. Concurrencia

Dos solicitudes pueden intentar utilizar el mismo token simultáneamente.

Una comprobación previa de disponibilidad no es suficiente por sí sola.

Ambas solicitudes podrían observar el token como disponible antes de que alguna confirme su consumo.

La implementación utiliza:

- Transacciones.
- Bloqueos cuando corresponde.
- Consumo condicional.
- Comprobaciones dentro de la transacción.
- Restricciones persistidas.

En PostgreSQL se utilizan mecanismos de bloqueo de registros.

En SQLite se serializan las escrituras correspondientes.

La actualización condicional exige que el token continúe disponible.

### 14.1. Resultado esperado

```mermaid
sequenceDiagram
    participant A as Solicitud A
    participant B as Solicitud B
    participant D as Base de datos

    A->>D: Intentar consumir token
    B->>D: Intentar consumir el mismo token
    D-->>A: Consumo permitido
    A->>D: Actualizar credenciales y confirmar
    D-->>B: Token no disponible
    Note over A,B: Solo una solicitud puede tener éxito
```

Una solicitud puede responder HTTP 200.

La otra debe rechazar el token que ya no está disponible.

El orden concreto depende de cuál solicitud obtiene primero el acceso transaccional correspondiente.

## 15. Revocación de sesiones

### 15.1. Problema

Un access JWT emitido antes del restablecimiento podría conservar una firma válida y no haber expirado.

Cambiar solamente la contraseña no invalidaría necesariamente ese JWT.

Tampoco impediría automáticamente utilizar un refresh anterior.

### 15.2. Versionado de autenticación

El modelo AuthPrincipal conserva una versión de autenticación.

Los access tokens incluyen el claim:

`token_version`

Las solicitudes protegidas comprueban que la versión del token coincida con la versión persistida.

Ejemplo conceptual:

| Momento            | JWT anterior | Versión persistida | Resultado                             |
| ------------------ | -----------: | -----------------: | ------------------------------------- |
| Antes del cambio   |            0 |                  0 | Válido si cumple los demás controles. |
| Después del cambio |            0 |                  1 | Rechazado.                            |

### 15.3. Revocación de refresh

El restablecimiento revoca todas las familias refresh correspondientes al principal afectado.

Los refresh anteriores no pueden generar nuevas sesiones válidas.

### 15.4. Alcance

El restablecimiento afecta únicamente a la identidad correspondiente.

Las sesiones de otros usuarios no deben revocarse por esta operación.

### 15.5. Diferencia respecto del logout

| Operación                      | Alcance                            |
| ------------------------------ | ---------------------------------- |
| Logout                         | Familia de sesión correspondiente. |
| Reutilización de refresh       | Familia afectada.                  |
| Restablecimiento de contraseña | Todas las familias del principal.  |

La recuperación reutiliza el sistema de sesiones desarrollado por Roberto González.

## 16. Revocación de otros tokens de recuperación

Una cuenta puede tener más de un token pendiente dentro del límite de solicitudes permitido.

Después de un cambio de contraseña exitoso, los demás tokens pendientes deben revocarse.

Esto evita que un token anterior permita modificar nuevamente las credenciales después de que el usuario recuperó su cuenta.

La revocación se integra con el mecanismo compartido de cambio de contraseña.

## 17. Protección de respuestas y secretos

Las respuestas de autenticación utilizan la cabecera:

```http
Cache-Control: no-store
```

Los errores de validación no deben exponer valores sensibles de:

- Contraseñas.
- Tokens de recuperación.
- Access tokens.
- Refresh tokens.
- Campos adicionales que contengan
  información sensible.

No deben versionarse:

- Archivos .env reales.
- Secretos JWT.
- Credenciales SMTP.
- Tokens obtenidos durante pruebas.
- Claves privadas TLS.
- Certificados temporales de testing.
- Capturas que expongan credenciales.

Los ejemplos de documentación utilizan valores ficticios.

## 18. Migraciones

### 18.1. Identidad de autenticación

Revisión:

`20261128_usuarios`

Introduce la entidad Usuario y su relación con Cliente.

### 18.2. Consolidación de credenciales

`20261129_credenciales_usuario`

Consolida las credenciales en Usuario y elimina la columna de contraseña de Cliente.

### 18.3. Tokens de recuperación

`20261129_password_reset`

Introduce el almacenamiento persistido de tokens de recuperación.

### 18.4. Limitación por IP

`20261129_rate_limit`

Introduce el almacenamiento persistido de los límites por IP.

### 18.5. Aplicación de migraciones

```bash
python -m alembic upgrade head
python -m alembic check
```

La revisión vigente de la implementación documentada es:

## 19. Testing unitario

### 19.1. JWT de recuperación

Archivo:

`tests/test_password_reset_jwt.py`

Cantidad: 17 pruebas.

Comprueba la generación y validación de tokens, incluyendo claims, propósito, audiencia, firma y expiración.

### 19.2. Servicio SMTP

`tests/test_correo.py`

Comprueba la configuración, construcción del mensaje, transporte y manejo de errores mediante pruebas aisladas.

### 19.3. Contraseñas

`tests/test_passwords.py`

Cantidad: 11 pruebas.

Comprueba Argon2id, política de contraseñas y compatibilidad con credenciales heredadas.

### 19.4. Ejecución

```bash
python -m unittest -v \
  tests.test_password_reset_jwt \
  tests.test_correo \
  tests.test_passwords
```

Estos tres módulos reúnen 45 pruebas unitarias.

Las otras 21 pruebas del nivel unitario corresponden a `tests.test_security` (6) y `tests.test_openapi` (15 pruebas estáticas de contrato).

## 20. Testing de integración

| Archivo                             | Pruebas |
| ----------------------------------- | ------: |
| `test_password_reset_orm.py`        |      10 |
| `test_password_reset_repository.py` |      18 |
| `test_password_reset_service.py`    |      25 |
| `test_password_reset_http.py`       |      18 |
| `test_rate_limit.py`                |       6 |
| `test_rate_limit_http.py`           |       2 |
| `test_seguridad_respuestas_auth.py` |      16 |
| Total                               |      95 |

Esta agrupación reúne módulos directamente relacionados con recuperación y controles de seguridad compartidos.

No representa la totalidad de las pruebas de integración del proyecto.

### 20.1. Escenarios

- Persistencia de tokens.
- Relaciones ORM.
- Restricciones de integridad.
- Solicitud para cuentas elegibles.
- Respuestas genéricas.
- Limitación de solicitudes.
- Consumo de uso único.
- Rechazo de tokens inválidos.
- Revocación de sesiones.
- Aislamiento entre usuarios.
- Concurrencia.
- Rollback.
- Protección de respuestas sensibles.

### 20.2. Ejecución

```bash
python -m unittest -v \
  tests.test_password_reset_orm \
  tests.test_password_reset_repository \
  tests.test_password_reset_service \
  tests.test_password_reset_http \
  tests.test_rate_limit \
  tests.test_rate_limit_http \
  tests.test_seguridad_respuestas_auth
```

## 21. Testing E2E con SMTP real

### 21.1. Objetivo

Las pruebas E2E comprueban el flujo completo mediante solicitudes HTTP externas a un servidor real.

El servicio SMTP de producción no se reemplaza por un mock.

La aplicación utiliza sus servicios, repositorios, modelos ORM y mecanismos JWT reales.

### 21.2. Infraestructura de testing

Se utiliza:

- Uvicorn como servidor HTTP.
- Base SQLite temporal migrada.
- Docker.
- Mailpit como servidor de correo.
- SMTP real.
- STARTTLS obligatorio.
- Certificados TLS temporales.
- Autoridad certificadora temporal.
- Puertos dinámicos.
- API HTTP de Mailpit.

Mailpit permite capturar correos de prueba sin enviarlos a destinatarios reales.

### 21.3. Archivos

```text
tests/
├── soporte_bd.py
├── soporte_smtp.py
└── test_password_reset_e2e.py
```

El soporte SMTP prepara los recursos necesarios y administra su limpieza.

### 21.4. Imagen de Mailpit

La infraestructura automatizada utiliza una imagen fijada por digest para mejorar la reproducibilidad.

```text
axllent/mailpit@sha256:23a2ef85bc50853ab3093645d1d64679afd8887e89da5e48a88940c172591a4e
```

El digest identifica la imagen utilizada en las pruebas.

No depende exclusivamente de una etiqueta mutable latest.

### 21.5. Certificados temporales

El soporte de testing genera:

- Una autoridad certificadora.
- Una clave privada de servidor.
- Un certificado de servidor.
- Las extensiones necesarias
  para validar su identidad.

El certificado permite comprobar la identidad del servidor local.

La aplicación utiliza la CA temporal para validar la conexión.

No se deshabilita la verificación TLS.

### 21.6. Aislamiento

Los servicios de testing utilizan puertos locales dinámicos.

Los puertos publicados se vinculan a la interfaz loopback.

Se utilizan destinatarios ficticios del dominio example.com.

Los recursos se eliminan después de las pruebas.

Mailpit no debe exponerse como un servicio público de producción.

### 21.7. Flujo E2E

```mermaid
sequenceDiagram
    participant T as Prueba E2E
    participant A as API Uvicorn
    participant D as Base de datos
    participant M as Mailpit

    T->>A: Registrar cliente
    A->>D: Persistir identidad
    T->>A: Solicitar recuperación
    A-->>T: HTTP 200 genérico
    A->>D: Persistir huella del JWT
    A->>M: Enviar correo SMTP con TLS
    T->>M: Consultar correo mediante HTTP
    M-->>T: Mensaje de recuperación
    T->>A: Presentar token y contraseña nueva
    A->>D: Consumir token y revocar sesiones
    A-->>T: HTTP 200
    T->>A: Reutilizar token
    A-->>T: HTTP 400
    T->>A: Utilizar sesión anterior
    A-->>T: HTTP 401
```

### 21.8. Escenarios automatizados

El archivo contiene tres pruebas E2E:

- Recuperación completa.
- Revocación y token de uso único.
- Respuesta genérica y límite por IP.

Los escenarios comprueban el flujo de recuperación, rechazo de credenciales anteriores, nueva autenticación, consumo único y revocación de sesiones.

### 21.9. Ejecución

Requisitos:

- Entorno Python del proyecto.
- Docker instalado y ejecutándose.
- OpenSSL disponible.
- Imagen Mailpit disponible o
  acceso para descargarla.

Comando:

```bash
python -m unittest -v tests.test_password_reset_e2e
```

Resultado local de referencia:

3 pruebas aprobadas.

Tiempo observado: 5,387 segundos.

El tiempo puede variar según el equipo y la disponibilidad de la imagen Docker.

## 22. Validación con PostgreSQL

Además de las pruebas automatizadas con bases temporales SQLite, se realizaron comprobaciones locales sobre PostgreSQL 17.12.

La base de datos de validación se ejecutó mediante un contenedor aislado.

### 22.1. Migraciones

Se comprobó:

- Aplicación de las nueve migraciones.
- Revisión final 20261129_rate_limit.
- Ausencia de cambios pendientes
  detectados por Alembic.

### 22.2. Flujo funcional

Se verificó:

- Registro.
- Hash Argon2id.
- Creación de múltiples sesiones.
- Solicitud de recuperación.
- Restablecimiento.
- Rechazo de sesiones anteriores.

### 22.3. Concurrencia

Se comprobaron dos solicitudes simultáneas de restablecimiento utilizando el mismo token.

Resultados observados:

- Una respuesta HTTP 200.
- Una respuesta HTTP 400.

También se comprobó el límite por IP con 20 solicitudes:

- 10 solicitudes permitidas.
- 10 solicitudes limitadas.

### 22.4. Rollback

Se introdujo un fallo controlado durante la revocación de sesiones.

Se comprobó que la transacción revirtió los cambios correspondientes.

Después de eliminar el fallo, el restablecimiento pudo completarse.

### 22.5. Alcance de la evidencia

Estas comprobaciones corresponden a validaciones locales adicionales.

No forman parte del conteo automatizado de 294 pruebas.

Durante estas comprobaciones PostgreSQL se utilizó correo simulado.

El transporte SMTP real se verificó posteriormente mediante Mailpit.

No debe confundirse esta evidencia con una prueba E2E completa sobre el entorno institucional.

## 23. Resultados globales

Consultar [evidencias-pruebas.md](evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 24. Trazabilidad de implementación

| Commit    | Responsabilidad                                  |
| --------- | ------------------------------------------------ |
| `ab1bc92` | Hash Argon2id y compatibilidad PBKDF2.           |
| `fbf54da` | Entidad Usuario y migración ORM.                 |
| `e5ed8ea` | Registro por correo y seguridad de credenciales. |
| `4a227d4` | Usuario actual y autorización por permisos.      |
| `a65e144` | Recuperación segura y revocación de sesiones.    |
| `6c579c8` | SMTP real y autorización HTTP E2E.               |

Los commits corresponden al trabajo individual realizado en la rama:

`feat/entrega-iii-gabriel`

La integración remota debe confirmarse mediante el Pull Request correspondiente.

## 25. Decisiones técnicas

### 25.1. JWT y estado persistido

Se utiliza JWT para proteger criptográficamente la identidad, el propósito y la vigencia.

Se utiliza persistencia para controlar consumo y revocación.

La combinación permite implementar tokens de uso único.

### 25.2. Transacciones

Se utiliza una única transacción para mantener consistencia entre credenciales, tokens y sesiones.

### 25.3. Argon2id

Se utiliza un algoritmo diseñado para el almacenamiento seguro de contraseñas.

### 25.4. SMTP real

Se utiliza SMTP real en E2E para comprobar el transporte de correo sin reemplazar el servicio de aplicación.

### 25.5. Mailpit

Se utiliza un servidor de captura de correos para evitar enviar mensajes de prueba a personas reales.

### 25.6. TLS

Se valida el certificado del servidor SMTP incluso en el entorno automatizado.

### 25.7. Límites persistidos

Se utiliza almacenamiento persistido para evitar que cada proceso mantenga límites completamente independientes.

## 26. Limitaciones y trabajo pendiente

- El envío de correo no utiliza
  una cola persistente.
- No existen reintentos SMTP
  automáticos mediante una cola.
- La recuperación pública se
  limita a cuentas de cliente.
- No existe una interfaz gráfica
  de recuperación.
- Debe verificarse la configuración
  de proxies confiables.
- Debe configurarse el servidor
  SMTP institucional.
- Debe verificarse HTTPS y la
  configuración efectiva de cookies.
- Debe confirmarse CI con los
  cambios integrados.
- Debe confirmarse el despliegue
  institucional.
- Mailpit debe mantenerse aislado
  y restringido al entorno de pruebas.

Los resultados locales no deben presentarse como evidencia de un despliegue institucional confirmado.

## 27. Referencias internas

- [README](../README.md).
- [Contrato compartido](../CONTRATO.md).
- [Progreso del equipo](../PROGRESO.md).
- [Autenticación y sesiones](autenticacion-sesiones.md).
- [Clientes y sucursales](clientes-sucursales.md).
- [Diagramas](diagramas.md).
- [Evidencias de pruebas](evidencias-pruebas.md).
- [Avance individual](avance-gabriel.md).

## 28. Referencias técnicas

- FastAPI:
  https://fastapi.tiangolo.com/

- SQLAlchemy:
  https://docs.sqlalchemy.org/

- Alembic:
  https://alembic.sqlalchemy.org/

- PyJWT:
  https://pyjwt.readthedocs.io/

- Argon2-cffi:
  https://argon2-cffi.readthedocs.io/

- Mailpit:
  https://mailpit.axllent.org/

- OWASP Forgot Password Cheat Sheet:
  https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html

- OWASP Password Storage Cheat Sheet:
  https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html

La implementación, las migraciones y las pruebas automatizadas constituyen la referencia ejecutable del sistema.

### Actualización de evidencia OpenAPI — 29/11/2026

La validación local posterior al sexto commit incorpora 15 pruebas estáticas de contrato en `tests/test_openapi.py`, incluidas en el nivel unitario (51 anteriores + 15 de contrato). La suite completa registró 294 pruebas aprobadas en 84.060 segundos, sin fallos ni errores, con 92,43 % de cobertura (1703 sentencias, 1574 cubiertas y 129 sin cubrir). Se verificaron 23 operaciones (15 de negocio, 7 de autenticación y health), esquemas comunes de error, seguridad Bearer, respuestas 204 sin cuerpo, modelos de sesión y Retry-After. Ruff confirmó 101 archivos formateados. La medición anterior de 279 pruebas y 92,39 % se conserva como referencia histórica del sexto commit. Estos resultados son locales; no acreditan CI remoto ni despliegue.

## Recuperacion de cuentas de personal

Las mismas rutas publicas `/auth/forgot-password` y `/auth/reset-password` admiten
cuentas activas de cliente y personal. La cuenta objetivo se determina mediante
el JWT validado y el registro persistido, sin aceptar rol o ID objetivo desde el
solicitante. Se conservan la respuesta generica, los limites, quince minutos de
caducidad, el consumo unico y la politica de contrasena de doce caracteres.

El cambio revoca access y refresh anteriores y otros permisos de recuperacion.
Para personal identifica el principal mediante Usuario.id; para clientes usa
Usuario.cliente_id. Esto evita revocar sesiones de otra identidad comercial.
El personal conserva su rol, permisos de login y secreto TOTP, incluido el ultimo
paso consumido. Los desafios de login o activacion anteriores se invalidan.
Un factor pendiente puede prepararse otra vez; un factor activo no necesita otro
QR y exige la nueva contrasena y un codigo vigente al iniciar sesion.

Se recupera la contrasena, no la perdida del telefono ni el segundo factor.
Perder el telefono requiere un procedimiento administrativo distinto. El correo
debe estar bajo control de su titular y SMTP configurado para recibir mensajes
reales. Las direcciones example.com solo son utiles con capturador de pruebas;
esta ampliacion no cambia correos existentes ni configura SMTP en Kubero.

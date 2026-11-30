# Contrato de autenticación, sesiones y permisos

Proyecto de Desarrollo de Backend — Universidad Católica de Temuco.

Este documento describe los mecanismos compartidos de autenticación, gestión de sesiones, autorización y recuperación de credenciales.

La implementación integra las responsabilidades de Roberto González, Gabriel Rivas y Piero Soto.

## 1. Responsabilidades

| Integrante       | Responsabilidad                                                                                                          |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Roberto González | Access JWT, refresh tokens, rotación, revocación, logout y autorización de reservas.                                     |
| Gabriel Rivas    | Usuario, credenciales, registro, estado de cuenta, usuario actual, recuperación y autorización de clientes y sucursales. |
| Piero Soto       | TOTP, integración de autenticación de personal, permisos de inventario e infraestructura.                                |

Los mecanismos de seguridad deben mantenerse compartidos entre los módulos de negocio.

No se deben implementar sistemas independientes de emisión de tokens para cada router.

## 2. Identidad de autenticación

### 2.1. Separación entre Cliente y Usuario

Cliente representa una entidad comercial.

Usuario representa una identidad de autenticación.

La entidad Usuario contiene:

- Identificador propio.
- Referencia opcional a Cliente.
- Correo de autenticación.
- Hash de contraseña.
- Rol.
- Estado de cuenta.
- Intentos fallidos.
- Bloqueo temporal.
- Fecha de creación.

La referencia a Cliente es única.

Un cliente comercial puede existir sin una cuenta de autenticación.

Una cuenta de personal no necesita estar vinculada a un Cliente.

### 2.2. Roles

Los roles admitidos son:

- `cliente`.
- `personal`.

El registro público asigna exclusivamente el rol `cliente`.

Los roles y permisos administrativos no pueden ser asignados libremente por el solicitante.

### 2.3. Estado de cuenta

Los estados admitidos son:

- `activo`.
- `inactivo`.

Una cuenta inactiva no puede utilizar los mecanismos de autenticación y renovación correspondientes.

La validación de solicitudes protegidas comprueba también el estado persistido de la cuenta.

### 2.4. Identificadores de principal

El modelo `AuthPrincipal` conserva el tipo, identificador y versión de autenticación del principal.

| Tipo de principal | Identificador            |
| ----------------- | ------------------------ |
| Cliente           | ID comercial de Cliente. |
| Personal          | ID de Usuario.           |

El identificador del principal cliente permite conservar el contrato de propiedad de reservas establecido anteriormente.

El identificador de Usuario se utiliza en los mecanismos de recuperación de contraseña.

No se debe asumir que el ID comercial de Cliente coincide con el ID de Usuario.

## 3. Operaciones HTTP de autenticación

| Método | Ruta                    | Respuesta correcta |
| ------ | ----------------------- | ------------------ |
| POST   | `/auth/registro`        | 201                |
| POST   | `/auth/login`           | 200                |
| POST   | `/auth/refresh`         | 200                |
| POST   | `/auth/logout`          | 204                |
| GET    | `/auth/me`              | 200                |
| POST   | `/auth/forgot-password` | 200                |
| POST   | `/auth/reset-password`  | 200                |

Las operaciones de autenticación son adicionales a las 15 operaciones de negocio.

## 4. Registro público de clientes

`POST /auth/registro` crea un cliente comercial y su cuenta de autenticación.

Ejemplo con información ficticia:

```json
{
  "rut": "12345678-5",
  "nombre": "Cliente Ejemplo",
  "correo": "cliente@example.com",
  "telefono": "452123456",
  "direccion": "Direccion de prueba",
  "contrasena": "ContrasenaEjemplo2026!"
}
```

El servidor:

1. Valida los datos recibidos.
2. Normaliza el correo de autenticación.
3. Normaliza el RUT comercial.
4. Comprueba las restricciones de unicidad.
5. Genera el hash de contraseña.
6. Crea el Cliente.
7. Crea el Usuario asociado.
8. Asigna el rol cliente.
9. Establece el estado activo.
10. Crea el principal de autenticación.
11. Emite la sesión inicial.

Las escrituras relacionadas forman parte de una transacción.

Si ocurre un conflicto de integridad, la operación debe revertirse sin dejar cuentas comerciales o credenciales parcialmente creadas.

El DTO rechaza campos adicionales.

El solicitante no puede establecer su propio rol, estado, identificador ni permisos administrativos.

### 4.1. Diferencia respecto de POST /clientes

`POST /clientes` crea exclusivamente un cliente comercial.

No crea automáticamente credenciales ni sesiones.

Esta operación requiere autorización administrativa.

`POST /auth/registro` constituye el flujo público de registro con credenciales.

Un cliente comercial existente sin cuenta no debe intentar registrarse nuevamente utilizando un RUT duplicado.

La incorporación de credenciales para esos clientes requiere un procedimiento específico de vinculación y verificación de identidad, que no forma parte del flujo público actual.

## 5. Inicio de sesión

`POST /auth/login` autentica clientes mediante correo electrónico y contraseña.

Ejemplo:

```json
{
  "correo": "cliente@example.com",
  "contrasena": "ContrasenaEjemplo2026!"
}
```

El RUT ya no constituye la credencial de inicio de sesión.

El servicio comprueba:

- Correo normalizado.
- Existencia de cuenta.
- Rol elegible.
- Estado activo.
- Ausencia de bloqueo temporal vigente.
- Validez de la contraseña.

Una autenticación correcta permite emitir una sesión.

Las credenciales incorrectas, cuentas inexistentes, cuentas no elegibles y bloqueos temporales utilizan una respuesta genérica de autenticación.

La respuesta correspondiente es HTTP 401.

El servicio realiza verificaciones simuladas de contraseña cuando corresponde para reducir diferencias observables entre cuentas existentes e inexistentes.

Esta medida reduce riesgos de enumeración, pero no constituye una garantía absoluta de tiempos de respuesta idénticos.

## 6. Seguridad de contraseñas

### 6.1. Política

Las contraseñas nuevas deben tener entre 12 y 128 caracteres.

La política se aplica tanto al registro como al restablecimiento.

Los espacios de una contraseña no se eliminan automáticamente.

El inicio de sesión admite la verificación de credenciales heredadas dentro de las restricciones de su DTO.

### 6.2. Argon2id

Las contraseñas nuevas se almacenan mediante Argon2id.

La implementación utiliza `argon2-cffi`.

| Parámetro         |     Valor |
| ----------------- | --------: |
| Coste temporal    |         3 |
| Coste de memoria  | 65536 KiB |
| Paralelismo       |         4 |
| Longitud del hash |  32 bytes |
| Longitud del salt |  16 bytes |

Argon2id incorpora un coste computacional y de memoria que dificulta ataques de fuerza bruta contra hashes obtenidos indebidamente.

La contraseña original no se almacena en texto plano.

### 6.3. Compatibilidad con PBKDF2

Los hashes heredados PBKDF2-HMAC-SHA256 conservan compatibilidad.

La implementación permite verificar estos hashes y determinar si requieren actualización.

Después de una autenticación correcta, un hash heredado puede reemplazarse por Argon2id.

La actualización no requiere recuperar la contraseña original desde la base de datos.

### 6.4. Migración de credenciales

Las credenciales existentes se trasladan desde Cliente hacia Usuario mediante migraciones Alembic.

La migración conserva los hashes heredados cuando corresponde.

Una vez consolidada la información, se elimina la columna de contraseña de Cliente.

Los clientes sin credenciales no reciben contraseñas ficticias ni cuentas habilitadas automáticamente.

## 7. Control de intentos de autenticación

Los intentos fallidos se registran de manera persistente.

| Parámetro                   |      Valor |
| --------------------------- | ---------: |
| Máximo de intentos fallidos |          5 |
| Duración del bloqueo        | 15 minutos |

Cuando se alcanza el límite, la cuenta queda temporalmente bloqueada para autenticación.

Una autenticación correcta reinicia los intentos correspondientes.

Al finalizar el bloqueo, el servicio permite volver a intentar la autenticación.

Un restablecimiento correcto de contraseña también reinicia el contador y el bloqueo.

Los límites de recuperación son independientes de este mecanismo.

Solicitar recuperación no debe provocar por sí mismo un bloqueo de inicio de sesión de la cuenta.

## 8. Access JWT

### 8.1. Características

El access token utiliza JWT firmado mediante HS256.

Tiene una vigencia de veinte minutos. La respuesta de autenticación informa `expires_in: 1200`.

Su emisor y audiencia son `concesionaria-api`.

El token identifica al principal y contiene información necesaria para comprobar su sesión.

### 8.2. Claims

| Claim            | Propósito                           |
| ---------------- | ----------------------------------- |
| `sub`            | Identificador del principal.        |
| `principal_type` | Tipo de principal.                  |
| `purpose`        | Propósito del token.                |
| `permissions`    | Permisos asociados a la sesión.     |
| `token_version`  | Versión de autenticación.           |
| `sid`            | Identificador de familia de sesión. |
| `mfa`            | Estado de segundo factor.           |
| `iss`            | Emisor.                             |
| `aud`            | Audiencia.                          |
| `iat`            | Fecha y hora de emisión.            |
| `exp`            | Fecha y hora de expiración.         |
| `jti`            | Identificador único del token.      |

El propósito de un access token debe ser `access`.

### 8.3. Transporte

El access token se presenta mediante la cabecera:

```http
Authorization: Bearer <ACCESS_TOKEN>
```

No debe incluirse en URLs ni parámetros de consulta.

Los tokens no deben incorporarse a logs, archivos versionados ni capturas de evidencia que puedan divulgar credenciales.

### 8.4. Validación

Las solicitudes protegidas comprueban:

1. Presencia de credencial.
2. Algoritmo permitido.
3. Firma criptográfica.
4. Emisor.
5. Audiencia.
6. Expiración.
7. Claims requeridos.
8. Propósito de access.
9. Identidad del principal.
10. Versión de autenticación.
11. Estado de la familia de sesiones.
12. Estado del Usuario.
13. Permisos y MFA cuando corresponda.

Un JWT firmado correctamente no garantiza por sí solo que la sesión siga autorizada.

La aplicación consulta el estado persistido para comprobar revocaciones y cambios de versión.

Los JWT de recuperación no son access tokens válidos.

### 8.5. Revocación inmediata

La expiración limita la duración de un access token.

La versión del principal y el estado de su familia permiten invalidarlo antes de su expiración natural.

Esto permite que un logout o un cambio de contraseña tenga efecto sobre solicitudes protegidas posteriores.

## 9. Refresh tokens

### 9.1. Características

El refresh token es opaco.

Tiene una vigencia de 30 días.

La base de datos almacena su huella SHA-256 y los datos necesarios para administrar su ciclo de vida.

El valor original no se almacena en texto plano.

### 9.2. Estado persistido

Los registros de sesión permiten identificar:

- Principal.
- Familia de sesiones.
- Hash del refresh token.
- Expiración.
- Versión de autenticación.
- Estado de consumo.
- Estado de revocación.
- Información de permisos y MFA correspondiente.

### 9.3. Renovación

`POST /auth/refresh` permite renovar una sesión válida.

Los clientes que no utilizan navegador pueden presentar el refresh mediante JSON.

Los navegadores pueden utilizar el mecanismo de cookies definido por la aplicación.

La renovación comprueba el estado del token, su vigencia, la versión del principal y el estado del Usuario.

Cada renovación correcta consume el refresh anterior y genera uno nuevo dentro de la misma familia.

La operación se realiza mediante una transacción.

### 9.4. Rotación

```mermaid
sequenceDiagram
    participant C as Cliente HTTP
    participant A as API
    participant D as Base de datos

    C->>A: Refresh R1
    A->>D: Validar y consumir R1
    A->>D: Persistir hash de R2
    D-->>A: Confirmar transacción
    A-->>C: Nuevo access y refresh R2
```

El refresh anterior no debe seguir disponible para una renovación posterior.

### 9.5. Detección de reutilización

Si se presenta nuevamente un refresh ya consumido, la aplicación detecta su reutilización.

La familia correspondiente queda revocada.

Los access tokens pertenecientes a esa familia dejan de superar las comprobaciones de autenticación.

Este mecanismo protege frente a la reutilización de un refresh previamente rotado.

### 9.6. Concurrencia

Las renovaciones simultáneas deben proteger el consumo del refresh anterior.

La aplicación utiliza transacciones y mecanismos de bloqueo o actualización condicional según la base de datos.

Las pruebas comprueban dos renovaciones simultáneas y la restricción posterior de la familia.

## 10. Cierre de sesión

`POST /auth/logout` revoca la familia de sesiones correspondiente.

La respuesta correcta es HTTP 204 sin cuerpo.

Después del cierre:

- El refresh revocado no puede renovar la sesión.
- Los access de la familia dejan de pasar autenticación.
- Las cookies correspondientes se eliminan cuando aplica
  el flujo de navegador.

El cierre de sesión afecta a la familia correspondiente.

El restablecimiento de contraseña, en cambio, revoca todas las familias del principal afectado.

## 11. Usuario actual

`GET /auth/me` devuelve información del Usuario autenticado.

Requiere un access token válido y una cuenta habilitada.

Campos de respuesta:

| Campo        | Descripción                                       |
| ------------ | ------------------------------------------------- |
| `id`         | Identificador de Usuario.                         |
| `cliente_id` | Identificador comercial asociado, si corresponde. |
| `correo`     | Correo de autenticación.                          |
| `rol`        | Rol persistido.                                   |
| `estado`     | Estado de la cuenta.                              |
| `permisos`   | Permisos asociados a la sesión.                   |

La respuesta no incluye:

- Contraseña.
- Hash de contraseña.
- Refresh token.
- Secreto TOTP.
- Token de recuperación.
- Otros secretos internos.

Una sesión revocada o una cuenta inactiva no puede acceder correctamente a este endpoint.

## 12. Dependencias de seguridad

Las dependencias compartidas se encuentran en:

`app/dependencies.py`

### 12.1. get_current_principal

Resuelve y valida el principal autenticado.

Comprueba el JWT, la versión de autenticación, el estado de la familia y la cuenta correspondiente.

### 12.2. get_current_user

Obtiene el Usuario asociado al principal autenticado.

Permite que los endpoints trabajen con la identidad persistida y no únicamente con datos recibidos del JWT.

### 12.3. require_permissions

Comprueba los permisos requeridos por una operación.

Centraliza las reglas de autorización administrativa.

Los routers utilizan estas dependencias para evitar duplicación de lógica de seguridad.

## 13. Catálogo de permisos

| Permiso               | Propósito                               |
| --------------------- | --------------------------------------- |
| `clientes:leer`       | Consultar clientes comerciales.         |
| `clientes:escribir`   | Crear clientes comerciales.             |
| `sucursales:escribir` | Crear sucursales.                       |
| `inventario:leer`     | Consultar vehículos.                    |
| `inventario:escribir` | Crear, actualizar y eliminar vehículos. |

Los permisos administrativos pertenecen a sesiones de personal.

Una sesión de cliente no puede adquirir permisos administrativos mediante el registro público.

Las sesiones de personal deben utilizar permisos pertenecientes al catálogo admitido.

## 14. Autorización de clientes y sucursales

### 14.1. Clientes

| Operación            | Autorización                                        |
| -------------------- | --------------------------------------------------- |
| `POST /clientes`     | Personal con `clientes:escribir`.                   |
| `GET /clientes`      | Personal con `clientes:leer`.                       |
| `GET /clientes/{id}` | Cliente propietario o personal con `clientes:leer`. |

La autorización se comprueba antes de exponer información comercial protegida.

Un cliente autenticado no puede listar todos los clientes ni consultar libremente información de otros clientes.

### 14.2. Sucursales

| Operación              | Autorización                        |
| ---------------------- | ----------------------------------- |
| `POST /sucursales`     | Personal con `sucursales:escribir`. |
| `GET /sucursales`      | Pública.                            |
| `GET /sucursales/{id}` | Pública.                            |

Las consultas de sucursales permanecen públicas.

La creación de sucursales constituye una operación administrativa.

## 15. Autorización de reservas

Las cuatro rutas `/reservas` exigen un access válido de tipo `cliente`.

El DTO HTTP de creación no acepta `cliente_id`.

El router deriva el identificador comercial del principal autenticado.

Las listas se filtran por cliente.

Consultar o cancelar una reserva de otro cliente responde HTTP 403.

Una identidad ausente, inválida, expirada o revocada responde HTTP 401.

Se mantiene la comprobación transaccional del estado disponible del vehículo.

La revisión `20261128_reserva_activa_unica` incorpora un índice parcial único.

Dos solicitudes concurrentes no pueden dejar dos reservas activas para el mismo vehículo.

El segundo intento controlado responde HTTP 409.

Estas reglas conservan la implementación de reservas y sesiones desarrollada por Roberto.

## 16. Integración de personal e inventario

### 16.1. Contrato de emisión de sesiones

La autenticación y MFA de personal pertenecen al flujo de integración de Piero.

Después de verificar correctamente las credenciales y el segundo factor, ese flujo debe utilizar:

```python
emitir_sesion_personal_tras_mfa(personal_id, permisos)
```

El identificador debe corresponder a un Usuario de personal activo.

Los permisos deben pertenecer al catálogo permitido.

La función no verifica MFA por sí misma.

La verificación previa del segundo factor constituye una precondición obligatoria del contrato.

La función no debe exponerse directamente mediante un endpoint público.

### 16.2. Permisos de inventario

| Operación                | Permiso               |
| ------------------------ | --------------------- |
| `GET /vehiculos`         | Público, sin sesión. |
| `GET /vehiculos/{id}`    | Público, sin sesión. |
| `POST /vehiculos`        | `inventario:escribir` |
| `PATCH /vehiculos/{id}`  | `inventario:escribir` |
| `DELETE /vehiculos/{id}` | `inventario:escribir` |

Las operaciones POST, PATCH y DELETE requieren un principal de personal y una sesión con MFA.

El catálogo permite consultar vehículos sin sesión. Las reservas requieren la identidad del cliente autenticado.

### 16.3. Servicio TOTP

El servicio interno permite:

- Preparar la activación.
- Confirmar la activación.
- Iniciar un desafío.
- Verificar un desafío.

El desafío tiene una vigencia de 180 segundos.

El servicio limita los intentos de verificación.

Los secretos TOTP se almacenan cifrados.

El desafío no equivale a un access token.

La verificación satisfactoria debe preceder a la emisión de la sesión de personal.

### 16.4. Estado de integración

El servicio interno TOTP está implementado y probado.

La integración HTTP completa de autenticación de personal permanece pendiente de coordinación.

La asociación entre el identificador de cuenta TOTP y Usuario es lógica en el esquema actual.

La incorporación de una clave foránea física debe coordinarse mediante una migración correspondiente.

Las fixtures de testing pueden preparar cuentas de personal y emitir sesiones mediante el servicio real.

Esto permite comprobar la autorización sin exponer un mecanismo público que omita el segundo factor.

Consultar [totp.md](totp.md).

## 17. Diferencia entre autenticación y autorización

La autenticación establece la identidad del solicitante.

La autorización determina qué operaciones puede realizar.

| Situación                                     | Código HTTP                    |
| --------------------------------------------- | ------------------------------ |
| Access token ausente                          | 401                            |
| Access token inválido                         | 401                            |
| Access token expirado                         | 401                            |
| Sesión revocada                               | 401                            |
| Cuenta inactiva                               | 401                            |
| Identidad válida sin permiso                  | 403                            |
| Cliente intentando acceder a un recurso ajeno | 403                            |
| Personal autorizado con datos válidos         | Código exitoso correspondiente |

Ejemplo de autorización:

`POST /sucursales`

| Solicitante                                     | Resultado |
| ----------------------------------------------- | --------- |
| Sin sesión                                      | 401       |
| Cliente autenticado                             | 403       |
| Personal sin permiso de escritura de sucursales | 403       |
| Personal con `sucursales:escribir`              | 201       |

La prueba E2E verifica también que únicamente se persiste el recurso creado por el solicitante autorizado.

## 18. Recuperación de contraseña

Consultar [recuperacion-contrasena.md](recuperacion-contrasena.md) para la especificación y las evidencias correspondientes.

## 19. Contrato interno de cambio de contraseña

Se conserva el punto de integración definido originalmente para el restablecimiento:

```python
restablecer_contrasena_cliente(
    cliente_id,
    nueva_contrasena,
)
```

La función actualiza el hash, incrementa la versión del principal y revoca sus familias de sesiones.

También se incorpora la variante transaccional:

```python
restablecer_contrasena_cliente_en_sesion(
    session,
    cliente_id,
    nuevo_hash,
)
```

Esta variante permite integrar el cambio de credenciales dentro de la transacción del consumo del token de recuperación.

La responsabilidad de confirmar o revertir la transacción corresponde al servicio llamador.

Estas funciones internas no sustituyen la validación del derecho a restablecer una contraseña.

No deben exponerse como endpoints públicos que permitan cambiar credenciales utilizando solamente un identificador.

## 20. Navegador, cookies y CSRF

### 20.1. Transporte de refresh

Los clientes que no utilizan navegador presentan el refresh token mediante JSON.

El flujo de navegador utiliza una cookie HttpOnly para el refresh.

HttpOnly impide el acceso directo a esa cookie mediante JavaScript.

### 20.2. Protección CSRF

El navegador utiliza adicionalmente una cookie CSRF legible por el cliente.

El valor correspondiente debe presentarse mediante:

```http
X-CSRF-Token: <CSRF_TOKEN>
```

La aplicación comprueba el valor utilizando el hash persistido correspondiente.

La protección CSRF evita que otro sitio pueda utilizar automáticamente las credenciales de una sesión para ejecutar operaciones sensibles.

### 20.3. SameSite

Las cookies utilizan `SameSite=Lax`.

Esta política corresponde a una interfaz servida en un contexto del mismo sitio.

Las operaciones sensibles mediante cookies requieren además las comprobaciones de origen y CSRF correspondientes.

### 20.4. Secure

El atributo Secure se activa cuando FastAPI recibe la solicitud como HTTPS.

En producción debe utilizarse HTTPS.

Si TLS termina en un proxy inverso, el proxy debe configurarse como confiable para que la aplicación reciba correctamente el esquema de la solicitud.

No debe confiarse indiscriminadamente en cabeceras de proxy proporcionadas por clientes externos.

La configuración efectiva debe comprobarse en Kubero antes de considerar validado el despliegue.

## 21. CORS

La variable:

`CONCESIONARIA_CORS_ORIGINS`

establece los orígenes permitidos.

Los orígenes se configuran de manera exacta, separados por comas.

Ejemplo ficticio:

```text
https://ventas.example.cl
```

No se admiten comodines para este contrato.

Las solicitudes de autenticación con un encabezado Origin fuera de la lista permitida responden 403.

CORS y CSRF cumplen responsabilidades diferentes.

CORS controla el acceso entre orígenes desde el navegador.

CSRF protege operaciones sensibles que utilizan credenciales enviadas automáticamente.

Ninguno de estos mecanismos sustituye la validación de identidad y permisos del servidor.

## 22. Protección de respuestas y secretos

Las respuestas de autenticación incluyen:

```http
Cache-Control: no-store
```

Los errores de validación no deben exponer valores sensibles de contraseñas, tokens o campos adicionales.

El secreto JWT debe configurarse mediante:

`CONCESIONARIA_JWT_SECRET`

Debe contener al menos 32 bytes y mantenerse estable entre reinicios y réplicas del mismo entorno.

La clave de cifrado TOTP debe administrarse independientemente.

Las credenciales SMTP y PostgreSQL deben mantenerse fuera del historial Git.

Los archivos de ejemplo solo deben contener nombres de variables y valores ficticios o no sensibles.

## 23. Migraciones requeridas

Consultar [diagramas.md](diagramas.md) para la especificación y las evidencias correspondientes.

## 24. Pruebas automatizadas

Consultar [evidencias-pruebas.md](evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 25. Limitaciones y coordinación pendiente

- Verificar el escaneo de los teléfonos reales siguiendo [personal.md](personal.md).
- Confirmar en CI las rutas de login del personal y verificación TOTP.
- Coordinar la asociación física entre Usuario y TOTP.
- Verificar la configuración de proxies confiables.
- Verificar cookies Secure bajo HTTPS institucional.
- Adaptar las comprobaciones de inventario del workflow.
- Confirmar la ejecución de CI con los cambios integrados.
- Confirmar publicación de imagen y despliegue.
- Definir un procedimiento de incorporación de credenciales
  para clientes comerciales existentes sin cuenta.
- Considerar mecanismos de recuperación de personal si
  posteriormente se incorporan al alcance.

El envío de correo mediante BackgroundTasks no constituye una cola persistente de mensajes.

La limitación por IP no sustituye una estrategia general contra abuso distribuido.

Las pruebas locales no sustituyen las comprobaciones de seguridad y configuración del entorno institucional.

## 26. Referencias

- [README](../README.md).
- [Contrato compartido](../CONTRATO.md).
- [Progreso del equipo](../PROGRESO.md).
- [Clientes y sucursales](clientes-sucursales.md).
- [TOTP](totp.md).
- [Diagramas](diagramas.md).
- [Evidencias de pruebas](evidencias-pruebas.md).

La implementación, las migraciones y las pruebas automatizadas constituyen la referencia ejecutable de estos contratos.

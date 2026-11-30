# Segundo factor del personal

Proyecto de Desarrollo de Backend — Universidad Católica de Temuco.

Entrega III.

Responsable de la implementación TOTP: Piero Soto.

Integración con identidad y cuentas: Gabriel Rivas.

Integración con sesiones: Roberto González.

## 1. Antecedentes

El servicio interno `app/services/totp.py` quedó implementado en `571a841` para integrar con las cuentas de Gabriel Rivas y las sesiones de Roberto González.

La migración `20261125_factores_totp` crea el estado del segundo factor.

El ajuste `99e7068` conserva el sello de revisión al cruzar la migración histórica de SQLite en una bajada y posterior subida.

La Entrega III incorpora posteriormente la entidad Usuario, el registro público de clientes, la emisión de sesiones JWT, la autorización por permisos y la recuperación de contraseña.

El servicio interno TOTP se conserva como componente independiente.

La integración HTTP del personal se encuentra en POST /auth/personal/login y POST /auth/personal/totp/verificar. La preparación de las cuentas y los teléfonos está en [personal.md](personal.md).

## 2. Objetivo

TOTP proporciona un segundo factor de autenticación basado en códigos temporales.

Su finalidad es complementar la comprobación de credenciales del personal antes de emitir una sesión administrativa.

El conocimiento de una contraseña no debe ser suficiente para completar el flujo de autenticación multifactor previsto.

El segundo factor no sustituye la autorización por permisos.

## 3. Responsabilidades

| Responsable      | Componente                                                                                 |
| ---------------- | ------------------------------------------------------------------------------------------ |
| Piero Soto       | Servicio TOTP, activación, desafíos y verificación del segundo factor.                     |
| Gabriel Rivas    | Identidad Usuario, credenciales, estado de cuenta y autorización de clientes y sucursales. |
| Roberto González | Access JWT, refresh tokens, rotación, revocación y emisión de sesiones.                    |

Los componentes deben integrarse mediante contratos compartidos, sin duplicar mecanismos de autenticación o persistencia.

## 4. Identidad del personal

La entidad Usuario representa la identidad de autenticación.

Las cuentas de personal poseen:

- Identificador propio.
- Correo de autenticación.
- Hash de contraseña.
- Rol personal.
- Estado de cuenta.
- Contador de intentos fallidos.
- Información de bloqueo temporal.

Las cuentas de personal no requieren un Cliente asociado.

El registro público asigna exclusivamente el rol cliente desde el servidor.

No permite seleccionar el rol personal ni adquirir permisos administrativos mediante campos enviados por el solicitante.

La creación y activación de cuentas de personal debe realizarse mediante un procedimiento controlado.

## 5. Activación y recuperación del segundo factor

1. Un operador autorizado verifica la identidad del empleado
   por el canal institucional y confirma que su cuenta activa
   tiene rol de personal.

2. El operador inicia la activación mediante
   `preparar_activacion(cuenta_id)`.

El servicio devuelve un PNG y un token de activación con diez minutos de vigencia.

El empleado recibe ambos mediante un canal privado y escanea el PNG con una aplicación autenticadora compatible, como Google Authenticator.

3. El empleado confirma desde su cuenta verificada mediante
   `confirmar_activacion(cuenta_id, token, codigo)`.

El primer código confirma el vínculo, consume el desafío y reserva ese intervalo TOTP.

Debe esperar al código siguiente antes de utilizarlo para iniciar sesión.

La integración HTTP debe utilizar HTTPS, impedir el almacenamiento en caché del QR y excluir de los logs los cuerpos de estos intercambios.

Una activación pendiente vencida puede prepararse nuevamente mediante el mismo procedimiento.

### 5.1. Pérdida del dispositivo

Si el empleado pierde su dispositivo con el factor activo, el procedimiento previsto requiere:

- Verificar nuevamente su identidad.
- Revocar las sesiones de la cuenta.
- Invalidar el factor anterior.
- Preparar y confirmar un nuevo factor.

El flujo completo de reemplazo permanece pendiente de integración.

La recuperación pública de contraseña de clientes no constituye un mecanismo de reemplazo de TOTP del personal.

## 6. Contrato de integración

| Punto                              | Entrada confiable                                                                        | Resultado                                                                        |
| ---------------------------------- | ---------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| Primer paso del login de personal  | ID interno obtenido después de comprobar contraseña, estado y rol persistido.            | `iniciar_desafio(cuenta_id)` devuelve token opaco y vencimiento Unix.            |
| Segundo paso del login de personal | Token de desafío y código de seis dígitos.                                               | `verificar_desafio(token, codigo)` consume el desafío y devuelve el ID asociado. |
| Emisión de sesión de personal      | Identidad verificada mediante el flujo anterior y permisos determinados por el servidor. | Emisión de sesión mediante el servicio compartido de autenticación.              |
| Login de cliente                   | Identidad activa de cliente validada mediante correo y contraseña.                       | Emisión directa de sesión de cliente.                                            |
| Operaciones protegidas             | Access JWT válido, identidad activa y permisos correspondientes.                         | Autorización de la operación o respuesta HTTP 401/403.                           |

Una nueva emisión de desafío reemplaza el desafío anterior de la misma cuenta.

El emisor de sesiones debe volver a comprobar el estado y el rol persistido de la cuenta.

El desafío TOTP no constituye una sesión autenticada.

## 7. Flujo previsto de autenticación de personal

```mermaid
sequenceDiagram
    participant P as Personal
    participant A as Autenticacion
    participant U as Usuario
    participant T as Servicio TOTP
    participant S as Servicio de sesiones

    P->>A: Correo y contrasena
    A->>U: Comprobar credenciales, estado y rol
    U-->>A: Identidad validada
    A->>T: iniciar_desafio(cuenta_id)
    T-->>A: Token opaco y vencimiento
    A-->>P: Desafio TOTP
    P->>A: Token de desafio y codigo
    A->>T: verificar_desafio(token, codigo)
    T-->>A: ID de cuenta verificada
    A->>S: Emitir sesion de personal
    S-->>P: Access JWT y refresh token
```

Este diagrama representa el contrato de integración previsto.

Los componentes internos existen, pero el recorrido HTTP completo de autenticación de personal todavía no se encuentra integrado.

No deben interpretarse los mensajes del diagrama como endpoints HTTP actualmente disponibles.

## 8. Parámetros de seguridad TOTP

| Parámetro                        | Valor           |
| -------------------------------- | --------------- |
| Longitud del código              | 6 dígitos ASCII |
| Intervalo TOTP                   | 30 segundos     |
| Vigencia del desafío de login    | 180 segundos    |
| Vigencia del token de activación | 10 minutos      |
| Máximo de intentos fallidos      | 5               |
| Ventana de intentos              | 5 minutos       |

Solo se acepta el código ASCII de seis dígitos del intervalo vigente.

El servidor debe mantener su reloj sincronizado.

El quinto fallo dentro de una ventana de cinco minutos desde el primer fallo bloquea los intentos hasta que vence dicha ventana.

Emitir otro desafío conserva el contador.

La verificación guarda el último intervalo aceptado y consume el desafío mediante la misma escritura condicional.

Esto protege frente a la reutilización del código y del desafío correspondiente.

## 9. Integración con sesiones JWT

Consultar [autenticacion-sesiones.md](autenticacion-sesiones.md) para la especificación y las evidencias correspondientes.

## 10. Autorización de recursos

Consultar [../CONTRATO.md](../CONTRATO.md) para la especificación y las evidencias correspondientes.

## 11. Persistencia

La migración `20261125_factores_totp` introduce la tabla `factores_totp`.

El servicio conserva:

- Identificador de cuenta.
- Secreto TOTP cifrado.
- Estado del factor.
- Huella del desafío.
- Información de expiración.
- Contadores de intentos.
- Último intervalo aceptado.

La descripción anterior resume la información persistida y no sustituye las definiciones exactas del modelo ORM.

### 11.1. Relación con Usuario

La identidad de autenticación se encuentra actualmente representada por Usuario.

El campo `factores_totp.cuenta_id` identifica la cuenta asociada al segundo factor.

La relación debe utilizar el identificador interno de Usuario, no el identificador comercial de Cliente.

La incorporación de una clave foránea física entre `factores_totp.cuenta_id` y `usuarios.id` permanece pendiente.

También debe coordinarse el ciclo de eliminación o desactivación de cuentas y factores.

No debe representarse esta relación lógica como una restricción de clave foránea ya implementada.

## 12. Errores

Los errores utilizan `ErrorAplicacion` y el formato compartido del proyecto.

| Estado | Código                     | Condición                                                        |
| ------ | -------------------------- | ---------------------------------------------------------------- |
| 401    | `TOTP_CHALLENGE_INVALID`   | Token inválido, vencido, consumido o de otro propósito o cuenta. |
| 401    | `TOTP_CODE_INVALID`        | Código incorrecto, vencido o reutilizado.                        |
| 403    | `TOTP_NOT_ENROLLED`        | La cuenta requiere activación.                                   |
| 409    | `TOTP_ALREADY_PROVISIONED` | Existe una activación vigente o un factor vinculado.             |
| 409    | `TOTP_STATE_CHANGED`       | Otra solicitud modificó el estado concurrentemente.              |
| 429    | `TOTP_ATTEMPTS_EXCEEDED`   | Se alcanzó el límite de intentos.                                |
| 503    | `TOTP_UNAVAILABLE`         | Falta la clave de cifrado o el secreto no puede abrirse.         |

Estos errores corresponden al contrato del servicio TOTP.

Las rutas de personal exponen los errores correspondientes y protegen los intercambios con Cache-Control: no-store. El desafío se comprueba contra el ID del usuario cuya contraseña y estado se vuelven a validar.

## 13. Configuración

Inyectar `CONCESIONARIA_TOTP_KEY` como secreto del entorno.

Debe utilizarse una clave Fernet exclusiva de este propósito, compartida por las réplicas de la API.

Puede generarse mediante:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

La clave generada debe mantenerse fuera de Git, capturas de pantalla y registros públicos.

Debe conservarse junto con los respaldos según el procedimiento institucional de secretos.

La base de datos almacena el secreto TOTP cifrado y la huella del desafío.

No deben publicarse:

- Secretos TOTP.
- Claves Fernet.
- Códigos QR de cuentas reales.
- Tokens de activación.
- Tokens de desafío.
- Contraseñas.
- Access tokens.
- Refresh tokens.

La clave Fernet debe mantenerse separada del secreto JWT.

## 14. Pruebas automatizadas

Archivo:

`tests/test_totp.py`

Cantidad: nueve pruebas.

Las pruebas utilizan:

- SQLite temporal migrada.
- Clave de cifrado aleatoria.
- Reloj controlado.
- Material de prueba generado en memoria.

Estas pruebas se clasifican como integración porque utilizan persistencia real.

### 14.1. Ejecución en macOS y Linux

Con el entorno virtual activo:

```bash
python -m unittest tests.test_totp -v
```

### 14.2. Ejecución en Windows PowerShell

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_totp -v
```

### 14.3. Evidencia histórica

En la validación original del componente se aprobaron los nueve casos TOTP y los 62 casos de la suite completa.

En PostgreSQL 17 temporal se migró desde `20261101_ids_sin_reuso` con datos demo hasta `head`.

Se comprobó que permanecieron los 11 vehículos, que `alembic check` no detectó cambios pendientes y que el servicio completó activación, confirmación y desafío.

El driver `psycopg` se instaló en el entorno aislado de esa comprobación.

Estos resultados corresponden a la validación histórica realizada por Piero Soto.

### 14.4. Evidencia integrada

La suite local posterior a la integración de cuentas, sesiones y recuperación registra:

| Nivel       | Pruebas aprobadas |
| ----------- | ----------------: |
| Unitarias   |                66 |
| Integración |               205 |
| E2E         |                23 |
| Total       |               294 |

Cobertura global local: 92,43 %.

Los nueve casos TOTP forman parte de las 205 pruebas de integración.

La suite integrada no constituye evidencia de un recorrido HTTP completo de login de personal mediante TOTP.

## 15. Pruebas E2E de autorización

Consultar [evidencias-pruebas.md](evidencias-pruebas.md) para la especificación y las evidencias correspondientes.

## 16. Estado de integración

| Componente                              | Estado         |
| --------------------------------------- | -------------- |
| Servicio interno TOTP                   | Implementado.  |
| Activación y confirmación interna       | Implementadas. |
| Desafío y verificación interna          | Implementados. |
| Persistencia del segundo factor         | Implementada.  |
| Identidad Usuario                       | Implementada.  |
| Registro público de clientes            | Implementado.  |
| Emisor interno de sesiones de personal  | Implementado.  |
| Validación de sesiones y permisos       | Implementada.  |
| Login HTTP de personal mediante TOTP    | Pendiente.     |
| Activación TOTP mediante HTTP           | Pendiente.     |
| Clave foránea física hacia Usuario      | Pendiente.     |
| Reemplazo del factor activo             | Pendiente.     |
| E2E completo de login MFA               | Pendiente.     |
| Configuración institucional de secretos | Por verificar. |

El estado anterior corresponde a la implementación local integrada documentada.

## 17. Coordinación pendiente

Para completar el flujo HTTP de autenticación multifactor se requiere:

1. Definir el procedimiento controlado de creación
   de cuentas de personal.
2. Integrar la comprobación de credenciales de personal.
3. Validar estado y rol antes de iniciar el desafío.
4. Integrar los mecanismos de activación y verificación.
5. Determinar los permisos mediante el servidor.
6. Emitir la sesión únicamente después de completar MFA.
7. Coordinar la migración de clave foránea.
8. Implementar el reemplazo seguro del factor.
9. Incorporar pruebas HTTP del recorrido completo.
10. Verificar HTTPS, secretos y configuración institucional.

Estas tareas requieren coordinación entre los responsables de TOTP, identidad y sesiones.

## 18. Preparación de demostraciones

Para una demostración del servicio interno:

- Utilizar cuentas ficticias.
- Preparar el entorno de pruebas.
- Utilizar secretos temporales.
- Evitar proyectar claves o códigos QR de cuentas reales.
- Mostrar únicamente la información necesaria.
- Distinguir una prueba interna de un flujo HTTP completo.

El estado pendiente de integración debe comunicarse explícitamente durante la defensa.

## 19. Referencias

### Documentación interna

- [README](../README.md).
- [Contrato compartido](../CONTRATO.md).
- [Progreso del equipo](../PROGRESO.md).
- [Autenticación y sesiones](autenticacion-sesiones.md).
- [Recuperación de contraseña](recuperacion-contrasena.md).
- [Diagramas](diagramas.md).
- [Evidencias de pruebas](evidencias-pruebas.md).

### Referencias de implementación

- [PyOTP](https://pyauth.github.io/pyotp/).
- [Fernet](https://cryptography.io/en/latest/fernet/).
- [qrcode](https://pypi.org/project/qrcode/).

La implementación, las migraciones y las pruebas automatizadas constituyen la referencia ejecutable del componente.

### Actualización de evidencia OpenAPI — 29/11/2026

La validación local posterior al sexto commit incorpora 15 pruebas estáticas de contrato en `tests/test_openapi.py`, incluidas en el nivel unitario (51 anteriores + 15 de contrato). La suite completa registró 294 pruebas aprobadas en 84.060 segundos, sin fallos ni errores, con 92,43 % de cobertura (1703 sentencias, 1574 cubiertas y 129 sin cubrir). Se verificaron 23 operaciones (15 de negocio, 7 de autenticación y health), esquemas comunes de error, seguridad Bearer, respuestas 204 sin cuerpo, modelos de sesión y Retry-After. Ruff confirmó 101 archivos formateados. La medición anterior de 279 pruebas y 92,39 % se conserva como referencia histórica del sexto commit. Estos resultados son locales; no acreditan CI remoto ni despliegue.

# Segundo factor del personal

El servicio interno `app/services/totp.py` quedó implementado en `571a841`
para integrar con las cuentas de Gabriel Rivas y las sesiones de Roberto
González. La migración `20261125_factores_totp` crea el estado del segundo
factor. El ajuste `99e7068` conserva el sello de revisión al cruzar la
migración histórica de SQLite en una bajada y posterior subida.

## Activación y recuperación

1. Un operador autorizado verifica la identidad del empleado por el canal
   institucional y confirma que su cuenta activa tiene rol de personal. El
   registro público debe asignar el rol de cliente en el servidor.
2. El operador inicia la activación con `preparar_activacion(cuenta_id)`. El
   servicio devuelve un PNG y un token de activación con diez minutos de
   vigencia. El empleado recibe ambos por un canal privado y escanea el PNG
   con Google Authenticator. La integración HTTP debe usar HTTPS, impedir
   cachear el QR y excluir de los logs los cuerpos de estos intercambios.
3. El empleado confirma desde su cuenta verificada con
   `confirmar_activacion(cuenta_id, token, codigo)`. El primer código
   confirma el vínculo, consume el desafío y reserva ese intervalo TOTP.
   Espera al código siguiente antes de usarlo para iniciar sesión.

Una activación pendiente vencida se puede preparar de nuevo mediante el
mismo procedimiento. Para un teléfono perdido con el factor activo, el
operador debe volver a verificar la identidad, revocar las sesiones de la
cuenta e invalidar el factor anterior antes de preparar otro. El flujo de
reemplazo depende de la revocación de sesiones y queda pendiente de
integración. Para la defensa, prepara una cuenta ficticia vinculada antes de
proyectar y muestra solo el código temporal necesario en el momento de uso.

## Contrato de integración

| Punto | Entrada confiable | Resultado |
| --- | --- | --- |
| Primer paso del login de personal | ID interno devuelto tras comprobar contraseña, estado y rol persistido | `iniciar_desafio(cuenta_id)` devuelve token opaco y vencimiento Unix. Una nueva emisión reemplaza el desafío anterior de la cuenta. |
| Segundo paso del login de personal | Token y código de seis dígitos enviados en el cuerpo de la solicitud | `verificar_desafio(token, codigo)` consume el desafío y devuelve el ID asociado. El emisor debe volver a comprobar estado y rol persistidos al emitir la sesión. |
| Login de cliente | Identidad activa de cliente validada por el servicio de cuentas | La autenticación pasa directamente al emisor de sesiones. |
| Escritura de vehículos | Access token de sesión validado por el servicio de sesiones | `401` sin sesión válida, incluso durante el desafío. `403` para cliente autenticado. Los GET del catálogo siguen públicos. |

El desafío de login dura 180 segundos. Solo se acepta el código ASCII de
seis dígitos del intervalo vigente de 30 segundos. El servidor debe tener el
reloj sincronizado. El quinto fallo en una ventana de cinco minutos desde el
primer fallo bloquea los intentos hasta vencer la ventana. Emitir otro
desafío conserva el contador. La verificación guarda el último intervalo
aceptado y consume el desafío en la misma escritura condicional.

Los errores usan `ErrorAplicacion` y el formato compartido.

| Estado | Código | Condición |
| --- | --- | --- |
| 401 | `TOTP_CHALLENGE_INVALID` | Token inválido, vencido, consumido o de otro propósito o cuenta. |
| 401 | `TOTP_CODE_INVALID` | Código incorrecto, vencido o reutilizado. |
| 403 | `TOTP_NOT_ENROLLED` | La cuenta de personal aún requiere activación. |
| 409 | `TOTP_ALREADY_PROVISIONED` | Hay una activación vigente o un factor ya vinculado. |
| 409 | `TOTP_STATE_CHANGED` | Otra solicitud modificó el estado concurrentemente. |
| 429 | `TOTP_ATTEMPTS_EXCEEDED` | Se alcanzó el límite de intentos. |
| 503 | `TOTP_UNAVAILABLE` | Falta la clave de cifrado o el secreto almacenado no se puede abrir. |

Al integrar la cuenta persistida, coordinar el orden de las revisiones
Alembic y agregar la clave foránea de `factores_totp.cuenta_id` al ID real
de la cuenta junto con su ciclo de eliminación. Un desafío queda fuera del
validador de access tokens y la sesión de cliente sigue su flujo habitual.
Las rutas HTTP de autenticación y permisos quedan pendientes de los
servicios compartidos.

## Configuración y prueba local

Inyecta `CONCESIONARIA_TOTP_KEY` como secreto del entorno. Usa una clave
Fernet generada con `Fernet.generate_key()`, exclusiva de este propósito y
compartida por las réplicas de la API. Consérvala junto con los respaldos
según el procedimiento de secretos. La base guarda el secreto cifrado y el
hash del desafío. Mantén los QR, tokens, contraseñas y claves fuera de Git,
logs y capturas.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest tests.test_totp -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Las pruebas usan SQLite temporal migrada, una clave aleatoria y un reloj
controlado. El material de prueba se genera en memoria. Pasaron los nueve
casos TOTP y los 62 casos de la suite completa en local.

En PostgreSQL 17 temporal se migró desde `20261101_ids_sin_reuso` con
datos demo hasta `head`. Se comprobó que quedaron los 11 vehículos,
`alembic check` no detectó cambios de esquema pendientes y el servicio
completó activación, confirmación y desafío. El driver `psycopg` se
instaló en el entorno aislado de esa comprobación.

Referencias de implementación. [PyOTP](https://pyauth.github.io/pyotp/),
[Fernet](https://cryptography.io/en/latest/fernet/) y
[qrcode](https://pypi.org/project/qrcode/).

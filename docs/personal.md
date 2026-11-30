# Personal y Google Authenticator

Cada integrante tiene su cuenta, su contraseña y su teléfono. La administración crea el rol personal. Los registros públicos siguen creando cuentas de cliente.

| Integrante | Correo de demostración |
| --- | --- |
| Piero Soto | piero.soto@example.com |
| Gabriel Rivas | gabriel.rivas@example.com |
| Roberto Gonzalez | roberto.gonzalez@example.com |

Los correos identifican las cuentas de demostración. La creación y vinculación se realizan en el entorno elegido. Cada integrante introduce su propia contraseña, de 12 a 128 caracteres, mediante entrada oculta.

## Preparar el entorno

Ejecuta las migraciones y configura CONCESIONARIA_DATABASE_URL con la misma base que utiliza la API. Configura CONCESIONARIA_TOTP_KEY con una clave Fernet estable y CONCESIONARIA_JWT_SECRET con al menos 32 bytes aleatorios. Conserva ambas como secretos del entorno. La aplicación no carga automáticamente el archivo .env en el host.

En Docker, configura esas claves en .env y arranca Compose siguiendo el README. Sus comandos de administración utilizan la base PostgreSQL interna de la API.

## Crear las tres cuentas

Con el entorno virtual activo y la base configurada:

```text
python -m app.personal crear --correo piero.soto@example.com
python -m app.personal crear --correo gabriel.rivas@example.com
python -m app.personal crear --correo roberto.gonzalez@example.com
```

El comando pide la contraseña dos veces. Las cuentas existentes producen un error y conservan sus credenciales y rol. Cada cuenta se crea en una transacción y las contraseñas se guardan como hash Argon2id.

Para la API en Docker, antepone docker compose exec api a cada comando:

```text
docker compose exec api python -m app.personal crear --correo piero.soto@example.com
```

## Obtener el QR desde Swagger en Kubero o en local

La cuenta de personal debe estar creada en la base que usa esa API. Configura su clave TOTP como secreto estable y utiliza la URL HTTPS institucional al desplegar.

1. Abre /docs y busca POST /auth/personal/totp/activar.
2. Pulsa Try it out. Escribe el correo y la contraseña de tu cuenta de personal y pulsa Execute.
3. En Server response, comprueba 200 y escanea la imagen PNG que aparece en Response body. En Google Authenticator pulsa + y Escanear un código QR.
4. En Response headers copia solo el valor de x-totp-desafio. x-totp-vence-en indica el vencimiento de la activación, que dura diez minutos.
5. En POST /auth/personal/totp/confirmar envía el correo, la contraseña, el desafío copiado y el código actual del teléfono:

```json
{
  "correo": "gabriel.rivas@example.com",
  "contrasena": "TU_CONTRASENA",
  "desafio": "VALOR_DE_X_TOTP_DESAFIO",
  "codigo": "CODIGO_DEL_TELEFONO"
}
```

La confirmación responde con un mensaje. Espera a que el teléfono muestre el siguiente código y continúa con el login de personal indicado más abajo. La activación comprueba credenciales y rol, y rechaza volver a generar un QR para un factor activo. Un desafío de activación sirve únicamente para confirmar esa vinculación. Las respuestas llevan Cache-Control: no-store y cada cuenta recibe un secreto distinto.

La cuenta de Piero ya está vinculada en la demo local. Un intento de activar otra vez su factor devuelve 409. Las cuentas de Gabriel y Roberto pueden vincularse cuando tengan sus teléfonos disponibles. La preparación en Kubero depende de las cuentas y secretos configurados en su base institucional.

## Vincular desde la consola de administración


En el host, para la cuenta de Piero:

```text
python -m app.personal vincular --correo piero.soto@example.com --qr .local/piero-qr.png
```

El comando comprueba la contraseña y el rol. Mientras espera el código, abre el PNG en tu equipo. En Google Authenticator pulsa +, escanea el QR y escribe en la terminal los seis dígitos actuales. Al confirmar, el comando elimina el PNG temporal. Espera a que cambie el código antes de iniciar sesión. Repite con los correos y archivos de Gabriel y Roberto.

La carpeta .local está excluida de Git. Mantén los QR fuera de las capturas. Los secretos se guardan cifrados con la clave TOTP del entorno.

Para vincular la cuenta en Docker:

```text
docker compose exec api python -m app.personal vincular --correo piero.soto@example.com --qr /tmp/piero-qr.png
```

Cuando aparezca la solicitud del código, abre otra terminal y copia el PNG:

```text
docker compose cp api:/tmp/piero-qr.png .local/piero-qr.png
```

Crea antes la carpeta .local en el host. Escanea la copia y escribe el código en la primera terminal. El comando elimina el PNG del contenedor. Elimina también la copia del host después de confirmar.

Si la confirmación falla o se interrumpe, la activación pendiente caduca a los diez minutos. Luego puedes repetirla con un nuevo QR. El comando rechaza sobrescribir archivos existentes y reemplazar un factor activo. La recuperación de un teléfono perdido requiere verificación del operador y revocación controlada, según docs/totp.md.

## Iniciar sesión desde Swagger

Abre /docs y ejecuta POST /auth/personal/login:

```json
{
  "correo": "piero.soto@example.com",
  "contrasena": "TU_CONTRASENA"
}
```

La respuesta contiene desafio, vence_en y requiere_totp. El desafío dura 180 segundos y todavía no permite operar el inventario.

En POST /auth/personal/totp/verificar envía:

```json
{
  "correo": "piero.soto@example.com",
  "contrasena": "TU_CONTRASENA",
  "desafio": "DESAFIO_DE_LA_RESPUESTA",
  "codigo": "CODIGO_ACTUAL_DEL_TELEFONO"
}
```

Se vuelven a comprobar contraseña, estado y rol para la cuenta objetivo, y el desafío debe pertenecer a esa cuenta. El código correcto consume el desafío y permite emitir la sesión. Los permisos se asignan en el servidor. Las tres cuentas de demostración reciben el conjunto de permisos de personal existente.

En Authorize pega el access_token. Comprueba /auth/me y crea o modifica un vehículo. El catálogo sigue público. Los clientes conservan POST /auth/login y su flujo de reservas.

El access token dura cinco horas y la respuesta informa `expires_in: 18000`. Al desplegar una versión con esta duración, inicia sesión de nuevo: los tokens emitidos anteriormente conservan su vencimiento original.

En un navegador con Origin autorizado, el refresh se entrega como cookie HttpOnly y conserva los controles CSRF, SameSite y Secure del proyecto. Cada respuesta del intercambio lleva Cache-Control: no-store. Evita proyectar contraseñas, desafíos o tokens. Prepara el login antes de la demostración o comparte únicamente los resultados que oculten esos valores.

## Comprobaciones

```text
python -m unittest tests.test_personal_cli tests.test_personal_totp_http tests.test_totp tests.test_openapi -v
python -m unittest discover -s tests
```

Las pruebas del personal realizan solicitudes HTTP contra Uvicorn y una base migrada. Solo fijan el reloj para evitar esperas. Comprueban contraseña, código, consumo del desafío, estado de cuenta, acceso al inventario, aislamiento de cuentas, límites y transporte del refresh. El escaneo físico de los tres teléfonos se confirma durante la preparación de las cuentas reales.

## Contrasena olvidada

El personal solicita `/auth/forgot-password` con su correo registrado y usa el JWT
recibido en `/auth/reset-password`, igual que un cliente. Necesita acceso al correo
y SMTP operativo. La nueva contrasena no elimina el factor TOTP: usar el telefono
ya vinculado en el siguiente login, con un desafio nuevo. Las sesiones y desafios
anteriores quedan invalidados. El QR y el ultimo codigo consumido se conservan.
Este flujo no recupera un telefono perdido ni habilita cuentas inactivas.

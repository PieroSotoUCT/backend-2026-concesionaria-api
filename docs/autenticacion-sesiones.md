# Contrato de autenticacion, sesiones y permisos

## Cliente

- `POST /auth/registro`: crea un cliente con RUT y contrasena, y emite una
  sesion al terminar correctamente el registro.
- `POST /auth/login`: valida RUT normalizado y contrasena antes de emitir la
  sesion. Una credencial incorrecta responde 401.
- `POST /auth/refresh`: acepta el refresh opaco por JSON para clientes no
  navegador o por cookie para navegador; cada uso valido rota el token dentro
  de una transaccion.
- `POST /auth/logout`: revoca la familia de refresh y responde 204. Los access
  de esa familia dejan de pasar autenticacion inmediatamente.

El access JWT se firma con HS256, dura cinco minutos y se valida con algoritmo,
firma, emisor, audiencia, sujeto, expiracion y `purpose=access`. Cada solicitud
protegida comprueba tambien la version del principal y que su familia siga
activa. El refresh se genera opaco; la base persiste su hash SHA-256, expiracion,
familia, principal, version y estado de uso/revocacion, nunca el valor original.
La reutilizacion de un refresh ya rotado revoca toda la familia.

La clave de cliente se almacena con PBKDF2-HMAC-SHA256 y salt aleatorio. La
columna nueva permite migrar clientes existentes sin asignarles contrasenas:
deben registrarse por el flujo con credenciales antes de iniciar sesion.
`POST /clientes` conserva el comportamiento anterior y no crea credenciales.

## Reservas

Las cuatro rutas `/reservas` exigen un access válido de tipo `cliente`. El DTO
HTTP de creacion no acepta `cliente_id`; el router lo deriva del sujeto del
token. Las listas se filtran por cliente. Consultar o cancelar una reserva de
otro cliente responde 403; una identidad ausente, invalida, expirada o revocada
responde 401. Se mantiene la comprobacion transaccional del estado disponible
del vehiculo. La revisión `20261128_reserva_activa_unica` agrega un índice
parcial único: dos solicitudes concurrentes no pueden dejar dos reservas
activas para el mismo vehículo; el segundo intento controlado responde 409.

## Integracion de personal e inventario (Piero)

La autenticacion/MFA de personal pertenece al flujo de Piero. Una vez que ese
flujo haya validado el segundo factor, debe llamar:

```python
emitir_sesion_personal_tras_mfa(personal_id, permisos)
```

La funcion **no verifica MFA por sí misma**: el nombre y esta precondicion son
el contrato del punto de integracion y no debe exponerse como endpoint público.
Solo acepta permisos de inventario definidos:

| Operaciones | Permiso |
|---|---|
| `GET /vehiculos`, `GET /vehiculos/{id}` | Público, sin sesión |
| `POST`, `PATCH`, `DELETE /vehiculos` | `inventario:escribir` |

El E2E de permisos y los recorridos de inventario se ejecutan con:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_autenticacion_http tests.test_vehiculos_orm -v
```

Piero debe conectar su verificacion MFA a esta funcion y mantener en su E2E
los casos sin token (401), cliente sin permiso de inventario (403), personal
con permiso de lectura y escritura, y personal de solo lectura al intentar
escribir (403).

## Restablecimiento de clave (Gabriel)

Despues de validar por un canal externo el derecho de restablecer la clave,
Gabriel puede llamar:

```python
restablecer_contrasena_cliente(cliente_id, nueva_contrasena)
```

La funcion actualiza el hash, incrementa la version del principal y revoca
todas sus familias refresh. Los access anteriores quedan invalidados por la
version. No se publica un endpoint que permita cambiar la clave usando solo
un ID; el controlador del proceso de recuperacion debe autenticar primero al
solicitante.

## Navegador, CSRF y CORS

Configurar `CONCESIONARIA_CORS_ORIGINS` con origenes exactos separados por
comas, por ejemplo `https://ventas.example.cl`; no se admiten comodines. Las
solicitudes de autenticacion con un encabezado `Origin` fuera de esa lista
responden 403. El refresh del navegador usa cookie HttpOnly para el refresh y
una cookie CSRF legible por el cliente, exigida tambien en `X-CSRF-Token` y
comparada con el hash guardado en la base.

Las cookies usan `SameSite=Lax`: la interfaz se sirve en un contexto del mismo
sitio; las escrituras con cookies ademas requieren el token CSRF y un origen
explícitamente permitido. `Secure` se activa cuando FastAPI recibe la
solicitud como HTTPS. Si se termina TLS en un proxy, este debe estar
configurado como proxy de confianza para que la app reciba el esquema real.
Los clientes que no usan navegador envian el refresh en el cuerpo JSON y no
dependen de cookies.

Definir `CONCESIONARIA_JWT_SECRET` con al menos 32 bytes aleatorios y mantener
el mismo valor entre reinicios. No guardar la clave en el repositorio ni en
`.env.example`. Alembic debe aplicar la revision `20261127_auth_sessions`
antes de iniciar la API y continuar hasta
`20261128_reserva_activa_unica`.

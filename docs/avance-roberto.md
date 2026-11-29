# Avance de Roberto González

## Estado local

Trabajo realizado en `feat/entrega-iii-roberto`, sin commits, push, PR ni
despliegue. El PR #10 de Piero se incorporó localmente con `--no-commit` y se
conservaron todos los cambios previos. La base TOTP queda antes de sesiones:
`20261125_factores_totp` -> `20261127_auth_sessions` ->
`20261128_reserva_activa_unica`.

## Responsabilidad implementada

- Emisión y validación de access JWT con algoritmo, firma, propósito, sujeto,
  expiración, versión del principal y familia activa.
- Refresh opaco con hash persistido, rotación, detección de reutilización,
  revocación por logout y reinicio de contraseña.
- Dependencia reutilizable para identidad autenticada y permisos.
- Cookies HttpOnly, protección CSRF, orígenes CORS explícitos y Bearer para
  acceso.
- Reservas enlazadas al cliente del access, sin aceptar `cliente_id` en HTTP;
  listado, consulta y cancelación filtrados por propietario.
- Restricción persistida para impedir dos reservas activas del mismo vehículo
  bajo solicitudes concurrentes.
- Interfaz documentada para que Piero emita sesión personal solo después de
  verificar TOTP y para que Gabriel invalide sesiones al recuperar claves.

## Verificación

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m coverage erase
.\.venv\Scripts\python.exe -m coverage run -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m coverage report -m
```

Resultado local: 66 pruebas aprobadas, Ruff y formato correctos, 85,30 % de
cobertura y un único head de Alembic. Las pruebas concurrentes pasaron
repetidamente: una sola renovación o reserva puede prevalecer.

## Interfaces de integración

- **Piero:** después de `verificar_desafio`, volver a comprobar estado y rol y
  llamar `emitir_sesion_personal_tras_mfa(personal_id, permisos)`.
- **Gabriel:** después de validar recuperación, llamar
  `restablecer_contrasena_cliente(cliente_id, nueva_contrasena)`.
- El restablecimiento incrementa la versión persistida y revoca todas las
  familias; los access y refresh anteriores dejan de pasar.

## Pendiente

Revisar el diff integrado, crear los commits significativos cuando el usuario
lo autorice y completar un PR integrado. No se ha subido ni desplegado nada.

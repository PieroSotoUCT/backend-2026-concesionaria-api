# Retroalimentacion y verificacion de cierre

## Observacion comunicada por el equipo

| Observacion | Accion y evidencia | Estado |
| --- | --- | --- |
| Dificultad para explicar el recorrido en VS Code | Recorrido de una reserva en app/routers/reservas.py, app/schemas/reserva.py, app/dependencies.py, app/services/reservas.py, app/repositories/reservas.py, app/models.py y app/db.py; guion en la presentacion | Material preparado; ensayo de los tres integrantes pendiente |

No se registran otras observaciones del docente que no hayan sido aportadas.

## Comprobaciones acumulativas

- Cuatro entidades de negocio y relaciones en app/models.py.
- CRUD de vehiculos y consulta con filtros, orden y paginacion.
- Reglas transaccionales de reservas, minimo por tramos y exclusividad por vehiculo.
- Autenticacion, permisos, recuperacion de ambos perfiles y revocacion: pruebas en tests/.
- Docker, migraciones y persistencia PostgreSQL: workflow verificar.yml.
- Evidencia anterior de CI: PR #22, 320 pruebas y 93,11 % de cobertura.
- Cierre de Swagger: pruebas del PR de cierre, sin eliminar cookies HttpOnly ni CSRF.

## Preparacion final

Comprobar el SHA del pod despues de actualizar Kubero y ensayar refresh, logout
y recuperacion sin exponer secretos. El cambio de codigo y el tag no acreditan
por si solos el despliegue. Revisar con el docente la duracion actual del access
(cinco horas para demo) frente al requisito de expiracion corta.

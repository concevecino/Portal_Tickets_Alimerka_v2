# 03 — Especificación Técnica: Espacio de Manager (Gestión y Auditoría)  

## 1. Objetivo y alcance  
- \*\*Problema a resolver\*\*: Proveer a los usuarios con \`role="manager"\` una consola centralizada para visualizar todos los tickets del portal, filtrarlos, asignarlos, actualizar estados/prioridades, registrar notas internas y dejar traza de auditoría.  
- \*\*Dentro del alcance\*\*:  
- Modelo ORM \`TicketHistory\` en MySQL para registrar cada cambio de estado, prioridad o asignación.  
- Bandeja global (\`GET /manager\`) con contadores rápidos y filtros combinados (\`status\`, \`priority\`, \`category\`, \`assigned_to\`, búsqueda por \`code\` o texto).  
- Vista de gestión de ticket (\`GET /manager/tickets/{ticket_id}\`).  
- Acciones de actualización (\`POST /manager/tickets/{ticket_id}/actualizar\`) y comentarios públicos o internos (\`POST /manager/tickets/{ticket_id}/comentarios\`).  
- \*\*Fuera del alcance\*\*:  
- Eliminación física (\`DELETE\`) de tickets o registros de historial.  

## 2. Contratos de datos y reglas de negocio  

### Base de datos (\`MySQL\` + \`SQLAlchemy\`)  
- \*\*Tabla \`ticket_history\` (\`TicketHistory\`)\*\*:  
- \`id\`: \`Integer\`, PK, autoincremental.  
- \`ticket_id\`: \`Integer\`, FK -> \`tickets.id\`, \`nullable=False\`, indexado.  
- \`changed_by\`: \`Integer\`, FK -> \`users.id\`, \`nullable=False\`.  
- \`field_name\`: \`String(50)\`, \`nullable=False\` (ej. \`"status"\`, \`"priority"\`, \`"assigned_to"\`).  
- \`old_value\`: \`String(100)\`, \`nullable=True\`.  
- \`new_value\`: \`String(100)\`, \`nullable=False\`.  
- \`changed_at\`: \`DateTime\`, UTC.  

### Reglas de negocio y flujo operativo  
- \*\*Bandeja global (\`GET /manager\`)\*\*:  
- Muestra todos los tickets ordenados por prioridad crítica primero y fecha de creación descendente.  
- Permite filtrar simultáneamente por \`status\`, \`priority\`, \`category\`, \`assigned_to\` (\`"unassigned"\` para sin asignar, o \`user_id\`) y búsqueda parcial \`q\` sobre \`code\` o \`title\`.  
- \*\*Actualización de ticket (\`POST /manager/tickets/{ticket_id}/actualizar\`)\*\*:  
- Permite modificar \`status\`, \`priority\` y \`assigned_to\` (validando que el usuario asignado exista y tenga \`role="manager"\`).  
- Por cada campo cuyo valor haya cambiado respecto al valor anterior en BD, inserta una fila en \`ticket_history\` dentro de la misma transacción SQLAlchemy y actualiza \`ticket.updated_at\`.  
- Si \`status\` cambia a \`"resuelto"\` o \`"cerrado"\`, se registra la marca temporal para cálculo de tiempos de resolución.  
- \*\*Comentarios y notas internas (\`POST /manager/tickets/{ticket_id}/comentarios\`)\*\*:  
- El manager puede marcar un checkbox \`is_internal\` (\`True\` = nota interna solo visible para managers; \`False\` = respuesta visible para el usuario creador).  
- En la vista de detalle del manager, las notas internas se distinguen visualmente usando el token \`--md-sys-color-primary-container\` (\`#FFF3B0\`) de Alimerka.  

## 3. Criterios de aceptación  
- \*\*CA-01\*\*: Dado un manager autenticado, cuando accede a \`GET
/manager?status=abierto&priority=alta\`, entonces obtiene exclusivamente los tickets que cumplen ambos criterios.  
- \*\*CA-02\*\*: Dado un manager que cambia el estado de un ticket de \`"abierto"\` a \`"en_progreso"\` y lo asigna a otro manager, cuando guarda los cambios, entonces se actualiza el ticket y se crean exactamente 2 registros en \`ticket_history\`.  
- \*\*CA-03\*\*: Dado un intento de asignar un ticket a un \`user_id\` con \`role="user"\`, cuando se envía la actualización, entonces la operación es rechazada con error de validación.  
- \*\*CA-04\*\*: Dado un comentario creado por un manager con \`is_internal=True\`, cuando se consulta desde \`/manager/tickets/{id}\`, se muestra etiquetado como nota interna, mientras que permanece oculto en \`/usuario/tickets/{id}\`.  

## 4. Dudas bloqueantes  
- Ninguna.  

 

# 02 — Especificación Técnica: Espacio de Usuario (Creación y Seguimiento)  

## 1. Objetivo y alcance  
- \*\*Problema a resolver\*\*: Permitir que cualquier usuario autenticado (\`role="user"\`) registre incidencias o solicitudes de forma guiada y consulte únicamente el estado y las respuestas de sus propios tickets.  
- \*\*Dentro del alcance\*\*:  
- Modelos ORM \`Ticket\` y \`TicketComment\` en MySQL.  
- Vista principal del usuario (\`GET /usuario\`) con listado de sus tickets y filtro por estado.  
- Formulario de alta (\`GET /usuario/tickets/nuevo\` y \`POST /usuario/tickets/nuevo\`).  
- Vista de detalle (\`GET /usuario/tickets/{ticket_id}\`) y envío de comentarios públicos (\`POST /usuario/tickets/{ticket_id}/comentarios\`).  
- \*\*Fuera del alcance\*\*:  
- Edición o borrado de tickets ya enviados.  
- Visualización de tickets creados por otros usuarios o notas internas de managers.  

## 2. Contratos de datos y reglas de negocio  

### Base de datos (\`MySQL\` + \`SQLAlchemy\`)  
- \*\*Tabla \`tickets\` (\`Ticket\`)\*\*:  
- \`id\`: \`Integer\`, PK, autoincremental.  
- \`code\`: \`String(20)\`, único, indexado, \`nullable=False\` (formato \`TCK-YYYY-XXXX\`, ej. \`TCK-2026-0001\`).  
- \`title\`: \`String(200)\`, \`nullable=False\`.  
- \`description\`: \`Text\`, \`nullable=False\`.  
- \`category\`: \`Enum("TI", "Logistica", "Tienda", "Mantenimiento", "RRHH",
name="ticket_category")\`, \`nullable=False\`, indexado.  
- \`priority\`: \`Enum("baja", "media", "alta", "critica", name="ticket_priority")\`, \`default="media"\`, \`nullable=False\`.  
- \`status\`: \`Enum("abierto", "en_progreso", "resuelto", "cerrado", name="ticket_status")\`, \`default="abierto"\`, \`nullable=False\`, indexado.  
- \`created_by\`: \`Integer\`, FK -> \`users.id\`, \`nullable=False\`, indexado.  
- \`assigned_to\`: \`Integer\`, FK -> \`users.id\`, \`nullable=True\`.  
- \`created_at\`: \`DateTime\`, UTC.  
- \`updated_at\`: \`DateTime\`, UTC (actualizable en cada cambio).  
- \*\*Tabla \`ticket_comments\` (\`TicketComment\`)\*\*:  
- \`id\`: \`Integer\`, PK, autoincremental.  
- \`ticket_id\`: \`Integer\`, FK -> \`tickets.id\`, \`nullable=False\`, indexado.  
- \`author_id\`: \`Integer\`, FK -> \`users.id\`, \`nullable=False\`.  
- \`body\`: \`Text\`, \`nullable=False\`.  
- \`is_internal\`: \`Boolean\`, \`default=False\`, \`nullable=False\`.  
- \`created_at\`: \`DateTime\`, UTC.  

### Reglas de negocio y validación (\`Pydantic\` / Formularios)  
- \*\*Creación de ticket\*\*:  
- \`title\`: obligatorio, mínimo 5 caracteres, máximo 200.  
- \`description\`: obligatoria, mínimo 15 caracteres.  
- \`category\` y \`priority\`: deben pertenecer a los valores permitidos del \`Enum\`.  
- El código \`code\` se genera automáticamente de forma correlativa por año (\`TCK-2026-0001\`, \`TCK-2026-0002\`...).  
- Todo ticket nace con \`status="abierto"\` y \`created_by=current_user.id\`.  
- \*\*Aislamiento de datos\*\*:  
- En \`GET /usuario\`, la consulta filtra obligatoriamente por \`Ticket.created_by == current_user.id\`, ordenado por \`created_at DESC\`.  
- En \`GET /usuario/tickets/{ticket_id}\`, si el ticket no existe o \`ticket.created_by != current_user.id\`, devuelve HTTP \`404\` o \`403\`.  
- Los comentarios mostrados al usuario filtran estrictamente por \`TicketComment.is_internal == False\`.  
- \*\*Nuevos comentarios del usuario\*\*:  
- Siempre se guardan con \`is_internal=False\`.  
- No se permite comentar si \`ticket.status == "cerrado"\`.  

## 3. Criterios de aceptación  
- \*\*CA-01\*\*: Dado un usuario autenticado, cuando envía el formulario \`POST /usuario/tickets/nuevo\` con datos válidos, entonces se guarda el ticket en MySQL con código \`TCK-YYYY-XXXX\` y estado \`"abierto"\`, y redirige a \`/usuario\`.  
- \*\*CA-02\*\*: Dado un formulario con \`title\` vacío o menor de 5 caracteres, cuando se envía \`POST /usuario/tickets/nuevo\`, entonces no se inserta registro y se muestra el error de validación en el formulario.  
- \*\*CA-03\*\*: Dado un usuario A y un usuario B, cuando el usuario A consulta \`GET /usuario\` o intenta abrir \`GET /usuario/tickets/{id_de_B}\`, entonces no puede ver ni acceder a los tickets del usuario B.  
- \*\*CA-04\*\*: Dado un ticket con comentarios públicos e internos, cuando el usuario entra al detalle del ticket, entonces solo visualiza los comentarios con \`is_internal=False\`.  

## 4. Dudas bloqueantes  
- Ninguna.  

 

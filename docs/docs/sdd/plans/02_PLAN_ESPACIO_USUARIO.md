# Plan Técnico: Espacio de Usuario

**Especificaciones de origen:** [`../00_SPEC_PORTAL_MAESTRO.md`](../00_SPEC_PORTAL_MAESTRO.md) y [`../02_SPEC_ESPACIO_USUARIO.md`](../02_SPEC_ESPACIO_USUARIO.md).  
**Base de autenticación:** [`01_PLAN_AUTH_Y_ROLES.md`](01_PLAN_AUTH_Y_ROLES.md).  
**Estado:** aprobado; implementación realizada. La verificación HTTP/MySQL completa queda pendiente de dependencias y servidor local disponibles.

## 1. Archivos afectados

### Crear

- `src/models/ticket_sequence.py`: contador anual transaccional para generar códigos sin colisiones concurrentes.
- `src/schemas/comment.py`: contrato y validación del comentario público.
- `src/templates/user/ticket_detail.html`: detalle del ticket y conversación visible al usuario.
- `tests/test_user_tickets.py`: creación, filtros, propiedad, detalle y comentarios.
- `tests/test_ticket_model.py`: enums, relaciones, código único y campos temporales.
- `tests/test_user_routes.py`: respuestas HTTP, protección, validación de formularios y aislamiento.

### Modificar

- `src/models/ticket.py`: modelo `Ticket`, enums de categoría/prioridad/estado, índices y relaciones.
- `src/models/comment.py`: modelo `TicketComment` y relación con ticket/autor.
- `src/models/__init__.py`: registrar `Ticket`, `TicketComment` y `TicketSequence` en metadata.
- `src/schemas/ticket.py`: validación de alta y filtro de estado.
- `src/services/ticket_service.py`: transacciones de alta, consulta por propietario y comentarios públicos.
- `src/routers/user_space.py`: listado filtrado, formulario, detalle y envío de comentarios.
- `src/templates/user/dashboard.html`: listado ordenado y filtro de estado.
- `src/templates/user/new_ticket.html`: formulario de creación y errores por campo.
- `src/static/css/alimerka-m3.css`: estilos de formulario, filtros, estado, detalle y comentarios.

No se modificarán las rutas ni las vistas de manager. Las notas internas siguen fuera del alcance de este ciclo.

## 2. Diseño técnico

### Modelos y persistencia SQLAlchemy

- `Ticket` conserva el contrato de la especificación: `id`, `code`, `title`, `description`, `category`, `priority`, `status`, `created_by`, `assigned_to`, `created_at` y `updated_at`.
- `TicketComment` conserva `id`, `ticket_id`, `author_id`, `body`, `is_internal` y `created_at`.
- Los enums serán exactos: categoría `TI`, `Logistica`, `Tienda`, `Mantenimiento`, `RRHH`; prioridad `baja`, `media`, `alta`, `critica`; estado `abierto`, `en_progreso`, `resuelto`, `cerrado`.
- Las tablas usan InnoDB y `utf8mb4`; índices para `code`, `created_by`, `status`, `category` y `ticket_id`. Las FK de autor, asignado y creador se declaran explícitamente para evitar ambigüedad ORM.
- Las fechas se guardan como UTC naive, en coherencia con `User.created_at` y MySQL `DATETIME`; `updated_at` se actualiza al modificar un ticket.
- El código se genera como `TCK-YYYY-NNNN`, reiniciando el contador por año. Para evitar duplicados concurrentes, se añade `ticket_sequences(year, last_number)` y se incrementa atómicamente en la misma transacción de creación. La secuencia y el ticket se confirman o revierten juntos.
- Las escrituras se confirman explícitamente en el servicio; cualquier excepción hace `rollback()`. Las lecturas usan la sesión inyectada por `get_db()`.

### Contratos y reglas de negocio

- La tabla `ticket_sequences` es una decisión técnica propuesta para cumplir el formato correlativo por año bajo concurrencia; se incluye aquí para revisión explícita antes de implementarla.
- `TicketCreate`: `title` obligatorio, recortado, entre 5 y 200 caracteres; `description` obligatoria y con al menos 15 caracteres; `category` y `priority` limitados a sus enums.
- `TicketCommentCreate.body`: texto recortado y no vacío; se almacena como `Text` sin añadir un límite que no aparece en la especificación.
- El cliente nunca proporciona `created_by`, `status`, `code`, fechas ni `is_internal`. El servicio asigna el usuario autenticado, estado inicial `abierto`, código anual y fechas UTC.
- El listado de `GET /usuario` siempre filtra `created_by == current_user.id`, ordena por `created_at DESC` y acepta estado opcional validado.
- El detalle busca por `ticket_id` y `created_by` en la misma consulta; un ticket ajeno o inexistente responde 404 para no revelar su existencia.
- El detalle filtra comentarios por `is_internal == False`. Un comentario enviado por usuario siempre fija `author_id=current_user.id` e `is_internal=False` en servidor.
- Se permite comentar mientras el ticket no esté `cerrado`; en ese estado se responde 409 y no se inserta comentario.
- Tras crear ticket o comentario, responder con 303 hacia el detalle/listado correspondiente. Los errores de formulario vuelven a mostrar el formulario con HTTP 422 y mensajes asociados a campos.

### Firmas previstas

```python
def create_ticket(db: Session, owner: User, payload: TicketCreate) -> Ticket: ...
def list_user_tickets(
    db: Session, owner_id: int, status: TicketStatus | None = None
) -> Sequence[Ticket]: ...
def get_user_ticket(db: Session, ticket_id: int, owner_id: int) -> Ticket | None: ...
def list_public_comments(db: Session, ticket_id: int) -> Sequence[TicketComment]: ...
def add_public_comment(
    db: Session, ticket: Ticket, author: User, payload: TicketCommentCreate
) -> TicketComment: ...
```

Los servicios no aceptan `owner_id` desde el formulario; las rutas pasan el usuario obtenido mediante `require_user`.

### Rutas HTML

- `GET /usuario`: dashboard con filtro opcional `status` y solo tickets propios.
- `GET /usuario/tickets/nuevo`: formulario vacío.
- `POST /usuario/tickets/nuevo`: validar, crear ticket y redirigir con 303.
- `GET /usuario/tickets/{ticket_id}`: detalle propio y comentarios públicos.
- `POST /usuario/tickets/{ticket_id}/comentarios`: añadir respuesta pública si no está cerrado.
- Todas las rutas dependen de `require_user`; no basta con ocultar enlaces en la plantilla.

### Interfaz y branding

- Aplicar Material Design 3 con los tokens oficiales leídos en `.agents/skills/material-branding/references/BRAND_TOKENS.md`: amarillo `#FECF07`, azul `#003B71`, verde `#2E7D32`, superficies claras y texto de contraste legible.
- Mantener campos etiquetados, errores accesibles, botones con foco visible y estados textuales además del color.
- No se generan gráficos en este módulo; la visualización analítica corresponde al ciclo 04.

## 3. Mapeo de aceptación

- **CA-01:** alta válida crea ticket con código anual, propietario autenticado y estado abierto, y redirige.
- **CA-02:** título vacío/corto no persiste; el formulario muestra validación.
- **CA-03:** listado propio y detalle aplican aislamiento por `created_by`; acceso ajeno responde 404.
- **CA-04:** el detalle solo devuelve comentarios públicos.
- **Reglas adicionales:** valores fuera de enums rechazados; comentario de usuario nunca es interno; ticket cerrado no acepta comentarios; secuencia anual no duplica códigos bajo concurrencia.

## 4. Checklist de implementación (pendiente de aprobación)

- [x] Añadir modelos y enums con FK, índices, relaciones, InnoDB y `utf8mb4`.
- [x] Añadir el contador anual con incremento atómico dentro de la transacción de creación.
- [x] Añadir esquemas Pydantic para alta, filtros y comentarios.
- [x] Implementar servicios de creación/listado/detalle/comentarios con rollback ante fallos.
- [x] Implementar rutas HTML protegidas con `require_user` y aislamiento por propietario.
- [x] Crear formularios, dashboard y detalle con comentarios públicos únicamente.
- [x] Aplicar estilos Material 3 Alimerka y estados accesibles.
- [x] Añadir pruebas unitarias e integración que cubran CA-01 a CA-04 y las reglas de aislamiento.
- [ ] Ejecutar pruebas HTTP completas y verificar esquema/consultas en MySQL local configurado.

**Verificación disponible:** 9 pruebas de modelo y servicio con SQLite pasaron; `compileall` pasó. Las pruebas HTTP no pudieron importarse porque el entorno activo carece de FastAPI/Passlib, y la conexión MySQL no está disponible en `localhost:3306`.

## 5. Fuera de este ciclo

Edición/borrado de tickets, asignación, cambio de estado por manager, notas internas, auditoría y analítica. No se añaden carga de adjuntos ni paginación porque no forman parte de la especificación del módulo.

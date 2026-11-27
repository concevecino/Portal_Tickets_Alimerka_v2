# Plan Técnico: Espacio de Manager

**Especificaciones de origen:** [`../00_SPEC_PORTAL_MAESTRO.md`](../00_SPEC_PORTAL_MAESTRO.md) y [`../03_SPEC_ESPACIO_MANAGER.md`](../03_SPEC_ESPACIO_MANAGER.md).  
**Dependencias:** plan 01 de Auth y Roles; modelos `Ticket` y `TicketComment` del ciclo 02.  
**Estado:** aprobado; implementación realizada. La verificación HTTP/MySQL completa queda pendiente de dependencias y servidor local disponibles.

## 1. Revisión del estado actual

- `src/models/user.py` contiene el modelo `User` y los roles.
- `src/models/ticket.py` y `src/models/comment.py` implementan ahora los modelos y enums del ciclo 02.
- `src/routers/manager_space.py` implementa las rutas protegidas del módulo.
- La especificación 03 define el contrato de auditoría y la gestión; la especificación 02 define los campos y enums base de tickets/comentarios.

## 2. Archivos afectados

### Crear

- `src/models/ticket_history.py`: modelo ORM `TicketHistory`.
- `src/schemas/manager_ticket.py`: filtros, cambios de ticket y comentarios enviados por manager.
- `src/services/manager_service.py`: bandeja, contadores, detalle, asignación, actualización, comentarios e historial.
- `src/templates/manager/ticket_detail.html`: detalle completo, historial y formularios de acción/comentario.
- `tests/test_manager.py`: autorización, filtros, asignación, comentarios e historial.
- `tests/test_manager_routes.py`: filtros HTTP combinados, auditoría de acciones y visibilidad de notas internas.
- `tests/test_ticket_history.py`: modelo, restricciones y relación con ticket/manager.
- `tests/test_user_routes.py`: comprobación cruzada de que una nota interna no se muestra al propietario.

### Modificar

- `src/models/__init__.py`: registrar `TicketHistory` junto con los modelos de los ciclos 01 y 02.
- `src/routers/manager_space.py`: implementar bandeja, detalle, actualización y creación de comentarios bajo `require_manager`.
- `src/templates/manager/dashboard.html`: contadores, filtros combinables y lista global.
- `src/static/css/alimerka-m3.css`: estilos de filtros, prioridades, estados, historial y notas internas.
- `src/schemas/comment.py`: conservar el contrato del ciclo 02 y añadir un esquema específico de manager con `is_internal` controlado por el formulario.

Los archivos `src/models/ticket.py` y `src/models/comment.py` se consumirán según el contrato del ciclo 02. Solo se añadirán relaciones ORM si hacen falta para consultas o plantillas y se documentará ese ajuste en el plan del ciclo 02 antes de implementarlo.

## 3. Diseño técnico

### Modelo de auditoría y transacciones

- `TicketHistory`: `id` entero PK/autoincremental; `ticket_id` FK no nula e indexada; `changed_by` FK no nula a `users.id`; `field_name String(50)` no nulo; `old_value String(100)` nullable; `new_value String(100)` no nulo; `changed_at DateTime` UTC.
- Tabla InnoDB y `utf8mb4`; sin borrado en cascada del historial. La especificación excluye la eliminación física de tickets e historial.
- Una actualización carga el ticket dentro de la sesión SQLAlchemy, valida el nuevo `assigned_to`, compara los valores actuales con los enviados y crea una fila de historial solo por cada campo realmente cambiado (`status`, `priority`, `assigned_to`).
- Ticket, filas de historial y `updated_at` se escriben en la misma transacción. Si falla cualquier validación o persistencia, `rollback()` revierte todos los cambios. Una petición sin cambios no genera historial ni altera `updated_at`.
- `changed_by` siempre es el ID del manager autenticado. Nunca se acepta desde el formulario.
- `old_value`/`new_value` almacenan valores enum exactos; los IDs de asignación se serializan como decimal y una asignación retirada se serializa como `"null"` en `new_value` (y `old_value = NULL` si antes no había persona asignada).
- La fecha `changed_at` del cambio de estado a `resuelto` o `cerrado` sirve como marca temporal de resolución que pide la especificación; no se duplica en otra columna.

### Consultas y filtros de bandeja

- Todas las rutas del router manager usan `Depends(require_manager)`.
- Los filtros opcionales se aplican simultáneamente: `status`, `priority`, `category`, `assigned_to` y `q`.
- `assigned_to="unassigned"` se convierte en `Ticket.assigned_to IS NULL`; un ID debe identificar una cuenta con rol `manager` para la acción de asignación.
- `q` busca parcialmente sobre `code` o `title`, con longitud máxima definida por el esquema y parámetros ORM.
- Orden explícito de prioridad: `critica`, `alta`, `media`, `baja`, mediante expresión `CASE`; a igualdad, `created_at DESC`.
- Los contadores se calculan en SQL y no cargando todos los tickets en memoria. Propuesta inicial: total, abiertos, en progreso y sin asignar. Se muestran junto a los filtros y no sustituyen a los filtros.
- La vista de detalle carga el ticket, el creador, el manager asignado, todos los comentarios y el historial. El historial se presenta cronológicamente.

### Cambios de ticket

- `ManagerTicketUpdate` acepta `status`, `priority` y `assigned_to`; enums limitados a los valores del modelo. `assigned_to` permite un ID de manager o el literal `unassigned`.
- Si el ID no existe o su rol no es `manager`, la operación responde con validación HTTP 422, no actualiza el ticket y no inserta historial.
- Se permite cualquier estado declarado en el enum, ya que la especificación no define una matriz de transiciones.
- Cada campo cambiado produce exactamente una fila de historial. Por ejemplo, cambio de estado y asignación produce dos filas.
- Si el estado cambia a `resuelto` o `cerrado`, la fila de historial registra `changed_at` para consulta posterior de tiempos.

### Comentarios y visibilidad

- El manager puede crear un comentario público o interno mediante `is_internal`.
- `author_id` siempre procede del manager autenticado; el esquema no acepta `author_id`.
- `is_internal=True` se etiqueta visualmente con `--md-sys-color-primary-container` (`#FFF3B0`) y solo aparece en manager.
- Los comentarios públicos (`is_internal=False`) aparecen en manager y en el espacio de usuario del propietario. Se preserva el filtro de comentarios públicos del ciclo 02.
- La gestión de notas no modifica ni elimina comentarios existentes.

### Firmas previstas

```python
def list_manager_tickets(
    db: Session, filters: ManagerTicketFilters
) -> Sequence[Ticket]: ...
def get_manager_ticket(db: Session, ticket_id: int) -> Ticket | None: ...
def list_dashboard_counts(db: Session) -> ManagerDashboardCounts: ...
def update_ticket(
    db: Session, ticket: Ticket, actor: User, payload: ManagerTicketUpdate
) -> Ticket: ...
def add_manager_comment(
    db: Session, ticket: Ticket, actor: User, payload: ManagerCommentCreate
) -> TicketComment: ...
def list_ticket_history(db: Session, ticket_id: int) -> Sequence[TicketHistory]: ...
```

Los servicios trabajan con la sesión inyectada por `get_db()`, usan `select()`/expresiones SQLAlchemy y gestionan commit/rollback explícitamente.

### Interfaz y branding

- Aplicar Material Design 3 usando los tokens leídos en `.agents/skills/material-branding/references/BRAND_TOKENS.md`: azul `#003B71` para navegación/estructura, amarillo `#FECF07` para énfasis, verde terciario `#2E7D32` y `#FFF3B0` para notas internas.
- Prioridad y estado deben mostrarse también como texto/icono, no solo por color; foco visible y etiquetas accesibles en filtros y formularios.
- No se crean gráficas en este ciclo; pertenecen al módulo 04.

## 4. Mapeo de aceptación

- **CA-01:** `status=abierto` y `priority=alta` producen una intersección de filtros aplicada a todos los tickets.
- **CA-02:** cambiar estado y asignar a otro manager produce dos cambios persistidos y exactamente dos filas de historial.
- **CA-03:** asignar a una cuenta con rol `user` se rechaza y deja ticket/historial intactos.
- **CA-04:** una nota interna se muestra etiquetada en manager y permanece oculta en la vista de usuario.
- **Reglas complementarias:** solo manager accede a rutas; prioridad crítica primero; comentarios e historial conservan autor y fecha; no hay borrado físico.

## 5. Checklist de implementación

- [x] Confirmar que el ciclo 02 implementó `Ticket`, `TicketComment` y sus enums antes de iniciar este ciclo.
- [x] Añadir `TicketHistory` e importarlo en la metadata ORM.
- [x] Añadir esquemas de filtros, actualización y comentario de manager.
- [x] Implementar queries de bandeja con filtros combinados, búsqueda, orden y contadores SQL.
- [x] Implementar detalle con comentarios públicos/internos e historial.
- [x] Implementar validación de asignación a manager y transacción atómica para cambios/historial.
- [x] Implementar comentarios públicos/internos con autor autenticado.
- [x] Completar vistas y estilos Material 3 Alimerka.
- [x] Añadir pruebas para CA-01 a CA-04, rollback y ausencia de filas de auditoría para campos sin cambios.
- [x] Añadir pruebas HTTP para filtros combinados, asignaciones y privacidad de notas internas.
- [ ] Ejecutar pruebas HTTP y revisar el esquema/comportamiento en MySQL local configurado.

**Verificación disponible:** 16 pruebas de modelos y servicios con SQLite pasaron; `compileall` pasó. Las pruebas HTTP no pudieron ejecutarse porque el Python activo carece de FastAPI/Passlib; MySQL no estaba escuchando en `localhost:3306` al comprobarlo.

## 6. Dependencias y límites

Este plan presupone los modelos y enums definidos por el módulo 02. Si sus nombres o campos difieren al aprobar/implementar el módulo 02, actualizar este plan antes de programar. Analítica, gráficos, exportaciones, paginación y eliminación física quedan fuera del alcance.

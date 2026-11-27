# Plan Técnico: Autenticación y Control de Roles

**Especificaciones de origen:** [`../00_SPEC_PORTAL_MAESTRO.md`](../00_SPEC_PORTAL_MAESTRO.md) y [`../01_SPEC_AUTH_Y_ROLES.md`](../01_SPEC_AUTH_Y_ROLES.md).  
**Estado:** propuesta para revisión y aprobación; aún no se ha implementado código.

## 1. Archivos afectados

### Crear

- `src/services/auth_service.py`: normalizar email, buscar usuario y verificar hash de contraseña.
- `scripts/seed_users.py`: crear de forma idempotente los usuarios iniciales desde valores configurados por entorno o argumentos, sin credenciales incrustadas.
- `tests/test_auth.py`: criterios de login, logout y autorización de rutas.
- `tests/test_user_model.py`: restricciones esenciales del modelo y persistencia.

### Modificar

- `src/core/config.py`: settings para `DATABASE_URL`, clave de sesión, entorno y opciones de cookie.
- `src/core/database.py`: motor SQLAlchemy, `SessionLocal` y dependencia `get_db()`.
- `src/core/security.py`: hash/verificación bcrypt y dependencias `get_current_user`, `require_user` y `require_manager`.
- `src/models/user.py`: modelo ORM `User`.
- `src/models/__init__.py`: exportar el modelo para el registro de metadata.
- `src/routers/auth.py`: rutas `GET /login`, `POST /login` y `POST /logout`.
- `src/routers/user_space.py` y `src/routers/manager_space.py`: destinos provisionales protegidos `/usuario` y `/manager` para validar CA-03 y CA-04 sin incluir funciones de tickets.
- `src/main.py`: configurar `SessionMiddleware`, plantillas y router de autenticación.
- `src/templates/login.html`: formulario y mensaje genérico de error.
- `src/templates/base.html`: estructura común y carga de `alimerka-m3.css` si aún no la incluye.
- `src/templates/user/dashboard.html` y `src/templates/manager/dashboard.html`: páginas provisionales tras iniciar sesión.
- `src/static/css/alimerka-m3.css`: estilos de login y páginas provisionales con los tokens de marca.
- `requirements.txt`: añadir únicamente dependencias que no estén ya presentes y sean necesarias para el plan.
- `.env.example`: documentar nombres de variables sin secretos reales.

## 2. Diseño técnico

### Configuración y base de datos

- Leer configuración desde entorno mediante `pydantic-settings`; no fijar secretos ni credenciales en el código.
- Construir el motor con `create_engine(settings.database_url, pool_pre_ping=True)` y exigir URL `mysql+pymysql` con `charset=utf8mb4`.
- Crear `SessionLocal` con `autoflush=False` y `expire_on_commit=False`.
- `get_db()` abre una sesión por petición, hace `rollback()` si una excepción atraviesa la dependencia y siempre cierra la sesión. No hace `commit()` automático: cada operación de escritura confirma explícitamente.

### Modelo y acceso a datos

- `User`: `id` entero autoincremental; `email` `String(150)` único, indexado y no nulo; `full_name` `String(120)` no nulo; `password_hash` `String(255)` no nulo; `role` enum `user|manager` no nulo con default `user`; `is_active` booleano no nulo con default `True`; `created_at` UTC.
- Normalizar el email con `strip().lower()` antes de consultar o sembrar.
- El endpoint de login solo lee. El seed crea los usuarios en una transacción, confirma al terminar y revierte ante error; la operación es idempotente por email.

### Seguridad y sesión

- Usar `passlib.context.CryptContext` con bcrypt para generar y verificar hashes; nunca persistir ni registrar la contraseña original.
- `SessionMiddleware` recibe la clave desde configuración, `same_site="lax"`, `https_only` activado en producción y `max_age` configurable.
- Tras autenticar, limpiar la sesión anterior y guardar `user_id` y `role`; responder con redirección HTTP 303 al destino del rol.
- `get_current_user()` vuelve a cargar la cuenta desde la base de datos en cada petición protegida y rechaza cuentas inexistentes o inactivas. La autorización se basa en el rol persistido, evitando confiar en un rol obsoleto de la cookie.
- Sin sesión válida, las rutas protegidas redirigen a `/login`; `require_manager` devuelve HTTP 403 si la cuenta autenticada no es manager.
- Para credenciales erróneas o cuenta inactiva, devolver HTTP 401 con el texto genérico especificado y no indicar si el email existe.
- `POST /logout` limpia la sesión y redirige a `/login`.

### Interfaz y marca

- Aplicar Material Design 3 y los tokens existentes de Alimerka: primario `#FECF07`, secundario `#003B71`, terciario `#2E7D32`, superficies blancas y texto de alto contraste.
- Cargar estilos desde `src/static/css/alimerka-m3.css`; mantener el formulario accesible, con etiquetas asociadas a los campos y error genérico visible.

### Firmas previstas

```python
def get_db() -> Generator[Session, None, None]: ...
def normalize_email(email: str) -> str: ...
def hash_password(password: str) -> str: ...
def verify_password(plain_password: str, password_hash: str) -> bool: ...
def authenticate_user(db: Session, email: str, password: str) -> User | None: ...
def get_current_user(request: Request, db: Session) -> User: ...
def require_user(current_user: User) -> User: ...
def require_manager(current_user: User) -> User: ...
```

Las dependencias de FastAPI usarán `Depends(get_db)` y `Depends(get_current_user)`; las firmas finales se ajustarán al mecanismo de inyección elegido para que FastAPI pueda resolverlas correctamente.

### Flujo de rutas

1. `GET /login`: mostrar el formulario sin sesión; con sesión válida, comprobar el usuario y redirigir a `/usuario` o `/manager`.
2. `POST /login`: validar formulario, normalizar email, verificar estado y contraseña, guardar sesión y responder 303; ante error, renderizar el formulario con HTTP 401 y mensaje genérico.
3. `POST /logout`: limpiar sesión y responder 303 a `/login`.
4. Proteger las páginas provisionales `/usuario` y `/manager` con `require_user` y `require_manager`; no implementar todavía los módulos de tickets.

## 3. Mapeo de aceptación

- **CA-01 y CA-02:** login correcto por rol, cookie de sesión y redirección adecuada.
- **CA-03:** usuario autenticado recibe 403 al solicitar espacio manager.
- **CA-04:** visitante recibe redirección a login al acceder a rutas protegidas.
- **CA-05:** contraseña incorrecta o cuenta inactiva no crea sesión y muestra el mismo error genérico.
- **Seguridad de datos:** el modelo persiste solo bcrypt; email normalizado y único.

## 4. Checklist de tareas

- [x] Añadir settings desde entorno y documentar `.env.example`.
- [x] Configurar engine SQLAlchemy/MySQL y ciclo de vida `get_db()`.
- [x] Implementar modelo `User` y registro de metadata.
- [x] Implementar normalización, bcrypt y autenticación de usuario.
- [x] Implementar dependencias de sesión y rol con estado activo verificado en DB.
- [x] Implementar login, logout y middleware de sesión firmada.
- [x] Crear formulario de login compatible con plantilla base y branding existente.
- [x] Crear seed idempotente sin credenciales hardcodeadas.
- [x] Añadir las pruebas previstas para CA-01 a CA-05.
- [ ] Ejecutar la suite completa de autenticación cuando estén instaladas las dependencias del proyecto.

**Verificación disponible:** `compileall` y una prueba de persistencia de `User` con SQLite pasaron. La suite completa no pudo iniciarse porque el Python activo no tiene FastAPI ni Passlib; la instalación de dependencias tampoco pudo acceder a PyPI por un error DNS.

## 5. Fuera de este ciclo

Auto-registro, recuperación por correo, SSO, formularios y bandejas de tickets, autorización de comentarios y analítica. La estructura de dichos módulos ya existe, pero se implementarán en sus respectivos ciclos SDD.

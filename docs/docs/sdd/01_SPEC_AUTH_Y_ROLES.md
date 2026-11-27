# 01 — Especificación Técnica: Autenticación y Control de Roles  

## 1. Objetivo y alcance  
- \*\*Problema a resolver\*\*: Garantizar que cada empleado entre con sus credenciales corporativas y sea dirigido automáticamente a su espacio correspondiente (\*\*Espacio de Usuario\*\* o \*\*Espacio de Manager\*\*), impidiendo el acceso cruzado entre roles.  
- \*\*Dentro del alcance\*\*:  
- Modelo ORM \`User\` en MySQL.  
- Endpoints y vistas HTML de inicio de sesión (\`GET /login\`, \`POST /login\`) y cierre de sesión (\`POST /logout\`).  
- Gestión de sesión mediante cookie firmada (\`SessionMiddleware\` de FastAPI/Starlette).  
- Dependencias de seguridad (\`get_current_user\`, \`require_user\`, \`require_manager\`).  
- Script inicial (\`seed\`) para crear un usuario \`manager\` y un usuario \`user\` de prueba.  
- \*\*Fuera del alcance\*\*:  
- Auto-registro público de usuarios.  
- Recuperación de contraseña por correo electrónico.  

## 2. Contratos de datos y reglas de negocio  

### Base de datos (\`MySQL\` + \`SQLAlchemy\`)  
- \*\*Tabla \`users\` (\`User\`)\*\*:  
- \`id\`: \`Integer\`, PK, autoincremental.  
- \`email\`: \`String(150)\`, único, indexado, \`nullable=False\`.  
- \`full_name\`: \`String(120)\`, \`nullable=False\`.  
- \`password_hash\`: \`String(255)\`, \`nullable=False\` (hash \`bcrypt\`).  
- \`role\`: \`Enum("user", "manager", name="user_role")\`, \`default="user"\`, \`nullable=False\`.  
- \`is_active\`: \`Boolean\`, \`default=True\`, \`nullable=False\`.  
- \`created_at\`: \`DateTime\`, UTC.  
- \*\*Política de transacciones\*\*: Lectura en \`/login\`; escritura solo en el script inicial \`seed\` con \`commit()\` y \`rollback()\` ante fallo.  

### Reglas de negocio y rutas  
- \*\*\`GET /login\`\*\*:  
- Si no hay sesión activa, renderiza \`login.html\` con el branding Material 3 de Alimerka.  
- Si ya hay sesión activa, redirige con \`303 See Other\` a \`/manager\` (si \`role == "manager"\`) o \`/usuario\` (si \`role == "user"\`).  
- \*\*\`POST /login\`\*\*:  
- Valida \`email\` (normalizado a minúsculas y sin espacios) y \`password\` contra \`password_hash\`.  
- Si las credenciales son inválidas o \`is_active == False\`, devuelve \`login.html\` con estado \`401\` y mensaje genérico: \*"Credenciales incorrectas o usuario inactivo"\*.  
- Si es válido, guarda \`user_id\` y \`role\` en \`request.session\` y redirige según el rol.  
- \*\*\`POST /logout\`\*\*:  
- Limpia \`request.session.clear()\` y redirige a \`/login\`.  
- \*\*Protección de rutas\*\*:  
- Cualquier petición sin sesión a \`/usuario/\*\` o \`/manager/\*\` redirige a \`/login\`.  
- Si un usuario con \`role == "user"\` intenta acceder a \`/manager/\*\`, devuelve HTTP \`403 Forbidden\`.  

## 3. Criterios de aceptación  
- \*\*CA-01\*\*: Dado un usuario válido con \`role="user"\`, cuando inicia sesión en \`POST /login\`, entonces se crea la cookie de sesión y es redirigido a \`/usuario\`.  
- \*\*CA-02\*\*: Dado un usuario válido con \`role="manager"\`, cuando inicia sesión en \`POST /login\`, entonces se crea la cookie de sesión y es redirigido a \`/manager\`.  
- \*\*CA-03\*\*: Dado un usuario autenticado con \`role="user"\`, cuando solicita \`GET /manager\`, entonces el servidor bloquea la petición con código HTTP \`403\`.  
- \*\*CA-04\*\*: Dado un visitante sin sesión activa, cuando solicita \`GET /usuario\` o \`GET /manager\`, entonces es redirigido a \`/login\`.  
- \*\*CA-05\*\*: Dado un intento de login con contraseña errónea, cuando envía \`POST /login\`, entonces no se crea sesión y se muestra el error sin revelar si el correo existe.  

## 4. Dudas bloqueantes  
- Ninguna.  

 

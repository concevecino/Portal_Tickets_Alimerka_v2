#
# 00 — Especificación Maestra: Portal de Tickets Alimerka  

## 1. Objetivo y alcance  
- \*\*Objetivo\*\*: Construir un portal web interno para la gestión de incidencias y solicitudes con dos espacios separados por rol: \*\*Espacio de Usuario\*\* (creación y seguimiento propio) y \*\*Espacio de Manager\*\* (gestión global, asignación, auditoría y analítica).  
- \*\*Stack tecnológico\*\*:  
- \*\*Backend\*\*: FastAPI + Jinja2 (renderizado HTML) + sesiones firmadas
(\`SessionMiddleware\`).  
- \*\*Base de datos\*\*: MySQL 8+ mediante SQLAlchemy 2.0 (\`mysql+pymysql\`, codificación \`utf8mb4\`).  
- \*\*Analítica y visualización\*\*: Pandas, NumPy, Scikit-learn y Matplotlib.  
- \*\*Identidad visual\*\*: Material Design 3 adaptado al branding de Alimerka (\`#FECF07\`, \`#003B71\`, \`#2E7D32\`).  

## 2. Arquitectura de navegación y control de acceso  

| Ruta base | Rol requerido | Comportamiento si no cumple |  
| :--- | :--- | :--- |  
| \`/login\` | Público | Si ya está autenticado, redirige a \`/usuario\` o \`/manager\` según su rol. |  
| \`/usuario/\*\` | \`user\` | Redirige a \`/login\` si no hay sesión, o devuelve \`403\` si el rol no corresponde. |  
| \`/manager/\*\` | \`manager\` | Redirige a \`/login\` si no hay sesión, o devuelve \`403\` si un \`user\` intenta acceder. |  

## 3. Reglas globales de base de datos (\`MySQL\` + \`SQLAlchemy\`)  
- Todas las tablas usarán motor \`InnoDB\` y \`utf8mb4\` para soportar tildes, eñes y caracteres especiales sin errores.  
- Las sesiones de SQLAlchemy se inyectarán en FastAPI mediante dependencia \`get_db()\` con cierre garantizado (\`try / finally\`) y \`rollback()\` automático ante excepciones.  
- Ninguna contraseña se almacenará en texto plano (\`bcrypt\` obligatorio).  

## 4. Orden de desarrollo modular (Ciclos SDD)  
1. \*\*Módulo 01 (\`01_SPEC_AUTH_Y_ROLES.md\`)\*\*: Modelos \`User\`, login/logout y middlewares/dependencias de rol.  
2. \*\*Módulo 02 (\`02_SPEC_ESPACIO_USUARIO.md\`)\*\*: Modelos \`Ticket\` y \`TicketComment\`, formulario de alta y listado personal.  
3. \*\*Módulo 03 (\`03_SPEC_ESPACIO_MANAGER.md\`)\*\*: Bandeja global con filtros, cambio de estado, asignación y notas internas.  
4. \*\*Módulo 04 (\`04_SPEC_ANALITICA_Y_GRAFICOS.md\`)\*\*: KPIs con Pandas/NumPy, estimación de prioridad/tiempo con Scikit-learn y gráficas Matplotlib Alimerka.  


 

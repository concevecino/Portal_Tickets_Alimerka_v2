# 04 — Especificación Técnica: Analítica, ML y Gráficos (Espacio Manager)  

## 1. Objetivo y alcance  
- \*\*Problema a resolver\*\*: Explotar los datos operativos almacenados en MySQL mediante \*\*Pandas\*\*, \*\*NumPy\*\*, \*\*Scikit-learn\*\* y \*\*Matplotlib\*\* para ofrecer al manager indicadores clave (KPIs), gráficas con la identidad visual de Alimerka y una estimación automática de prioridad/riesgo de retraso en tickets nuevos.  
- \*\*Dentro del alcance\*\*:  
- Servicio de extracción y cálculo de métricas (\`analytics_service.py\`) con \*\*Pandas\*\* y \*\*NumPy\*\*.  
- Modelo base de clasificación (\`Scikit-learn\`) para sugerir prioridad o estimar riesgo de incumplimiento de SLA según categoría y longitud/palabras clave del ticket.  
- Servicio de generación de gráficos (\`chart_service.py\`) con \*\*Matplotlib\*\* aplicando el skill \`material-branding\` (paleta Alimerka \`#003B71\`, \`#FECF07\`, \`#2E7D32\`).  
- Vista web (\`GET /manager/analitica\`) que muestra tarjetas KPI y las gráficas exportadas en \`src/static/charts/\`.  
- \*\*Fuera del alcance\*\*:  
- Entrenamiento distribuido en tiempo real en cada petición HTTP (el modelo se entrena bajo demanda mediante botón/endpoint o script y se serializa o cachea en memoria).  

## 2. Contratos de datos y reglas de negocio  

### Procesamiento y transformaciones (\`Pandas\` / \`NumPy\`)  
- \*\*Entrada desde MySQL (\`SQLAlchemy\` -> \`pd.DataFrame\`)\*\*:  

| Columna | Tipo (\`dtype\`) | Nulos permitidos | Regla / Transformación |  
| :--- | :--- | :--- | :--- |  
| \`id\` | \`int64\` | No | Identificador único del ticket |  
| \`category\` | \`object\` / \`category\` | No | Agrupación por departamento |  
| \`priority\` | \`object\` | No | \`baja\`, \`media\`, \`alta\`, \`critica\` |  
| \`status\` | \`object\` | No | \`abierto\`, \`en_progreso\`, \`resuelto\`, \`cerrado\` |  
| \`created_at\` | \`datetime64[ns]\` | No | Fecha de apertura |  
| \`updated_at\` | \`datetime64[ns]\` | No | Última actualización / cierre |  

- \*\*KPIs calculados\*\*:  
- \`total_tickets\`: entero (\`int\`).  
- \`tickets_activos\`: conteo donde \`status\` está en \`["abierto", "en_progreso"]\`.  
- \`tasa_resolucion_pct\`: \`float\` redondeado a 1 decimal (\`0.0\` si \`total_tickets == 0\`).  
- \`tiempo_medio_resolucion_horas\`: calculado con \`NumPy\` (\`np.mean\`) sobre tickets en estado \`resuelto\` o \`cerrado\` (\`(updated_at - created_at).dt.total_seconds() / 3600\`). Si no hay tickets resueltos, devuelve \`0.0\`.  
- \*\*Casos límite (\`edge cases\`)\*\*:  
- Si la tabla \`tickets\` está vacía (\`df.empty\`), los KPIs devuelven \`0\` / \`0.0\` y las gráficas generan una imagen limpia con el mensaje \*"Sin datos suficientes para mostrar"\* sin lanzar excepciones.  

### Modelado (\`Scikit-learn\`)  
- \*\*Objetivo\*\*: Estimar si un ticket abierto tiene riesgo alto de requerir escalado (\`priority\` en \`["alta", "critica"]\`).  
- \*\*Pipeline\*\*:  
- \`ColumnTransformer\` con \`TfidfVectorizer(max_features=200)\` sobre \`title + " " + description\` y \`OneHotEncoder(handle_unknown="ignore")\` sobre \`category\`.  
- Estimador: \`LogisticRegression(random_state=42, max_iter=500)\`.  
- Validación: \`train_test_split(test_size=0.2, random_state=42)\` si existen al menos 20 tickets históricos etiquetados; si hay menos de 20, devuelve aviso \`"Datos históricos insuficientes para entrenar modelo (<20 registros)"\` sin romper la vista.  

### Visualización (\`Matplotlib\` + Branding Alimerka)  
- \*\*Gráfico 1 (\`tickets_por_categoria.png\`)\*\*: Barras horizontales o verticales con color primario amarillo Alimerka (\`#FECF07\`) y borde \`#D4A900\`, etiquetas de valor en \`#1A1C1E\`.  
- \*\*Gráfico 2 (\`evolucion_diaria.png\`)\*\*: Línea de tendencia de tickets creados últimos 14 días en azul institucional Alimerka (\`#003B71\`, \`linewidth=2.5\`) con área sombreada en \`#D6E3FF\`.  
- \*\*Gráfico 3 (\`distribucion_estados.png\`)\*\*: Barras agrupadas usando la paleta categórica oficial (\`#003B71\`, \`#FECF07\`, \`#2E7D32\`, \`#666666\`).  
- \*\*Reglas técnicas\*\*: Exportar a \`300 DPI\`, \`facecolor="#FFFFFF"\`, sin bordes superior ni derecho, y ejecutar siempre \`plt.close(fig)\` tras \`fig.savefig(...)\`.  

## 3. Criterios de aceptación  
- \*\*CA-01\*\*: Dado un conjunto de tickets en MySQL, cuando el manager accede a \`GET /manager/analitica\`, entonces se muestran los 4 KPIs calculados con Pandas/NumPy y se renderizan las 3 gráficas PNG en \`src/static/charts/\`.  
- \*\*CA-02\*\*: Dado una base de datos vacía (0 tickets), cuando se ejecuta el servicio de analítica y gráficos, entonces responde sin errores (\`HTTP 200\`), muestra KPIs en \`0\` y genera gráficos de estado vacío.  
- \*\*CA-03\*\*: Dado un dataset con menos de 20 tickets, cuando se invoca el entrenamiento de Scikit-learn, entonces controla la excepción de muestra insuficiente y muestra un mensaje informativo al manager.  
- \*\*CA-04\*\*: Dado cualquier gráfico generado por \`chart_service.py\`, cuando se inspecciona su estilo, entonces utiliza exclusivamente los códigos HEX definidos en \`BRAND_TOKENS.md\` (Alimerka) y cierra la figura en memoria (\`plt.close\`).  

## 4. Dudas bloqueantes  
- Ninguna.  

 

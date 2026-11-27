# Manual de instalación · Portal de Tickets Alimerka

Versión 2.1.0 · Simulación con datos ficticios

**Contenido:** 1. Requisitos · 2. Instalar Python · 3. Instalación y arranque · 4. Actualizar a una
versión nueva · 5. Opciones del lanzador · 6. Configuración · 7. Ejecutable de predicciones ·
8. Qué se crea en la carpeta · 9. Generar el paquete de distribución · 10. Solución de problemas

---

## 1. Requisitos

| Requisito | Detalle |
|---|---|
| Sistema | Windows 10/11 o macOS 12 o superior (también funciona en Linux) |
| Python | **3.10 o superior**. Es lo único que hay que instalar a mano |
| Internet | Solo la primera vez, para descargar las librerías (unos 150 MB). Después funciona sin conexión |
| Disco | Unos 450 MB tras la instalación |
| Navegador | Cualquiera actual (Chrome, Edge, Firefox, Safari) |

No hace falta servidor de base de datos: el portal usa un archivo SQLite (`portal.db`) que se crea solo.
Tampoco usa servicios externos: ni las predicciones ni el asistente de decisiones envían datos fuera
del equipo.

---

## 2. Instalar Python (si no lo tienes)

**Windows**

1. Descarga el instalador de <https://www.python.org/downloads/>.
2. Al instalar, marca **“Add python.exe to PATH”**.
3. Alternativa en una terminal: `winget install Python.Python.3.12`

**macOS**

1. Descarga el instalador de <https://www.python.org/downloads/macos/> y ejecútalo.
2. Alternativa con Homebrew: `brew install python@3.12`

Para comprobarlo, abre una terminal y escribe `python --version` (Windows) o `python3 --version` (macOS).
Si tienes una versión anterior a la 3.10, el lanzador lo detecta y te indica cómo actualizar.

---

## 3. Instalación y arranque

La carpeta de descarga contiene:

| Archivo | Para qué |
|---|---|
| `PortalTicketsAlimerka-2.1.0.zip` | El programa |
| `PortalTicketsAlimerka-2.1.0.zip.sha256` | Huella para comprobar que la descarga está completa |
| `LEEME.txt` | Instalación en tres pasos |
| `MANUAL_INSTALACION.md`, `MANUAL_USUARIO.md` | Este manual y el de uso |

1. Descomprime `PortalTicketsAlimerka-2.1.0.zip` en una carpeta, por ejemplo *Documentos*.
2. Abre la carpeta `PortalTicketsAlimerka` y haz **doble clic** en:
   - **Windows:** `iniciar.bat`
   - **macOS:** `iniciar.command`
3. Se abre una ventana que va indicando cada paso:

```
Portal de Tickets Alimerka 2.1.0
Simulación con datos ficticios · instalación y arranque

[1/8] Comprobando Python
      [OK] Python 3.12.4
      [OK] Sistema: Windows
[2/8] Preparando el entorno aislado (.venv)
      [OK] Entorno creado en .venv\
[3/8] Instalando dependencias
      Primera vez: se descargan unos 150 MB. Puede tardar unos minutos según la conexión.
      · descargando fastapi>=0.111
      · …
      · instalando los paquetes descargados…
      [OK] Dependencias instaladas en 256 s
[4/8] Preparando la configuración (.env)
      [OK] Creado .env con una clave secreta aleatoria.
[5/8] Preparando la base de datos y los usuarios de demostración
      [OK] Base de datos lista (portal.db)
[6/8] Creando el acceso directo en el escritorio
      [OK] Creado «Portal de Tickets Alimerka.lnk» en C:\Users\…\Desktop
[7/8] Arrancando el servidor
      Generando dos años de tickets sintéticos (unos segundos)…
      [OK] Servidor en marcha en http://127.0.0.1:8000 (6 s)
[8/8] Abriendo el navegador
      [OK] Abierto http://127.0.0.1:8000
```

4. El navegador se abre en la pantalla de acceso. **Deja la ventana abierta** mientras uses el portal.
5. Para **detenerlo**, pulsa `Ctrl+C` en esa ventana o ciérrala.

**Tiempos:** la primera instalación tarda entre 3 y 6 minutos (casi todo es la descarga de
librerías). Los arranques siguientes tardan unos segundos: los pasos 2, 3 y 6 detectan que ya están
hechos y se saltan.

### Acceso directo en el escritorio

La instalación crea en el escritorio el icono **Portal de Tickets Alimerka**. A partir de entonces
basta con hacer doble clic en él (no hace falta volver a abrir la carpeta).

| Sistema | Acceso directo |
|---|---|
| Windows | `Portal de Tickets Alimerka.lnk`, con el icono de Alimerka, que abre `iniciar.bat` |
| macOS | `Portal de Tickets Alimerka.command`, que abre `iniciar.command` |
| Linux | `portal-tickets-alimerka.desktop` |

Si mueves la carpeta del portal, el siguiente arranque desde la carpeta vuelve a crear el acceso
directo con la ruta nueva. Para no crearlo: `python portal.py --sin-acceso-directo`.

### Primera vez en macOS: aviso de seguridad

macOS puede bloquear `iniciar.command` por venir de Internet (“no se puede abrir porque procede de un
desarrollador no identificado”). Solución, una sola vez:

- Clic derecho (o Control+clic) sobre `iniciar.command` → **Abrir** → **Abrir**.
- O en Terminal, dentro de la carpeta: `xattr -dr com.apple.quarantine .`

### Comprobar la descarga (opcional)

- Windows: `certutil -hashfile PortalTicketsAlimerka-2.1.0.zip SHA256`
- macOS: `shasum -a 256 -c PortalTicketsAlimerka-2.1.0.zip.sha256`

El resultado debe coincidir con la huella del archivo `.sha256` (y de `LEEME.txt`).

---

## 4. Actualizar a una versión nueva

1. Detén el portal (`Ctrl+C` en su ventana o ciérrala).
2. Descomprime el zip nuevo **sobre la misma carpeta**, aceptando reemplazar los archivos.
3. Arranca con el acceso directo del escritorio o con `iniciar.bat` / `iniciar.command`.

Se conservan el entorno `.venv` (solo se descargan las librerías que hayan cambiado), la
configuración `.env` y el acceso directo. Si algo falla tras actualizar: `python portal.py --reinstalar`.

> No arranques dos copias del portal a la vez en el mismo equipo sin querer: la segunda usará otro
> puerto (8001, 8002…) y es fácil acabar mirando la versión antigua en el navegador.

---

## 5. Opciones del lanzador

Desde una terminal en la carpeta del portal (`python` en Windows, `python3` en macOS):

| Orden | Qué hace |
|---|---|
| `python portal.py` | Instala lo que falte y arranca (lo mismo que el doble clic) |
| `python portal.py --puerto 9000` | Usa otro puerto. Si el elegido está ocupado, busca el siguiente libre |
| `python portal.py --sin-navegador` | No abre el navegador automáticamente |
| `python portal.py --solo-instalar` | Instala (pasos 1 a 6, con acceso directo) y sale, sin arrancar |
| `python portal.py --reinstalar` | Borra y vuelve a crear el entorno `.venv` |
| `python portal.py --sin-acceso-directo` | No crea el acceso directo del escritorio |
| `python portal.py --prediccion [opciones]` | Prepara Python y ejecuta el notebook de predicciones (apartado 7) |

---

## 6. Configuración (`.env`)

El archivo `.env` se crea en el primer arranque a partir de `.env.example`. Variables disponibles:

| Variable | Por defecto | Efecto |
|---|---|---|
| `SECRET_KEY` | aleatoria | Firma de las sesiones. No la compartas |
| `SESSION_HOURS` | `8` | Duración de la sesión |
| `DATABASE_URL` | SQLite `portal.db` | Para MySQL: `mysql+pymysql://usuario:clave@host/alitickets` (y `pip install pymysql` en `.venv`) |
| `SYNTHETIC_DATA` | `1` | `0` desactiva la regeneración de datos ficticios en cada arranque |
| `SYNTHETIC_DAYS` | `730` | Días de historial sintético |
| `SYNTHETIC_PER_DAY` | `25` | Tickets medios por día laborable |
| `SYNTHETIC_SEED` | — | Semilla fija para obtener siempre los mismos datos |
| `ASISTENTE_CAPACIDAD` | `12` | Tickets por persona y día que usa el asistente de decisiones para calcular personal |

Los cambios se aplican al volver a arrancar el portal.

> **Importante:** con `SYNTHETIC_DATA=1` (valor por defecto) los tickets se **borran y regeneran en
> cada arranque**. Los tickets creados a mano se pierden al reiniciar.

---

## 7. Ejecutable del notebook de predicciones

`notebooks/prediccion_campanas.py` es la versión ejecutable del notebook de Colab: hace la misma
predicción sin Colab ni Jupyter y con las mismas cifras que la pantalla Predicciones.

- **Doble clic:** `ejecutar_prediccion.bat` (Windows) o `ejecutar_prediccion.command` (macOS).
  Prepara Python igual que el portal (pasos 1 a 3) y ejecuta la predicción indicando sus 6 pasos.
- **Terminal:** `python portal.py --prediccion --campana navidad --modelo ensemble --representacion calor`

| Opción | Valores |
|---|---|
| `--campana` | `black_friday`, `navidad`, `rebajas_invierno`, `rebajas_verano`, `proximos_30` |
| `--modelo` | `gradient`, `random_forest`, `lineal`, `ensemble`, `ingenuo` |
| `--representacion` | `lineas`, `barras`, `acumulado`, `calor`, `tabla` |
| `--fuente` | `auto` (base de datos del portal si tiene tickets; si no, sintéticos), `portal`, `csv`, `sintetico` |
| `--csv RUTA` | Serie descargada en *Predicciones → Descargar serie (CSV)* |
| `--salida CARPETA` | Dónde guardar (por defecto `resultados_prediccion/`) |
| `--sin-abrir` | No abrir el informe en el navegador |
| `--ayuda-opciones` | Lista los valores admitidos y sale |

Cada ejecución crea una carpeta con `informe.html` (se abre solo), las gráficas en SVG y PNG
(predicción y matriz de confusión) y las tablas `dia_a_dia.csv` y `comparativa_modelos.csv`.

Justo después de instalar, la base de datos aún no tiene tickets (se generan al arrancar el portal):
el ejecutable lo avisa y usa datos sintéticos. Arranca el portal una vez para trabajar con sus datos.

---

## 8. Qué se crea en la carpeta

| Elemento | Contenido | ¿Se puede borrar? |
|---|---|---|
| `.venv/` | Python aislado con las librerías del portal | Sí, se recrea en el siguiente arranque |
| `portal.db` | Base de datos | Sí, se recrea (con datos nuevos) |
| `.env` | Configuración | Sí, se recrea con una clave nueva (cierra las sesiones abiertas) |
| `logs/servidor.log` | Registro del último arranque | Sí |
| `resultados_prediccion/` | Informes del ejecutable de predicciones | Sí |
| Acceso directo del escritorio | Único elemento fuera de la carpeta | Sí |

**Desinstalar:** borra la carpeta `PortalTicketsAlimerka` y el acceso directo del escritorio. No se
instala nada más en el sistema.

---

## 9. Generar el paquete de distribución (solo para quien distribuye)

En la carpeta del proyecto:

```
python empaquetar.py
```

El programa indica sus 6 pasos (comprobación, notebook y ejecutable, archivos, zip, verificación y
carpeta de descarga) y deja en **`descarga/`** lo que se entrega:

- `PortalTicketsAlimerka-<versión>.zip`: el paquete para Windows y macOS.
- `PortalTicketsAlimerka-<versión>.zip.sha256`: huella para comprobar que el archivo no se ha alterado.
- `MANUAL_INSTALACION.md` y `MANUAL_USUARIO.md`.
- `LEEME.txt`: instalación en tres pasos, accesos de demostración y huella.

El paquete no incluye `.venv`, base de datos, `.env`, registros ni cachés: se crean al instalar.
La versión se toma del archivo `VERSION`; `dist/` guarda la copia de trabajo del zip.

---

## 10. Solución de problemas

| Síntoma | Solución |
|---|---|
| “No se ha encontrado Python 3.10 o superior” | Instala Python (apartado 2) y vuelve a hacer doble clic |
| Falla el paso 3 (dependencias) | Revisa la conexión a Internet o el proxy y vuelve a lanzar. Si persiste: `python portal.py --reinstalar` |
| “El puerto 8000 está ocupado; se usa el 8001” | No es un error: el portal usa el siguiente libre y lo indica. Comprueba que no tengas otra copia abierta |
| No veo los cambios de una versión nueva | Probablemente sigue abierta la copia antigua: ciérrala y arranca la nueva (apartado 4) |
| El servidor se detiene al arrancar | Mira `logs/servidor.log`; las últimas líneas también aparecen en la ventana |
| El navegador no se abre | Copia la dirección que muestra el paso 8 en el navegador |
| Analítica o la primera predicción tardan 10–25 s justo después de instalar | Normal: la primera vez se prepara la caché de las gráficas. Las siguientes tardan 1–4 s |
| La pregunta «¿Qué modelo uso?» del asistente tarda unos 15 s | Normal la primera vez: valida todos los modelos. Después responde al momento |
| macOS no deja abrir `iniciar.command` | Apartado 3, “aviso de seguridad” (vale también para `ejecutar_prediccion.command` y el acceso directo) |
| No aparece el acceso directo | El paso 6 muestra un aviso con el motivo; el portal funciona igual desde la carpeta |
| La sesión caduca | Vuelve a iniciar sesión. La duración se ajusta con `SESSION_HOURS` |

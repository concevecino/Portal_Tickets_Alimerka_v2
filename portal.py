#!/usr/bin/env python3
"""Lanzador portable del Portal de Tickets Alimerka (Windows y macOS).

Solo necesita Python 3.10 o superior. Usa únicamente la biblioteca estándar y va
indicando cada paso al usuario:

  1. Comprueba Python          5. Prepara la base de datos y los usuarios demo
  2. Crea el entorno aislado   6. Crea el acceso directo en el escritorio
  3. Instala dependencias      7. Arranca el servidor (genera los datos sintéticos)
  4. Prepara la configuración  8. Abre el navegador

Uso:  python portal.py [--puerto 8000] [--sin-navegador] [--reinstalar] [--solo-instalar]
                       [--sin-acceso-directo]
      python portal.py --prediccion [opciones del ejecutable]   pasos 1-3 y ejecuta el notebook
En Windows basta con doble clic en iniciar.bat; en macOS, en iniciar.command.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
VENV = RAIZ / ".venv"
LOGS = RAIZ / "logs"
PY_MIN = (3, 10)
TOTAL = 8
NOMBRE_ACCESO = "Portal de Tickets Alimerka"
EJECUTABLE_NOTEBOOK = RAIZ / "notebooks" / "prediccion_campanas.py"
ES_WINDOWS = os.name == "nt"

# --------------------------------------------------------------------------- salida

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        pass
if ES_WINDOWS:
    os.system("")  # activa los colores ANSI en la consola de Windows 10/11

_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
def _c(cod: str, txt: str) -> str:
    return f"\033[{cod}m{txt}\033[0m" if _COLOR else txt

def paso(n: int, texto: str) -> None:
    print(f"\n{_c('1;33', f'[{n}/{TOTAL}]')} {_c('1', texto)}", flush=True)

def info(texto: str) -> None:
    print(f"      {texto}", flush=True)

def ok(texto: str) -> None:
    print(f"      {_c('32', '[OK]')} {texto}", flush=True)

def aviso(texto: str) -> None:
    print(f"      {_c('33', '[AVISO]')} {texto}", flush=True)

def fallo(texto: str, ayuda: str = "") -> "None":
    print(f"\n      {_c('1;31', '[ERROR]')} {texto}")
    if ayuda:
        for linea in ayuda.strip().splitlines():
            print(f"              {linea}")
    sys.exit(1)

# --------------------------------------------------------------------------- utilidades

def python_venv() -> Path:
    return VENV / ("Scripts/python.exe" if ES_WINDOWS else "bin/python")

def leer_env() -> dict[str, str]:
    """Variables de .env (KEY=VALOR, admite comentarios con #)."""
    valores: dict[str, str] = {}
    fichero = RAIZ / ".env"
    if fichero.exists():
        for linea in fichero.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                valores[clave.strip()] = valor.strip().strip('"').strip("'")
    return valores

def puerto_libre(desde: int) -> int:
    for puerto in range(desde, desde + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", puerto))
                return puerto
            except OSError:
                continue
    fallo(f"No hay ningún puerto libre entre {desde} y {desde + 49}.")

def huella_requisitos() -> str:
    return hashlib.sha256((RAIZ / "requirements.txt").read_bytes()).hexdigest()

# --------------------------------------------------------------------------- pasos

def comprobar_python() -> None:
    paso(1, "Comprobando Python")
    version = ".".join(map(str, sys.version_info[:3]))
    if sys.version_info < PY_MIN:
        fallo(f"Python {version} es demasiado antiguo: se necesita {PY_MIN[0]}.{PY_MIN[1]} o superior.",
              "Descárgalo de https://www.python.org/downloads/ e inténtalo de nuevo.")
    ok(f"Python {version} ({sys.executable})")
    ok(f"Sistema: {'Windows' if ES_WINDOWS else 'macOS' if sys.platform == 'darwin' else sys.platform}")


def crear_entorno(reinstalar: bool) -> None:
    paso(2, "Preparando el entorno aislado (.venv)")
    if reinstalar and VENV.exists():
        info("Borrando el entorno anterior (--reinstalar)…")
        shutil.rmtree(VENV)
    if python_venv().exists():
        ok("El entorno ya existe; se reutiliza.")
        return
    info("Creando el entorno: las librerías del portal no tocan tu Python del sistema…")
    r = subprocess.run([sys.executable, "-m", "venv", str(VENV)], capture_output=True, text=True)
    if r.returncode != 0 or not python_venv().exists():
        fallo("No se pudo crear el entorno aislado.", r.stderr or r.stdout or
              "En Linux instala el paquete python3-venv.")
    ok(f"Entorno creado en {VENV.name}{os.sep}")


def instalar_dependencias() -> None:
    paso(3, "Instalando dependencias")
    marca = VENV / ".requisitos.sha256"
    if marca.exists() and marca.read_text().strip() == huella_requisitos():
        ok("Las dependencias ya están instaladas y al día.")
        return
    info("Primera vez: se descargan unos 150 MB. Puede tardar unos minutos según la conexión.")
    cmd = [str(python_venv()), "-m", "pip", "install", "-r", str(RAIZ / "requirements.txt"),
           "--disable-pip-version-check", "--progress-bar", "off"]
    inicio = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    salida: list[str] = []
    for linea in proc.stdout:  # type: ignore[union-attr]
        salida.append(linea)
        linea = linea.strip()
        if linea.startswith("Collecting "):
            info(f"· descargando {linea.split()[1]}")
        elif linea.startswith("Installing collected packages"):
            info("· instalando los paquetes descargados…")
    if proc.wait() != 0:
        fallo("La instalación de dependencias ha fallado.",
              "Comprueba la conexión a Internet y vuelve a lanzar el portal.\n"
              "Últimas líneas de pip:\n" + "".join(salida[-8:]))
    marca.write_text(huella_requisitos())
    ok(f"Dependencias instaladas en {time.time() - inicio:.0f} s")


def preparar_configuracion() -> None:
    paso(4, "Preparando la configuración (.env)")
    destino = RAIZ / ".env"
    if destino.exists():
        ok("Se usa el archivo .env existente.")
        return
    plantilla = (RAIZ / ".env.example").read_text(encoding="utf-8")
    clave = secrets.token_urlsafe(32)
    lineas = [f"SECRET_KEY={clave}" if l.startswith("SECRET_KEY=") else l for l in plantilla.splitlines()]
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    ok("Creado .env con una clave secreta aleatoria.")


def preparar_base_datos(entorno: dict[str, str]) -> None:
    paso(5, "Preparando la base de datos y los usuarios de demostración")
    r = subprocess.run([str(python_venv()), "-m", "scripts.seed_users"], cwd=RAIZ, env=entorno,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        fallo("No se pudo preparar la base de datos.", r.stderr[-1500:])
    for linea in r.stdout.splitlines():
        if linea.strip().startswith(("Creado", "Ya existe")):
            info("· " + linea.strip())
    ok("Base de datos lista (portal.db)")


def _escritorio() -> Path:
    """Carpeta del escritorio (PORTAL_ESCRITORIO permite cambiarla, por ejemplo en pruebas)."""
    if os.environ.get("PORTAL_ESCRITORIO"):
        return Path(os.environ["PORTAL_ESCRITORIO"])
    if ES_WINDOWS:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return Path(r.stdout.strip())  # respeta escritorios redirigidos (OneDrive)
    return Path.home() / "Desktop"


def _crear_acceso_windows(destino: Path) -> Path:
    lnk = destino / f"{NOMBRE_ACCESO}.lnk"
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:ACC_LNK); "
              "$s.TargetPath = $env:ACC_DESTINO; $s.WorkingDirectory = $env:ACC_CARPETA; "
              "$s.IconLocation = $env:ACC_ICONO; $s.Description = 'Portal de Tickets Alimerka'; $s.Save()")
    env = {**os.environ, "ACC_LNK": str(lnk), "ACC_DESTINO": str(RAIZ / "iniciar.bat"),
           "ACC_CARPETA": str(RAIZ), "ACC_ICONO": str(RAIZ / "src" / "static" / "img" / "alimerka.ico")}
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                       env=env, capture_output=True, text=True)
    if r.returncode != 0 or not lnk.exists():
        raise OSError(r.stderr.strip() or "PowerShell no pudo crear el acceso directo")
    return lnk


def _crear_acceso_unix(destino: Path) -> Path:
    lanzador = shlex.quote(str(RAIZ / "iniciar.command"))
    if sys.platform == "darwin":
        acceso = destino / f"{NOMBRE_ACCESO}.command"
        acceso.write_text("#!/bin/bash\n# Acceso directo creado por el instalador del Portal de Tickets Alimerka\n"
                          f"exec {lanzador}\n", encoding="utf-8")
    else:
        acceso = destino / "portal-tickets-alimerka.desktop"
        acceso.write_text("[Desktop Entry]\nType=Application\nName=Portal de Tickets Alimerka\n"
                          f"Exec=bash {lanzador}\nTerminal=true\nPath={RAIZ}\n", encoding="utf-8")
    acceso.chmod(0o755)
    return acceso


def crear_acceso_directo(omitir: bool) -> None:
    paso(6, "Creando el acceso directo en el escritorio")
    if omitir:
        info("Omitido (--sin-acceso-directo).")
        return
    marca = VENV / ".acceso_directo"
    try:
        if marca.exists():
            ruta, carpeta = (marca.read_text(encoding="utf-8").splitlines() + ["", ""])[:2]
            if carpeta == str(RAIZ) and Path(ruta).exists():
                ok(f"Ya existe: {ruta}")
                return
        destino = _escritorio()
        destino.mkdir(parents=True, exist_ok=True)
        acceso = _crear_acceso_windows(destino) if ES_WINDOWS else _crear_acceso_unix(destino)
        marca.write_text(f"{acceso}\n{RAIZ}\n", encoding="utf-8")
        ok(f"Creado «{acceso.name}» en {destino}")
        info("La próxima vez basta con hacer doble clic en ese icono.")
    except OSError as e:
        aviso(f"No se pudo crear el acceso directo ({e}). Usa el lanzador de esta carpeta.")


def arrancar_servidor(entorno: dict[str, str], puerto_pedido: int) -> tuple[subprocess.Popen, str]:
    paso(7, "Arrancando el servidor")
    puerto = puerto_libre(puerto_pedido)
    if puerto != puerto_pedido:
        aviso(f"El puerto {puerto_pedido} está ocupado; se usa el {puerto}.")
    LOGS.mkdir(exist_ok=True)
    log = open(LOGS / "servidor.log", "w", encoding="utf-8")
    cmd = [str(python_venv()), "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(puerto)]
    proc = subprocess.Popen(cmd, cwd=RAIZ, env=entorno, stdout=log, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{puerto}"
    if entorno.get("SYNTHETIC_DATA", "1") != "0":
        info("Generando dos años de tickets sintéticos (unos segundos)…")
    inicio = time.time()
    while time.time() - inicio < 180:
        if proc.poll() is not None:
            log.close()
            cola = (LOGS / "servidor.log").read_text(encoding="utf-8", errors="replace")[-1500:]
            fallo("El servidor se ha detenido al arrancar.", cola)
        try:
            with urllib.request.urlopen(url + "/login", timeout=2) as r:
                if r.status == 200:
                    ok(f"Servidor en marcha en {url} ({time.time() - inicio:.0f} s)")
                    return proc, url
        except OSError:
            time.sleep(0.7)
    proc.terminate()
    fallo("El servidor no respondió en 3 minutos.", f"Revisa {LOGS / 'servidor.log'}")


def abrir_navegador(url: str, abrir: bool) -> None:
    paso(8, "Abriendo el navegador")
    if abrir and webbrowser.open(url):
        ok(f"Abierto {url}")
    else:
        info(f"Abre esta dirección en tu navegador: {url}")


def ejecutar_prediccion(argumentos: list[str]) -> None:
    paso(4, "Ejecutando el notebook de predicciones (prediccion_campanas.py)")
    if not EJECUTABLE_NOTEBOOK.exists():
        fallo("No se encuentra notebooks/prediccion_campanas.py.")
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([str(python_venv()), str(EJECUTABLE_NOTEBOOK), *argumentos], cwd=RAIZ, env=entorno)
    if r.returncode != 0:
        sys.exit(r.returncode)


def main() -> None:
    global TOTAL
    parser = argparse.ArgumentParser(description="Instala y arranca el Portal de Tickets Alimerka.")
    parser.add_argument("--puerto", type=int, default=8000, help="puerto preferido (por defecto 8000)")
    parser.add_argument("--sin-navegador", action="store_true", help="no abrir el navegador")
    parser.add_argument("--reinstalar", action="store_true", help="borrar y recrear el entorno .venv")
    parser.add_argument("--solo-instalar", action="store_true", help="instalar (pasos 1 a 6) y salir")
    parser.add_argument("--sin-acceso-directo", action="store_true", help="no crear el acceso directo del escritorio")
    parser.add_argument("--prediccion", action="store_true",
                        help="preparar Python y ejecutar el notebook de predicciones; el resto de opciones "
                             "se pasan al ejecutable (p. ej. --campana navidad)")
    args, resto = parser.parse_known_args()
    if resto and not args.prediccion:
        parser.error("opciones no reconocidas: " + " ".join(resto))

    version = (RAIZ / "VERSION").read_text().strip() if (RAIZ / "VERSION").exists() else ""
    print(_c("1", f"Portal de Tickets Alimerka {version}".strip()))
    print("Simulación con datos ficticios · instalación y arranque")

    os.chdir(RAIZ)
    if args.prediccion:
        TOTAL = 4
        print("Modo predicción: ejecutable del notebook de Colab")
        comprobar_python()
        crear_entorno(args.reinstalar)
        instalar_dependencias()
        ejecutar_prediccion(resto)
        return

    comprobar_python()
    crear_entorno(args.reinstalar)
    instalar_dependencias()
    preparar_configuracion()
    entorno = {**os.environ, **leer_env(), "PYTHONIOENCODING": "utf-8"}
    preparar_base_datos(entorno)
    crear_acceso_directo(args.sin_acceso_directo)
    if args.solo_instalar:
        print(f"\n{_c('1;32', 'Instalación completada.')} Lanza de nuevo sin --solo-instalar para arrancar el portal.")
        return

    proc, url = arrancar_servidor(entorno, args.puerto)
    abrir_navegador(url, not args.sin_navegador)
    print(f"\n{_c('1;32', 'Portal en marcha:')} {url}")
    print("      Manager: manager@alimerka.es / manager123 · Usuario: usuario@alimerka.es / usuario123")
    print(f"      Registro del servidor: {LOGS / 'servidor.log'}")
    print(_c("1", "      Pulsa Ctrl+C (o cierra esta ventana) para detener el portal."))
    try:
        proc.wait()
        aviso("El servidor se ha detenido. Revisa logs/servidor.log.")
    except KeyboardInterrupt:
        print("\nDeteniendo el portal…")
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        print("Portal detenido. ¡Hasta pronto!")


if __name__ == "__main__":
    main()

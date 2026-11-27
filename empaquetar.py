#!/usr/bin/env python3
"""Programa de distribución: genera el paquete portable del Portal de Tickets Alimerka.

Crea dist/PortalTicketsAlimerka-<versión>.zip con solo lo necesario para instalar y usar el
portal en Windows o macOS (sin entorno virtual, base de datos ni archivos temporales), y la
carpeta descarga/ lista para entregar: zip, huella SHA-256, manuales y LEEME.txt.
El destinatario descomprime el zip y hace doble clic en iniciar.bat (Windows) o
iniciar.command (macOS); portal.py instala lo mínimo y arranca.

Uso:  python empaquetar.py
"""
from __future__ import annotations

import hashlib
import os
import py_compile
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
NOMBRE = "PortalTicketsAlimerka"
TOTAL = 6

# Qué entra en el paquete
INCLUIR = [
    "portal.py", "iniciar.bat", "iniciar.command", "ejecutar_prediccion.bat", "ejecutar_prediccion.command",
    "main.py", "requirements.txt",
    ".env.example", "VERSION", "README.md",
    "src", "scripts", "notebooks", "docs/manuales",
]
EXCLUIR_DIRS = {"__pycache__", ".venv", "logs", "charts", ".pytest_cache", "resultados_prediccion"}
EXCLUIR_EXT = {".pyc", ".pyo", ".db", ".log"}
EJECUTABLES = {"iniciar.command", "ejecutar_prediccion.command", "portal.py", "prediccion_campanas.py"}
CRLF = {".bat"}          # los .bat de Windows necesitan fin de línea CRLF
LF = {".command", ".py", ".sh"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def paso(n: int, texto: str) -> None:
    print(f"\n[{n}/{TOTAL}] {texto}")


def info(texto: str) -> None:
    print(f"      {texto}")


def fallo(texto: str) -> None:
    print(f"\n      [ERROR] {texto}")
    sys.exit(1)


def archivos() -> list[Path]:
    lista: list[Path] = []
    for entrada in INCLUIR:
        ruta = RAIZ / entrada
        if ruta.is_file():
            lista.append(ruta)
        elif ruta.is_dir():
            for f in sorted(ruta.rglob("*")):
                rel = f.relative_to(RAIZ)
                if f.is_file() and not EXCLUIR_DIRS & set(rel.parts) and f.suffix not in EXCLUIR_EXT:
                    lista.append(f)
    return lista


def contenido(f: Path) -> bytes:
    datos = f.read_bytes()
    if f.suffix in CRLF:
        datos = datos.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    elif f.suffix in LF:
        datos = datos.replace(b"\r\n", b"\n")
    return datos


def main() -> None:
    version = (RAIZ / "VERSION").read_text().strip()
    print(f"Programa de distribución · {NOMBRE} {version}")

    paso(1, "Comprobando el proyecto")
    faltan = [e for e in INCLUIR if not (RAIZ / e).exists()]
    if faltan:
        fallo("Faltan archivos necesarios: " + ", ".join(faltan))
    errores = []
    for f in [RAIZ / "portal.py", RAIZ / "main.py", *sorted((RAIZ / "src").rglob("*.py")), *sorted((RAIZ / "scripts").rglob("*.py"))]:
        if "__pycache__" in f.parts:
            continue
        try:
            py_compile.compile(str(f), cfile=os.path.join(tempfile.gettempdir(), "chk.pyc"), doraise=True)
        except py_compile.PyCompileError as e:
            errores.append(str(e))
    if errores:
        fallo("Hay errores de sintaxis:\n" + "\n".join(errores))
    info("[OK] Archivos presentes y código Python sin errores de sintaxis")

    paso(2, "Regenerando el notebook de Colab desde el motor actual")
    r = subprocess.run([sys.executable, "-m", "scripts.build_notebook"], cwd=RAIZ, capture_output=True, text=True)
    if r.returncode != 0:
        venv_py = RAIZ / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
        if venv_py.exists():
            r = subprocess.run([str(venv_py), "-m", "scripts.build_notebook"], cwd=RAIZ, capture_output=True, text=True)
    if r.returncode != 0:
        info("[AVISO] No se pudo regenerar (faltan dependencias); se incluye el notebook existente.")
    else:
        for linea in r.stdout.strip().splitlines():
            info("[OK] " + linea)

    paso(3, "Reuniendo los archivos del paquete")
    lista = archivos()
    tam = sum(f.stat().st_size for f in lista)
    info(f"[OK] {len(lista)} archivos · {tam / 1024:.0f} KB sin comprimir")
    info("      (sin .venv, base de datos, .env, registros ni cachés: se crean al instalar)")

    paso(4, "Creando el zip")
    dist = RAIZ / "dist"
    dist.mkdir(exist_ok=True)
    destino = dist / f"{NOMBRE}-{version}.zip"
    fecha = time.localtime()[:6]
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in lista:
            rel = f.relative_to(RAIZ).as_posix()
            zi = zipfile.ZipInfo(f"{NOMBRE}/{rel}", date_time=fecha)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3  # Unix: conserva los permisos al descomprimir en macOS
            zi.external_attr = ((0o100755 if f.name in EJECUTABLES else 0o100644) << 16)
            z.writestr(zi, contenido(f))
    info(f"[OK] {destino.relative_to(RAIZ)}")

    paso(5, "Verificando el paquete")
    with zipfile.ZipFile(destino) as z:
        malos = z.testzip()
        nombres = set(z.namelist())
        if malos:
            fallo(f"Archivo dañado en el zip: {malos}")
        for clave in ("portal.py", "iniciar.bat", "iniciar.command", "ejecutar_prediccion.bat",
                      "ejecutar_prediccion.command", "notebooks/prediccion_campanas.py", "requirements.txt", "main.py"):
            if f"{NOMBRE}/{clave}" not in nombres:
                fallo(f"El paquete no contiene {clave}")
        for ejecutable in ("iniciar.command", "ejecutar_prediccion.command"):
            if not (z.getinfo(f"{NOMBRE}/{ejecutable}").external_attr >> 16) & 0o111:
                fallo(f"{ejecutable} no es ejecutable dentro del zip")
    huella = hashlib.sha256(destino.read_bytes()).hexdigest()
    linea_huella = f"{huella}  {destino.name}\n".encode()  # fin de línea LF: lo exigen sha256sum/shasum -c
    (dist / f"{destino.name}.sha256").write_bytes(linea_huella)
    info(f"[OK] Integridad comprobada · {destino.stat().st_size / 1024:.0f} KB")
    info(f"      SHA-256: {huella}")

    paso(6, "Preparando la carpeta de descarga")
    descarga = RAIZ / "descarga"
    if descarga.exists():
        for viejo in descarga.iterdir():  # solo archivos generados por este programa
            if viejo.is_file():
                viejo.unlink()
    descarga.mkdir(exist_ok=True)
    (descarga / destino.name).write_bytes(destino.read_bytes())
    (descarga / f"{destino.name}.sha256").write_bytes(linea_huella)
    for manual in ("MANUAL_INSTALACION.md", "MANUAL_USUARIO.md"):
        (descarga / manual).write_bytes((RAIZ / "docs" / "manuales" / manual).read_bytes())
    leeme = f"""PORTAL DE TICKETS ALIMERKA {version}
Simulación con datos ficticios · Windows y macOS
================================================

Contenido de esta carpeta
  {destino.name:<42} el programa
  {destino.name + '.sha256':<42} huella para comprobar la descarga
  MANUAL_INSTALACION.md                      instalación, opciones y problemas
  MANUAL_USUARIO.md                          uso del portal

Instalación (solo necesitas Python 3.10 o superior: https://www.python.org/downloads/)
  1. Descomprime {destino.name}.
  2. Abre la carpeta {NOMBRE} y haz doble clic en:
       Windows: iniciar.bat
       macOS:   iniciar.command  (la primera vez: clic derecho > Abrir)
  3. La ventana indica cada paso. Al terminar se abre el navegador y queda un acceso
     directo "Portal de Tickets Alimerka" en el escritorio para las siguientes veces.

Acceso
  Manager: manager@alimerka.es / manager123
  Usuario: usuario@alimerka.es / usuario123

Predicciones sin Colab (ejecutable del notebook)
  Doble clic en ejecutar_prediccion.bat (Windows) o ejecutar_prediccion.command (macOS).

Comprobar la descarga (opcional)
  Windows: certutil -hashfile {destino.name} SHA256
  macOS:   shasum -a 256 {destino.name}
  Debe coincidir con: {huella}
"""
    (descarga / "LEEME.txt").write_bytes(leeme.replace("\n", "\r\n").encode("utf-8-sig"))
    for f in sorted(descarga.iterdir()):
        info(f"[OK] {f.name}  ({f.stat().st_size / 1024:.0f} KB)")

    print(f"\nCarpeta de descarga lista: {descarga}")
    print("Para instalar: descomprimir el zip y doble clic en iniciar.bat (Windows) o iniciar.command (macOS).")
    print("Único requisito en el equipo de destino: Python 3.10 o superior e Internet la primera vez.")


if __name__ == "__main__":
    main()

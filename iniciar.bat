@echo off
rem Portal de Tickets Alimerka - lanzador para Windows (doble clic).
rem Busca Python 3 y delega todo en portal.py, que va indicando cada paso.
chcp 65001 >nul
cd /d "%~dp0"
title Portal de Tickets Alimerka

set "PY="
where py >nul 2>nul && py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python"
)

if not defined PY (
    echo.
    echo [ERROR] No se ha encontrado Python 3.10 o superior.
    echo.
    echo   Instálalo de una de estas formas y vuelve a hacer doble clic en iniciar.bat:
    echo     - Descarga: https://www.python.org/downloads/  ^(marca "Add python.exe to PATH"^)
    echo     - O en una terminal:  winget install Python.Python.3.12
    echo.
    pause
    exit /b 1
)

%PY% portal.py %*
if errorlevel 1 (
    echo.
    echo El portal se ha detenido con un error. Revisa los mensajes de arriba.
    pause
)

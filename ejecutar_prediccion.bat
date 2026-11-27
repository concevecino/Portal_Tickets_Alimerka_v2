@echo off
rem Ejecutable del notebook de predicciones (Windows, doble clic).
rem Prepara Python como el portal y lanza notebooks\prediccion_campanas.py.
call "%~dp0iniciar.bat" --prediccion %*

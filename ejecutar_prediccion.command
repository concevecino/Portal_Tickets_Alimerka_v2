#!/bin/bash
# Ejecutable del notebook de predicciones (macOS, doble clic).
# Prepara Python como el portal y lanza notebooks/prediccion_campanas.py.
exec "$(cd "$(dirname "$0")" && pwd)/iniciar.command" --prediccion "$@"

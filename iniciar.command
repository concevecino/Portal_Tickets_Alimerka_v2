#!/bin/bash
# Portal de Tickets Alimerka - lanzador para macOS (doble clic en Finder) y Linux.
# Busca Python 3 y delega todo en portal.py, que va indicando cada paso.
cd "$(dirname "$0")" || exit 1

PY=""
for candidato in python3 python; do
    if command -v "$candidato" >/dev/null 2>&1 && \
       "$candidato" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
        PY="$candidato"
        break
    fi
done

if [ -z "$PY" ]; then
    echo
    echo "[ERROR] No se ha encontrado Python 3.10 o superior."
    echo
    echo "  Instálalo y vuelve a hacer doble clic en iniciar.command:"
    echo "    - Descarga: https://www.python.org/downloads/macos/"
    echo "    - O con Homebrew:  brew install python@3.12"
    echo
    read -r -p "Pulsa Intro para cerrar..." _
    exit 1
fi

"$PY" portal.py "$@"
estado=$?
if [ $estado -ne 0 ]; then
    echo
    read -r -p "El portal se ha detenido con un error. Pulsa Intro para cerrar..." _
fi
exit $estado

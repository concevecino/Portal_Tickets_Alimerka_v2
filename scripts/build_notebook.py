"""Regenera el notebook de Colab y su ejecutable a partir del motor del portal.

Uso:  python -m scripts.build_notebook
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.services.notebook import build_script, notebook_json

if __name__ == "__main__":
    carpeta = ROOT / "notebooks"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "prediccion_campanas.ipynb").write_text(notebook_json(), encoding="utf-8")
    (carpeta / "prediccion_campanas.py").write_text(build_script(), encoding="utf-8", newline="\n")
    print("Notebook generado: notebooks/prediccion_campanas.ipynb")
    print("Ejecutable generado: notebooks/prediccion_campanas.py")

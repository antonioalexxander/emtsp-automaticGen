#!/usr/bin/env python3
"""Corre todo el estudio en orden: configuraciones, primitivas, ablación, tablas y figuras.

Se puede interrumpir y volver a lanzar: cada paso continúa donde quedó. Con --quick hace una prueba corta de todo el
flujo (12 instancias, 2 semillas, 2000 iteraciones), que se guarda aparte en results/*_test*.
"""
import argparse
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help="prueba corta de todo el flujo")
    ap.add_argument("--workers", type=int, default=None, help="corridas en paralelo (por defecto, núcleos - 2)")
    ap.add_argument("--config", default=None, help="ID de la configuración base de primitivas y ablación (en el artículo, 3089; por defecto, la 1.a del ranking)")
    args = ap.parse_args()

    faltan = [p for p in ("openpyxl", "scipy", "matplotlib") if importlib.util.find_spec(p) is None]
    if faltan:
        sys.exit(f"[ERROR] faltan paquetes ({', '.join(faltan)}): python3 -m pip install -r requirements.txt")
    if not (shutil.which("clang++") or shutil.which("g++")):
        sys.exit("[ERROR] no hay compilador de C++ (clang++ o g++)")

    corrida = ["--muestra", "12", "--semillas", "2", "--iter-max", "2000"] if args.quick else []
    if args.workers:
        corrida += ["--workers", str(args.workers)]
    base = ["--config", args.config] if args.config else []
    if args.quick:
        base += ["--ranking", str(SRC.parent / "results" / "configurations_test.xlsx")]
    final = (["--test"] if args.quick else []) + (["--agm", args.config] if args.config else [])
    pasos = [("01_run_configurations.py", corrida), ("02_run_primitives.py", corrida + base), ("03_run_ablation.py", corrida + base),
             ("04_make_tables.py", final), ("05_make_figures.py", final)]
    for script, opciones in pasos:
        print(f"\n===== {script}", flush=True)
        codigo = subprocess.run([sys.executable, "-B", str(SRC / script), *opciones]).returncode
        if codigo:
            sys.exit(f"[ERROR] {script} terminó con código {codigo}")


if __name__ == "__main__":
    main()

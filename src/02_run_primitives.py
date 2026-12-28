#!/usr/bin/env python3
"""Primitivas SA, GRASP, ILS y VNS: edita la mejor configuración y corre las cuatro con los 3 alfa.

Genera results/params_primitives.txt y results/primitives.xlsx.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

from engine import alpha as ca

cc = ca.cc
T_INICIAL, T_FINAL = 1e6, 100.0                             # calendario de --sa-calendario


def solo(clave, n=5):
    """Pesos p_per1..n con todo el peso en una perturbación (clave = 0: ninguna)."""
    return {f"p_per{k}": (1.0 if k == clave else 0.0) for k in range(1, n + 1)}


# Búsqueda local única: 2-opt de mejor mejora (p_bus2)
BUSQUEDA_2OPT = {"p_bl": 1.0, "p_bus1": 0.0, "p_bus2": 1.0, "p_bus3": 0.0, "p_bus4": 0.0, "p_bus5": 0.0, "p_bus6": 0.0}


def reinicio_total(it_rei):
    """Reinicio total cada it_rei iteraciones y sin memoria de reinicio (con it_rei = iterMax, nunca ocurre)."""
    return {"p_rei": 1.0, "p_rei1": 0.0, "p_rei2": 0.0, "it_rei": it_rei, "p_rei_ca": 0.0, "p_rei_elite": 0.0}


def iter_max_del_solver():
    for linea in cc.FUENTE.read_text().splitlines():
        m = re.match(r"int\s+iterMax\s*=\s*(\d+);", linea)
        if m:
            return int(m.group(1))
    sys.exit("[ERROR] no encontré 'int iterMax = ...;' en el solver")


def primitivas(iter_max, sa_calendario=False):
    """Cambios de cada primitiva sobre la mejor configuración. Lo que no aparece aquí queda como en la configuración."""
    sa = {"ca": 1, "p_pert": 1.0, **solo(3), "p_bl": 0.0}                # el resto (T, alpha_t, reinicios) queda igual
    if sa_calendario:
        sa = {"ca": 1, "T": T_INICIAL, "alpha_t": f"{(T_FINAL / T_INICIAL) ** (1.0 / iter_max):.10f}",
              "p_pert": 1.0, **solo(4), "p_bl": 0.0, "it_rei": iter_max}
    return {
        "SA": sa,
        "GRASP": {"ca": 0, "cils": 0.0, "eliteSize": 0, "p_pert": 0.0, **solo(0), "p_bl": 1.0, **reinicio_total(1)},
        "ILS": {"ca": 0, "p_pert": 1.0, **solo(5), **BUSQUEDA_2OPT, **reinicio_total(iter_max)},
        "VNS": {"ca": 0, "cils": 0.0, "eliteSize": 0, "p_pert": 1.0, **BUSQUEDA_2OPT, **reinicio_total(iter_max)},
    }


def formato(v):
    return str(v)


def construir(cfg, iter_max, sa_calendario):
    """{primitiva: [(clave, valor)]}: la línea de la configuración base con los cambios de cada primitiva."""
    pares = list(cfg["params"].items())                     # el orden de las claves es el de configurations.txt
    out, cambios = {}, {}
    for nombre, cambio in primitivas(iter_max, sa_calendario).items():
        valores = dict(pares)
        cambios[nombre] = []
        for k, v in cambio.items():
            nuevo = formato(v)
            if k not in valores:
                valores[k] = nuevo
                cambios[nombre].append((k, None, nuevo))
            elif float(valores[k]) != float(nuevo):
                cambios[nombre].append((k, valores[k], nuevo))
                valores[k] = nuevo
        out[nombre] = list(valores.items())
    return out, cambios


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None, help="ID de la configuración base (por defecto, la que más veces es la 1.a entre los alfa de configurations.xlsx)")
    ap.add_argument("--ranking", type=Path, default=cc.RESULTADOS / "configurations.xlsx", help="Excel de 01_run_configurations.py")
    ap.add_argument("--params", type=Path, default=cc.DATOS / "configurations.txt", help="archivo con las configuraciones")
    ap.add_argument("--salida", type=Path, default=cc.RESULTADOS / "params_primitives.txt")
    ap.add_argument("--sa-calendario", action="store_true", help="SA con vecino 2-opt y calendario de temperatura")
    ap.add_argument("--solo-generar", action="store_true", help="solo genera params_primitives.txt, sin correr las primitivas")
    ap.add_argument("--excel", type=Path, default=None, help="Excel de resultados (por defecto results/primitives.xlsx)")
    ap.add_argument("--semillas", type=int, default=10)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--muestra", type=int, default=None)
    ap.add_argument("--filtro", default=None)
    ap.add_argument("--iter-max", type=int, default=None, help="iterMax con el que se correrá (por defecto el del solver, 100000)")
    args = ap.parse_args()
    iter_max = args.iter_max or iter_max_del_solver()

    configs = cc.leer_configs(args.params)
    cfg, como = ca.elegir_config(args, configs)
    lineas, cambios = construir(cfg, iter_max, args.sa_calendario)

    texto = "".join(f"{nombre} " + " ".join(f"--{k} {v}" for k, v in pares) + "\n" for nombre, pares in lineas.items())
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(texto)
    print(f"[OK] {args.salida}  (base: configuración {cfg['id']}, {como})")
    for nombre, lista in cambios.items():
        print(f"  {nombre}: " + ", ".join(f"{k} {a if a is not None else '(nuevo)'}->{b}" for k, a, b in lista))

    if not args.solo_generar:
        reducida = bool(args.muestra or args.filtro or args.iter_max is not None or args.semillas < 10)
        excel = args.excel or cc.RESULTADOS / ("primitives_test.xlsx" if reducida else "primitives.xlsx")
        cmd = [sys.executable, "-B", str(Path(__file__).resolve().parent / "01_run_configurations.py"),
               "--params", str(args.salida), "--salida", str(excel), "--semillas", str(args.semillas)]
        for opcion, valor in (("--workers", args.workers), ("--muestra", args.muestra), ("--filtro", args.filtro), ("--iter-max", args.iter_max)):
            if valor is not None:
                cmd += [opcion, str(valor)]
        print(f"\n[INFO] corriendo las primitivas -> {excel.name}")
        sys.exit(subprocess.run(cmd).returncode)


if __name__ == "__main__":
    main()

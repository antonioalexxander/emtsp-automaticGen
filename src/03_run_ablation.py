#!/usr/bin/env python3
"""Estudio de ablación: genera las variantes de la mejor configuración y las corre con los 3 alfa.

Genera results/params_ablation.txt y results/ablation.xlsx. Los cambios exactos de cada variante están en variantes().
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

from engine import alpha as ca

import openpyxl
from openpyxl.styles import Font

cc = ca.cc

# Qué quita o iguala cada variante (texto para la hoja Ablacion)
DESCRIPCION = {
    "Base": "configuración completa (referencia)",
    "NoBL": "sin búsqueda local (p_bl = 0)",
    "NoPT": "sin perturbación (p_pert = 0)",
    "NoEL": "sin élite (eliteSize = 0, p_rei_ca = 1, p_rei_elite = 0)",
    "NoRE": "sin reinicio total (p_rei = 0)",
    "AlPT": "perturbación en todas las iteraciones (p_pert = 1)",
    "EqVC": "mismo peso a las 5 heurísticas del vecino más cercano (p_vmc = 0.2)",
    "EqBL": "mismo peso a las 6 búsquedas locales (p_bus = 0.1667)",
    "EqPT": "mismo peso a las 5 perturbaciones (p_per = 0.2)",
    "EqRE": "mismo peso a los tipos de reinicio (p_rei1 = p_rei2 = p_rei_ca = p_rei_elite = 0.5)",
}


def iguales(prefijo, n):
    """Pesos iguales p_<prefijo>1..n (1/n con 4 decimales, como en el estudio original)."""
    return {f"{prefijo}{k}": round(1.0 / n, 4) for k in range(1, n + 1)}


def variantes():
    """Cambios de cada variante sobre la mejor configuración. Lo que no aparece queda como en la configuración."""
    return {
        "Base": {},
        "NoBL": {"p_bl": 0.0},
        "NoPT": {"p_pert": 0.0},
        "NoEL": {"eliteSize": 0, "p_rei_ca": 1.0, "p_rei_elite": 0.0},
        "NoRE": {"p_rei": 0.0},
        "AlPT": {"p_pert": 1.0},
        "EqVC": iguales("p_vmc", 5),
        "EqBL": iguales("p_bus", 6),
        "EqPT": iguales("p_per", 5),
        "EqRE": {"p_rei1": 0.5, "p_rei2": 0.5, "p_rei_ca": 0.5, "p_rei_elite": 0.5},
    }


def construir(cfg):
    """({variante: [(clave, valor)]}, {variante: [(clave, antes, después)]}): línea base con los cambios de cada variante."""
    pares = list(cfg["params"].items())                     # el orden de las claves es el de configurations.txt
    lineas, cambios = {}, {}
    for nombre, cambio in variantes().items():
        valores = dict(pares)
        cambios[nombre] = []
        for k, v in cambio.items():
            nuevo = str(v)
            if k not in valores:
                valores[k] = nuevo
                cambios[nombre].append((k, None, nuevo))
            elif float(valores[k]) != float(nuevo):
                cambios[nombre].append((k, valores[k], nuevo))
                valores[k] = nuevo
        lineas[nombre] = list(valores.items())
    return lineas, cambios


def etiqueta(nombre):
    return "MA-H" if nombre == "Base" else f"MA-H-{nombre}"


def hoja_ablacion(excel, ids, cfg_id):
    """Agrega la hoja 'Ablacion' al Excel generado por 01_run_configurations.py: una tabla por alfa (la rehace si ya existía)."""
    wb = openpyxl.load_workbook(excel)
    if "Ablacion" in wb.sheetnames:
        del wb["Ablacion"]
    nombre = lambda i, a: f"{i}_a{a:g}"[:31]
    alfas = sorted(a for a in (0.1, 0.3, 0.5) if all(nombre(i, a) in wb.sheetnames for i in ids))
    if not alfas:
        return False
    ws = wb.create_sheet("Ablacion", 1)
    ws["A1"] = f"Estudio de ablación sobre la configuración {cfg_id}, por alfa"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = ("GAP en %, contra la referencia efectiva de cada alfa (menor entre el BKS externo, si existe, y el mejor costo hallado en estas "
                "corridas). Δ = variante − MA-H. Solo cuentan las instancias con datos en todas las variantes; el set R solo se corre con alfa 0.1.")
    fila = 4
    for a in alfas:
        datos = {i: {r[0]: r for r in wb[nombre(i, a)].iter_rows(min_row=2, values_only=True) if r[6] is not None} for i in ids}
        comunes = sorted(set.intersection(*(set(d) for d in datos.values())))
        if not comunes:
            continue
        # columnas de las hojas <id>_a<alfa>: 7 Average Time, 8 Average Iter, 10 GAP prom (%), 11 GAP mín (%)
        res = {i: {"best": cc.media(datos[i][n][11] for n in comunes), "av": cc.media(datos[i][n][10] for n in comunes),
                   "t": cc.media(datos[i][n][7] for n in comunes), "it": cc.media(datos[i][n][8] for n in comunes)} for i in ids}
        ws.cell(row=fila, column=1, value=f"Alfa = {a:g}  ({len(comunes)} instancias)").font = Font(bold=True, size=12)
        cc.encabezado(ws, fila + 1, ["Algorithm", "Qué cambia", "Best GAP (%)", "Av. GAP (%)", "Av. Time (s)", "Iteration",
                                     "Δ Best GAP (pts)", "Δ Av. GAP (pts)", "Tiempo vs MA-H (x)"])
        base = res[ids[0]]
        for k, i in enumerate(ids, fila + 2):
            r = res[i]
            vals = [etiqueta(i), DESCRIPCION[i], r["best"], r["av"], r["t"], r["it"],
                    r["best"] - base["best"], r["av"] - base["av"], r["t"] / base["t"] if base["t"] else None]
            for col, v in enumerate(vals, 1):
                cc.poner(ws, k, col, v, "0.000" if isinstance(v, float) and col >= 3 else None, negrita=(i == ids[0]))
        fila += len(ids) + 4
    for k, t in enumerate(["Cómo leer esta hoja",
                           "Best GAP usa el mejor costo de las semillas de cada instancia; Av. GAP usa el costo medio. "
                           "Ambos son promedios simples entre instancias.",
                           "Δ positivo = la variante es peor que la configuración completa (el componente que se quitó o igualó aporta). "
                           "Δ negativo = la variante es mejor.",
                           "Las hojas <variante>_a<alfa> tienen el detalle por instancia y por semilla; 'Comparacion' tiene el ranking por alfa y "
                           "'Tabla_Sets' la tabla por set."]):
        ws.cell(row=fila + k, column=1, value=t).font = Font(bold=(k == 0))
    cc.anchos(ws, [14, 78, 14, 13, 13, 11, 16, 16, 18])
    tmp = Path(excel).with_name("." + Path(excel).name + ".tmp")
    wb.save(tmp)
    os.replace(tmp, excel)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None, help="ID de la configuración base (por defecto, la que más veces es la 1.a entre los alfa de configurations.xlsx)")
    ap.add_argument("--ranking", type=Path, default=cc.RESULTADOS / "configurations.xlsx", help="Excel de 01_run_configurations.py")
    ap.add_argument("--params", type=Path, default=cc.DATOS / "configurations.txt", help="archivo con las configuraciones")
    ap.add_argument("--salida", type=Path, default=cc.RESULTADOS / "params_ablation.txt")
    ap.add_argument("--solo-generar", action="store_true", help="solo genera params_ablation.txt, sin correr las variantes")
    ap.add_argument("--excel", type=Path, default=None, help="Excel de resultados (por defecto results/ablation.xlsx)")
    ap.add_argument("--semillas", type=int, default=10)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--muestra", type=int, default=None)
    ap.add_argument("--filtro", default=None)
    ap.add_argument("--iter-max", type=int, default=None)
    args = ap.parse_args()

    configs = cc.leer_configs(args.params)
    cfg, como = ca.elegir_config(args, configs)
    lineas, cambios = construir(cfg)

    texto = "".join(f"{nombre} " + " ".join(f"--{k} {v}" for k, v in pares) + "\n" for nombre, pares in lineas.items())
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(texto)
    print(f"[OK] {args.salida}  (base: configuración {cfg['id']}, {como})")
    for nombre, lista in cambios.items():
        print(f"  {nombre}: " + (", ".join(f"{k} {a if a is not None else '(nuevo)'}->{b}" for k, a, b in lista) or "(sin cambios)"))

    if args.solo_generar:
        return
    reducida = bool(args.muestra or args.filtro or args.iter_max is not None or args.semillas < 10)
    excel = args.excel or cc.RESULTADOS / ("ablation_test.xlsx" if reducida else "ablation.xlsx")
    cmd = [sys.executable, "-B", str(Path(__file__).resolve().parent / "01_run_configurations.py"),
           "--params", str(args.salida), "--salida", str(excel), "--semillas", str(args.semillas)]
    for opcion, valor in (("--workers", args.workers), ("--muestra", args.muestra), ("--filtro", args.filtro), ("--iter-max", args.iter_max)):
        if valor is not None:
            cmd += [opcion, str(valor)]
    print(f"\n[INFO] corriendo las variantes -> {excel.name}")
    codigo = subprocess.run(cmd).returncode
    if codigo == 0:
        ok = hoja_ablacion(excel, list(lineas), cfg["id"])
        print(f"[OK] hoja 'Ablacion' {'agregada a' if ok else 'NO se pudo agregar a'} {excel.name}")
    sys.exit(codigo)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Genera las tablas de resultados del artículo a partir de los Excel de results/ -> results/tables/*.csv

Las tablas cuyos datos no estén en results/ se omiten con un aviso (las de MA necesitan results/ma/, ver el README).
"""
import argparse
import csv

from engine.analysis import ABLACION, ALFAS, PRIMITIVAS, TAMANOS_A, Datos, cc, holm, p_wilcoxon, resumen

SALIDA = cc.RESULTADOS / "tables"
METRICAS = ["gap_avg (%)", "gap_best (%)", "time (s)", "#BKS"]


def fmt(r):
    return ["" if r[0] is None else f"{x:.2f}" for x in r[:3]] + ["" if r[3] is None else r[3]]


def fmt_p(p):
    return "" if p is None else ("<0.001" if p < 0.001 else f"{p:.3f}")


def guardar(nombre, cabecera, filas):
    SALIDA.mkdir(parents=True, exist_ok=True)
    with open(SALIDA / f"{nombre}.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cabecera)
        w.writerows(filas)
    print(f"[OK] results/{SALIDA.name}/{nombre}.csv")


def cabecera(fijas, algoritmos):
    return fijas + [f"{a} {m}" for a in algoritmos for m in METRICAS]


def filas_p(control, otros, vacias):
    """Dos filas: p de Wilcoxon (gap_avg y gap_best) de cada algoritmo contra el control, y su ajuste de Holm por métrica."""
    ps = [[p_wilcoxon(control, o, k) for o in otros] for k in (0, 1)]
    aj = [holm(p) for p in ps]
    return [[t] + [""] * (vacias - 1 + 4) + [x for j in range(len(otros)) for x in (fmt_p(q[0][j]), fmt_p(q[1][j]), "", "")]
            for t, q in (("Wilcoxon signed-rank", ps), ("Holm-adjusted", aj))]


def tabla_configuraciones(d):
    claves = [k for k in d.params[0]["params"] if k != "init"]
    guardar("table_04_configurations", ["parameter"] + [d.nombres[c["id"]] for c in d.params],
            [["id"] + [c["id"] for c in d.params]] + [[k] + [c["params"][k] for c in d.params] for k in claves])


def tabla_por_alfa(d, nombre, algoritmos):
    """algoritmos: [(etiqueta, fuente, config)]"""
    cab = ["algorithm"] + [f"{g} {m}" for g in [f"alpha={a:g}" for a in ALFAS] + ["overall"] for m in METRICAS]
    guardar(nombre, cab, [[e] + [x for a in ALFAS + [None] for x in fmt(resumen(d.filas(f, c, a)))] for e, f, c in algoritmos])


def tabla_sets(d, nombre, algoritmos):
    """Sets E, P y R: una fila por alfa y set, total y tests."""
    sel = lambda i: i[0] != "A"
    filas = []
    for a in ALFAS:
        for s in "EPR":
            r = [resumen(d.filas(f, c, a, lambda i: i[0] == s)) for _, f, c in algoritmos]
            if r[0][0] is not None:
                filas.append([a, s] + [x for q in r for x in fmt(q)])
    todo = [d.filas(f, c, None, sel) for _, f, c in algoritmos]
    if not todo[0]:
        return
    filas.append(["Overall", ""] + [x for q in todo for x in fmt(resumen(q))])
    guardar(nombre, cabecera(["alpha", "set"], [e for e, _, _ in algoritmos]), filas + filas_p(todo[0], todo[1:], 2))


def tabla_set_a(d, nombre, algoritmos):
    sel = lambda i: i[0] == "A"
    filas = [[a] + [x for _, f, c in algoritmos for x in fmt(resumen(d.filas(f, c, a, sel)))] for a in ALFAS]
    todo = [d.filas(f, c, None, sel) for _, f, c in algoritmos]
    filas.append(["Overall"] + [x for q in todo for x in fmt(resumen(q))])
    guardar(nombre, cabecera(["alpha"], [e for e, _, _ in algoritmos]), filas + filas_p(todo[0], todo[1:], 1))


def tabla_tamanos(d, nombre, algoritmos, con_sets=False):
    """Detalle por tamaño del Set A (y, si con_sets, los sets E, P y R)."""
    filas = []
    for a in ALFAS:
        grupos = [(f"Set {s}", lambda i, s=s: i[0] == s) for s in "EPR"] if con_sets else []
        grupos += [(f"A{t}", lambda i, t=t: i.startswith(f"A{t}-")) for t in TAMANOS_A]
        grupos.append(("Average (Set A)", lambda i: i[0] == "A"))
        for g, sel in grupos:
            r = [resumen(d.filas(f, c, a, sel)) for _, f, c in algoritmos]
            if r[0][0] is not None:
                filas.append([a, g] + [x for q in r for x in fmt(q)])
    sel = (lambda i: True) if con_sets else (lambda i: i[0] == "A")
    filas.append(["Overall", ""] + [x for _, f, c in algoritmos for x in fmt(resumen(d.filas(f, c, None, sel)))])
    guardar(nombre, cabecera(["alpha", "instances"], [e for e, _, _ in algoritmos]), filas)


def tabla_ablacion(d):
    todo = {n: d.filas("ablation", c) for n, c in ABLACION.items()}
    otros = list(ABLACION)[1:]
    ps = [[p_wilcoxon(todo["AGM"], todo[n], k) for n in otros] for k in (0, 1)]
    aj = [holm(p) for p in ps]
    filas = [["AGM"] + fmt(resumen(todo["AGM"])) + [""] * 4]
    for j, n in enumerate(otros):
        filas.append([n] + fmt(resumen(todo[n])) + [fmt_p(x[j]) for x in ps + aj])
    guardar("table_10_ablation", ["algorithm"] + METRICAS + ["Wilcoxon p gap_avg", "Wilcoxon p gap_best", "Holm p gap_avg", "Holm p gap_best"], filas)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agm", default=None, help="ID de la configuración que se reporta como AGM (por defecto, la elegida por el ranking; en el artículo, 3089)")
    ap.add_argument("--test", action="store_true", help="usar los *_test.xlsx de una corrida reducida")
    args = ap.parse_args()
    global SALIDA
    if args.test:
        SALIDA = cc.RESULTADOS / "tables_test"
    d = Datos(args.test, args.agm)
    print(f"[INFO] AGM = configuración {d.agm} ({d.nombres[d.agm]})")
    agm = ("AGM", "configurations", d.agm)
    confs = [(d.nombres[i], "configurations", i) for i in d.ids]

    tabla_configuraciones(d)
    tabla_por_alfa(d, "table_05_best_configurations", confs)
    tabla_tamanos(d, "table_A11_A12_configurations_by_size", confs, con_sets=True)
    if "primitives" in d.fuentes:
        prim = [agm] + [(p, "primitives", p) for p in PRIMITIVAS]
        tabla_sets(d, "table_06_primitives_sets_EPR", prim)
        tabla_set_a(d, "table_07_primitives_set_A", prim)
        tabla_tamanos(d, "table_A13_primitives_by_size", prim)
    if "ma" in d.fuentes:
        ma = [agm, ("MA", "ma", "MA")]
        tabla_set_a(d, "table_09_MA_set_A", ma)
        tabla_tamanos(d, "table_A14_MA_by_size", ma)
    if "ablation" in d.fuentes:
        tabla_ablacion(d)
        tabla_por_alfa(d, "table_A15_ablation_by_alpha", [(n, "ablation", c) for n, c in ABLACION.items()])


if __name__ == "__main__":
    main()

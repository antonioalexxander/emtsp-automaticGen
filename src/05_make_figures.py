#!/usr/bin/env python3
"""Genera las figuras de resultados (5, 6 y 7) a partir de los Excel de results/ -> results/figures/*.pdf y *.png"""
import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, NullFormatter, NullLocator

from engine.analysis import ABLACION, ALFAS, TAMANOS_A, Datos, cc, holm, p_wilcoxon, resumen

SALIDA = cc.RESULTADOS / "figures"
TINTA, TINTA2, REJILLA = "#191919", "#666666", "#e4e4e4"
# Color y marcador fijos por algoritmo (el marcador distingue las series sin depender del color)
ESTILO = {"AGM": ("#257de0", "o"), "GRASP": ("#f47230", "s"), "VNS": ("#00b894", "^"), "ILS": ("#f2a600", "D"),
          "SA": ("#6a4ce2", "v"), "MA": ("#f47230", "s")}
PEOR, MEJOR, IGUAL = "#c93434", "#008a17", "#8a8a8a"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": TINTA2, "axes.labelcolor": TINTA, "text.color": TINTA,
                     "xtick.color": TINTA2, "ytick.color": TINTA2, "pdf.fonttype": 42,
                     "axes.spines.top": False, "axes.spines.right": False})


def guardar(fig, nombre):
    SALIDA.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(SALIDA / f"{nombre}.{ext}", dpi=200, bbox_inches="tight", metadata={"CreationDate": None} if ext == "pdf" else None)
    plt.close(fig)
    print(f"[OK] results/{SALIDA.name}/{nombre}.pdf y .png")


def por_tamano(d, nombre, algoritmos):
    """Fila superior: gap_avg medio por tamaño y rango mín-máx entre instancias. Fila inferior: tiempo medio por corrida."""
    fig, ejes = plt.subplots(2, 3, figsize=(10, 5.2), sharex=True, sharey="row")
    for k, a in enumerate(ALFAS):
        arriba, abajo = ejes[0][k], ejes[1][k]
        for e, fuente, cfg in algoritmos:
            color, marca = ESTILO[e]
            xs, medio, bajo, alto, tiempo = [], [], [], [], []
            for x, t in enumerate(TAMANOS_A):
                v = list(d.filas(fuente, cfg, a, lambda i: i.startswith(f"A{t}-")).values())
                if v:
                    g = [max(q[0], 0.0) for q in v]
                    xs.append(x); medio.append(cc.media(g)); bajo.append(min(g)); alto.append(max(g)); tiempo.append(cc.media(q[2] for q in v))
            z = 5 if e == "AGM" else 3
            arriba.fill_between(xs, bajo, alto, color=color, alpha=0.12, linewidth=0)
            arriba.plot(xs, medio, color=color, marker=marca, ms=4, lw=1.6, label=e, zorder=z)
            abajo.plot(xs, tiempo, color=color, marker=marca, ms=4, lw=1.6, zorder=z)
        arriba.set_title(f"α = {a:g}", fontsize=10)
        abajo.set_xlabel("Customers")
        abajo.set_xticks(range(len(TAMANOS_A)), TAMANOS_A, rotation=60)
    ejes[0][0].set_yscale("symlog", linthresh=0.1, linscale=0.5)
    ejes[0][0].set_yticks([0, 0.1, 1, 10])
    ejes[0][0].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ejes[0][0].yaxis.set_minor_locator(NullLocator())
    ejes[0][0].set_ylim(bottom=0)
    ejes[1][0].set_yscale("log")
    ejes[0][0].set_ylabel("gap$_{avg}$ (%)")
    ejes[1][0].set_ylabel("Computing time (s)")
    for eje in ejes.flat:
        eje.grid(axis="y", color=REJILLA, lw=0.6)
        eje.set_axisbelow(True)
    marcas, etiquetas = ejes[0][0].get_legend_handles_labels()
    fig.legend(marcas, etiquetas, loc="lower center", ncol=len(etiquetas), frameon=False, bbox_to_anchor=(0.5, -0.05))
    fig.tight_layout()
    guardar(fig, nombre)


def ablacion(d):
    todo = {n: d.filas("ablation", c) for n, c in ABLACION.items()}
    otros = list(ABLACION)[1:]
    r = {n: resumen(v) for n, v in todo.items()}
    aj = [dict(zip(otros, holm([p_wilcoxon(todo["AGM"], todo[n], k) for n in otros]))) for k in (0, 1)]

    def color(n):
        if n == "AGM":
            return ESTILO["AGM"][0]
        signif = [aj[k][n] is not None and aj[k][n] < 0.05 for k in (0, 1)]
        if any(signif[k] and r[n][k] > r["AGM"][k] for k in (0, 1)):
            return PEOR
        if signif[1] or signif[0]:
            return MEJOR
        return IGUAL

    fig, eje = plt.subplots(figsize=(7, 3.8))
    nombres = list(ABLACION)[::-1]
    eje.barh(nombres, [r[n][0] for n in nombres], color=[color(n) for n in nombres], height=0.62)
    eje.set_xscale("log")
    eje.set_xlim(0.1, max(40, 3 * max(x[0] for x in r.values())))
    eje.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    eje.xaxis.set_minor_formatter(NullFormatter())
    for n in nombres:
        eje.annotate(f"{r[n][0]:.2f}", (max(r[n][0], 0.1), n), xytext=(4, 0), textcoords="offset points", va="center", fontsize=8)
    eje.set_xlabel("gap$_{avg}$ over all instances (%)")
    eje.tick_params(axis="y", length=0)
    usados = {color(n) for n in nombres}
    leyenda = [(PEOR, "Significantly worse than AGM"), (MEJOR, "Significantly better gap$_{best}$"), (IGUAL, "No significant difference")]
    eje.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c, label=t) for c, t in leyenda if c in usados], frameon=False,
               fontsize=8, loc="upper center", bbox_to_anchor=(0.45, -0.17), ncol=3)
    guardar(fig, "figure_07_ablation")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--agm", default=None, help="ID de la configuración que se reporta como AGM (por defecto, la elegida por el ranking; en el artículo, 3089)")
    ap.add_argument("--test", action="store_true", help="usar los *_test.xlsx de una corrida reducida")
    args = ap.parse_args()
    global SALIDA
    if args.test:
        SALIDA = cc.RESULTADOS / "figures_test"
    d = Datos(args.test, args.agm)
    agm = ("AGM", "configurations", d.agm)
    if "primitives" in d.fuentes:
        por_tamano(d, "figure_05_primitives_by_size", [agm] + [(p, "primitives", p) for p in ("GRASP", "VNS", "ILS", "SA")])
    if "ma" in d.fuentes:
        por_tamano(d, "figure_06_MA_by_size", [agm, ("MA", "ma", "MA")])
    if "ablation" in d.fuentes:
        ablacion(d)


if __name__ == "__main__":
    main()

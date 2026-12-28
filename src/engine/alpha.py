"""Corre un archivo de configuraciones con alfa = 0.1, 0.3 y 0.5 (el set R solo con 0.1) y guarda un Excel comparativo."""
import argparse
import math
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from engine import runs as cc                                # motor compartido: corridas, reanudación, estilos

ALFAS_POR_DEFECTO = [0.1, 0.3, 0.5]

# Óptimos del paper (Cacchiani et al., 2023, International Transactions in Operational Research 30, tabla 6, columna WB&B).
# Solo las instancias E y P del set 1; el set 2 (R) no indica el alfa y coincide con nuestro BKS de alfa = 0.1.
PAPER = {
    "E-n16": {0.1: 28989, 0.3: 41660, 0.5: 53900},
    "E-n21": {0.1: 44919, 0.3: 65202, 0.5: 85134},
    "E-n22": {0.1: 3491300, 0.3: 4814300, 0.5: 6137300},
    "E-n23": {0.1: 1728187, 0.3: 2799765, 0.5: 3809551},
    "E-n26": {0.1: 64095, 0.3: 89742, 0.5: 114925},
    "P-n16": {0.1: 22013, 0.3: 30447, 0.5: 38483},
    "P-n19": {0.1: 29874, 0.3: 41220, 0.5: 52566},
    "P-n20": {0.1: 32670, 0.3: 44923, 0.5: 56889},
    "P-n21": {0.1: 31815, 0.3: 43664, 0.5: 55287},
    "P-n23": {0.1: 33854, 0.3: 47227, 0.5: 59968},
}


# ----------------------------------------------------------------------------- entradas
def elegir_configs(args, configs):
    """Todas las configuraciones de configurations.txt, o solo las indicadas con --config."""
    ids = [c["id"] for c in configs]
    if not args.config:
        return configs
    faltan = [x for x in args.config if x not in ids]
    if faltan:
        sys.exit(f"[ERROR] no están en {args.params.name}: {', '.join(faltan)} (hay: {', '.join(ids)})")
    return [c for c in configs if c["id"] in args.config]


def _rankings_alfa(ruta):
    """{alfa: [(config, posición)]} de las tablas de ranking por GAP promedio de la hoja Comparacion de configurations.xlsx,
    y {alfa: n instancias}."""
    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    filas = list(wb["Comparacion"].iter_rows(values_only=True)) if "Comparacion" in wb.sheetnames else []
    wb.close()
    rank, n_inst = {}, {}
    for k, f in enumerate(filas[:-2]):
        t = str(f[0]) if f and f[0] else ""
        m = re.match(r"Alfa ([\d.]+) .*ranking.*?(\d+) instancias", t)
        if m and filas[k + 1] and filas[k + 1][0] == "Pos":
            alfa, tabla = float(m.group(1)), []
            for g in filas[k + 2:]:
                if not g or not isinstance(g[0], (int, float)) or g[1] is None:
                    break
                tabla.append((str(g[1]), int(g[0])))
            rank[alfa], n_inst[alfa] = tabla, int(m.group(2))
    return rank, n_inst


def _ranking_alfa(ruta):
    """(config, n instancias, texto): la configuración que más veces es la 1.a del ranking entre los alfa de configurations.xlsx.
    Desempate: menor suma de posiciones en los rankings; luego, el orden del archivo."""
    rank, n_inst = _rankings_alfa(ruta)
    if not rank:
        return None
    primeras = [t[0][0] for t in rank.values() if t]
    pos = {}
    for tabla in rank.values():
        for cfg, p in tabla:
            pos.setdefault(cfg, []).append(p)
    cand = sorted(pos, key=lambda c: (-primeras.count(c), sum(pos[c]), list(pos).index(c)))
    elegido = cand[0]
    gano = [f"{a:g}" for a, t in sorted(rank.items()) if t and t[0][0] == elegido]
    texto = (f"la 1.a del ranking en {len(gano)} de {len(rank)} alfa ({', '.join(gano) if gano else 'ninguno; desempate por posición'})")
    return elegido, min(n_inst.values()), texto


def elegir_config(args, configs):
    """Configuración base de primitivas y ablación: --config ID o, por defecto, la que más veces es la 1.a del ranking
    entre los alfa de results/configurations.xlsx. Devuelve (configuración, texto que explica la elección)."""
    ids = [c["id"] for c in configs]
    if args.config:
        elegido, texto = args.config, "indicada con --config"
    else:
        if not args.ranking.exists():
            sys.exit(f"[ERROR] no existe {args.ranking}: corre antes 01_run_configurations.py o usa --config ID")
        r = _ranking_alfa(args.ranking)
        if r is None:
            sys.exit(f"[ERROR] no encontré el ranking en {args.ranking.name}: usa --config ID")
        elegido, texto = r[0], r[2]
    if elegido not in ids:
        sys.exit(f"[ERROR] la configuración {elegido} no está en {args.params.name} (hay: {', '.join(ids)})")
    return configs[ids.index(elegido)], texto


def aplica(inst, alfa):
    """El set R se corre solo con alfa = 0.1; los demás sets, con todos los alfa."""
    return inst[0] != "R" or abs(alfa - 0.1) < 1e-9


def pid(cfg_id, alfa):
    return f"{cfg_id}@{alfa:g}"


def pseudo(cfg, alfa):
    """Una 'configuración' por (configuración, alfa): así se reutiliza el motor de runs.py (clave = config@alfa)."""
    a = f"{alfa:g}"
    return {"id": pid(cfg["id"], alfa), "linea": cfg["linea"], "texto": cfg["texto"] + f" @alpha={a}",
            "params": cfg["params"], "alpha": a, "alfa": alfa, "base": cfg["id"]}


def referencias(bks, instancias, alfa):
    """Referencia externa por instancia: bks.csv (solo alfa 0.1) y/o óptimo del paper. None si no hay."""
    ext, fuente = {}, {}
    for i in instancias:
        cand = []
        if abs(alfa - 0.1) < 1e-9:
            cand.append((bks[i], "bks.csv"))
        p = PAPER.get(i, {}).get(round(alfa, 3))
        if p is not None:
            cand.append((float(p), "Paper"))
        if cand:
            v, f = min(cand)
            ext[i], fuente[i] = v, f
        else:
            ext[i], fuente[i] = None, "-"
    return ext, fuente


# ----------------------------------------------------------------------------- resumen
def grupos_de(instancias):
    g = {f"Familia {f}": [i for i in instancias if i[0] == f] for f in cc.FAMILIAS}
    g.update({f"Tam {e}": [i for i in instancias if cc.grupo_tamano(cc.tamano(i)) == e] for _, e in cc.TAMANOS})
    return {k: v for k, v in g.items() if v}


def analizar(args, pcs, instancias, bks, hechos):
    """Por alfa: agregados de todas las configuraciones, referencias y una fila de resumen por configuración."""
    out = {}
    for alfa in args.alfas:
        pa = [pc for pc in pcs if pc["alfa"] == alfa]
        inst_a = [i for i in instancias if aplica(i, alfa)]
        if not pa or not inst_a:
            continue
        ids = {pc["id"] for pc in pa}
        h = {k: v for k, v in hechos.items() if k[0] in ids}
        ext, fuente = referencias(bks, inst_a, alfa)
        ref = {i: (ext[i] if ext[i] is not None else math.inf) for i in inst_a}
        est, ref_ef, _, comunes = cc.agregar(h, pa, inst_a, ref)      # comunes: instancias con datos de todas las configs
        if not comunes:
            continue
        gr = grupos_de(comunes)
        con_ext = [i for i in comunes if ext[i] is not None]
        rank = {i: cc.rangos([est[(pc["id"], i)]["avg"] for pc in pa]) for i in comunes}
        filas = []
        for k, pc in enumerate(pa):
            e = {i: est[(pc["id"], i)] for i in comunes}
            filas.append({
                "pc": pc, "id": pc["base"],
                "gap": cc.media(x["gap"] for x in e.values()), "gapmin": cc.media(x["gapmin"] for x in e.values()),
                "t": cc.media(x["t"] for x in e.values()), "it": cc.media(x["it"] for x in e.values()),
                "rank": cc.media(rank[i][k] for i in comunes),
                "vict": sum(1 for i in comunes if e[i]["avg"] <= min(est[(q["id"], i)]["avg"] for q in pa) + 1e-9),
                "n_ext": len(con_ext),
                "igual": sum(1 for i in con_ext if e[i]["min"] <= ext[i] + cc.TOL),
                "mejora": sum(1 for i in con_ext if e[i]["min"] < ext[i] - cc.TOL),
                "gap_g": {g: cc.media(e[i]["gap"] for i in v) for g, v in gr.items()},
            })
        filas.sort(key=lambda f: f["gap"])
        out[alfa] = {"pa": pa, "inst": inst_a, "est": est, "ext": ext, "fuente": fuente, "ref_ef": ref_ef,
                     "comunes": comunes, "grupos": gr, "filas": filas}
    return out


# ----------------------------------------------------------------------------- hojas
def hoja_comparacion(wb, args, cfgs, an, n_inst, fallos):
    ws = wb.active
    ws.title = "Comparacion"
    ws["A1"] = "Todas las configuraciones con distintos alfa"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = (f"Generado {datetime.now():%Y-%m-%d %H:%M} | {len(cfgs)} configuraciones ({', '.join(c['id'] for c in cfgs)}) | "
                f"{n_inst} instancias (set R solo con alfa 0.1) | {args.semillas} semillas (desde {args.semilla_inicial}) | "
                f"iterMax {args.iter_max if args.iter_max else 'del solver'} | corridas con fallo: {len(fallos)}")
    alfas = sorted(an)
    base = alfas[0]
    todos = sorted({i for a in an.values() for i in a["comunes"]}, key=lambda n: (n[0], cc.tamano(n), n))
    gt = grupos_de(todos)
    grupos = list(gt)

    fila = 4
    ws.cell(row=fila, column=1, value="Mejor configuración por alfa (menor GAP promedio)").font = Font(bold=True, size=12)
    cc.encabezado(ws, fila + 1, ["Alfa", "Mejor config", "GAP prom (%)", "Tiempo medio (s)", "2.a config", "GAP prom 2.a (%)", "Instancias"])
    for k, a in enumerate(alfas):
        f = an[a]["filas"]
        vals = [a, f[0]["id"], f[0]["gap"], f[0]["t"], f[1]["id"] if len(f) > 1 else None,
                f[1]["gap"] if len(f) > 1 else None, len(an[a]["comunes"])]
        for col, v in enumerate(vals, 1):
            cc.poner(ws, fila + 2 + k, col, v, "0.000" if isinstance(v, float) and col > 1 else None,
                     relleno=cc.VERDE if col == 2 else None)
    fila += len(alfas) + 4

    cab = ["Pos", "Config", "GAP prom (%)", "GAP mín (%)", "Rango medio", "Victorias", "Tiempo medio (s)", "Iter medias",
           "Instancias", "Con ref. externa", "Igualan ref.", "Mejoran ref."] + [f"GAP {g} (%)" for g in grupos]
    for a in alfas:
        r = an[a]
        ws.cell(row=fila, column=1, value=f"Alfa {a:g} (w = {a:g}·D): ranking por GAP promedio, {len(r['comunes'])} instancias").font = Font(bold=True, size=12)
        cc.encabezado(ws, fila + 1, cab)
        for k, f in enumerate(r["filas"], 1):
            vals = [k, f["id"], f["gap"], f["gapmin"], f["rank"], f["vict"], f["t"], f["it"], len(r["comunes"]),
                    f["n_ext"], f["igual"], f["mejora"]] + [f["gap_g"].get(g) for g in grupos]
            for col, v in enumerate(vals, 1):
                cc.poner(ws, fila + 1 + k, col, v, "0.000" if isinstance(v, float) and col > 2 else None,
                         relleno=cc.VERDE if k == 1 and col == 2 else None)
        fila += len(r["filas"]) + 4

    if len(alfas) > 1:
        ws.cell(row=fila, column=1, value=f"Costo medio relativo a alfa = {base:g} (promedio de cocientes por instancia; 1 = igual)").font = Font(bold=True, size=12)
        cc.encabezado(ws, fila + 1, ["Config", "Alfa", "Global"] + grupos)
        r0 = fila + 2
        for c in cfgs:
            for a in alfas[1:]:
                celdas = [c["id"], a]
                for g in [None] + grupos:
                    cocientes = []
                    for i in an[a]["comunes"]:
                        if g is not None and i not in gt[g]:
                            continue
                        eb, ea = an[base]["est"].get((pid(c["id"], base), i)), an[a]["est"].get((pid(c["id"], a), i))
                        if eb and ea and eb["avg"] > 0:
                            cocientes.append(ea["avg"] / eb["avg"])
                    celdas.append(cc.media(cocientes) if cocientes else None)
                for col, v in enumerate(celdas, 1):
                    cc.poner(ws, r0, col, v, "0.000" if isinstance(v, float) and col > 2 else None)
                r0 += 1
        fila = r0 + 2

    notas = ["Cómo leer esta hoja",
             "w = alfa·D es el peso del vehículo vacío (curb weight); D es la demanda total. El costo de una ruta es la suma de dist·(w + carga).",
             "Diseño: sets A, E y P con alfa 0.1, 0.3 y 0.5; set R solo con alfa 0.1. Cada tabla de ranking usa solo las instancias con datos de todas las configuraciones.",
             "GAP = (costo / referencia efectiva - 1)·100. Referencia efectiva = la menor entre la externa y el mejor costo hallado entre todas las configuraciones y semillas de ese alfa.",
             "Referencia externa: alfa 0.1 -> bks.csv; otros alfa -> óptimo del paper (solo instancias E y P del set 1). "
             "Para alfa distinto de 0.1 en el resto de las instancias NO hay BKS: el GAP se mide contra el mejor hallado, "
             "así que indica diferencia entre configuraciones y semillas, no qué tan cerca se está del óptimo.",
             "Por eso los GAP de distintos alfa no son comparables como calidad absoluta; sí lo son el ranking dentro de cada alfa, el tiempo y la tabla de costo relativo.",
             "GAP prom usa el costo medio de las semillas de cada instancia; GAP mín usa el mejor de las semillas. Rango medio: posición promedio (1 = mejor) por instancia. "
             "Victorias: instancias en que la configuración tiene el menor costo promedio (empates cuentan para todas).",
             "Igualan / mejoran ref.: instancias (con referencia externa) en que el mínimo de las semillas es <= / < esa referencia.",
             "Grupos de tamaño según el número del nombre (A75-5 -> 75, E-n51 -> 51, R15-0 -> 15).",
             "Hojas <id>_a<alfa>: detalle por instancia y por semilla de cada configuración. Hoja Paper: comparación con los óptimos publicados (E y P)."]
    for k, t in enumerate(notas):
        ws.cell(row=fila + k, column=1, value=t).font = Font(bold=(k == 0))
    cc.anchos(ws, [14, 14, 15, 14, 17, 13, 16, 13, 12, 15, 13, 13] + [15] * len(grupos))
    ws.freeze_panes = "A4"


def bloques_sets(cfgs, an):
    """Datos de Tabla_Sets: (por set, resumen). Cada bloque es (alfa, set, n, [(hits, gap, gapmin, t) por configuración]);
    `por set` va por alfa y set (E, P, R, A); `resumen` es un único bloque 'Todas' que mezcla los alfa: cada pareja
    (instancia, alfa) cuenta como una instancia (795 con el diseño completo)."""
    def bloque(alfa, etiqueta, pares):
        por_col = []
        for c in cfgs:
            e, hits = [], 0
            for a, i in pares:
                r, x = an[a], an[a]["est"][(pid(c["id"], a), i)]
                ref_hit = r["ext"][i] if r["ext"][i] is not None else r["ref_ef"][i]
                hits += x["min"] <= ref_hit + cc.TOL
                e.append(x)
            por_col.append((hits, cc.media(x["gap"] for x in e), cc.media(x["gapmin"] for x in e), cc.media(x["t"] for x in e)))
        return (alfa, etiqueta, len(pares), por_col)
    por_set = [bloque(a, fam, [(a, i) for i in an[a]["comunes"] if i[0] == fam])
               for a in sorted(an) for fam in ("E", "P", "R", "A") if any(i[0] == fam for i in an[a]["comunes"])]
    resumen = [bloque("Todos", "Todas", [(a, i) for a in sorted(an) for i in an[a]["comunes"]])]
    return por_set, resumen


METRICAS_SETS = [("Hits BKS", "0", max), ("GAP prom (%)", "0.000", min), ("GAP mín (%)", "0.000", min), ("Tiempo prom (s)", "0.000", min)]


def hoja_sets(wb, cfgs, an):
    """Para reportar: UNA tabla; filas = alfa x set x métrica (y al final un resumen 'Todas'); columnas = configuraciones."""
    ws = wb.create_sheet("Tabla_Sets")
    ws["A1"] = "Promedios por alfa y set (E, P, R, A), una columna por configuración"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = ("Hits BKS = número de instancias del set (n) en que el mejor costo de las semillas es igual o mejor que el BKS. "
                "BKS = bks.csv con alfa 0.1; óptimo del paper en E y P; para los demás casos no existe BKS y se usa el mejor costo "
                "hallado entre las configuraciones. GAP prom usa el costo medio de las semillas y GAP mín el mejor; el GAP se mide contra "
                "la menor entre esa referencia y el mejor costo hallado. Todos son promedios simples entre las instancias del set. "
                "Verde = mejor valor de la fila (si no hay empate total). Set R solo con alfa 0.1. "
                "Las filas 'Todas' del final mezclan los alfa: cada pareja (instancia, alfa) cuenta como una instancia (n = 795 con el diseño completo).")
    ws["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=4 + len(cfgs))
    ws.row_dimensions[2].height = 92
    cc.encabezado(ws, 4, ["Alfa", "Set", "n", "Métrica"] + [c["id"] for c in cfgs])
    centro = Alignment(horizontal="center", vertical="center")
    por_set, resumen = bloques_sets(cfgs, an)
    fila = 5
    for seccion in (por_set, resumen):
        inicio, alfa_ant = fila, None
        for a, etiqueta, n, por_col in seccion + [(None, None, None, None)]:
            if alfa_ant is not None and a != alfa_ant and fila > inicio:       # alfa una sola vez por bloque contiguo
                ws.merge_cells(start_row=inicio, start_column=1, end_row=fila - 1, end_column=1)
                ws.cell(row=inicio, column=1).alignment = centro
                inicio = fila
            if a is None:
                break
            alfa_ant = a
            for q, (nombre, fmt, mejor) in enumerate(METRICAS_SETS):
                vals = [m[q] for m in por_col]
                tope, destacar = mejor(vals), max(vals) - min(vals) > 1e-9
                cc.poner(ws, fila, 1, a, "0.0", negrita=True)
                cc.poner(ws, fila, 2, etiqueta, negrita=True)
                cc.poner(ws, fila, 3, n)
                cc.poner(ws, fila, 4, nombre)
                for j, v in enumerate(vals):
                    cc.poner(ws, fila, 5 + j, v, fmt, relleno=cc.VERDE if (destacar and abs(v - tope) <= 1e-9) else None)
                fila += 1
            for col in (2, 3):                                 # set y n una sola vez por bloque de 4 filas
                ws.merge_cells(start_row=fila - 4, start_column=col, end_row=fila - 1, end_column=col)
                ws.cell(row=fila - 4, column=col).alignment = centro
    cc.anchos(ws, [8, 7, 7, 17] + [13] * len(cfgs))
    ws.freeze_panes = "E5"


def hoja_alfa(wb, pc, r, hechos, semillas):
    ws = wb.create_sheet(f"{pc['base']}_a{pc['alpha']}"[:31])
    instancias = r["inst"]
    fijas = ["Instance", "Grupo", "Tamaño", "Ref. externa", "Fuente ref.", "Ref. efectiva", "Average Cost", "Average Time (s)",
             "Average Iter", "Minimum Cost", "GAP prom (%)", "GAP mín (%)", "Semillas OK"]
    cc.encabezado(ws, 1, fijas + [f"Costo sem {s}" for s in semillas] + [f"Tiempo sem {s} (s)" for s in semillas])
    for k, i in enumerate(instancias, 2):
        e = r["est"].get((pc["id"], i))
        ref_ef = r["ref_ef"][i]
        vals = [i, i[0], cc.tamano(i), r["ext"][i], r["fuente"][i], None if math.isinf(ref_ef) else ref_ef]
        vals += [e["avg"], e["t"], e["it"], e["min"], e["gap"], e["gapmin"], e["n"]] if e else [None] * 7
        vals += [hechos[(pc["id"], i, s)][0] if (pc["id"], i, s) in hechos else None for s in semillas]
        vals += [hechos[(pc["id"], i, s)][1] if (pc["id"], i, s) in hechos else None for s in semillas]
        for col, v in enumerate(vals, 1):
            fmt = "0.000" if col in (11, 12) else ("0.00" if col in (7, 8, 9) or col > len(fijas) + len(semillas) else None)
            cc.poner(ws, k, col, v, fmt)
    cc.anchos(ws, [14, 8, 9, 14, 11, 14, 14, 16, 13, 14, 13, 12, 12] + [14] * (2 * len(semillas)))
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(fijas) + 2 * len(semillas))}{len(instancias) + 1}"


def hoja_paper(wb, an, cfgs, instancias):
    filas = [(i, a) for i in instancias if i in PAPER for a in sorted(an) if round(a, 3) in PAPER[i] and i in an[a]["inst"]
             and any((pid(c["id"], a), i) in an[a]["est"] for c in cfgs)]
    if not filas:
        return
    ws = wb.create_sheet("Paper")
    ws["A1"] = ("Óptimos publicados (Cacchiani et al., 2023, tabla 6, WB&B) frente a nuestros resultados. "
                "Instancias E y P del set 1, w = alfa·D. Cada columna 'Mín' es el mejor costo de las semillas de esa configuración.")
    ws["A1"].font = Font(bold=True)
    n = len(cfgs)
    cc.encabezado(ws, 3, ["Instance", "Alfa", "Óptimo paper"] + [f"Mín {c['id']}" for c in cfgs] +
                  ["Mejor mínimo", "GAP mejor vs paper (%)", "Configs que igualan"])
    por_cfg = {(c["id"], a): [] for c in cfgs for a in an}
    for k, (i, a) in enumerate(filas, 4):
        p = float(PAPER[i][round(a, 3)])
        mins = {}
        for c in cfgs:
            e = an[a]["est"].get((pid(c["id"], a), i))
            mins[c["id"]] = e
            if e:
                por_cfg[(c["id"], a)].append((e["min"], e["avg"], p))
        validos = [e["min"] for e in mins.values() if e]
        mejor = min(validos)
        iguala = [c["id"] for c in cfgs if mins[c["id"]] and mins[c["id"]]["min"] <= p + cc.TOL]
        vals = [i, a, p] + [mins[c["id"]]["min"] if mins[c["id"]] else None for c in cfgs] + \
               [mejor, (mejor / p - 1) * 100, f"{len(iguala)} de {n}" + (f" ({', '.join(iguala)})" if iguala else "")]
        for col, v in enumerate(vals, 1):
            ok = isinstance(v, (int, float)) and 4 <= col < 4 + n and v <= p + cc.TOL
            cc.poner(ws, k, col, v, "0.000" if col == 4 + n + 1 else None, relleno=cc.VERDE if ok else None)
    fin = 4 + len(filas) + 1
    ws.cell(row=fin, column=1, value="Resumen por configuración y alfa").font = Font(bold=True, size=12)
    cc.encabezado(ws, fin + 1, ["Config", "Alfa", "Igualan el óptimo", "Casos", "GAP mín medio (%)", "GAP prom medio (%)"])
    r0 = fin + 2
    for c in cfgs:
        for a in sorted(an):
            datos = por_cfg[(c["id"], a)]
            if not datos:
                continue
            vals = [c["id"], a, sum(1 for m, _, p in datos if m <= p + cc.TOL), len(datos),
                    cc.media((m / p - 1) * 100 for m, _, p in datos), cc.media((v / p - 1) * 100 for _, v, p in datos)]
            for col, v in enumerate(vals, 1):
                cc.poner(ws, r0, col, v, "0.000" if col > 4 else None)
            r0 += 1
    cc.anchos(ws, [12, 8, 14] + [12] * n + [14, 22, 28])
    ws.freeze_panes = "A4"


# ----------------------------------------------------------------------------- principal
def construir_libro(args, cfgs, pcs, instancias, bks, hechos, firmas, fallos):
    wb = openpyxl.Workbook()
    an = analizar(args, pcs, instancias, bks, hechos)
    if an:
        hoja_comparacion(wb, args, cfgs, an, len(instancias), fallos)
        hoja_sets(wb, cfgs, an)
        semillas = list(range(args.semilla_inicial, args.semilla_inicial + args.semillas))
        for c in cfgs:
            for a in sorted(an):
                pc = next(p for p in an[a]["pa"] if p["base"] == c["id"])
                hoja_alfa(wb, pc, an[a], hechos, semillas)
        hoja_paper(wb, an, cfgs, instancias)
        cc.hoja_parametros(wb, cfgs)
    else:
        wb.remove(wb.active)
    cc.hoja_corridas(wb, hechos, firmas, pcs, instancias)
    return wb, an


def guardar_libro(args, cfgs, pcs, instancias, bks, hechos, firmas, fallos):
    """Escritura atómica: a un archivo vecino y luego se reemplaza, para no dejar un Excel a medias."""
    wb, an = construir_libro(args, cfgs, pcs, instancias, bks, hechos, firmas, fallos)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.salida.with_name("." + args.salida.name + ".tmp")
    wb.save(tmp)
    os.replace(tmp, args.salida)
    return an


def main():
    ap = argparse.ArgumentParser(description="Corre configuraciones del solver con distintos alfa", formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", nargs="+", default=None, help="IDs de las configuraciones a correr (por defecto, todas las de configurations.txt)")
    ap.add_argument("--alfas", type=float, nargs="+", default=ALFAS_POR_DEFECTO, help="valores de alfa (por defecto 0.1 0.3 0.5; el set R solo corre con 0.1)")
    ap.add_argument("--params", type=Path, default=cc.DATOS / "configurations.txt", help="archivo con una configuración por línea")
    ap.add_argument("--bks", type=Path, default=cc.DATOS / "bks.csv", help="instancias y BKS (alfa = 0.1)")
    ap.add_argument("--salida", type=Path, default=None, help="Excel de salida (por defecto results/configurations.xlsx)")
    ap.add_argument("--semillas", type=int, default=10, help="semillas por instancia (por defecto 10)")
    ap.add_argument("--semilla-inicial", type=int, default=0)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2), help="corridas en paralelo")
    ap.add_argument("--filtro", default=None, help="expresión regular sobre el nombre de la instancia (ej. '^A(75|100)-')")
    ap.add_argument("--muestra", type=int, default=None, help="usar solo N instancias repartidas de forma pareja (para pruebas)")
    ap.add_argument("--iter-max", type=int, default=None, help="cambia iterMax (por defecto el del solver, 100000)")
    ap.add_argument("--timeout", type=float, default=900, help="segundos máximos por corrida")
    ap.add_argument("--guardar-cada", type=float, default=120, help="cada cuántos segundos se guarda el avance en el Excel")
    ap.add_argument("--compilador", default=shutil.which("clang++") or shutil.which("g++") or "clang++")
    ap.add_argument("--solo-excel", action="store_true", help="no correr nada: rehacer el Excel con las corridas ya guardadas en él")
    ap.add_argument("--ignorar-firma", action="store_true",
                    help="con --solo-excel: aceptar las corridas aunque la firma no coincida con el solver/configuración actuales "
                         "(por ejemplo, Excel generado en otro computador). No se verifica con qué versión se corrió")
    args = ap.parse_args()

    if len({round(a, 6) for a in args.alfas}) != len(args.alfas) or any(a <= 0 for a in args.alfas):
        sys.exit("[ERROR] --alfas debe tener valores positivos y distintos")
    args.alfas = sorted(args.alfas)
    reducida = bool(args.muestra or args.filtro or args.iter_max is not None or args.semillas < 10 or args.config
                    or [round(a, 6) for a in args.alfas] != ALFAS_POR_DEFECTO)
    if args.salida is None:                                   # una prueba nunca pisa el resultado completo
        args.salida = cc.RESULTADOS / ("configurations_test.xlsx" if reducida else "configurations.xlsx")
        if reducida:
            print(f"[INFO] corrida reducida: se guarda en {args.salida.name} (no se toca configurations.xlsx)")

    cfgs = elegir_configs(args, cc.leer_configs(args.params))
    bks = cc.leer_bks(args.bks)
    instancias = sorted(bks, key=lambda n: (n[0], cc.tamano(n), n))
    for i in instancias:
        cc.args_instancia(i)
    if args.filtro:
        instancias = [i for i in instancias if re.search(args.filtro, i)]
    if args.muestra and args.muestra < len(instancias):
        paso = len(instancias) / args.muestra
        instancias = [instancias[int(k * paso)] for k in range(args.muestra)]
    if not instancias:
        sys.exit("[ERROR] ninguna instancia coincide con el filtro")

    pcs = [pseudo(c, a) for c in cfgs for a in args.alfas]
    firmas = {pc["id"]: cc.firma(pc, args.iter_max) for pc in pcs}
    if args.ignorar_firma and args.solo_excel and args.salida.exists():
        wb = openpyxl.load_workbook(args.salida, read_only=True)
        if "Corridas" in wb.sheetnames:
            guardadas = {str(f[1]): f[0] for f in wb["Corridas"].iter_rows(min_row=2, values_only=True) if f[1] is not None}
            firmas = {k: guardadas.get(k, v) for k, v in firmas.items()}
            print("[AVISO] --ignorar-firma: se aceptan las corridas del Excel sin verificar con qué solver/configuración se hicieron")
        wb.close()
    hechos, tenia = cc.leer_corridas(args.salida, firmas)
    if args.solo_excel and not hechos:                       # nunca reemplazar un Excel por uno vacío
        sys.exit(f"[ERROR] --solo-excel: {args.salida.name} no tiene corridas con la firma actual; no se modifica nada "
                 f"(si el Excel viene de otro computador, usa --ignorar-firma)")
    if args.salida.exists() and not tenia:
        print(f"[AVISO] {args.salida.name} existe pero no tiene hoja 'Corridas' (no es de estos scripts): se reemplazará")
    n_r = sum(1 for i in instancias if i[0] == "R")
    print(f"[INFO] {len(cfgs)} configuraciones ({', '.join(c['id'] for c in cfgs)}) | alfas {', '.join(f'{a:g}' for a in args.alfas)} | "
          f"{len(instancias)} instancias ({n_r} del set R, solo con alfa 0.1) | {args.semillas} semillas | {args.workers} procesos en paralelo")
    guardar = lambda h, f: guardar_libro(args, cfgs, pcs, instancias, bks, h, firmas, f)

    fallos = []
    if args.solo_excel:
        print(f"[INFO] --solo-excel: {len(hechos)} corridas leídas de {args.salida.name}")
    else:
        with tempfile.TemporaryDirectory(prefix="emtsp_") as tmp:      # el binario no se queda en el proyecto
            exe = cc.compilar(tmp, args.compilador)
            fallos = cc.ejecutar(args, pcs, instancias, exe, firmas, hechos, guardar,
                                 aplica=lambda pc, i: aplica(i, pc["alfa"]))
        for f in fallos[:10]:
            print(f"[FALLO] {f[0]} {f[1]} semilla {f[2]}: {f[3]}")
        if len(fallos) > 10:
            print(f"[FALLO] ... y {len(fallos) - 10} más")

    an = guardar(hechos, fallos)
    if not an:
        sys.exit("[ERROR] no hay corridas válidas; nada que comparar")
    print(f"\n[OK] {args.salida}")
    for a in sorted(an):
        r = an[a]
        print(f"\nAlfa {a:g}  ({len(r['comunes'])} instancias)")
        print(f"  {'Config':>8s} {'GAP prom %':>11s} {'GAP min %':>10s} {'Tiempo s':>9s} {'Ref.ext':>8s} {'Igualan':>8s}")
        for f in r["filas"]:
            print(f"  {f['id']:>8s} {f['gap']:11.3f} {f['gapmin']:10.3f} {f['t']:9.3f} {f['n_ext']:8d} {f['igual']:8d}")

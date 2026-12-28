"""Motor común: lee configuraciones e instancias, compila el solver y lanza las corridas en paralelo (reanudable)."""
import csv
import hashlib
import math
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

RAIZ = Path(__file__).resolve().parents[2]               # raíz del repositorio
DATOS = RAIZ / "data"
INSTANCIAS = DATOS / "instances"
RESULTADOS = RAIZ / "results"
FUENTE = RAIZ / "src" / "solver" / "emtsp_solver.cpp"
TOL = 0.5                                                  # los costos son enteros: tolerancia para "igual al BKS"

# Grupos por tamaño (número que aparece en el nombre: A75-5 -> 75, E-n51 -> 51, R15-0 -> 15)
TAMANOS = [(25, "<=25"), (50, "26-50"), (100, "51-100"), (150, "101-150"), (200, "151-200")]
FAMILIAS = ["A", "E", "P", "R"]


# ----------------------------------------------------------------------------- lectura de entradas
def leer_configs(ruta):
    """Una configuración por línea. Se conserva el número de línea: es lo que el solver recibe."""
    configs, vistos = [], set()
    for nlinea, linea in enumerate(ruta.read_text().splitlines(), 1):
        t = linea.split()
        if not t or t[0].startswith("#"):
            continue
        pares = t[1:]
        if len(pares) % 2 or any(not k.startswith("--") for k in pares[0::2]):
            sys.exit(f"[ERROR] línea {nlinea} de {ruta.name}: se esperaba '<ID> --clave valor ...'")
        if t[0] in vistos:
            sys.exit(f"[ERROR] ID repetido en {ruta.name}: {t[0]}")
        vistos.add(t[0])
        configs.append({"id": t[0], "linea": nlinea, "texto": " ".join(t),
                        "params": dict(zip([k[2:] for k in pares[0::2]], pares[1::2]))})
    if not configs:
        sys.exit(f"[ERROR] {ruta} no tiene configuraciones")
    return configs


def leer_bks(ruta):
    """{instancia: BKS} de un CSV con columnas instance,bks."""
    with open(ruta, newline="") as f:
        bks = {r["instance"]: float(r["bks"]) for r in csv.DictReader(f)}
    faltan = sorted(n for n in bks if not (INSTANCIAS / f"{n}.txt").exists())
    if faltan:
        sys.exit(f"[ERROR] faltan instancias en {INSTANCIAS}: {', '.join(faltan)}")
    return bks


def args_instancia(nombre):
    """Nombre de la tabla -> los dos argumentos que recibe el solver (A75-5 -> A75 5, E-n16 -> E n16)."""
    for patron in (r"(A\d+)-(\d+)", r"([EP])-(n\d+[a-z]*)", r"(R\d+)-(\d+)"):
        m = re.fullmatch(patron, nombre)
        if m:
            return m.group(1), m.group(2)
    raise ValueError(f"nombre de instancia no reconocido: {nombre}")


def tamano(nombre):
    return int(re.search(r"(\d+)", nombre).group(1))


def grupo_tamano(n):
    for tope, etiqueta in TAMANOS:
        if n <= tope:
            return etiqueta
    return ">200"


# ----------------------------------------------------------------------------- compilación y corridas
def compilar(destino, compilador):
    """Compila src/solver/emtsp_solver.cpp; el binario va a una carpeta temporal."""
    exe = Path(destino) / "emtsp_solver"
    r = subprocess.run([compilador, "-std=c++17", "-O2", "-o", str(exe), str(FUENTE)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("[ERROR] no compiló el solver:\n" + r.stderr[-1500:])
    return exe


def firma(cfg, iter_max):
    """Identifica con qué se corrió: cambia si cambia la línea de parámetros, el solver o iterMax."""
    h = hashlib.sha1()
    h.update(cfg["texto"].encode())
    h.update(str(iter_max).encode())
    h.update(FUENTE.read_bytes())
    return h.hexdigest()[:12]


def leer_corridas(ruta, firmas):
    """Lee las corridas ya hechas desde la hoja 'Corridas' del Excel de salida (si existe)."""
    hechos = {}
    if not ruta.exists():
        return hechos, False
    wb = openpyxl.load_workbook(ruta, read_only=True)
    if "Corridas" not in wb.sheetnames:
        wb.close()
        return hechos, False
    for fila in wb["Corridas"].iter_rows(min_row=2, values_only=True):
        if fila[0] is not None and firmas.get(str(fila[1])) == fila[0]:
            hechos[(str(fila[1]), str(fila[2]), int(fila[3]))] = (float(fila[4]), float(fila[5]), float(fila[6]))
    wb.close()
    return hechos, True


def correr_una(exe, args, cfg, inst, semilla):
    """El solver recibe las rutas reales: archivo de parámetros (línea = configuración) y carpeta de instancias."""
    nombre, num = args_instancia(inst)
    cmd = [str(exe), nombre, num, str(semilla), str(cfg["linea"]), str(args.params.resolve()), str(INSTANCIAS)]
    alpha = cfg.get("alpha")
    if args.iter_max is not None or alpha is not None:
        cmd.append(str(args.iter_max if args.iter_max is not None else 0))     # 0 = iterMax por defecto del solver
    if alpha is not None:
        cmd.append(str(alpha))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=args.timeout)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if r.returncode != 0:
        return None, f"código {r.returncode}: {r.stderr.strip()[-120:]}"
    lineas = [l for l in r.stdout.splitlines() if l.strip()]
    if lineas:
        t = lineas[-1].split()
        if len(t) == 3:
            try:
                return (float(t[0]), float(t[1]), float(t[2])), None
            except ValueError:
                pass
    return None, "sin línea final 'costo tiempo iteraciones'"


def ejecutar(args, configs, instancias, exe, firmas, hechos, guardar, aplica=None):
    """Corre lo que falta. `guardar(hechos, fallos)` escribe el Excel (avance incluido) cada cierto tiempo.
    `aplica(config, instancia)` (opcional) dice si esa pareja se corre; por defecto todas."""
    semillas = range(args.semilla_inicial, args.semilla_inicial + args.semillas)
    parejas = [(c, i) for c in configs for i in instancias if aplica is None or aplica(c, i)]
    pendientes = [(c, i, s) for c, i in parejas for s in semillas if (c["id"], i, s) not in hechos]
    total = len(parejas) * args.semillas
    print(f"[INFO] corridas totales {total} | ya hechas {total - len(pendientes)} | pendientes {len(pendientes)}")
    fallos, t0, hechas_ahora = [], time.time(), 0
    if not pendientes:
        return fallos
    ultimo_msg = ultimo_guardado = t0
    with ThreadPoolExecutor(args.workers) as pool:
        futuros = {pool.submit(correr_una, exe, args, c, i, s): (c, i, s) for c, i, s in pendientes}
        for fut in as_completed(futuros):
            c, i, s = futuros[fut]
            res, err = fut.result()
            hechas_ahora += 1
            if res is None:
                fallos.append((c["id"], i, s, err))
            else:
                hechos[(c["id"], i, s)] = res
            ahora = time.time()
            if ahora - ultimo_msg > 30 or hechas_ahora == len(pendientes):
                ultimo_msg = ahora
                seg = ahora - t0
                eta = seg / hechas_ahora * (len(pendientes) - hechas_ahora)
                print(f"[INFO] {hechas_ahora}/{len(pendientes)} corridas | {seg/60:.1f} min | ETA {eta/60:.1f} min | fallos {len(fallos)}", flush=True)
            if ahora - ultimo_guardado > args.guardar_cada and hechas_ahora < len(pendientes):
                guardar(hechos, fallos)
                ultimo_guardado = time.time()
    return fallos


# ----------------------------------------------------------------------------- agregación
def media(v):
    v = list(v)
    return sum(v) / len(v) if v else float("nan")


def rangos(valores):
    """Rango de cada valor (1 = menor); los empates reciben el promedio de sus posiciones."""
    orden = sorted(range(len(valores)), key=lambda k: valores[k])
    r = [0.0] * len(valores)
    k = 0
    while k < len(orden):
        j = k
        while j + 1 < len(orden) and abs(valores[orden[j + 1]] - valores[orden[k]]) < 1e-9:
            j += 1
        for q in range(k, j + 1):
            r[orden[q]] = (k + j) / 2 + 1
        k = j + 1
    return r


def agregar(hechos, configs, instancias, bks):
    por = {}                                    # (config, instancia) -> lista de (costo, tiempo, iteraciones)
    for (c, i, s), v in hechos.items():
        por.setdefault((c, i), []).append(v)
    mejor_hallado = {}
    for i in instancias:
        costos = [v[0] for c in configs for v in por.get((c["id"], i), [])]
        mejor_hallado[i] = min(costos) if costos else None
    bks_ef = {i: min([bks[i]] + ([mejor_hallado[i]] if mejor_hallado[i] is not None else [])) for i in instancias}
    est = {}
    for c in configs:
        for i in instancias:
            v = por.get((c["id"], i))
            if not v:
                continue
            avg, mn = media(x[0] for x in v), min(x[0] for x in v)
            est[(c["id"], i)] = {"avg": avg, "min": mn, "t": media(x[1] for x in v), "it": media(x[2] for x in v),
                                 "n": len(v), "gap": (avg / bks_ef[i] - 1) * 100, "gapmin": (mn / bks_ef[i] - 1) * 100}
    comunes = [i for i in instancias if all((c["id"], i) in est for c in configs)]
    return est, bks_ef, mejor_hallado, comunes


# ----------------------------------------------------------------------------- Excel
AZUL = PatternFill("solid", fgColor="1F4E78")
GRIS = PatternFill("solid", fgColor="D9E1F2")
VERDE = PatternFill("solid", fgColor="C6EFCE")
BORDE = Border(*(Side(style="thin", color="BFBFBF"),) * 4)


def encabezado(ws, fila, textos, col0=1):
    for k, t in enumerate(textos):
        c = ws.cell(row=fila, column=col0 + k, value=t)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), AZUL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDE


def poner(ws, fila, col, valor, fmt=None, negrita=False, relleno=None):
    c = ws.cell(row=fila, column=col, value=None if (isinstance(valor, float) and math.isnan(valor)) else valor)
    if fmt:
        c.number_format = fmt
    if negrita:
        c.font = Font(bold=True)
    if relleno:
        c.fill = relleno
    c.border = BORDE
    return c


def anchos(ws, valores):
    for k, a in enumerate(valores, 1):
        ws.column_dimensions[get_column_letter(k)].width = a


def hoja_corridas(wb, hechos, firmas, configs, instancias):
    """Cada corrida individual: de aquí se reanuda la ejecución si se corta."""
    ws = wb.create_sheet("Corridas")
    ws.append(["firma", "config", "instancia", "semilla", "costo", "tiempo", "iteraciones"])
    orden_c = {c["id"]: k for k, c in enumerate(configs)}
    orden_i = {i: k for k, i in enumerate(instancias)}
    for (c, i, s), v in sorted(hechos.items(), key=lambda x: (orden_c.get(x[0][0], 99), orden_i.get(x[0][1], 0), x[0][2])):
        ws.append([firmas[c], c, i, s, v[0], v[1], v[2]])
    for col in range(1, 8):
        celda = ws.cell(row=1, column=col)
        celda.font, celda.fill = Font(bold=True, color="FFFFFF"), AZUL
    anchos(ws, [14, 10, 14, 9, 14, 12, 13])
    ws.freeze_panes = "A2"


def hoja_parametros(wb, configs):
    ws = wb.create_sheet("Parametros")
    claves = list(configs[0]["params"])
    encabezado(ws, 1, ["Config", "Línea en el archivo"] + claves)
    for k, c in enumerate(configs, 2):
        poner(ws, k, 1, c["id"], negrita=True)
        poner(ws, k, 2, c["linea"])
        for col, clave in enumerate(claves, 3):
            v = c["params"].get(clave)
            try:
                v = float(v) if "." in v else int(v)
            except (TypeError, ValueError):
                pass
            poner(ws, k, col, v)
    anchos(ws, [10, 12] + [11] * len(claves))
    ws.freeze_panes = "C2"



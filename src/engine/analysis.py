"""Lectura de las corridas y estadísticos comunes a las tablas (04) y las figuras (05)."""
import math
import sys
import warnings
from collections import defaultdict

import openpyxl
from scipy.stats import wilcoxon

from engine import alpha as ca

cc = ca.cc
ALFAS = [0.1, 0.3, 0.5]
TAMANOS_A = [10, 15, 20, 25, 30, 35, 40, 50, 75, 100, 150, 200]
PRIMITIVAS = ["ILS", "VNS", "SA", "GRASP"]
# Nombre de cada variante en el artículo -> nombre en params_ablation.txt
ABLACION = {"AGM": "Base", "AGM-A": "NoBL", "AGM-B": "NoPT", "AGM-C": "NoEL", "AGM-D": "NoRE", "AGM-E": "AlPT",
            "AGM-F": "EqVC", "AGM-G": "EqBL", "AGM-H": "EqPT", "AGM-I": "EqRE"}
MA_DIR = cc.RESULTADOS / "ma"
MA_TAMANOS = [10, 15, 20, 25, 30, 35, 40, 45, 50, 75, 100, 150, 200]   # orden de las filas (20 instancias por tamaño)
MA_SIN_DATO = 9999999                                                  # tope del campo "mejor costo" en la salida de MA


def leer(ruta):
    """{(config, alfa, instancia): (costo medio, mejor costo, tiempo medio)} desde la hoja 'Corridas'."""
    wb = openpyxl.load_workbook(ruta, read_only=True)
    corridas = defaultdict(list)
    for f in wb["Corridas"].iter_rows(min_row=2, values_only=True):
        if f[0] is not None:
            cfg, alfa = str(f[1]).rsplit("@", 1)
            corridas[(cfg, float(alfa), str(f[2]))].append((float(f[4]), float(f[5])))
    wb.close()
    return {k: (cc.media(c for c, _ in v), min(c for c, _ in v), cc.media(t for _, t in v)) for k, v in corridas.items()}


def leer_ma():
    """Salidas del código de MA (opcionales, solo Set A). Columnas: 7 costo medio, 8 mejor costo, 10 tiempo total.
    El mejor costo viene cortado en 9999999 en las instancias de costo mayor; ahí se usa la columna 5 (mejor costo de la
    etapa anterior), que es una cota superior del mejor costo de MA."""
    ma, cortados = {}, 0
    for alfa, n in zip(ALFAS, (1, 3, 5)):
        ruta = MA_DIR / f"output_MA_A.{n}.txt"
        if not ruta.exists():
            continue
        filas = [[float(x) for x in l.split()] for l in ruta.read_text().splitlines() if l.strip()]
        if len(filas) != 20 * len(MA_TAMANOS):
            sys.exit(f"[ERROR] {ruta.name}: se esperaban {20 * len(MA_TAMANOS)} filas y hay {len(filas)}")
        for k, f in enumerate(filas):
            t = MA_TAMANOS[k // 20]
            if t not in TAMANOS_A:
                continue
            mejor = f[7]
            if mejor >= MA_SIN_DATO:
                mejor, cortados = f[4], cortados + 1
            ma[("MA", alfa, f"A{t}-{k % 20 + 1}")] = (f[6], mejor, f[9])
    if cortados:
        print(f"[AVISO] MA: en {cortados} instancias el mejor costo está cortado en {MA_SIN_DATO}; se usa el de la etapa anterior")
    return ma


class Datos:
    """Todo lo disponible en results/ (o en los *_test.xlsx) con los GAP contra el BKS del estudio."""

    def __init__(self, prueba=False, agm=None):
        suf = "_test" if prueba else ""
        rutas = {n: cc.RESULTADOS / f"{n}{suf}.xlsx" for n in ("configurations", "primitives", "ablation")}
        if not rutas["configurations"].exists():
            sys.exit(f"[ERROR] no existe {rutas['configurations']}: corre antes 01_run_configurations.py")
        self.fuentes = {n: leer(r) for n, r in rutas.items() if r.exists()}
        self.faltan = [r.name for r in rutas.values() if not r.exists()]
        if self.faltan:
            print(f"[AVISO] faltan {', '.join(self.faltan)}: se omiten sus tablas y el BKS del Set A no las considera")
        ma = leer_ma() if not prueba else {}
        if ma:
            self.fuentes["ma"] = ma
        elif not prueba:
            print("[AVISO] no hay salidas de MA en results/ma/: se omiten sus tablas y el BKS del Set A no las considera")
        self.params = cc.leer_configs(cc.DATOS / "configurations.txt")
        self.ids = [c["id"] for c in self.params]
        presentes = {k[0] for k in self.fuentes["configurations"]}
        self.ids = [i for i in self.ids if i in presentes]
        self.nombres = {c["id"]: f"AGM{k}" for k, c in enumerate(self.params, 1)}
        self.agm = agm or ca._ranking_alfa(rutas["configurations"])[0]
        if self.agm not in self.ids:
            sys.exit(f"[ERROR] {self.agm} no está en {rutas['configurations'].name}")
        self.bks = self._bks(cc.leer_bks(cc.DATOS / "bks.csv"))

    def _bks(self, csv):
        """Sets E, P y R: valores de la literatura. Set A: mejor costo entre todas las corridas del estudio."""
        bks = {}
        for datos in self.fuentes.values():
            for (_, alfa, i), (_, mejor, _) in datos.items():
                if i[0] == "A":
                    bks[(alfa, i)] = min(mejor, bks.get((alfa, i), math.inf))
                else:
                    bks[(alfa, i)] = float(ca.PAPER[i][alfa]) if i in ca.PAPER else csv[i]
        return bks

    def filas(self, fuente, cfg, alfa=None, sel=lambda i: True):
        """{(alfa, instancia): (gap medio, gap mejor, tiempo, alcanza el BKS)}; alfa = None: los tres."""
        out = {}
        for (c, a, i), (avg, mn, t) in self.fuentes[fuente].items():
            if c == cfg and (alfa is None or a == alfa) and sel(i):
                b = self.bks[(a, i)]
                out[(a, i)] = ((avg / b - 1) * 100, (mn / b - 1) * 100, t, mn <= b + cc.TOL)
        return out


def resumen(filas):
    """(gap medio, gap mejor, tiempo, #BKS): promedios simples entre instancias."""
    v = list(filas.values())
    if not v:
        return (None,) * 4
    return tuple(cc.media(x[k] for x in v) for k in range(3)) + (sum(x[3] for x in v),)


def p_wilcoxon(a, b, k):
    """Wilcoxon de rangos con signo, bilateral, aproximación normal, sin las instancias empatadas. k: 0 gap medio, 1 gap mejor."""
    d = [a[i][k] - b[i][k] for i in a if i in b]
    d = [x for x in d if abs(x) > 1e-9]
    if not d:
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return float(wilcoxon(d, method="asymptotic").pvalue)


def holm(ps):
    """p ajustados de Holm, en el mismo orden (None se conserva)."""
    orden = sorted((k for k, p in enumerate(ps) if p is not None), key=lambda k: ps[k])
    out, previo = [None] * len(ps), 0.0
    for r, k in enumerate(orden):
        previo = max(previo, min(1.0, (len(orden) - r) * ps[k]))
        out[k] = previo
    return out

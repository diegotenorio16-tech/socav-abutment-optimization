# -*- coding: utf-8 -*-
"""01 - Geometrias a evaluar y reproduccion de los beta ya reportados (linea base).
Geometrias por estribo: E1 (expediente, E1_expediente.csv) y, para E2 y E3, la MEJOR corrida factible
(menor costo, cumple = True) de cada algoritmo y la mejor global, de definitivo/corridas.csv (misma
fuente de Supplementary_S4). Linea base: se recalcula beta_min con 5e4 muestras (semilla 3000) y se
contrasta con el beta de 1e6 muestras ya reportado (E1_expediente.csv; beta_1e6.csv) con una prueba
binomial sobre el numero de fallas; si alguna fila no cuadra, el script SE DETIENE (exit 2).
Solo CPU, sin optimizar. py -3.11 -P 01_geometrias_y_linea_base.py (cwd = raíz de trabajo)"""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import _mc as M
import numpy as np, pandas as pd
from scipy import stats

corr = pd.read_csv(M.DEF + r"\corridas.csv", usecols=["caso", "escenario", "variante", "algoritmo", "semilla", "costo", "cumple",
                                                   "beta_min", "tiempo_s", *M.GEOM])
b6 = pd.read_csv(M.DEF + r"\beta_1e6.csv")
e1 = pd.read_csv(M.DEF + r"\E1_expediente.csv", encoding="utf-8-sig")
casos = list(e1.caso)
filas = []
for c in casos:
    r = e1[e1.caso == c].iloc[0]
    filas.append(dict(caso=c, esc="E1", algoritmo="", semilla=0, mejor_global=True, costo=r.costo, beta_ref_1e6=r.beta_min,
                      **{g: r[g] for g in M.GEOM}))
for esc, var in (("E2", "determinista"), ("E3", "beta3.0")):
    d = corr[(corr.escenario == esc) & (corr.variante == var) & (corr.cumple == True)]
    for c in casos:
        dc = d[d.caso == c]
        if dc.empty:
            continue
        best = dc.loc[dc.groupby("algoritmo").costo.idxmin()]
        gl = dc.costo.idxmin()
        for i, r in best.iterrows():
            ref = b6[(b6.caso == c) & (b6.escenario == esc) & (b6.variante == var) & (b6.algoritmo == r.algoritmo) & (b6.semilla == r.semilla)]
            assert len(ref) == 1
            filas.append(dict(caso=c, esc=esc, algoritmo=r.algoritmo, semilla=int(r.semilla), mejor_global=(i == gl),
                              costo=r.costo, beta_ref_1e6=float(ref.beta_min_1e6.iloc[0]), **{g: r[g] for g in M.GEOM}))
G = pd.DataFrame(filas)
sin_E3 = [c for c in casos if not ((G.caso == c) & (G.esc == "E3")).any()]
print("estribos sin ninguna corrida factible en E3:", sin_E3)
G.to_csv(M.SAL + r"\01_geometrias.csv", index=False, encoding="utf-8-sig")

# ---------------- linea base: 5e4 vs 1e6
res = []
for i, r in G.iterrows():
    e = M.evaluar(r.caso, {g: r[g] for g in M.GEOM})
    n = M.N_MC
    pf_ref = float(stats.norm.cdf(-r.beta_ref_1e6))
    # referencia en cota (pf = 0 o 1 con 1e6 muestras): p efectivo 1e-6 o 1-1e-6
    pf_ref = min(max(pf_ref, 1e-6), 1 - 1e-6) if abs(r.beta_ref_1e6) > 4.7 else pf_ref
    modo_max = max(M.MODOS, key=lambda k: e["F"][k].sum())
    x = int(e["F"][modo_max].sum())
    p_bin = 2 * min(stats.binom.cdf(x, n, pf_ref), stats.binom.sf(x - 1, n, pf_ref))
    se = np.sqrt(max(pf_ref * (1 - pf_ref), 1e-12) / n) / max(stats.norm.pdf(r.beta_ref_1e6), 1e-12)
    res.append(dict(caso=r.caso, esc=r.esc, algoritmo=r.algoritmo, semilla=r.semilla, beta_5e4=e["beta_min"],
                    beta_1e6_reportado=r.beta_ref_1e6, dif=e["beta_min"] - r.beta_ref_1e6, se_5e4_aprox=se,
                    modo_gobernante=modo_max, fallas_5e4=x, p_binomial=min(p_bin, 1.0), cumple_motor=e["cumple"]))
R = pd.DataFrame(res)
R["reproduce"] = R.p_binomial > 0.001
R.to_csv(M.SAL + r"\01_linea_base_reproduccion.csv", index=False, encoding="utf-8-sig")
print(R.groupby("esc").agg(n=("reproduce", "size"), reproducen=("reproduce", "sum"), dif_max=("dif", lambda s: s.abs().max())))
print(R[~R.reproduce].to_string())
if not R.reproduce.all():
    print("DETENER: la linea base no reproduce todos los beta reportados"); sys.exit(2)
print("LINEA BASE REPRODUCIDA en", len(R), "geometrias")

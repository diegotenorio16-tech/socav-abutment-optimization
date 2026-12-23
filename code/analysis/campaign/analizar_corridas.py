# -*- coding: utf-8 -*-
"""
resultados_estadisticos/analizar_corridas.py
Resume las corridas independientes (csv/corridas_<lado>_<alg>.csv):
mejor, media, desviacion estandar, peor costo (solo corridas factibles), %
de corridas factibles, tiempo medio, iteracion media de convergencia; prueba
de Kruskal-Wallis entre los tres algoritmos y Wilcoxon-Mann-Whitney por
pares (muestras independientes: semillas distintas por algoritmo), y % de
diferencia de costo frente al diseño del expediente evaluado con los mismos
precios (backend.orquestador.verificar_diseno). Escribe resumen.csv,
pruebas.csv y RESUMEN_ESTADISTICO.md.
Uso: py -3.11 analizar_corridas.py
"""
import glob
import itertools
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats

AQUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(AQUI)
sys.path.insert(0, ROOT)
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
from core.caso import CasoDiseno  # noqa: E402
from backend import orquestador as o  # noqa: E402

df = pd.concat([pd.read_csv(f) for f in glob.glob(os.path.join(AQUI, "csv", "corridas_*.csv"))], ignore_index=True)
df["cumple"] = df["cumple"].astype(str).str.lower().eq("true")
ref = {}
for lado in sorted(df.lado.unique()):
    v = o.verificar_diseno(CasoDiseno.desde_ejemplo(lado), n_mc_beta=200_000, calcular_beta_estatico=False)
    ref[lado] = v

filas, pruebas = [], []
for (lado, alg), g in df.groupby(["lado", "algoritmo"]):
    fact = g[g.cumple]
    c = fact.costo
    filas.append(dict(
        lado=lado, algoritmo=alg, n=len(g), factibles=len(fact), pct_factibles=100 * len(fact) / len(g),
        mejor=c.min() if len(c) else np.nan, media=c.mean() if len(c) else np.nan,
        desv_est=c.std(ddof=1) if len(c) > 1 else np.nan, peor=c.max() if len(c) else np.nan,
        mediana=c.median() if len(c) else np.nan,
        tiempo_medio_s=g.tiempo_s.mean(), iter_conv_media=fact.iter_convergencia.mean() if len(fact) else np.nan,
        costo_expediente=ref[lado]["costo"],
        dif_media_vs_expediente_pct=(c.mean() - ref[lado]["costo"]) / ref[lado]["costo"] * 100 if len(c) else np.nan,
        dif_mejor_vs_expediente_pct=(c.min() - ref[lado]["costo"]) / ref[lado]["costo"] * 100 if len(c) else np.nan,
        expediente_cumple=ref[lado]["cumple"],
    ))
res = pd.DataFrame(filas)
for lado in sorted(df.lado.unique()):
    grupos = {a: df[(df.lado == lado) & (df.algoritmo == a) & df.cumple].costo.values for a in sorted(df.algoritmo.unique())}
    grupos = {a: v for a, v in grupos.items() if len(v) >= 3}
    if len(grupos) >= 2:
        h, p = stats.kruskal(*grupos.values())
        pruebas.append(dict(lado=lado, prueba="Kruskal-Wallis (3 algoritmos)", par="todos", estadistico=h, p_valor=p))
        for a, b in itertools.combinations(grupos, 2):
            u, p = stats.mannwhitneyu(grupos[a], grupos[b], alternative="two-sided")
            pruebas.append(dict(lado=lado, prueba="Wilcoxon rank-sum / Mann-Whitney U", par=f"{a} vs {b}",
                                estadistico=u, p_valor=p))
pr = pd.DataFrame(pruebas)
res.to_csv(os.path.join(AQUI, "resumen.csv"), index=False, encoding="utf-8-sig")
pr.to_csv(os.path.join(AQUI, "pruebas.csv"), index=False, encoding="utf-8-sig")

with open(os.path.join(AQUI, "RESUMEN_ESTADISTICO.md"), "w", encoding="utf-8") as f:
    f.write("# Corridas independientes GA / PSO / GWO, caso ejemplo\n\n")
    f.write("Generado por `analizar_corridas.py` a partir de `csv/corridas_*.csv` (script de corridas: "
            "`corridas_estadisticas.py`). Parámetros de producción: GA 80 × 160, PSO 50 × 160, GWO 50 × 160. "
            "Semillas 1000, 1001, ... registradas en cada CSV. Corridas en CPU (CUDA_VISIBLE_DEVICES vacío). "
            "Costos en S/ por m de estribo, costo directo a precios del presupuesto del expediente.\n\n")
    f.write("Las estadísticas de costo usan solo las corridas factibles (cumplen todas las restricciones).\n\n")
    f.write(res.to_markdown(index=False, floatfmt=".2f"))
    f.write("\n\n## Pruebas de hipótesis (corridas factibles)\n\n")
    f.write(pr.to_markdown(index=False, floatfmt=".4g") if len(pr) else "(insuficientes corridas factibles)")
    f.write("\n\n## Diseño del expediente con los mismos precios\n\n")
    for lado, v in ref.items():
        f.write(f"- {lado}: costo directo S/ {v['costo']:,.2f} por m; cumple = {v['cumple']}; "
                f"motivos: {'; '.join(v['motivos'])}\n")
print(res.to_string())
print(pr.to_string())

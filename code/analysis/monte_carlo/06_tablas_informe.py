# -*- coding: utf-8 -*-
"""06 - Arma las tablas en Markdown del INFORME a partir de salidas/*.csv (no calcula nada nuevo)."""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import _mc as M
import pandas as pd, numpy as np
f = lambda x, d=2: ("n. a." if pd.isna(x) else f"{x:.{d}f}".replace(".", ","))
D = pd.read_csv(M.SAL + r"\02_T1_detalle.csv")
FL = pd.read_csv(M.SAL + r"\02_T1_factores_LOBO.csv")
out = []
G = D[D.mejor_global]
ORD = ["b_LOBO", "c_-20%", "c_+20%", "d_-36%", "d_+30%"]
out.append("### Tabla T1-1. Resumen, mejor corrida factible de cada estribo\n")
out.append("| Diseño | Caso de socavación | Estribos | β≥3 en la base | β≥3 con el cambio | Dejan de cumplir | Δβ mediana [mín; máx] |\n|---|---|---|---|---|---|---|")
for esc in ("E1", "E2", "E3"):
    for v in ORD:
        x = G[(G.esc == esc) & (G.variante == v)]
        out.append(f"| {esc} | {v} | {len(x)} | {int(x.base_cumple_b3.sum())} | {int(x.var_cumple_b3.sum())} | {int(x.pasa_a_falla.sum())} | {f(x.delta_beta.median())} [{f(x.delta_beta.min())}; {f(x.delta_beta.max())}] |")
out.append("\n### Tabla T1-2. E3, detalle por estribo (β mínimo con 5×10⁴ muestras; entre corchetes, IC95 de Monte Carlo del Δβ)\n")
out.append("| Estribo | S exp. (m) | β base | (b) LOBO: factor, β, Δβ [IC] | (c) −20 % | (c) +20 % | (d) −36 % | (d) +30 % |\n|---|---|---|---|---|---|---|---|")
for c in G[G.esc == "E3"].caso.unique():
    x = G[(G.esc == "E3") & (G.caso == c)].set_index("variante")
    r0 = x.iloc[0]
    def cel(v):
        if v not in x.index: return "n. a."
        r = x.loc[v]; return f"{f(r.beta_var)} ({f(r.delta_beta)})"
    if "b_LOBO" in x.index:
        r = x.loc["b_LOBO"]; b = f"{f(r.factor)}; {f(r.beta_var)}; {f(r.delta_beta)} [{f(r.delta_ic_lo)}; {f(r.delta_ic_hi)}]"
    else: b = "sin predicción LOBO"
    out.append(f"| {c} | {f(r0.scour_base_m)} | {f(r0.beta_base)}{'*' if r0.base_cota else ''} | {b} | {cel('c_-20%')} | {cel('c_+20%')} | {cel('d_-36%')} | {cel('d_+30%')} |")
out.append("\n\\* β en la cota inferior de 5×10⁴ muestras (sin fallas: β ≥ 4,11).\n")
out.append("### Tabla T1-3. Factores LOBO aplicados a la socavación del expediente\n")
out.append("| Estribo | ds/h_a real (expediente) | ds/h_a predicho (LOBO s3) | Factor | S exp. (m) | S LOBO (m) | h_a implícita (m) |\n|---|---|---|---|---|---|---|")
for _, r in FL.iterrows():
    out.append(f"| {r.caso} | {f(r.ds_ha_real,3)} | {f(r.ds_ha_pred_LOBO,3)} | {f(r.factor_pred_real,3)} | {f(r.socavacion_expediente_m)} | {f(r.socavacion_LOBO_m)} | {f(r.ha_implicita_m)} |")
out.append("\n### Tabla T1-4. E3, las tres mejores corridas (una por algoritmo): estribos que dejan de cumplir β≥3\n")
out.append("| Caso | Corridas | Dejan de cumplir |\n|---|---|---|")
x3 = D[D.esc == "E3"]
for v in ORD:
    x = x3[x3.variante == v]
    out.append(f"| {v} | {len(x)} | {int(x.pasa_a_falla.sum())} ({f(100*x.pasa_a_falla.mean(),0)} %) |")
out.append("\n### Tabla T1-5. Desplante bajo la socavación (≥1,00 m) con la socavación modificada, mismas geometrías\n")
out.append("| Diseño | " + " | ".join(ORD) + " |\n|---|" + "---|" * len(ORD))
for esc in ("E1", "E2", "E3"):
    out.append(f"| {esc} | " + " | ".join(f"{int((~G[(G.esc==esc)&(G.variante==v)].desplante_cumple_var).sum())} de {len(G[(G.esc==esc)&(G.variante==v)])} incumplen" for v in ORD) + " |")
# T3
R = pd.read_csv(M.SAL + r"\05_T3_resumen.csv")
out.append("\n### Tabla T3-1. Correlación φ_f–c_f (mejor corrida de cada estribo)\n")
out.append("| Diseño | ρ | Estribos | Δβ mediana [mín; máx] | β≥3 con ρ=0 → con ρ | Dejan de cumplir |\n|---|---|---|---|---|---|")
for _, r in R[R.subconjunto == "mejor corrida global"].sort_values(["esc", "rho"], ascending=[True, False]).iterrows():
    out.append(f"| {r.esc} | {f(r.rho,1)} | {r.n} | {f(r.delta_mediana,3)} [{f(r.delta_min,3)}; {f(r.delta_max,3)}] | {r.n_cumple_b3_rho0} → {r.n_cumple_b3_con_rho} | {r.n_pasa_a_falla} |")
open(M.SAL + r"\tablas_informe.md", "w", encoding="utf-8").write("\n".join(out))
print("\n".join(out))

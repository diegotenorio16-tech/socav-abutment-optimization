# -*- coding: utf-8 -*-
"""Item I. Optimizadores con las corridas guardadas (corridas.csv, precios de referencia). Sin correr nada.
- Friedman/Wilcoxon con bloques por puente (8) vs por estribo (13-14), con Holm
- Tamano de la diferencia (% de costo) con IC por puentes
- Brecha al mejor conocido, tasa de exito dentro de 1 % y 5 %, perfil de desempeno
- Igual numero de evaluaciones (8000) con los historiales: evaluaciones = poblacion x iteraciones (verificado en los datos)
- Familias de pruebas de pruebas.csv"""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
import ast
plt = estilo()
d = pd.read_csv(CAMP / "corridas.csv")
PUENTE = mapa_caso_puente()   # tabla externa no publicada (SOCAV_DATOS_EXTERNOS)
d["puente"] = d.caso.map(PUENTE)
# verificacion evaluaciones = pop x len(historial)
d["hh"] = d.historial.map(lambda s: np.array([np.nan if v is None else v for v in ast.literal_eval(s.replace("NaN", "None"))], float))
d["nh"] = d.hh.map(len)
print("evaluaciones == pop*len(historial):", (d.evaluaciones == d["pop"] * d.nh).mean())
ALG = ["GA", "GWO", "PSO"]
esc = {"E2": ("E2", "determinista"), "E3": ("E3", "beta3.0")}
res_fr, res_w, res_gap, res_perf, res_budget = [], [], [], [], []

def pruebas(M, bloque):
    """M: DataFrame bloques x algoritmos (mediana de costo)."""
    fr = stats.friedmanchisquare(*[M[a] for a in ALG]); rk = M.rank(axis=1).mean()
    f = dict(bloques=bloque, n=len(M), chi2=fr.statistic, p=fr.pvalue, rangos={a: round(rk[a], 3) for a in ALG})
    ws = []
    for a, b in [("GA", "GWO"), ("GA", "PSO"), ("GWO", "PSO")]:
        dif = M[a] - M[b]
        try:
            w = stats.wilcoxon(M[a], M[b], method="exact")
        except Exception:
            w = stats.wilcoxon(M[a], M[b], method="approx")
        rel = ((M[a] / M[b] - 1) * 100)
        ws.append(dict(bloques=bloque, par=f"{a} vs {b}", n=len(M), W=w.statistic, p=w.pvalue, dif_mediana_pct=rel.median(),
                       n_a_favor_de_segundo=int((dif > 0).sum()), n_empates=int((dif == 0).sum())))
    ws = pd.DataFrame(ws); ws["p_holm"] = holm(ws.p); return f, ws

for en, (e, v) in esc.items():
    s = d[(d.escenario == e) & (d.variante == v)]
    sf = s[s.cumple]
    med = sf.groupby(["caso", "algoritmo"]).costo.median().unstack()[ALG].dropna()
    f, w = pruebas(med, "estribo"); f["escenario"] = en; res_fr.append(f); w["escenario"] = en; res_w.append(w)
    medp = med.groupby(med.index.map(PUENTE)).median()    # mediana de los dos estribos del puente
    f, w = pruebas(medp, "puente"); f["escenario"] = en; res_fr.append(f); w["escenario"] = en; res_w.append(w)
    # tamano de la diferencia con IC por puentes (diferencia relativa de medianas por estribo)
    for a, b in [("GA", "GWO"), ("GA", "PSO"), ("GWO", "PSO")]:
        rel = ((med[a] / med[b] - 1) * 100).values; gg = med.index.map(PUENTE).values
        lo, hi, _ = boot_puentes(lambda x: np.median(x), gg, NB, SEED, rel)
        res_w.append(pd.DataFrame([dict(escenario=en, bloques="IC por puentes de la dif. mediana (%)", par=f"{a} vs {b}", n=len(rel), dif_mediana_pct=np.median(rel), p=np.nan, W=np.nan, p_holm=np.nan, IC_inf=lo, IC_sup=hi)]))
    # brecha al mejor conocido (todas las corridas factibles del estribo, los 3 algoritmos)
    best = sf.groupby("caso").costo.min()
    s2 = s.copy(); s2["mejor"] = s2.caso.map(best); s2["brecha_pct"] = np.where(s2.cumple, (s2.costo / s2.mejor - 1) * 100, np.nan)
    for a in ALG:
        x = s2[s2.algoritmo == a]; n = len(x)
        res_gap.append(dict(escenario=en, algoritmo=a, corridas=n, factibles=int(x.cumple.sum()), brecha_mediana_pct=x.brecha_pct.median(),
                            brecha_media_pct=x.brecha_pct.mean(), brecha_p90_pct=x.brecha_pct.quantile(.9),
                            exito_1pct_sobre_factibles=100 * (x.brecha_pct <= 1).sum() / max(x.cumple.sum(), 1),
                            exito_1pct_sobre_todas=100 * (x.brecha_pct <= 1).sum() / n, exito_5pct_sobre_todas=100 * (x.brecha_pct <= 5).sum() / n,
                            encuentra_el_mejor_conocido_pct_estribos=100 * np.mean([(x[x.caso == c].brecha_pct <= 1e-9).any() for c in best.index])))
    # perfil de desempeno (Dolan-Moré) usando cada corrida como instancia; infactible = infinito
    r = (s2.costo / s2.mejor).where(s2.cumple, np.inf)
    taus = np.linspace(1, 1.5, 101)
    for a in ALG:
        ra = r[s2.algoritmo == a].values
        for t_ in taus:
            res_perf.append(dict(escenario=en, algoritmo=a, tau=t_, rho=np.mean(ra <= t_)))
    # igual numero de evaluaciones: costo del mejor hasta 8000 evaluaciones (GA/PSO: 100 iteraciones)
    B = 8000
    for _, x in s2.iterrows():
        k = min(int(B // x["pop"]), x.nh); hv = x["hh"][k - 1]
        res_budget.append(dict(escenario=en, caso=x.caso, puente=x.puente, algoritmo=x.algoritmo, semilla=x.semilla, costo_a_8000=hv,
                               costo_final=x.costo if x.cumple else np.nan, mejor=x["mejor"]))
FR = pd.DataFrame(res_fr); WW = pd.concat(res_w); GAP = pd.DataFrame(res_gap); PERF = pd.DataFrame(res_perf); BUD = pd.DataFrame(res_budget)
guardar(FR.astype({"rangos": str}), "I_friedman_estribo_vs_puente.csv"); guardar(WW, "I_wilcoxon_holm_estribo_vs_puente.csv")
guardar(GAP, "I_brecha_exito.csv"); guardar(PERF, "I_perfil_desempeno.csv")
print(FR.to_string()); print(WW.round(4).to_string()); print(GAP.round(2).to_string())
# a 8000 evaluaciones
bd = []
for en in esc:
    b = BUD[BUD.escenario == en].copy(); b["fact8000"] = b.costo_a_8000.notna()
    best = b.groupby("caso").costo_a_8000.min()
    # mediana por estribo y algoritmo a 8000 eval
    med = b.groupby(["caso", "algoritmo"]).costo_a_8000.median().unstack()[ALG].dropna()
    f, w = pruebas(med, "estribo (8000 ev.)"); f["escenario"] = en; w["escenario"] = en
    print(en, "A 8000 evaluaciones:", f["chi2"], f["p"], f["rangos"]); print(w.round(4).to_string())
    bd.append(w)
    gap8 = b.assign(g=lambda z: (z.costo_a_8000 / z.caso.map(b.groupby("caso").costo_a_8000.min()) - 1) * 100).groupby("algoritmo").g.agg(["median", "mean"])
    gap8["factibles_a_8000_pct"] = b.groupby("algoritmo").fact8000.mean() * 100; gap8["escenario"] = en
    print(gap8.round(2).to_string()); bd.append(gap8.reset_index())
guardar(pd.concat(bd), "I_igual_presupuesto_8000_evaluaciones.csv"); guardar(BUD.drop(columns=[]), "I_costo_a_8000_por_corrida.csv")
# figura perfil
fig, ax = plt.subplots(1, 2, figsize=(11, 4)); col = {"GA": "#d03b3b", "GWO": "#3987e5", "PSO": "#2b8a3e"}
for i, en in enumerate(esc):
    for a in ALG:
        z = PERF[(PERF.escenario == en) & (PERF.algoritmo == a)]; ax[i].plot(z.tau, z.rho, label=a, color=col[a])
    ax[i].set_title(f"Perfil de desempeño {en} (corridas guardadas)"); ax[i].set_xlabel("τ = costo / mejor conocido del estribo"); ax[i].set_ylabel("fracción de corridas con razón ≤ τ"); ax[i].legend()
fig.tight_layout(); fig.savefig(FIG / "I_perfil_desempeno.png", dpi=200); plt.close(fig)

# ---- familias de pruebas en pruebas.csv
pr = pd.read_csv(CAMP / "pruebas.csv")
fam = pr.groupby(["escenario", "variante", "prueba"]).agg(n_pruebas=("p", "size"), sig_p_cruda=("p", lambda x: (x < .05).sum()),
                                                            sig_holm=("p_holm", lambda x: (x < .05).sum()), con_holm=("p_holm", lambda x: x.notna().sum())).reset_index()
guardar(fam, "I_familias_pruebas_csv.csv")
tot = pr.groupby("prueba").agg(n=("p", "size"), p_menor_005=("p", lambda x: (x < .05).sum()), holm_no_nulo=("p_holm", lambda x: x.notna().sum()),
                               sig_holm=("p_holm", lambda x: (x < .05).sum())).reset_index()
guardar(tot, "I_resumen_pruebas_csv.csv"); print(len(pr), "pruebas"); print(tot.to_string())

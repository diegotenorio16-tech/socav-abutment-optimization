# Analisis de sensibilidad del modelo final (XGBoost-PSO) bajo LOBO.
# Fuente: ANALISIS_RESIDUOS_REGIMEN/tabla_completa_residuos_regimen.csv (pred_LOBO_s3 = modelo final)
import pandas as pd, numpy as np
from pathlib import Path
import os
ATIPICO = os.environ.get("SOCAV_PUENTE_ATIPICO", "")  # nombre no publicado; requiere la base completa
from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error
B = Path(__file__).resolve().parent
d = pd.read_csv(B.parent / "ANALISIS_RESIDUOS_REGIMEN" / "tabla_completa_residuos_regimen.csv")
d["pred"] = d["pred_LOBO_s3"]; d["y"] = d["y_real"]
rng = np.random.default_rng(42); NB = 5000

def met(s):
    y, p = s.y.values, s.pred.values
    return dict(n=len(s), puentes=s.Puente.nunique(), R2=r2_score(y, p),
                RMSE=np.sqrt(mean_squared_error(y, p)), MAE=mean_absolute_error(y, p),
                sesgo=np.mean(p - y), pct_conservador=100*np.mean(p >= y),
                pct_dentro_25=100*np.mean(np.abs(p-y)/y <= 0.25),
                pct_dentro_50=100*np.mean(np.abs(p-y)/y <= 0.50))

def ic_bootstrap_puentes(s):
    # bootstrap por puente (remuestrea puentes completos, coherente con LOBO)
    pts = s.Puente.unique(); out = {k: [] for k in ["R2", "RMSE", "MAE"]}
    g = {p: s[s.Puente == p] for p in pts}
    for _ in range(NB):
        m = pd.concat([g[p] for p in rng.choice(pts, len(pts), replace=True)])
        if m.y.nunique() < 2: continue
        r = met(m); [out[k].append(r[k]) for k in out]
    return {k: (np.percentile(v, 2.5), np.percentile(v, 97.5)) for k, v in out.items()}

filas = []
for nombre, s in [("Todos los estribos", d), ("Sin el puente atipico", d[~d.Puente.str.contains(ATIPICO, regex=False)] if ATIPICO else d)]:
    r = met(s); ic = ic_bootstrap_puentes(s)
    r.update({f"{k}_IC95": f"[{a:.3f}; {b:.3f}]" for k, (a, b) in ic.items()}); r["conjunto"] = nombre
    filas.append(r)
glob = pd.DataFrame(filas).set_index("conjunto")
glob.round(3).to_csv(B / "metricas_con_sin_puente_atipico.csv", encoding="utf-8-sig")

# Error por clases (analisis por rangos de la variable respuesta)
d["clase_dsh"] = pd.cut(d.y, [0, 1.0, 1.7, 5.0, 99], labels=["Pequena (<1.0)", "Media (1.0-1.7)", "Grande (1.7-5.0)", "Extrema (>5.0)"])
d["clase_Fr"] = pd.cut(d.Froude, [0, 0.4, 0.8, 9], labels=["Fr<0.4", "0.4-0.8", "Fr>0.8"])
d["clase_Lh"] = pd.cut(d.L_h, [-0.01, 2, 8, 999], labels=["L/h<2", "2-8", "L/h>8"])
tabs = []
for c in ["clase_dsh", "clase_Fr", "clase_Lh", "metodo"]:
    t = d.groupby(c, observed=True).apply(lambda s: pd.Series(met(s))).reset_index().rename(columns={c: "clase"})
    t.insert(0, "variable", c); tabs.append(t)
cl = pd.concat(tabs)[["variable", "clase", "n", "puentes", "MAE", "RMSE", "sesgo", "pct_conservador", "pct_dentro_50"]]
cl.round(3).to_csv(B / "error_por_clases.csv", index=False, encoding="utf-8-sig")
peso = (((d[d.Puente.str.contains(ATIPICO, regex=False)] if ATIPICO else d.iloc[0:0]).pipe(lambda s: (s.pred-s.y)**2)).sum() / ((d.pred-d.y)**2).sum())
with open(B / "RESUMEN.md", "w", encoding="utf-8") as f:
    f.write("# Sensibilidad del modelo final bajo LOBO\n\n")
    f.write(glob.round(3).to_markdown() + "\n\n")
    f.write(f"El puente atipico (2 de 59 estribos) aporta el {100*peso:.1f} % del error cuadratico total.\n\n")
    f.write("## Error por clases\n\n" + cl.round(3).to_markdown(index=False) + "\n")
print(open(B / "RESUMEN.md", encoding="utf-8").read())

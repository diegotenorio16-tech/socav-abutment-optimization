# -*- coding: utf-8 -*-
"""Items D y E. D: p de Holm por puentes (wilcoxon_holm_59.csv), Friedman, IC de la diferencia de MAE por puentes.
E: metricas de Briaud y de error relativo con IC por puentes. Entradas: predicciones LOBO guardadas. Sin entrenar."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
import json

P = pd.read_csv(LOBO / "predicciones_lobo_8_modelos.csv")
mods = list(P.columns[3:]); y = P.y_real.values; g = P.Puente.values
E = np.abs(P[mods].values - y[:, None])
# ---------------- D
W = pd.read_csv(LOBO / "wilcoxon_holm_59.csv")
fj = json.load(open(LOBO / "friedman_wilcoxon.json"))["59"]
# reproduce p por puentes
Ep = pd.DataFrame(E, columns=mods).groupby(g).mean()
filas = []
for j, nom in enumerate(mods[1:], start=1):
    wp = stats.wilcoxon(Ep.iloc[:, 0], Ep.iloc[:, j], method="approx")
    dif = E[:, 0] - E[:, j]
    lo, hi, _ = boot_puentes(lambda a: a.mean(), g, NB, SEED, dif)
    filas.append(dict(comparado=nom, p_bloques_puente_recalc=wp.pvalue, dMAE=dif.mean(), dMAE_IC_inf=lo, dMAE_IC_sup=hi))
R = pd.DataFrame(filas); R["p_Holm_puente_recalc"] = holm(R.p_bloques_puente_recalc)
R = W.merge(R, on="comparado")
R["coincide_p_Holm_puente"] = (R.p_Holm_puente - R.p_Holm_puente_recalc).abs() < 0.002
R["significativo_Holm_puente_0_05"] = R.p_Holm_puente_recalc < 0.05
guardar(R, "D_wilcoxon_holm_por_puente.csv")
print(R[["comparado", "p_Holm", "p_Holm_puente", "p_Holm_puente_recalc", "dMAE", "dMAE_IC_inf", "dMAE_IC_sup", "coincide_p_Holm_puente"]].round(4).to_string())
rk = pd.Series(fj["rango_medio"]).sort_values(); guardar(rk.rename("rango_medio").reset_index().rename(columns={"index": "modelo"}), "D_friedman_rangos.csv")
print(rk.to_string()); print({k: fj[k] for k in ["friedman_chi2", "friedman_p", "friedman_puentes_chi2", "friedman_puentes_p", "n_puentes"]})
# reproduce Friedman
fr = stats.friedmanchisquare(*E.T); frp = stats.friedmanchisquare(*Ep.values.T)
print("Friedman recalculado", fr, frp)

# ---------------- E
d = cargar_pred(); y, p, g = d.y_real.values, d.pred.values, d.Puente.values
SL = d.SL.values


def todas(y, p):
    e = p - y; lam = y / p
    ok = y != 0
    ssy = np.sum((y - y.mean()) ** 2)
    ly, lp = np.log(y), np.log(p)
    return dict(lambda_i_media=lam.mean(), lambda_i_COV=lam.std(ddof=1) / lam.mean(), lambda_i_mediana=np.median(lam),
                sesgo_medio=e.mean(), r_Pearson=np.corrcoef(y, p)[0, 1], MAPE_pct=100 * np.mean(np.abs(e) / y),
                mediana_err_rel_pct=100 * np.median(np.abs(e) / y), mediana_err_abs=np.median(np.abs(e)),
                pct_subest_severa_lt75=100 * np.mean(p < 0.75 * y), pct_subest_gt25=100 * np.mean(p < 0.75 * y),
                pct_subest_gt50=100 * np.mean(p < 0.5 * y),
                R2_ln=1 - np.sum((lp - ly) ** 2) / np.sum((ly - ly.mean()) ** 2), MAE=np.mean(np.abs(e)))


filas = []
for nom, mask in [("59 estribos", np.ones(59, bool)), ("57 sin puente atipico", ~SL)]:
    r = todas(y[mask], p[mask])
    for k, v in r.items():
        lo, hi, _ = boot_puentes(lambda a, b, k=k: todas(a, b)[k], g[mask], 2000, SEED, y[mask], p[mask])
        filas.append(dict(conjunto=nom, metrica=k, valor=v, IC95_inf=lo, IC95_sup=hi))
t = pd.DataFrame(filas); guardar(t, "E_metricas_briaud_y_relativas.csv")
print(t.pivot(index="metrica", columns="conjunto", values="valor").round(3).to_string())
ref = pd.read_csv(LOBO / "metricas_ampliadas_con_sin_puente_atipico.csv", index_col=0)
cmp_ = []
for k_csv, k_me in [("lambda_i_media", "lambda_i_media"), ("lambda_i_CV", "lambda_i_COV"), ("sesgo_medio", "sesgo_medio"), ("r_Pearson", "r_Pearson")]:
    for c, nom in zip(ref.columns, ["59 estribos", "57 sin puente atipico"]):
        mine = t[(t.conjunto == nom) & (t.metrica == k_me)].valor.values[0]
        cmp_.append(dict(metrica=k_me, conjunto=nom, csv=ref.loc[k_csv, c], recalculado=mine, coincide=abs(ref.loc[k_csv, c] - mine) < 5e-4))
guardar(pd.DataFrame(cmp_), "E_comparacion_con_csv.csv"); print(pd.DataFrame(cmp_).round(4).to_string())
# Por modelo (59): lambda_i, subestimacion
fil = []
for nom in mods:
    r = todas(y, P[nom].values); r["modelo"] = nom; fil.append(r)
guardar(pd.DataFrame(fil), "E_metricas_por_modelo_59.csv")

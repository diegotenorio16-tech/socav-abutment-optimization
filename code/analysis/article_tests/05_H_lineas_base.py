# -*- coding: utf-8 -*-
"""Item H. Linea base trivial (mediana/media por metodo bajo LOBO, formulas aplicadas siempre), ablacion y SHAP ya guardados.
Entradas: predicciones LOBO, aplicabilidad_formulas_59_estribos.csv, eliminacion_variable_lobo.csv, shap_media_abs_modelo_final.csv.
Las medianas/medias por metodo son estadisticos descriptivos, no modelos entrenados. Sin entrenar."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
d = cargar_pred(); y, g = d.y_real.values, d.Puente.values
R2f = lambda yy, pp: 1 - np.sum((pp - yy) ** 2) / np.sum((yy - yy.mean()) ** 2)
MAEf = lambda yy, pp: np.mean(np.abs(pp - yy))

def base_loo_puente(stat):
    out = np.empty(len(d))
    for i, (pt, me) in enumerate(zip(d.Puente, d.metodo)):
        o = d[(d.Puente != pt) & (d.metodo == me)]
        if len(o) == 0:
            o = d[d.Puente != pt]  # metodo sin otros casos: estadistico global fuera del puente
        out[i] = getattr(o.y_real, stat)()
    return out

lineas = {"Mediana por metodo (LOBO)": base_loo_puente("median"), "Media por metodo (LOBO)": base_loo_puente("mean"),
          "Mediana global fuera del puente (LOBO)": np.array([d[d.Puente != pt].y_real.median() for pt in d.Puente]),
          "Modelo final XGBoost-PSO (s3)": d.pred.values}
A = pd.read_csv(MOD / "CRITERIO_NORMATIVO" / "aplicabilidad_formulas_59_estribos.csv")
assert (A.puente.values == d.Puente.values).all()
for c, n in [("dsh_Froehlich_Kf1", "Aplicar siempre Froehlich (K=1, datos del expediente)"), ("dsh_HIRE_Kf1", "Aplicar siempre HIRE (K=1)"),
             ("dsh_Melville_Kf1", "Aplicar siempre Melville (K=1)"), ("dsh_Liu_Kf2_15", "Aplicar siempre Liu-Chang-Skinner")]:
    lineas[n] = A[c].values
filas = []
for n, p in lineas.items():
    ok = ~np.isnan(p); yy, pp, gg = y[ok], p[ok], g[ok]
    lo, hi, _ = boot_puentes(R2f, gg, 2000, SEED, yy, pp); lo2, hi2, _ = boot_puentes(MAEf, gg, 2000, SEED, yy, pp)
    filas.append(dict(linea_base=n, n=int(ok.sum()), R2=R2f(yy, pp), R2_IC_inf=lo, R2_IC_sup=hi, MAE=MAEf(yy, pp), MAE_IC_inf=lo2, MAE_IC_sup=hi2))
    if "Froehlich" in n:
        # solo en filas Froehlich del expediente (donde L es el del estribo y la formula reproduce al consultor)
        mk = (d.metodo == "Froehlich").values & ok
        filas.append(dict(linea_base=n + " solo filas Froehlich del expediente (circular)", n=int(mk.sum()), R2=R2f(y[mk], p[mk]), MAE=MAEf(y[mk], p[mk])))
        mk = (d.metodo == "Artamonov").values & ok
        filas.append(dict(linea_base=n + " solo filas Artamonov (L = ancho del cauce, no L')", n=int(mk.sum()), R2=R2f(y[mk], p[mk]), MAE=MAEf(y[mk], p[mk])))
t = pd.DataFrame(filas); guardar(t, "H_lineas_base.csv"); print(t.round(3).to_string())
# diferencia final vs mediana por metodo (errores absolutos pareados por puente)
ea = np.abs(d.pred.values - y); eb = np.abs(lineas["Mediana por metodo (LOBO)"] - y)
dfp = pd.DataFrame({"g": g, "a": ea, "b": eb}).groupby("g").mean()
w = stats.wilcoxon(dfp.a, dfp.b, method="approx"); lo, hi, _ = boot_puentes(lambda a: a.mean(), g, 5000, SEED, ea - eb)
print("Final vs mediana por metodo: dMAE", (ea - eb).mean(), [lo, hi], "Wilcoxon por puente p =", w.pvalue)
pd.DataFrame([dict(comparacion="Final - mediana por metodo (MAE)", dMAE=(ea - eb).mean(), IC_inf=lo, IC_sup=hi, p_wilcoxon_puentes=w.pvalue)]).to_csv(SAL / "H_final_vs_mediana_metodo.csv", index=False, encoding="utf-8-sig")
# constante por metodo en sub-conjuntos
for me in ["Artamonov", "Froehlich"]:
    mk = (d.metodo == me).values
    print(me, "R2 intra-metodo del modelo final", R2f(y[mk], d.pred.values[mk]), " de la mediana por metodo", R2f(y[mk], lineas['Mediana por metodo (LOBO)'][mk]))

abl = pd.read_csv(LOBO / "eliminacion_variable_lobo.csv"); abl["dR2_vs_completo"] = abl.R2_LOBO - abl.R2_LOBO.iloc[0]
guardar(abl, "H_ablacion_LOBO_copia.csv"); print(abl.round(4).to_string())
sh = pd.read_csv(LOBO / "shap_media_abs_modelo_final.csv", index_col=0).iloc[:, 0].sort_values(ascending=False)
sh = (sh / sh.sum() * 100).rename("pct_de_SHAP_total").to_frame().join(pd.read_csv(LOBO / "shap_media_abs_modelo_final.csv", index_col=0).iloc[:, 0].rename("media_abs_SHAP"))
guardar(sh.reset_index().rename(columns={"index": "variable"}), "H_shap_copia.csv"); print(sh.round(3).to_string())

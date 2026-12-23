# -*- coding: utf-8 -*-
"""Item C. Tabla de los 78 sitios de campo (USGS, Carolina del Sur) con ML (RF bloque Campo) y 4 formulas.
Entrada: merge_usgs_sitios_4_formulas.csv (predicciones YA guardadas) y comparacion_5_formulas_usgs.csv.
Metricas en pies como el script 07 original. IC por bootstrap de puentes (bn). Sin entrenar."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *

m = pd.read_csv(MOD / "resultados" / "merge_usgs_sitios_4_formulas.csv")
ref = pd.read_csv(MOD / "resultados" / "comparacion_5_formulas_usgs.csv", index_col=0)
print("n sitios", len(m), "puentes", m.bn.nunique())
y = m.obs_ft.values; g = m.bn.astype(str).values
mods = {"ML (Random Forest, bloque Campo)": "ml_ft", "Maryland (ABSCOUR, Laursen)": "maryland_ft",
        "HIRE (HEC-18)": "hire_ft", "Froehlich (1989, HEC-18)": "froehlich_ft",
        "Young et al. (2002, FHWA, no publicada)": "young_ft"}
R2 = lambda yy, pp: 1 - np.sum((pp - yy) ** 2) / np.sum((yy - yy.mean()) ** 2)
MAE = lambda yy, pp: np.mean(np.abs(pp - yy))
MAPE = lambda yy, pp: 100 * np.mean(np.abs(pp - yy) / yy)
filas = []; err = {}
for nom, col in mods.items():
    p = m[col].values; mt = metricas(y, p); err[nom] = np.abs(p - y)
    r = ref.loc[nom]
    ic = boot_puentes(R2, g, NB, SEED, y, p); icm = boot_puentes(MAE, g, NB, SEED, y, p)
    filas.append(dict(modelo=nom, n=len(y), puentes=len(np.unique(g)), R2=mt["R2"], R2_IC_inf=ic[0], R2_IC_sup=ic[1],
                      RMSE_ft=mt["RMSE"], MAE_ft=mt["MAE"], MAE_IC_inf=icm[0], MAE_IC_sup=icm[1],
                      MAPE_pct=mt["MAPE"], mediana_err_rel_pct=mt["mediana_err_rel"],
                      sesgo_ft=mt["sesgo"], pct_subpredicho=100 * np.mean(p < y),
                      R2_csv_original=r["R2"], MAPE_csv_original=r["MAPE_%"],
                      coincide_csv=bool(abs(mt["R2"] - r["R2"]) < 1e-6 and abs(mt["MAPE"] - r["MAPE_%"]) < 1e-4)))
t = pd.DataFrame(filas); guardar(t, "C_campo_78_sitios.csv")
print(t[["modelo", "R2", "R2_IC_inf", "R2_IC_sup", "MAE_ft", "MAPE_pct", "mediana_err_rel_pct", "pct_subpredicho", "coincide_csv"]].round(3).to_string())

# ML frente a cada formula: Wilcoxon pareado de errores absolutos (por sitio y por puente) con Holm
ml = err["ML (Random Forest, bloque Campo)"]; pr = []
for nom in list(mods)[1:]:
    w = stats.wilcoxon(ml, err[nom], method="approx")
    d = pd.DataFrame({"g": g, "a": ml, "b": err[nom]}).groupby("g").mean()
    wp = stats.wilcoxon(d.a, d.b, method="approx")
    pr.append(dict(comparacion=f"ML vs {nom}", p_sitios=w.pvalue, p_puentes=wp.pvalue, mediana_dif_ft=np.median(ml - err[nom]),
                   n_puentes=len(d)))
pr = pd.DataFrame(pr); pr["p_Holm_sitios"] = holm(pr.p_sitios); pr["p_Holm_puentes"] = holm(pr.p_puentes)
guardar(pr, "C_campo_wilcoxon_ML_vs_formulas.csv"); print(pr.round(5).to_string())

# Referencia: predecir la media del campo (R2 = 0 por construccion) y la mediana
print("MAE predecir la media observada:", np.mean(np.abs(y - y.mean())), " MAE predecir mediana:", np.mean(np.abs(y - np.median(y))))
pd.DataFrame([dict(MAE_media=np.mean(np.abs(y - y.mean())), MAE_mediana=np.median(y) and np.mean(np.abs(y - np.median(y))))]).to_csv(SAL / "C_campo_linea_base_media.csv", index=False)

# Laboratorio: solo hay resumen guardado (sin predicciones por fila): se reporta tal cual
lab = pd.read_csv(MOD / "resultados" / "comparacion_vs_formulas_empiricas.csv", index_col=0)
guardar(lab.reset_index().rename(columns={"index": "modelo"}), "C_laboratorio_resumen_guardado.csv")
print(lab.round(3).to_string())

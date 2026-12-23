# -*- coding: utf-8 -*-
"""
Analisis estadistico ampliado del modelo final (XGBoost-PSO, semilla 3) bajo LOBO.
Amplia sensibilidad_lobo.py (12-nov-2026). 100 % CPU (CUDA_VISIBLE_DEVICES="").

1) Metricas sobre 59 y 57 estribos (sin el puente atipico): R2 (= NSE, misma formula), RMSE, MAE,
   KGE (Gupta et al. 2009), indice de Willmott d (1981), factor de sesgo (Briaud et al. 2014),
   % subpredicho, % dentro de +-25 % y +-50 %. IC 95 % por bootstrap remuestreando PUENTES
   (5000 remuestreos, semilla 42).
2) Error por clases (ds/h, Fr, L/h, metodo) con n y numero de puentes.
3) Comparacion entre modelos bajo LOBO: se regeneran las predicciones LOBO por estribo de las
   lineas base y de los optimizadores (no existian por estribo; solo existian con LOO por fila),
   con las configuraciones y semillas de los scripts originales (15, 35, 05). Friedman sobre el
   error absoluto (bloques = estribos; control con bloques = puentes) y Wilcoxon pareado del
   modelo final contra cada uno, con correccion de Holm.
   NO se compara contra las formulas empiricas en el Modulo B: la socavacion "real" de cada
   estribo es la que el expediente calculo con esas mismas formulas (circularidad).
4) Figuras: observado vs predicho con bandas, error por puente, Taylor, SHAP y eliminacion de
   una variable con LOBO (hiperparametros fijos de la semilla 3, sin reoptimizar).
"""
import os
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import json
import warnings
warnings.filterwarnings("ignore")
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import r2_score
from sklearn.model_selection import LeaveOneGroupOut, cross_val_predict
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

B = Path(__file__).resolve().parent
FIG = B / "figuras"; FIG.mkdir(exist_ok=True)
XLSX = __import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "02_DATA_PERUANA_Modulo_B_5_variables.xlsx")
TAB = B.parent / "ANALISIS_RESIDUOS_REGIMEN" / "tabla_completa_residuos_regimen.csv"
NB, SEED = 5000, 42

# ---------------------------------------------------------------- datos
d = pd.read_csv(TAB)
ent = pd.read_excel(XLSX, sheet_name="Entrada_al_modelo_5_variables")
assert len(d) == len(ent) == 59 and (d.Puente.values == ent.Puente.values).all()
OBJ = [c for c in ent.columns if c.startswith("OBJETIVO")][0]
MET = [c for c in ent.columns if c.startswith("Metodo")][0]
assert np.allclose(ent[OBJ].values, d.y_real.values)
grupos = ent.Puente.values
dm = pd.get_dummies(ent.drop(columns=["Puente", "Estribo"]), columns=[MET])
COLS = [c for c in dm.columns if c != OBJ]
X = dm[COLS].values.astype(float); y = dm[OBJ].values
ATIPICO = os.environ.get("SOCAV_PUENTE_ATIPICO", "")  # nombre no publicado
SL = (d.Puente.str.contains(ATIPICO, regex=False).values if ATIPICO else np.zeros(len(d), bool))
logo = LeaveOneGroupOut()


# ---------------------------------------------------------------- metricas
def metricas(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    e = p - y
    r = np.corrcoef(y, p)[0, 1]
    alpha, beta = p.std() / y.std(), p.mean() / y.mean()
    lam_i = y / p
    return dict(
        n=len(y),
        R2=r2_score(y, p),                               # = NSE (Nash y Sutcliffe 1970)
        RMSE=np.sqrt(np.mean(e ** 2)), MAE=np.mean(np.abs(e)),
        KGE=1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2),
        d_Willmott=1 - np.sum(e ** 2) / np.sum((np.abs(p - y.mean()) + np.abs(y - y.mean())) ** 2),
        r_Pearson=r,
        sesgo_medio=e.mean(),
        lambda_medias=y.mean() / p.mean(),               # media medida / media predicha
        lambda_i_media=lam_i.mean(), lambda_i_CV=lam_i.std(ddof=1) / lam_i.mean(),
        pct_subpredicho=100 * np.mean(p < y), pct_lado_seguro=100 * np.mean(p >= y),
        pct_dentro_25=100 * np.mean(np.abs(e) / y <= 0.25),
        pct_dentro_50=100 * np.mean(np.abs(e) / y <= 0.50),
    )


def bootstrap_puentes(yv, pv, g, claves=("R2", "RMSE", "MAE", "KGE", "d_Willmott")):
    rng = np.random.default_rng(SEED)
    pts = np.unique(g); idx = {k: np.where(g == k)[0] for k in pts}
    out = {k: [] for k in claves}
    for _ in range(NB):
        sel = np.concatenate([idx[k] for k in rng.choice(pts, len(pts), replace=True)])
        if np.unique(yv[sel]).size < 2:
            continue
        m = metricas(yv[sel], pv[sel])
        for k in claves:
            out[k].append(m[k])
    return {k: (np.percentile(v, 2.5), np.percentile(v, 97.5)) for k, v in out.items()}


pred_final = d.pred_LOBO_s3.values
filas = []
for nombre, mask in [("59 estribos (32 puentes)", np.ones(59, bool)), ("57 estribos sin puente atipico (31 puentes)", ~SL)]:
    m = metricas(y[mask], pred_final[mask]); m["puentes"] = len(np.unique(grupos[mask]))
    ic = bootstrap_puentes(y[mask], pred_final[mask], grupos[mask])
    for k, (a, b) in ic.items():
        m[f"{k}_IC95_inf"], m[f"{k}_IC95_sup"] = a, b
    m["conjunto"] = nombre; filas.append(m)
glob = pd.DataFrame(filas).set_index("conjunto")
glob.T.round(4).to_csv(B / "metricas_ampliadas_con_sin_puente_atipico.csv", encoding="utf-8-sig")
peso_SL = np.sum((pred_final[SL] - y[SL]) ** 2) / np.sum((pred_final - y) ** 2)

# ---------------------------------------------------------------- clases
d["pred"] = pred_final
d["clase_dsh"] = pd.cut(d.y_real, [0, 1.0, 1.7, 5.0, 99], labels=["<1.0", "1.0-1.7", "1.7-5.0", ">5.0"])
d["clase_Fr"] = pd.cut(d.Froude, [0, 0.4, 0.8, 9], labels=["<0.4", "0.4-0.8", ">0.8"])
d["clase_Lh"] = pd.cut(d.L_h, [-0.01, 2, 8, 999], labels=["<2", "2-8", ">8"])
tabs = []
for c in ["clase_dsh", "clase_Fr", "clase_Lh", "metodo"]:
    for k, s in d.groupby(c, observed=True):
        e = s.pred - s.y_real
        tabs.append(dict(variable=c, clase=k, n=len(s), puentes=s.Puente.nunique(), MAE=np.mean(np.abs(e)),
                         sesgo=e.mean(), pct_lado_seguro=100 * np.mean(e >= 0),
                         pct_dentro_50=100 * np.mean(np.abs(e) / s.y_real <= 0.5)))
clases = pd.DataFrame(tabs)
clases.round(3).to_csv(B / "error_por_clases_ampliado.csv", index=False, encoding="utf-8-sig")

# rango de validez: percentiles de ds/h sin el puente atipico
rango = dict(min_57=y[~SL].min(), max_57=y[~SL].max(), p05=np.percentile(y, 5), p95=np.percentile(y, 95),
             max_sin_SL=y[~SL].max(), siguiente=np.sort(y)[-3])

# ---------------------------------------------------------------- modelos bajo LOBO
def xgb(n, md, lr, ss):
    return XGBRegressor(n_estimators=int(n), max_depth=int(md), learning_rate=lr, subsample=ss,
                        random_state=42, n_jobs=1)

cfg = json.load
R = __import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "optimizadores_semillas")
def params(f):
    j = json.load(open(os.path.join(R, f)))
    return j["n_estimators"], j["max_depth"], j["learning_rate"], j["subsample"]

pl = json.load(open(__import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "PSO_LOBO_fitness_D0_s3.json")))["mejores_hiperparametros"]
MODELOS = {
    "XGBoost-PSO LOBO (final, s3)": lambda: xgb(pl["n_estimators"], pl["max_depth"], pl["learning_rate"], pl["subsample"]),
    "XGBoost-PSO LOO (s1)": lambda: xgb(*params("PSO_D0_s1.json")),
    "XGBoost-GA LOO (s1)": lambda: xgb(*params("GA_D0_s1.json")),
    "XGBoost-GWO LOO (s2)": lambda: xgb(*params("GWO_D0_s2.json")),
    "XGBoost GridSearch": lambda: xgb(*params("GridSearch_D0_s0.json")),
    "XGBoost sin afinar": lambda: xgb(200, 4, 0.05, 1.0),
    "Random Forest sin afinar": lambda: RandomForestRegressor(n_estimators=300, min_samples_leaf=2, random_state=42, n_jobs=1),
    "Red neuronal MLP (16-8)": lambda: make_pipeline(StandardScaler(), MLPRegressor(hidden_layer_sizes=(16, 8), max_iter=3000,
                                                                                    random_state=42, early_stopping=True)),
}
preds = {}
for nom, ctor in MODELOS.items():
    preds[nom] = cross_val_predict(ctor(), X, y, cv=logo, groups=grupos)
P = pd.DataFrame(preds); P.insert(0, "y_real", y); P.insert(0, "Estribo", ent.Estribo.values); P.insert(0, "Puente", grupos)
P.to_csv(B / "predicciones_lobo_8_modelos.csv", index=False, encoding="utf-8-sig")
assert np.allclose(P["XGBoost-PSO LOBO (final, s3)"], pred_final, atol=1e-5), "No se reproduce la prediccion oficial s3"

comp = []
for nom in MODELOS:
    for etiqueta, mask in [("59", np.ones(59, bool)), ("57", ~SL)]:
        m = metricas(y[mask], P[nom].values[mask]); m.update(modelo=nom, conjunto=etiqueta); comp.append(m)
comp = pd.DataFrame(comp)
comp.round(4).to_csv(B / "metricas_lobo_8_modelos.csv", index=False, encoding="utf-8-sig")


def holm(pv):
    pv = np.asarray(pv); o = np.argsort(pv); m = len(pv); adj = np.empty(m); run = 0
    for r, i in enumerate(o):
        run = max(run, min(1, (m - r) * pv[i])); adj[i] = run
    return adj


pruebas = {}
for etiqueta, mask in [("59", np.ones(59, bool)), ("57", ~SL)]:
    E = np.abs(P[list(MODELOS)].values[mask] - y[mask][:, None])
    fr = stats.friedmanchisquare(*E.T)
    Ep = pd.DataFrame(E, columns=list(MODELOS)).groupby(grupos[mask]).mean()  # bloques = puentes
    frp = stats.friedmanchisquare(*Ep.values.T)
    rangos = pd.DataFrame(E, columns=list(MODELOS)).rank(axis=1).mean()
    fin = E[:, 0]; filas_w = []
    for j, nom in enumerate(list(MODELOS)[1:], start=1):
        w = stats.wilcoxon(fin, E[:, j], method="approx")
        r_ef = abs(w.zstatistic) / np.sqrt(len(fin))
        wp = stats.wilcoxon(Ep.iloc[:, 0], Ep.iloc[:, j], method="approx")
        filas_w.append(dict(comparado=nom, MAE_final=fin.mean(), MAE_otro=E[:, j].mean(),
                            mediana_dif=np.median(fin - E[:, j]), W=w.statistic, z=w.zstatistic, p=w.pvalue, r=r_ef,
                            p_bloques_puente=wp.pvalue))
    W = pd.DataFrame(filas_w); W["p_Holm"] = holm(W.p); W["p_Holm_puente"] = holm(W.p_bloques_puente)
    W.round(4).to_csv(B / f"wilcoxon_holm_{etiqueta}.csv", index=False, encoding="utf-8-sig")
    pruebas[etiqueta] = dict(friedman_chi2=fr.statistic, friedman_p=fr.pvalue, k=E.shape[1], n_bloques=E.shape[0],
                             friedman_puentes_chi2=frp.statistic, friedman_puentes_p=frp.pvalue, n_puentes=len(Ep),
                             rango_medio=rangos.round(3).to_dict(), wilcoxon=W.round(4).to_dict("records"))
json.dump(pruebas, open(B / "friedman_wilcoxon.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False, default=float)

# ---------------------------------------------------------------- eliminacion de una variable (LOBO)
base_cols = {"Numero de Froude": [c for c in COLS if c.startswith("Numero de Froude")],
             "L/h": [c for c in COLS if c.startswith("Relacion longitud")],
             "d50/h": [c for c in COLS if c.startswith("Relacion diametro")],
             "Tipo de suelo": [c for c in COLS if c.startswith("Tipo de suelo")],
             "Metodo de calculo": [c for c in COLS if c.startswith(MET)]}
assert all(len(v) > 0 for v in base_cols.values()), base_cols
drop = [dict(variable="(ninguna)", R2_LOBO=r2_score(y, pred_final))]
for nom, cs in base_cols.items():
    keep = [i for i, c in enumerate(COLS) if c not in cs]
    p = cross_val_predict(MODELOS["XGBoost-PSO LOBO (final, s3)"](), X[:, keep], y, cv=logo, groups=grupos)
    drop.append(dict(variable=nom, R2_LOBO=r2_score(y, p), MAE_LOBO=np.mean(np.abs(p - y))))
pd.DataFrame(drop).round(4).to_csv(B / "eliminacion_variable_lobo.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- figuras
BLUE_250, BLUE_400, BLUE_650 = "#86b6ef", "#3987e5", "#104281"
INK, INK2, MUTED, GRID, SURF, RED = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#ffffff", "#d03b3b"
plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "Arial", "DejaVu Sans"],
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "text.color": INK, "figure.facecolor": SURF, "axes.facecolor": SURF, "font.size": 10})


# DEC="." genera la version con punto decimal; por defecto coma (articulo).
SEP = os.environ.get("DEC", ",")
SUF = "_tesis" if SEP == "." else ""


def guardar(fig, nombre):
    for ext in ("png", "pdf"):
        fig.savefig(FIG / f"{nombre}{SUF}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)


# (a) observado vs predicho con bandas
fig, ax = plt.subplots(figsize=(6.0, 5.6))
lo, hi = 0.12, 14
xx = np.geomspace(lo, hi, 200)
ax.fill_between(xx, xx * 0.5, xx * 1.5, color=BLUE_250, alpha=0.18, lw=0, label="Banda ±50 %")
ax.fill_between(xx, xx * 0.75, xx * 1.25, color=BLUE_250, alpha=0.35, lw=0, label="Banda ±25 %")
ax.plot(xx, xx, ls="--", color=INK2, lw=1.1, label="Línea 1:1")
ax.scatter(y[~SL], pred_final[~SL], s=34, color=BLUE_400, edgecolor="white", lw=0.6, zorder=3, label="Estribos (57)")
ax.scatter(y[SL], pred_final[SL], s=60, marker="D", color=RED, edgecolor="white", lw=0.6, zorder=4, label="Puente atípico (2)")
for yi, pi, t in zip(y[SL], pred_final[SL], d.Estribo.values[SL]):
    ax.annotate(f"Puente atípico {t.lower()}.", (yi, pi), xytext=(-8, 9), textcoords="offset points", ha="right", fontsize=8, color=RED)
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter
tk = [0.2, 0.5, 1, 2, 5, 10]
for a_ in (ax.xaxis, ax.yaxis):
    a_.set_major_locator(FixedLocator(tk)); a_.set_minor_formatter(NullFormatter())
    a_.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", SEP)))
ax.set_xlabel("$d_s/h$ del expediente"); ax.set_ylabel("$d_s/h$ estimado sin el puente (LOBO)")
ax.grid(True, which="major", color=GRID, lw=0.6); ax.set_axisbelow(True)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.legend(loc="upper left", frameon=False, fontsize=8.5)
guardar(fig, "fig_obs_vs_pred_lobo_bandas")

# (b) error absoluto por puente
d["err"] = np.abs(pred_final - y)
orden = d.groupby("Puente").err.mean().sort_values()
fig, ax = plt.subplots(figsize=(6.6, 7.4))
pos = {p: i for i, p in enumerate(orden.index)}
ax.barh(range(len(orden)), orden.values, color=[RED if (bool(ATIPICO) and ATIPICO in p) else BLUE_250 for p in orden.index], height=0.65, zorder=2)
ax.scatter(d.err, d.Puente.map(pos), s=14, color=INK2, zorder=3, label="Estribo")
ax.axvline(np.mean(d.err), color=INK2, ls="--", lw=1, label=f"MAE global = {np.mean(d.err):.3f}".replace(".", SEP))
ax.set_yticks(range(len(orden))); ax.set_yticklabels(list(orden.index), fontsize=8)
ax.set_xlabel("Error absoluto en $d_s/h$ (puente dejado fuera del entrenamiento)")
ax.grid(True, axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.legend(loc="lower right", frameon=False, fontsize=8.5)
guardar(fig, "fig_error_por_puente_lobo")

# (c) diagrama de Taylor (8 modelos, 59 estribos)
sd_o = y.std()
fig = plt.figure(figsize=(6.2, 5.4)); ax = fig.add_subplot(111, polar=True)
ax.set_thetamin(0); ax.set_thetamax(90)
smax = 1.6
for rr in np.arange(0.25, smax + 0.01, 0.25):
    pass
ax.set_rlim(0, smax)
ax.set_rgrids([0.4, 0.8, 1.2, 1.6], labels=["0,4", "0,8", "1,2", "1,6"], fontsize=8)
corr_ticks = np.array([0, 0.2, 0.4, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99, 1.0])
ax.set_thetagrids(np.degrees(np.arccos(corr_ticks)), labels=[f"{c:g}".replace(".", ",") for c in corr_ticks], fontsize=8)
th = np.linspace(0, np.pi / 2, 200)
for rc in (0.5, 1.0, 1.5):  # isolineas de RMSD centrado normalizado
    xs = 1 + rc * np.cos(np.linspace(0, np.pi, 200)); ys = rc * np.sin(np.linspace(0, np.pi, 200))
    rr, tt = np.hypot(xs, ys), np.arctan2(ys, xs); ok = (rr <= smax) & (tt <= np.pi / 2)
    ax.plot(tt[ok], rr[ok], color=GRID, lw=0.8, ls=":")
ax.plot(th, np.ones_like(th), color=INK2, lw=0.8, ls="--")
ax.plot([0], [1.0], marker="*", ms=13, color=INK, ls="", label="Expedientes (referencia)")
mk = ["o", "s", "^", "v", "P", "X", "D", "h"]
cols = [RED, BLUE_650, BLUE_400, BLUE_250, "#6c757d", "#adb5bd", "#2b8a3e", "#e8590c"]
for (nom, m_, c_) in zip(MODELOS, mk, cols):
    p = P[nom].values; r = np.corrcoef(y, p)[0, 1]
    ax.plot(np.arccos(r), p.std() / sd_o, marker=m_, ms=8, color=c_, ls="", label=nom)
ax.set_xlabel("Desviación estándar normalizada"); ax.xaxis.set_label_coords(0.5, -0.08)
ax.text(np.radians(52), smax * 1.10, "Correlación", fontsize=9, color=INK2, rotation=-38)
ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False, fontsize=8)
guardar(fig, "fig_taylor_lobo_8_modelos")

# (d) SHAP del modelo final entrenado con los 59 estribos
try:
    import shap
    mod = MODELOS["XGBoost-PSO LOBO (final, s3)"]().fit(X, y)
    sv = shap.TreeExplainer(mod).shap_values(X)
    agr = {k: np.abs(sv[:, [COLS.index(c) for c in v]].sum(axis=1)).mean() for k, v in base_cols.items()}
    agr = pd.Series(agr).sort_values()
    agr.round(4).to_csv(B / "shap_media_abs_modelo_final.csv", encoding="utf-8-sig")
    fig, ax = plt.subplots(figsize=(6.0, 3.2))
    ax.barh(agr.index, agr.values, color=BLUE_400, height=0.6)
    ax.set_xlabel("Media de |SHAP| sobre $d_s/h$ (59 estribos)")
    ax.grid(True, axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    guardar(fig, "fig_shap_modelo_final")
except Exception as exc:
    print("SHAP no disponible:", exc)

# ---------------------------------------------------------------- resumen
with open(B / "RESUMEN_ESTADISTICA_AMPLIADA.md", "w", encoding="utf-8") as f:
    f.write("# Estadistica ampliada del modelo final bajo LOBO (12-nov-2026)\n\n")
    f.write("Generado por `estadistica_lobo_ampliada.py` (CPU). R2 = NSE (misma formula).\n\n")
    f.write(glob.T.round(3).to_markdown() + "\n\n")
    f.write(f"El puente atipico aporta el {100*peso_SL:.1f} % del error cuadratico total.\n\n")
    f.write(f"Rango ds/h: {json.dumps({k: round(float(v),3) for k,v in rango.items()})}\n\n")
    f.write("## Error por clases\n\n" + clases.round(3).to_markdown(index=False) + "\n\n")
    f.write("## Modelos bajo LOBO (59 y 57)\n\n" + comp[["modelo", "conjunto", "R2", "RMSE", "MAE", "KGE", "d_Willmott", "pct_subpredicho"]].round(3).to_markdown(index=False) + "\n\n")
    f.write("## Friedman y Wilcoxon-Holm\n\n```\n" + json.dumps(pruebas, indent=1, ensure_ascii=False, default=float) + "\n```\n\n")
    f.write("## Eliminacion de una variable (LOBO, hiperparametros s3 fijos)\n\n" + pd.DataFrame(drop).round(4).to_markdown(index=False) + "\n")
print(open(B / "RESUMEN_ESTADISTICA_AMPLIADA.md", encoding="utf-8").read())

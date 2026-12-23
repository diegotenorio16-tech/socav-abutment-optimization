# -*- coding: utf-8 -*-
"""
Analisis de sensibilidad del Modulo B a la version del dataset.

Mismo PSO-XGBoost que 19_pso_xgboost_modulo_b.py (mismos limites, mismas
semillas, misma evaluacion final Leave-One-Out). Las versiones se definieron
ANTES de ver resultados, cada una por un criterio tecnico, y se reportan
TODAS -- no solo la de mayor R2 -- para que la eleccion sea defendible.

  V1 Completo auditado ........ todas las filas auditadas.
  V2 Solo Artamonov ........... la variable objetivo sale de una sola
                                formula (no mezcla Froehlich/HIRE/etc.).
  V3 Solo Tr = 500 anios ...... periodo de retorno exigido por el Manual
                                de Puentes para socavacion; excluye los
                                puentes con otro Tr (no hay entre los publicados).
  V4 Solo suelo no cohesivo ... Lischtvan-Lebediev rama no cohesiva; los
                                cohesivos siguen otra ley de erosion.
  V5 Solo verificados en pagina  excluye los puentes cuyos
                                valores se validaron por consistencia
                                aritmetica y no sobre la pagina misma.
  V6 Sin atipicos de So/h ..... excluye filas con So/h > Q3 + 3*IQR
                                (criterio estadistico estandar, fijado antes).
"""
import runpy
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datos_externos import meta_estribo   # tabla de metodo/suelo por estribo: no se publica (SOCAV_DATOS_EXTERNOS)
import warnings
warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
from xgboost import XGBRegressor
from sklearn.model_selection import KFold, LeaveOneOut, cross_val_predict
from sklearn.metrics import r2_score, mean_absolute_error

G = 9.81
M = __import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "")

ns10 = runpy.run_path(M + r"\10_validacion_uniformizada.py")
puentes = ns10["puentes"]

META = meta_estribo()

TR_NO_500 = set()   # ningun puente de los publicados tiene Tr distinto de 500
VERIF_ARITMETICA = set()   # ninguno de los puentes publicados

rows = []
for p in puentes:
    h = p["Ho_estribo"]
    meta = META.get((p["puente"], p["margen"]))
    if np.isnan(p["L"]) or h <= 0 or meta is None:
        continue
    rows.append(dict(puente=p["puente"], margen=p["margen"],
                     Fr=p["V"] / np.sqrt(G * h), L_h=p["L"] / h, d50_h=(p["d50_mm"] / 1000.0) / h,
                     cohesivo=meta["cohesivo"], metodo=meta["metodo"], ds_h=p["So"] / h))
base = pd.DataFrame(rows)

q1, q3 = base.ds_h.quantile([0.25, 0.75])
lim_atipico = q3 + 3 * (q3 - q1)

VERSIONES = {
    "V1 Completo auditado": base,
    "V2 Solo Artamonov": base[base.metodo == "Artamonov"],
    "V3 Solo Tr=500": base[~base.puente.isin(TR_NO_500)],
    "V4 Solo no cohesivo": base[base.cohesivo == 0],
    "V5 Solo verificados en pagina": base[~base.puente.isin(VERIF_ARITMETICA)],
    "V6 Sin atipicos So/h": base[base.ds_h <= lim_atipico],
}

BOUNDS = np.array([[30, 300], [2, 8], [0.01, 0.3], [0.5, 1.0]])
N_PART, N_ITER = 20, 30
W, C1, C2 = 0.6, 1.5, 1.5


def pso_xgb(X, y):
    np.random.seed(42)
    kf = KFold(n_splits=5, shuffle=True, random_state=1)

    def fitness(prm):
        m = XGBRegressor(n_jobs=1, n_estimators=int(round(prm[0])), max_depth=int(round(prm[1])),
                         learning_rate=prm[2], subsample=prm[3], random_state=42)
        return r2_score(y, cross_val_predict(m, X, y, cv=kf))

    pos = np.random.uniform(BOUNDS[:, 0], BOUNDS[:, 1], size=(N_PART, 4))
    vel = np.zeros((N_PART, 4))
    pb_pos, pb_val = pos.copy(), np.array([fitness(p) for p in pos])
    g_pos, g_val = pb_pos[np.argmax(pb_val)].copy(), pb_val.max()
    for _ in range(N_ITER):
        r1, r2 = np.random.rand(N_PART, 4), np.random.rand(N_PART, 4)
        vel = W * vel + C1 * r1 * (pb_pos - pos) + C2 * r2 * (g_pos - pos)
        pos = np.clip(pos + vel, BOUNDS[:, 0], BOUNDS[:, 1])
        vals = np.array([fitness(p) for p in pos])
        mej = vals > pb_val
        pb_pos[mej], pb_val[mej] = pos[mej], vals[mej]
        if pb_val.max() > g_val:
            g_val, g_pos = pb_val.max(), pb_pos[np.argmax(pb_val)].copy()
    best = dict(n_estimators=int(round(g_pos[0])), max_depth=int(round(g_pos[1])),
                learning_rate=round(g_pos[2], 4), subsample=round(g_pos[3], 3))
    pred = cross_val_predict(XGBRegressor(n_jobs=1, random_state=42, **best), X, y, cv=LeaveOneOut())
    return r2_score(y, pred), mean_absolute_error(y, pred), best


resultados = []
for nombre, df in VERSIONES.items():
    enc = pd.get_dummies(df, columns=["metodo"], prefix="metodo")
    cols = ["Fr", "L_h", "d50_h", "cohesivo"] + [c for c in enc.columns if c.startswith("metodo_")]
    cols = [c for c in cols if enc[c].nunique() > 1]
    X, y = enc[cols].values.astype(float), enc["ds_h"].values
    r2, mae, best = pso_xgb(X, y)
    resultados.append(dict(Version=nombre, n=len(y), puentes=df.puente.nunique(),
                           R2_LOO=round(r2, 3), MAE_LOO=round(mae, 3), hiperparametros=best))
    print(f"{nombre:32s} n={len(y):3d} puentes={df.puente.nunique():3d}  R2_LOO={r2:.3f}  MAE={mae:.3f}", flush=True)

res = pd.DataFrame(resultados)
print("\n" + "=" * 78)
print("RESUMEN -- PSO-XGBoost por version del dataset (Leave-One-Out)")
print("=" * 78)
print(res.drop(columns="hiperparametros").to_string(index=False))
print(f"\nUmbral de atipicos So/h (Q3+3*IQR): {lim_atipico:.2f}")
res.to_csv(M + r"\resultados\versiones_dataset_modulo_b.csv", index=False, encoding="utf-8-sig")
print("Guardado: resultados\\versiones_dataset_modulo_b.csv")

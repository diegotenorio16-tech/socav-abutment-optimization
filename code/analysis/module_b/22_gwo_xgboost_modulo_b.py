# -*- coding: utf-8 -*-
"""
Tercer metaheuristico para Modulo B: Grey Wolf Optimizer (GWO), para
comparar contra PSO (0.518) y GA (0.495) -- mismo protocolo, mismos
4 hiperparametros, misma validacion externa (Leave-One-Out).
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

np.random.seed(42)
G = 9.81

ns10 = runpy.run_path(__import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "10_validacion_uniformizada.py"))
puentes = ns10["puentes"]
META = meta_estribo()
META.update(ns10.get("META_NUEVOS", {}))
rows = []
for p in puentes:
    h = p["Ho_estribo"]
    if np.isnan(p["L"]) or h <= 0: continue
    meta = META.get((p["puente"], p["margen"]))
    if meta is None: continue
    Fr = p["V"]/np.sqrt(G*h); L_h = p["L"]/h; d50_h = (p["d50_mm"]/1000.0)/h; ds_h = p["So"]/h
    rows.append(dict(Fr=Fr, L_h=L_h, d50_h=d50_h, cohesivo=meta["cohesivo"], metodo=meta["metodo"], ds_h=ds_h))
df = pd.DataFrame(rows)
df_enc = pd.get_dummies(df, columns=["metodo"], prefix="metodo")
feat_cols = ["Fr","L_h","d50_h","cohesivo"] + [c for c in df_enc.columns if c.startswith("metodo_")]
X = df_enc[feat_cols].values.astype(float)
y = df_enc["ds_h"].values

BOUNDS = np.array([[30,300],[2,8],[0.01,0.3],[0.5,1.0]])
kf_fitness = KFold(n_splits=5, shuffle=True, random_state=1)

def fitness(params):
    n_est, max_d, lr, sub = params
    model = XGBRegressor(n_jobs=1, n_estimators=int(round(n_est)), max_depth=int(round(max_d)),
                          learning_rate=lr, subsample=sub, random_state=42)
    pred = cross_val_predict(model, X, y, cv=kf_fitness)
    return r2_score(y, pred)

# ---- Grey Wolf Optimizer ----
N_WOLVES, N_ITER = 20, 30
pos = np.random.uniform(BOUNDS[:,0], BOUNDS[:,1], size=(N_WOLVES,4))
fit = np.array([fitness(w) for w in pos])

print("="*78)
print(f"GWO -- {N_WOLVES} lobos, {N_ITER} iteraciones")
print("="*78)

for it in range(1, N_ITER+1):
    orden = np.argsort(-fit)
    alpha, beta, delta = pos[orden[0]].copy(), pos[orden[1]].copy(), pos[orden[2]].copy()
    a = 2 - it * (2 / N_ITER)  # decrece linealmente de 2 a 0

    for i in range(N_WOLVES):
        nuevo = np.zeros(4)
        for lider, peso in [(alpha,1),(beta,1),(delta,1)]:
            r1, r2 = np.random.rand(4), np.random.rand(4)
            A = 2*a*r1 - a
            Cc = 2*r2
            D = np.abs(Cc*lider - pos[i])
            nuevo += lider - A*D
        pos[i] = np.clip(nuevo/3, BOUNDS[:,0], BOUNDS[:,1])
    fit = np.array([fitness(w) for w in pos])

    if it % 5 == 0 or it == N_ITER:
        best_now = pos[np.argmax(fit)]
        print(f"Iter {it}: R2={fit.max():.4f} (n_est={best_now[0]:.0f}, max_depth={best_now[1]:.0f}, lr={best_now[2]:.3f}, subsample={best_now[3]:.2f})")

best = pos[np.argmax(fit)]
best_params = dict(n_estimators=int(round(best[0])), max_depth=int(round(best[1])),
                    learning_rate=round(best[2],4), subsample=round(best[3],3))
loo = LeaveOneOut()
pred_loo = cross_val_predict(XGBRegressor(n_jobs=1, random_state=42, **best_params), X, y, cv=loo)
r2_loo = r2_score(y, pred_loo)

print("\n" + "="*78)
print("COMPARACION FINAL -- 4 METODOS DE AFINAMIENTO, MODULO B")
print("="*78)
print(f"""
XGBoost por defecto:        R2 LOO = 0.411
XGBoost + GridSearchCV:     R2 LOO = 0.487
XGBoost + GA:                R2 LOO = 0.495
XGBoost + GWO:                R2 LOO = {r2_loo:.3f}
XGBoost + PSO:                R2 LOO = 0.518

Hiperparametros GWO: {best_params}
""")

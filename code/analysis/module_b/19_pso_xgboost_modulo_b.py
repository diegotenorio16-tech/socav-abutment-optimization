# -*- coding: utf-8 -*-
"""
Afinamiento de hiperparametros de XGBoost (modelo sustituto Modulo B,
6 variables) usando PSO (Particle Swarm Optimization) en vez de
GridSearchCV -- mismo espiritu que Eini et al. (2023, "Estimation and
interpretation of equilibrium scour depth around circular bridge piers
using XGBoost and SHAP") de nuestra propia revision de literatura, que
usa PSO-XGBoost/RFO-XGBoost/RPSO-XGBoost para el mismo tipo de
problema (prediccion de socavacion).

Implementacion propia de PSO (sin libreria externa, por transparencia
total de lo que se esta haciendo): enjambre de particulas que exploran
el espacio continuo de hiperparametros (n_estimators, max_depth,
learning_rate, subsample), cada particula evaluada con el mismo
esquema de validacion externa honesto (Leave-One-Out) que ya veniamos
usando, para que el numero final sea comparable con el 0.487 de
GridSearchCV.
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

# =================================================================
# Dataset: modelo sustituto Modulo B, 6 variables (igual que script 18)
# =================================================================
ns10 = runpy.run_path(__import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "10_validacion_uniformizada.py"))
puentes = ns10["puentes"]

META = meta_estribo()
META.update(ns10.get("META_NUEVOS", {}))

rows = []
for p in puentes:
    h = p["Ho_estribo"]
    if np.isnan(p["L"]) or h <= 0:
        continue
    meta = META.get((p["puente"], p["margen"]))
    if meta is None:
        continue
    Fr = p["V"] / np.sqrt(G * h)
    L_h = p["L"] / h
    d50_h = (p["d50_mm"] / 1000.0) / h
    ds_h = p["So"] / h
    rows.append(dict(Fr=Fr, L_h=L_h, d50_h=d50_h, cohesivo=meta["cohesivo"], metodo=meta["metodo"], ds_h=ds_h))

df = pd.DataFrame(rows)
df_enc = pd.get_dummies(df, columns=["metodo"], prefix="metodo")
feat_cols = ["Fr", "L_h", "d50_h", "cohesivo"] + [c for c in df_enc.columns if c.startswith("metodo_")]
X = df_enc[feat_cols].values.astype(float)
y = df_enc["ds_h"].values
print(f"n={len(y)}, variables={feat_cols}")

# =================================================================
# PSO sobre 4 hiperparametros continuos de XGBoost:
#   n_estimators [30, 300], max_depth [2, 8], learning_rate [0.01, 0.3],
#   subsample [0.5, 1.0]
# Fitness = R2 en CV 5-fold INTERNA (rapida, para que PSO pueda
# evaluar muchas particulas); el mejor resultado final se re-evalua
# con Leave-One-Out EXTERNA para reportar el numero comparable.
# =================================================================
BOUNDS = np.array([
    [30, 300],    # n_estimators
    [2, 8],       # max_depth
    [0.01, 0.3],  # learning_rate
    [0.5, 1.0],   # subsample
])
N_PART = 20
N_ITER = 30
W, C1, C2 = 0.6, 1.5, 1.5

kf_fitness = KFold(n_splits=5, shuffle=True, random_state=1)


def fitness(params):
    n_est, max_d, lr, sub = params
    model = XGBRegressor(n_jobs=1, 
        n_estimators=int(round(n_est)), max_depth=int(round(max_d)),
        learning_rate=lr, subsample=sub, random_state=42)
    pred = cross_val_predict(model, X, y, cv=kf_fitness)
    return r2_score(y, pred)


# inicializacion del enjambre
pos = np.random.uniform(BOUNDS[:, 0], BOUNDS[:, 1], size=(N_PART, 4))
vel = np.zeros((N_PART, 4))
pbest_pos = pos.copy()
pbest_val = np.array([fitness(p) for p in pos])
gbest_idx = np.argmax(pbest_val)
gbest_pos = pbest_pos[gbest_idx].copy()
gbest_val = pbest_val[gbest_idx]

print("\n" + "=" * 78)
print(f"PSO -- {N_PART} particulas, {N_ITER} iteraciones, fitness = R2 CV 5-fold interna")
print("=" * 78)
print(f"Iter 0: mejor R2 inicial = {gbest_val:.4f}")

for it in range(1, N_ITER + 1):
    r1, r2 = np.random.rand(N_PART, 4), np.random.rand(N_PART, 4)
    vel = W * vel + C1 * r1 * (pbest_pos - pos) + C2 * r2 * (gbest_pos - pos)
    pos = pos + vel
    pos = np.clip(pos, BOUNDS[:, 0], BOUNDS[:, 1])

    vals = np.array([fitness(p) for p in pos])
    mejora = vals > pbest_val
    pbest_pos[mejora] = pos[mejora]
    pbest_val[mejora] = vals[mejora]

    if pbest_val.max() > gbest_val:
        gbest_val = pbest_val.max()
        gbest_pos = pbest_pos[np.argmax(pbest_val)].copy()

    if it % 5 == 0 or it == N_ITER:
        print(f"Iter {it}: mejor R2 hasta ahora = {gbest_val:.4f}  "
              f"(n_est={gbest_pos[0]:.0f}, max_depth={gbest_pos[1]:.0f}, "
              f"lr={gbest_pos[2]:.3f}, subsample={gbest_pos[3]:.2f})")

print("\n" + "-" * 78)
print("MEJOR HIPERPARAMETROS ENCONTRADOS POR PSO")
print("-" * 78)
best_params = dict(
    n_estimators=int(round(gbest_pos[0])), max_depth=int(round(gbest_pos[1])),
    learning_rate=round(gbest_pos[2], 4), subsample=round(gbest_pos[3], 3))
print(best_params)
print(f"R2 (CV 5-fold interna, fitness de PSO): {gbest_val:.3f}")

# Evaluacion externa honesta: Leave-One-Out, comparable con GridSearchCV
loo = LeaveOneOut()
pred_loo = cross_val_predict(XGBRegressor(n_jobs=1, random_state=42, **best_params), X, y, cv=loo)
r2_loo = r2_score(y, pred_loo)
mae_loo = mean_absolute_error(y, pred_loo)

print("\n" + "=" * 78)
print("COMPARACION FINAL")
print("=" * 78)
print(f"""
XGBoost por defecto (sin afinar):           R2 LOO = 0.411
XGBoost afinado con GridSearchCV:           R2 LOO = 0.487
XGBoost afinado con PSO:                    R2 LOO = {r2_loo:.3f}  (MAE={mae_loo:.3f})

Hiperparametros PSO: {best_params}
""")

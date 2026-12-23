# -*- coding: utf-8 -*-
"""
Segundo metaheuristico para afinar XGBoost (Modulo B, 6 variables):
Algoritmo Genetico (GA), para comparar contra PSO (script 19) --
mismo patron metodologico que Dang et al. (2019, "ANN optimized by
PSO and Firefly algorithms for predicting scour depths around bridge
piers") comparan 2+ metaheuristicos sobre el mismo problema, no se
quedan con uno solo.

GA real-valued (codificacion continua, no binaria): seleccion por
torneo, cruce aritmetico (blend), mutacion gaussiana con prob. y
magnitud decrecientes. Misma funcion de fitness (R2 CV 5-fold interna)
y misma evaluacion externa honesta (Leave-One-Out) que PSO, para que
los 2 numeros sean directamente comparables.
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

BOUNDS = np.array([[30, 300], [2, 8], [0.01, 0.3], [0.5, 1.0]])
kf_fitness = KFold(n_splits=5, shuffle=True, random_state=1)


def fitness(params):
    n_est, max_d, lr, sub = params
    model = XGBRegressor(n_jobs=1, 
        n_estimators=int(round(n_est)), max_depth=int(round(max_d)),
        learning_rate=lr, subsample=sub, random_state=42)
    pred = cross_val_predict(model, X, y, cv=kf_fitness)
    return r2_score(y, pred)


# =================================================================
# Algoritmo Genetico real-valued
# =================================================================
POP = 20
GEN = 30
P_CROSS = 0.8
P_MUT = 0.25
ELITISM = 2

pop = np.random.uniform(BOUNDS[:, 0], BOUNDS[:, 1], size=(POP, 4))
fit = np.array([fitness(ind) for ind in pop])

print("\n" + "=" * 78)
print(f"GA -- poblacion={POP}, generaciones={GEN}, fitness = R2 CV 5-fold interna")
print("=" * 78)
print(f"Gen 0: mejor R2 inicial = {fit.max():.4f}")

best_hist = [fit.max()]
for gen in range(1, GEN + 1):
    # elitismo: los 2 mejores pasan directo
    orden = np.argsort(-fit)
    nueva_pop = [pop[orden[i]].copy() for i in range(ELITISM)]

    while len(nueva_pop) < POP:
        # seleccion por torneo (tamaño 3)
        def torneo():
            idx = np.random.choice(POP, 3, replace=False)
            return pop[idx[np.argmax(fit[idx])]]

        p1, p2 = torneo(), torneo()
        if np.random.rand() < P_CROSS:
            alpha = np.random.rand(4)
            hijo = alpha * p1 + (1 - alpha) * p2
        else:
            hijo = p1.copy()

        if np.random.rand() < P_MUT:
            sigma = (BOUNDS[:, 1] - BOUNDS[:, 0]) * 0.1 * (1 - gen / GEN)
            hijo = hijo + np.random.normal(0, sigma)

        hijo = np.clip(hijo, BOUNDS[:, 0], BOUNDS[:, 1])
        nueva_pop.append(hijo)

    pop = np.array(nueva_pop)
    fit = np.array([fitness(ind) for ind in pop])
    best_hist.append(fit.max())

    if gen % 5 == 0 or gen == GEN:
        best_ind = pop[np.argmax(fit)]
        print(f"Gen {gen}: mejor R2 hasta ahora = {max(best_hist):.4f}  "
              f"(n_est={best_ind[0]:.0f}, max_depth={best_ind[1]:.0f}, "
              f"lr={best_ind[2]:.3f}, subsample={best_ind[3]:.2f})")

best_ind = pop[np.argmax(fit)]
best_params_ga = dict(
    n_estimators=int(round(best_ind[0])), max_depth=int(round(best_ind[1])),
    learning_rate=round(best_ind[2], 4), subsample=round(best_ind[3], 3))

print("\n" + "-" * 78)
print("MEJORES HIPERPARAMETROS ENCONTRADOS POR GA")
print("-" * 78)
print(best_params_ga)

loo = LeaveOneOut()
pred_loo_ga = cross_val_predict(XGBRegressor(n_jobs=1, random_state=42, **best_params_ga), X, y, cv=loo)
r2_loo_ga = r2_score(y, pred_loo_ga)
mae_loo_ga = mean_absolute_error(y, pred_loo_ga)

print("\n" + "=" * 78)
print("COMPARACION FINAL DE TODOS LOS METODOS DE AFINAMIENTO")
print("=" * 78)
print(f"""
XGBoost por defecto (sin afinar):           R2 LOO = 0.411
XGBoost afinado con GridSearchCV:           R2 LOO = 0.487
XGBoost afinado con PSO:                    R2 LOO = 0.518
XGBoost afinado con GA:                     R2 LOO = {r2_loo_ga:.3f}  (MAE={mae_loo_ga:.3f})

Hiperparametros GA: {best_params_ga}

>>> GANADOR ABSOLUTO: {'GA' if r2_loo_ga > 0.518 else 'PSO'} con R2={max(r2_loo_ga, 0.518):.3f}
""")

# -*- coding: utf-8 -*-
"""
entrenar_modelo_ejemplo.py: genera un modelo de socavacion de EJEMPLO SINTETICO.

EJEMPLO SINTETICO, NO CORRESPONDE A NINGUN PUENTE NI ESTRIBO REAL. Los datos se simulan con una
relacion empirica sencilla mas ruido (semilla fija) solo para que el Paso 2 de la interfaz pueda
arrancar y probarse. El modelo resultante NO tiene validez ingenieril ni reproduce el modelo del
articulo (XGBoost + PSO entrenado con la base completa de estribos, disponible a solicitud
razonable junto con los pesos).

Escribe en esta carpeta (ignorados por git los .joblib):
  modelo_xgboost_pso_modulo_b.joblib, metadata_modelo.json, dominio_validez.json

Uso:  python entrenar_modelo_ejemplo.py     (requiere numpy, pandas, scikit-learn, xgboost, joblib)

Esquema de columnas de entrada del modelo (orden fijo):
  Fr, L_h, d50_h, cohesivo (0/1), metodo_Artamonov, metodo_Froehlich, metodo_HIRE,
  metodo_Liu-Chang-Skinner, metodo_Melville  (one-hot del metodo de calculo)
Objetivo: ds_h (socavacion local relativa, ds/h).
"""
import json
import sys

if hasattr(sys.stdout, "reconfigure"):      # consolas Windows cp1252: evita UnicodeEncodeError (p. ej. con "β")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import r2_score, mean_absolute_error
from sklearn.model_selection import LeaveOneGroupOut
from xgboost import XGBRegressor

AQUI = Path(__file__).resolve().parent
METODOS = ["Artamonov", "Froehlich", "HIRE", "Liu-Chang-Skinner", "Melville"]
HIPERPARAMETROS = dict(n_estimators=150, max_depth=3, learning_rate=0.1, subsample=0.8)
SEMILLA = 2026


def generar(n_puentes=24, por_puente=(3, 6)):
    rng = np.random.default_rng(SEMILLA)
    filas, grupos, y = [], [], []
    for g in range(n_puentes):
        sesgo = rng.normal(0, 0.15)
        for _ in range(int(rng.integers(*por_puente))):
            fr = float(rng.uniform(0.08, 1.4))
            l_h = float(rng.uniform(0.5, 25.0))
            d50_h = float(10 ** rng.uniform(-4, -1.2))
            coh = int(rng.integers(0, 2))
            m = int(rng.integers(0, len(METODOS)))
            ds_h = 0.6 + 1.1 * fr ** 0.43 * (l_h ** 0.35) * 0.5 - 2.0 * d50_h ** 0.3 * 0.2 + 0.1 * coh + 0.05 * m + sesgo
            ds_h = float(np.clip(ds_h + rng.normal(0, 0.12), 0.2, 6.0))
            filas.append([fr, l_h, d50_h, float(coh)] + [1.0 if i == m else 0.0 for i in range(len(METODOS))])
            grupos.append(g)
            y.append(ds_h)
    return np.array(filas), np.array(y), np.array(grupos)


def main():
    X, y, g = generar()
    pred = np.zeros_like(y)
    for tr, te in LeaveOneGroupOut().split(X, y, g):
        m = XGBRegressor(random_state=SEMILLA, n_jobs=1, tree_method="hist", **HIPERPARAMETROS).fit(X[tr], y[tr])
        pred[te] = m.predict(X[te])
    r2 = float(r2_score(y, pred)); mae = float(mean_absolute_error(y, pred))
    final = XGBRegressor(random_state=SEMILLA, n_jobs=1, tree_method="hist", **HIPERPARAMETROS).fit(X, y)
    joblib.dump(final, AQUI / "modelo_xgboost_pso_modulo_b.joblib")
    rangos = {"Fr": [float(X[:, 0].min()), float(X[:, 0].max())],
              "L_h": [float(X[:, 1].min()), float(X[:, 1].max())],
              "d50_h": [float(X[:, 2].min()), float(X[:, 2].max())]}
    meta = {
        "EJEMPLO_SINTETICO": "Modelo entrenado con datos simulados; no corresponde a ningun puente real ni tiene validez ingenieril.",
        "hiperparametros": HIPERPARAMETROS,
        "esquema_validacion": "Leave-One-Bridge-Out (LOBO) sobre datos sinteticos",
        "metodos_orden": METODOS,
        "features_orden": ["Fr", "L_h", "d50_h", "cohesivo"] + [f"metodo_{m}" for m in METODOS],
        "n_filas_entrenamiento": int(len(y)),
        "n_puentes": int(len(set(g))),
        "r2_lobo_promedio_reportado": round(r2, 3),
        "r2_lobo_std_promedio_reportado": 0.0,
        "mae_lobo": round(mae, 3),
        "rangos_dataset": dict(rangos, ds_h_objetivo=[float(y.min()), float(y.max())]),
        "rango_tirante_m": [0.3, 3.0],
    }
    (AQUI / "metadata_modelo.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    dom = {
        "EJEMPLO_SINTETICO": "Dominio de validez del modelo de ejemplo sintetico.",
        "n_estribos": int(len(y)),
        "rangos": {k: {"min": v[0], "max": v[1]} for k, v in rangos.items()},
        "ds_h_max": round(float(y.max()), 2),
        "ds_h_max_exacto": float(y.max()),
        "ds_h_max_origen": "maximo de los datos sinteticos",
        "script": "entrenar_modelo_ejemplo.py",
    }
    (AQUI / "dominio_validez.json").write_text(json.dumps(dom, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Modelo de ejemplo sintetico: {len(y)} filas, {len(set(g))} grupos, R2 LOBO = {r2:.3f} (sin validez ingenieril)")


if __name__ == "__main__":
    main()

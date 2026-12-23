# -*- coding: utf-8 -*-
"""
backend/motor/gwo.py
Copia congelada, sin modificar la logica, de la funcion gwo() documentada en
documentos internos del proyecto (no publicados)
(Grey Wolf Optimizer, Mirjalili, Mirjalili & Lewis, 2014, "Grey Wolf Optimizer",
Advances in Engineering Software, 69, 46-61, https://doi.org/10.1016/j.advengsoft.2013.12.007).

Sigue el mismo patron que los demas archivos de backend/motor/ (motor_estribo.py,
confiabilidad.py, diseno_estribo.py, datos_ejemplo.py, validacion_articulos.py):
se copia la funcion tal cual -- ni una linea de la logica del algoritmo se toco --
y solo se ajustan los imports de modulo para que resuelvan dentro de backend/motor/
(mismo patron de sys.path.insert que usa backend/motor/diseno_estribo.py).

NO se copio el resto de diseno_estribo_con_gwo.py (ga_run/pso_run/correr_caso/
resumen_algoritmo/el bloque __main__ de la comparacion de 5 semillas): eso es el
corredor de la comparacion de material no publicado, no hace falta para que
el orquestador pueda llamar gwo(P, sp, n=, its=, seed=) igual que llama a
de.ga()/de.pso().

Firma (idéntica a ga()/pso() en diseno_estribo.py):
    gwo(P, sp, n=50, its=160, seed=99) -> ((costo, viol), X_idx), hist_df
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import diseno_estribo as de  # mismo patron que los demas archivos de backend/motor/


def gwo(P, sp, n=50, its=160, seed=99):
    """Grey Wolf Optimizer (Mirjalili, Mirjalili & Lewis, 2014).
    Mismo espacio/codificacion/objetivo/restricciones que ga() y pso() en
    diseno_estribo.py (reutiliza de.decodificar, de.evaluar_diseno, de.mejor).
    Copia exacta de la funcion gwo() en material no publicado."""
    rng = np.random.default_rng(seed)
    nv = len(sp)
    ub = np.array([len(v) - 1 for v in sp.values()], float)
    X = rng.uniform(0, ub, size=(n, nv))

    def fit(x):
        q = de.decodificar(P, sp, np.round(x))
        c, v, _ = de.evaluar_diseno(q)
        return (c, v)

    F = [fit(x) for x in X]
    order = sorted(range(n), key=lambda i: (F[i][1] > 0, F[i][1], F[i][0]))
    best = (F[order[0]], X[order[0]].copy())
    hist = []
    for it in range(its):
        a = 2.0 - it * (2.0 / its)          # a decrece linealmente 2 -> 0 (ec. 3.3)
        order = sorted(range(n), key=lambda i: (F[i][1] > 0, F[i][1], F[i][0]))
        alpha, beta_w, delta = X[order[0]].copy(), X[order[1]].copy(), X[order[2]].copy()
        Xnew = np.empty_like(X)
        for i in range(n):
            x = X[i]
            r1, r2 = rng.random(nv), rng.random(nv)
            A1, C1 = 2 * a * r1 - a, 2 * r2
            X1 = alpha - A1 * np.abs(C1 * alpha - x)
            r1, r2 = rng.random(nv), rng.random(nv)
            A2, C2 = 2 * a * r1 - a, 2 * r2
            X2 = beta_w - A2 * np.abs(C2 * beta_w - x)
            r1, r2 = rng.random(nv), rng.random(nv)
            A3, C3 = 2 * a * r1 - a, 2 * r2
            X3 = delta - A3 * np.abs(C3 * delta - x)
            Xnew[i] = np.clip((X1 + X2 + X3) / 3.0, 0, ub)
        X = Xnew
        F = [fit(x) for x in X]
        order = sorted(range(n), key=lambda i: (F[i][1] > 0, F[i][1], F[i][0]))
        cur = (F[order[0]], X[order[0]].copy())
        if de.mejor(cur[0], best[0]):
            best = cur
        hist.append(dict(it=it, mejor_costo=best[0][0] if best[0][1] == 0 else np.nan,
                          violacion=best[0][1]))
    return (best[0], np.round(best[1])), pd.DataFrame(hist)

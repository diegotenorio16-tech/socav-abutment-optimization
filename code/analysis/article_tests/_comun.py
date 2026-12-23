# -*- coding: utf-8 -*-
"""Utilidades comunes (requieren la base completa de 59 estribos, no publicada: no corren con data/). Solo CPU. No entrena modelos ni corre optimizadores.
Uso: py -3.11 -P "<script>" con el directorio de trabajo en la raíz de trabajo"""
import os
import sys
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import warnings
warnings.filterwarnings("ignore")
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

OUT = Path(__import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "salidas_articulo"))
SAL = OUT / "salidas"; SAL.mkdir(exist_ok=True)
FIG = OUT / "figuras"; FIG.mkdir(exist_ok=True)

BASE = Path(__import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "datos_intermedios"))
ART = BASE / "articulo" / "articulo.tex"
LOBO = BASE / "ANALISIS_SENSIBILIDAD_LOBO"
MOD = BASE
CAMP = BASE / "resultados_estadisticos" / "definitivo"
CEXP = CAMP / "tablas_tesis" / "costos_por_expediente"
CREF = CAMP / "tablas_tesis"

NB, SEED = 5000, 42
# Puente atipico excluido en los analisis "sin el puente atipico" (nombre no publicado; se da por entorno).
ATIPICO = os.environ.get("SOCAV_PUENTE_ATIPICO", "")

# La region de cada puente no se publica: se lee de region_puente.json en SOCAV_DATOS_EXTERNOS.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datos_externos import mapa_caso_puente, region_puente  # noqa: E402


def cargar_pred():
    """Predicciones LOBO (semilla 3 = modelo final) y datos por estribo."""
    p = pd.read_csv(LOBO / "predicciones_lobo_8_modelos.csv")
    p = p.rename(columns={"XGBoost-PSO LOBO (final, s3)": "pred"})
    r = pd.read_csv(MOD / "ANALISIS_RESIDUOS_REGIMEN" / "tabla_completa_residuos_regimen.csv")
    assert (r.Puente.values == p.Puente.values).all() and np.allclose(r.pred_LOBO_s3, p.pred, atol=1e-5)
    p["metodo"] = r.metodo.values
    p["Froude"] = r.Froude.values
    p["L_h"] = r.L_h.values
    p["d50_h"] = r.d50_h.values
    p["region"] = p.Puente.map(region_puente())
    p["region"] = p.region.fillna("No publicado")
    p["SL"] = p.Puente.str.contains(ATIPICO, regex=False) if ATIPICO else False
    return p


def metricas(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    e = p - y
    ok = y != 0
    ss = np.sum((y - y.mean()) ** 2)
    return dict(n=len(y), R2=1 - np.sum(e ** 2) / ss if ss > 0 else np.nan,
                RMSE=np.sqrt(np.mean(e ** 2)), MAE=np.mean(np.abs(e)), sesgo=e.mean(),
                MAPE=100 * np.mean(np.abs(e[ok]) / y[ok]), mediana_err_rel=100 * np.median(np.abs(e[ok]) / y[ok]),
                mediana_err_abs=np.median(np.abs(e)))


def boot_puentes(f, g, nb=NB, seed=SEED, *arrs):
    """IC95 percentil remuestreando puentes (conglomerados). f(*arrs_sel)->escalar."""
    g = np.asarray(g)
    rng = np.random.default_rng(seed)
    pts = np.unique(g)
    idx = {k: np.where(g == k)[0] for k in pts}
    v = []
    for _ in range(nb):
        sel = np.concatenate([idx[k] for k in rng.choice(pts, len(pts), replace=True)])
        try:
            x = f(*[a[sel] for a in arrs])
        except Exception:
            continue
        if x is not None and np.isfinite(x):
            v.append(x)
    v = np.array(v)
    return float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5)), len(v)


def holm(pv):
    pv = np.asarray(pv, float); o = np.argsort(pv); m = len(pv); adj = np.empty(m); run = 0
    for r, i in enumerate(o):
        run = max(run, min(1, (m - r) * pv[i])); adj[i] = run
    return adj


def fmt(x, d=3):
    return f"{x:.{d}f}".replace(".", ",")


def guardar(df, nombre, **kw):
    df.to_csv(SAL / nombre, index=False, encoding="utf-8-sig", **kw)
    return SAL / nombre


def estilo():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": "#e1e0d9", "grid.linewidth": 0.6,
                         "figure.dpi": 120})
    return plt

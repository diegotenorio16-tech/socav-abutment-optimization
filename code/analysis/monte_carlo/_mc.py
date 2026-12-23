# -*- coding: utf-8 -*-
"""
_mc.py  -  Utilidades comunes de las pruebas Monte Carlo (18-dic-2026).
SOLO CPU. NO modifica el motor ni los datos originales: importa el motor tal cual y,
dentro del proceso, sustituye cf.betas por una copia FIEL (mismo muestreo, misma semilla,
mismos estados límite) que además GUARDA el indicador de falla de cada muestra, para
poder (i) usar números aleatorios comunes entre geometrías/perturbaciones y (ii) calcular
el IC de Monte Carlo del propio cálculo con un bootstrap pareado.
Uso: py -3.11 -P <script>.py  con el directorio de trabajo en la raíz de trabajo
"""
import os, sys
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["SOCAV_DEVICE"] = "cpu"
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
sys.dont_write_bytecode = True            # no escribir __pycache__ en las carpetas del motor
import math, warnings
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
from scipy import stats

SOC = __import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "socav_ia")
EST = SOC + r"\resultados_estadisticos"
DEF = EST + r"\definitivo"
OUT = __import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "salidas_montecarlo")
SAL = OUT + r"\salidas"
os.makedirs(SAL, exist_ok=True)

N_MC = 50_000          # muestras por evaluación
SEED_MC = 3000         # semilla de verificar_diseno (la misma de la campaña): números aleatorios comunes
SEED_BOOT = 20261218   # semilla del bootstrap de los IC de Monte Carlo
NB = 4000              # remuestreos del bootstrap pareado

GEOM = ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")
MODOS = ("sli", "ecc", "bea")        # beta_min = min de estos tres (igual que verificar_diseno)

_cargado = {}


def motor():
    """Importa orquestador y la función caso_base de la campaña (sin escribir nada)."""
    if "o" in _cargado:
        return _cargado["o"], _cargado["ee"]
    for p in (SOC, EST):
        if p not in sys.path:
            sys.path.insert(0, p)
    import torch
    torch.set_num_threads(2)
    from backend import orquestador as o
    import estudio_estadistico as ee
    _cargado["o"], _cargado["ee"] = o, ee
    _instalar_registrador(o)
    return o, ee


# ---------------------------------------------------------------- registrador de betas
RHO = {"valor": 0.0}          # correlación (de las normales subyacentes) entre phif y cf; 0 = como la campaña
ULTIMO = {}                   # indicadores de falla de la última llamada


def _muestrear(cf, m, p, n, seed, rho=0.0):
    """Copia fiel de confiabilidad.muestrear; con rho != 0 correlaciona z_cf con z_phif
    (z_cf <- rho*z_phif + sqrt(1-rho^2)*z_cf). Con rho = 0 es idéntica (se comprueba)."""
    import torch
    DEV, DT = cf.DEV, cf.DT
    g = torch.Generator(device=DEV).manual_seed(seed)
    q = dict(p)
    kh_mean = m.kh_fac_norma(p) * p["Fpga"] * p["PGA"]
    means = {k: (kh_mean if k == "kh" else p[k]) for k in cf.VARIABLES}
    zs = {}
    for k, (dist, cov, _) in cf.VARIABLES.items():
        mu = means[k]
        z = torch.randn(n, generator=g, device=DEV, dtype=DT)
        if k == "cf" and rho != 0.0:
            z = rho * zs["phif"] + math.sqrt(1 - rho ** 2) * z
        zs[k] = z
        if mu == 0 or cov == 0:
            q[k] = torch.full((n,), float(mu), device=DEV, dtype=DT)
            continue
        if dist == "N":
            x = mu * (1 + cov * z)
        else:
            s2 = math.log(1 + cov ** 2)
            x = torch.exp(math.log(mu) - s2 / 2 + math.sqrt(s2) * z)
        if k == "kh":
            x = torch.clamp(x, min=0.0)
        q[k] = x
    return q


def _instalar_registrador(o):
    import torch
    cf = o.cf
    m = cf.m
    original = cf.betas
    cf._betas_original = original

    @torch.no_grad()
    def betas_rec(p, n=1_000_000, seed=1234, sismo=True, pasivo=True, lote=250_000, cov_override=None):
        fallas = {k: [] for k in ("sli", "ecc", "bea", "ot", "sys")}
        hecho, k = 0, 0
        while hecho < n:
            nn = min(lote, n - hecho)
            q = _muestrear(cf, m, p, nn, seed + k, RHO["valor"])
            if not sismo:
                q["kh"] = torch.zeros(nn, device=cf.DEV, dtype=cf.DT); q["PGA"] = 0.0
            gf = m.estados_limite_basha(q, pasivo=pasivo)
            fa = torch.zeros(nn, dtype=torch.bool, device=cf.DEV)
            for key in ("sli", "ecc", "bea", "ot"):
                f = (gf[key] < 0) | torch.isnan(gf[key])
                fallas[key].append(f.cpu().numpy())
                fa |= f
            fallas["sys"].append(fa.cpu().numpy())
            hecho += nn; k += 1
        F = {key: np.concatenate(v) for key, v in fallas.items()}
        ULTIMO["F"] = F
        out = {}
        for key, f in F.items():
            pf = float(f.sum()) / n
            b, cota = cf.beta_de_pf(pf, n)
            out[key] = dict(pf=pf, beta=b, cota_inferior=bool(cota), cota_superior=(cota is None))
        return out

    cf.betas = betas_rec


def evaluar(caso_nombre, geom=None, f_socavacion=1.0, rho=0.0, n=N_MC):
    """beta de una geometria con el motor de la campana (verificar_diseno).
    f_socavacion: factor sobre la socavacion TOTAL del expediente (se escalan la general y la local).
    rho: correlacion phif-cf. Devuelve dict con betas e indicadores de falla (F)."""
    o, ee = motor()
    caso = ee.caso_base(caso_nombre)
    cambios = {}
    if geom:
        cambios.update({k: float(geom[k]) for k in GEOM})
    if f_socavacion != 1.0:
        g, l = float(caso.scour_general), float(caso.scour_local)
        cambios.update(scour_general=g * f_socavacion, scour_local=l * f_socavacion,
                       scour=(g + l) * f_socavacion)
    if cambios:
        caso = caso.copiar(**cambios)
    RHO["valor"] = rho
    ULTIMO.clear()
    try:
        v = o.verificar_diseno(caso, n_mc_beta=n, calcular_beta_estatico=False)
    finally:
        RHO["valor"] = 0.0
    F = ULTIMO["F"]
    b = v["betas_sismo"]
    return dict(beta_min=v["beta_min"], beta_sli=b["sli"], beta_ecc=b["ecc"], beta_bea=b["bea"],
                beta_sys=b["sys"], beta_ot=b["ot"], F=F, cumple=v["cumple"], motivos=v["motivos"],
                dc_max=v["dc_max"], desplante=v["desplante"], scour_total=v["datos_usados"]["scour_total"],
                costo=v["costo"], v=v)


# ---------------------------------------------------------------- beta e IC de Monte Carlo
def beta_de_pf(pf, n=N_MC):
    """Igual que confiabilidad.beta_de_pf (cotas incluidas)."""
    if pf <= 0:
        return float(stats.norm.ppf(1 - 1.0 / n))
    if pf >= 1:
        return float(-stats.norm.ppf(1 - 1.0 / n))
    return float(-stats.norm.ppf(pf))


def _pf_modos(F):
    return np.array([F[k].mean() for k in MODOS])


def beta_min_de_F(F, n=N_MC):
    return beta_de_pf(float(_pf_modos(F).max()), n)


def _codigos(Fa, Fb):
    """Codigo de 6 bits por muestra: fallas de los 3 modos en A (bits 0-2) y en B (bits 3-5)."""
    c = np.zeros(len(Fa["sli"]), dtype=np.int64)
    for i, k in enumerate(MODOS):
        c += Fa[k].astype(np.int64) << i
        c += Fb[k].astype(np.int64) << (i + 3)
    return c


def ic_pareado(Fa, Fb, nb=NB, seed=SEED_BOOT, n=N_MC):
    """Bootstrap de Monte Carlo (remuestreo de las muestras, pareado porque A y B comparten
    los numeros aleatorios): IC95 de beta_min(A), beta_min(B) y de Delta = B - A.
    Se cuentan las 64 celdas de fallas conjuntas y se remuestrea de forma multinomial."""
    c = np.bincount(_codigos(Fa, Fb), minlength=64).astype(float)
    rng = np.random.default_rng(seed)
    mult = rng.multinomial(len(Fa["sli"]), c / c.sum(), size=nb)           # nb x 64
    bits = ((np.arange(64)[:, None] >> np.arange(6)[None, :]) & 1).astype(float)   # 64 x 6
    pf = mult @ bits / len(Fa["sli"])                                      # nb x 6
    bA = np.array([beta_de_pf(x, n) for x in pf[:, :3].max(axis=1)])
    bB = np.array([beta_de_pf(x, n) for x in pf[:, 3:].max(axis=1)])
    d = bB - bA
    q = lambda x: (float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5)))
    return dict(A=q(bA), B=q(bB), D=q(d), pB_ge3=float((bB >= 3.0).mean()))


def ic_solo(F, nb=NB, seed=SEED_BOOT, n=N_MC):
    c = np.zeros(8)
    code = sum(F[k].astype(np.int64) << i for i, k in enumerate(MODOS))
    c = np.bincount(code, minlength=8).astype(float)
    rng = np.random.default_rng(seed)
    mult = rng.multinomial(len(code), c / c.sum(), size=nb)
    bits = ((np.arange(8)[:, None] >> np.arange(3)[None, :]) & 1).astype(float)
    pf = mult @ bits / len(code)
    b = np.array([beta_de_pf(x, n) for x in pf.max(axis=1)])
    return float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))


def fmt(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")

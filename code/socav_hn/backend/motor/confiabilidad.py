# -*- coding: utf-8 -*-
"""
Confiabilidad tipo Basha & Sivakumar Babu (2010a, 2010b): índice beta por modo de
falla con Monte Carlo en GPU (torch). Variables aleatorias y COV de Basha (2010a)
Tabla 1 y del ejemplo de la Sec. 5.8 (salvo la cohesión, ver VARIABLES).
"""
import math
import numpy as np
import torch
import motor_estribo as m

import os
#  (v2): SOCAV_DEVICE=cpu fuerza la CPU (campañas estadísticas, para no
# competir con otros entrenamientos en la GPU). Misma semilla y mismas muestras.
_dev = os.environ.get("SOCAV_DEVICE", "").strip().lower()
DEV = torch.device(_dev if _dev in ("cpu", "cuda") else ("cuda" if torch.cuda.is_available() else "cpu"))
DT = torch.float64

# nombre: (distribución, COV, fuente)
VARIABLES = {
    "gs":    ("N",  0.05, "Basha 2010a Tabla 1 y ejemplo 5.8 (gamma relleno 5 %)"),
    "phi":   ("LN", 0.10, "Basha 2010a ejemplo 5.8 (phi 10 %, lognormal)"),
    "gc":    ("N",  0.05, "Basha 2010a Tabla 1 (gamma_w 5 %, Mirza et al. 1979)"),
    "phif":  ("LN", 0.10, "Basha 2010a ejemplo 5.8 (phi_b 10 %, lognormal)"),
    "cf":    ("LN", 0.10, "Basha 2010a ejemplo 5.8 (c 10 %, lognormal); 20 % en la hoja SENSIBILIDAD"),
    "gfsat": ("N",  0.05, "Basha 2010a Tabla 1 (gamma_b 5 %)"),
    "PDC":   ("N",  0.10, "Basha 2010a Tabla 1 (V 10 %)"),
    "PDW":   ("N",  0.10, "Basha 2010a Tabla 1 (V 10 %)"),
    "PLL":   ("N",  0.20, "Basha 2010a Tabla 1 (V, extremo 20 %)"),
    "kh":    ("N",  0.20, "Basha 2010a ejemplo 5.8 (kh 20 %)"),
}


def muestrear(p, n, seed=1234, cov_override=None):
    g = torch.Generator(device=DEV).manual_seed(seed)
    q = dict(p)
    #  (norma): kh medio según la norma del caso (AASHTO2020: kh_fac·kh0,
    # igual que antes; MTC2018: 1.0·kh0, Manual Art. 2.8.1.1.14.4, p. 251)
    kh_mean = m.kh_fac_norma(p) * p["Fpga"] * p["PGA"]
    means = {k: (kh_mean if k == "kh" else p[k]) for k in VARIABLES}
    for k, (dist, cov, _) in VARIABLES.items():
        if cov_override and k in cov_override:
            cov = cov_override[k]
        mu = means[k]
        z = torch.randn(n, generator=g, device=DEV, dtype=DT)
        if mu == 0 or cov == 0:
            q[k] = torch.full((n,), float(mu), device=DEV, dtype=DT)
            continue
        if dist == "N":
            x = mu * (1 + cov * z)
        else:
            s2 = math.log(1 + cov ** 2)
            x = torch.exp(math.log(mu) - s2 / 2 + math.sqrt(s2) * z)
        if k in ("kh",):
            x = torch.clamp(x, min=0.0)
        q[k] = x
    return q


def beta_de_pf(pf, n):
    """beta = -Phi^-1(pf). Sin fallas en n muestras: cota inferior Phi^-1(1 - 1/n).
    F2: con TODAS las muestras en falla (pf = 1) beta = -inf; se informa
    la cota superior -Phi^-1(1 - 1/n) (p. ej. -4.75 con 10^6) en vez de -inf."""
    from scipy.stats import norm
    if pf <= 0:
        return float(norm.ppf(1 - 1.0 / n)), True   # cota inferior
    if pf >= 1:
        return float(-norm.ppf(1 - 1.0 / n)), None  # cota superior (pf ~ 1)
    return float(-norm.ppf(pf)), False


@torch.no_grad()
def betas(p, n=1_000_000, seed=1234, sismo=True, pasivo=True, lote=250_000, cov_override=None):
    """beta por modo (deslizamiento, excentricidad, portante, volteo) y del sistema en serie."""
    cuenta = dict(sli=0, ecc=0, bea=0, ot=0, sys=0)
    hecho = 0
    k = 0
    while hecho < n:
        nn = min(lote, n - hecho)
        q = muestrear(p, nn, seed + k, cov_override)
        if not sismo:
            q["kh"] = torch.zeros(nn, device=DEV, dtype=DT); q["PGA"] = 0.0
        gfun = m.estados_limite_basha(q, pasivo=pasivo)
        fail_any = torch.zeros(nn, dtype=torch.bool, device=DEV)
        for key in ("sli", "ecc", "bea", "ot"):
            f = (gfun[key] < 0) | torch.isnan(gfun[key])
            cuenta[key] += int(f.sum())
            fail_any |= f
        cuenta["sys"] += int(fail_any.sum())
        hecho += nn; k += 1
    out = {}
    for key, c in cuenta.items():
        pf = c / n
        b, cota = beta_de_pf(pf, n)
        out[key] = dict(pf=pf, beta=b, cota_inferior=bool(cota), cota_superior=(cota is None))
    return out

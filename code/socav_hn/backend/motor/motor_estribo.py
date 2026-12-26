# -*- coding: utf-8 -*-
"""
motor_estribo.py
Motor de cálculo del estribo en voladizo (y del muro/alero como caso particular)
de un puente corto (caso de ejemplo sintético). Unidades: t (tonelada-fuerza), m, grados.

Sigue la geometría y la secuencia de una hoja de cálculo de diseño de estribos
y de una guía de diseño, con correcciones documentadas.

Todas las funciones aceptan escalares o arreglos (numpy o torch), de modo que
el mismo código sirve para el diseño determinista, el Monte Carlo en GPU y el GA.
"""
import math
import numpy as np

try:
    import torch
except Exception:  # pragma: no cover
    torch = None

RAD = math.pi / 180.0
GW = 1.0  # peso unitario del agua, t/m3

# ============================================================================
# DENTELLON COMPLETO
# Configuración del modelado del dentellón. SIN la variable de entorno SOCAV_DENTELLON se usa el
# preset "completo"; SOCAV_DENTELLON=original desactiva todo lo de abajo.
#   SOCAV_DENTELLON=completo                      -> preset por omisión
#   SOCAV_DENTELLON={"preset":"completo","kp_metodo":"coulomb"}   -> preset + cambios
#   SOCAV_DENTELLON={"momento_pasivo":"requerido"}                -> sobre "original"
# Se lee del entorno (no del caso) para que lo hereden los procesos hijos de una campaña.
# ============================================================================
import os as _os
import json as _json

DENT_ORIGINAL = dict(
    # --- estabilidad (motor_estribo) ---
    momento_pasivo=False,        # False | "requerido" | "total": momento de Rd respecto de la base (volcamiento, e)
    phi_ep_ext=None,             # None = norma (1.0 en Evento Extremo); número = φep fijo en EV I (p. ej. 0.50)
    socav_ee_dent="norma",       # "norma": mitad de la socavación en EV I (A3); "total": la de Resistencia, solo para el dentellón
    kp_metodo="rankine",         # "rankine" | "coulomb" (cuña con δ = kp_delta_frac·φ, δ <= φ/2: AASHTO 3.11.5.4)
    kp_delta_frac=0.5,           # δ/φ para Coulomb (tope 0.5, AASHTO 3.11.5.4 y Manual MTC 2.4.4.1.5.4)
    activo_posterior=False,      # empuje activo sobre la cara posterior del dentellón (bajo la base)
    mc_mov_pasivo=1.0,           # factor de movilización del pasivo en el Monte Carlo (C10.6.3.4: ~0.50)
    # --- verificación estructural del dentellón (diseno_estribo.dentellon_detalle) ---
    estructural_completa=False,  # True: γ de carga, fisuración, cortante por fricción en la junta, anclaje
    fisuracion_dent=True,        # Con estructural_completa, ¿la fisuración del dentellón (AASHTO 5.6.7) es restricción?
                                 #   True = sí (comportamiento anterior); False = se calcula pero NO restringe (fuera de alcance). El preset
                                 #   COMPLETO la pone en False. Solo afecta al dentellón; la fisuración de pantalla/talón/punta es del original.
    gamma_dent_res=1.0,          # γ sobre el pasivo nominal en Resistencia (1.50 = γEH de COMBOS)
    gamma_dent_ext=1.0,          # γ en Evento Extremo I
    junta="no_rugosa",           # "no_rugosa" | "rugosa" | "monolitica" (AASHTO 5.7.4.4)
    # --- costo (diseno_estribo.costo) ---
    dent_sobreancho=0.0,         # m por lado de sobreexcavación de la zanja (0 = como el original)
    dent_excav_factor=1.0,       # multiplicador de (excav + elimin) para el volumen de la zanja del dentellón
    dent_entibado_pu=0.0,        # S/ por m2 de pared de zanja (2·h_dent) por entibado/desvío; 0 = no se cobra
)
DENT_COMPLETO = dict(
    DENT_ORIGINAL,
    momento_pasivo="requerido",
    socav_ee_dent="total",
    estructural_completa=True, gamma_dent_res=1.50, gamma_dent_ext=1.00, junta="no_rugosa",
    fisuracion_dent=False,       # Fisuración del dentellón fuera de alcance; True = sensibilidad
)


# ---- Por omisión el motor usa el dentellón completo.
# Sin variable de entorno se usa el preset "completo".
# SOCAV_DENTELLON=original reproduce el motor original bit a bit (regresión). Lo que sigue SIN fuente leída
# (criterio propio, no de la norma) queda listado y se imprime en el manifiesto de toda campaña:
DENT_PENDIENTES_DE_FUENTE = (
    "regla de fuerza pasiva MOVILIZADA para el momento (modo 'requerido'): criterio propio, sin artículo",
    "γ = 1,50 sobre el pasivo nominal en Resistencia y 1,00 en EV I: se tomó de COMBOS (γEH); Tabla 3.4.1 no releída",
    "fisuración del dentellón (AASHTO 5.6.7 / 5.6.3): APAGADA como restricción en el preset completo (fisuracion_dent=False); artículo no releído; activable como sensibilidad",
    "empuje activo posterior sobre la cara del dentellón: criterio propio (apagado por omisión)",
    "espiral logarítmica del Manual MTC 2.8.1.1.14.5 para pasivo sísmico con embebido >= 1,524 m: NO implementada",
    "Kp por defecto sigue Rankine; Coulomb (δ = φ/2, AASHTO 3.11.5.4 leída) es opcional: no adoptado",
    "tope constructivo de h_dent (la auditoría sugería 1,50-2,00 m; el espacio de diseño llega a 3,75 m)",
    "precios de excavación bajo agua / entibado / desvío: sin dato (dent_entibado_pu = 0, dent_excav_factor = 1)",
)
DENT_DEFECTO_V40 = "completo"


def _cargar_dent():
    cfg = dict(DENT_ORIGINAL)
    raw = _os.environ.get("SOCAV_DENTELLON", "").strip() or DENT_DEFECTO_V40
    if not raw:
        return cfg
    if raw.lower() == "completo":
        return dict(DENT_COMPLETO)
    if raw.lower() == "original":
        return cfg
    d = _json.loads(raw)
    base = DENT_COMPLETO if str(d.pop("preset", "original")).lower() == "completo" else DENT_ORIGINAL
    cfg = dict(base)
    bad = set(d) - set(DENT_ORIGINAL)
    if bad:
        raise ValueError(f"SOCAV_DENTELLON: llaves desconocidas {sorted(bad)}")
    cfg.update(d)
    return cfg


DENT = _cargar_dent()


# ---------------------------------------------------------------- utilidades
def _is_t(*a):
    return torch is not None and any(isinstance(x, torch.Tensor) for x in a)


def sin(x):  return torch.sin(x) if _is_t(x) else np.sin(x)
def cos(x):  return torch.cos(x) if _is_t(x) else np.cos(x)
def tan(x):  return torch.tan(x) if _is_t(x) else np.tan(x)
def atan(x): return torch.atan(x) if _is_t(x) else np.arctan(x)
def sqrt(x): return torch.sqrt(x) if _is_t(x) else np.sqrt(x)
def exp(x):  return torch.exp(x) if _is_t(x) else np.exp(x)


def clip(x, lo=None, hi=None):
    if _is_t(x):
        return torch.clamp(x, min=lo, max=hi)
    return np.clip(x, lo, hi)


def where(c, a, b):
    if _is_t(c, a, b):
        if not isinstance(a, torch.Tensor):
            a = torch.as_tensor(a, dtype=torch.float64, device=c.device)
        if not isinstance(b, torch.Tensor):
            b = torch.as_tensor(b, dtype=torch.float64, device=c.device)
        return torch.where(c, a, b)
    return np.where(c, a, b)


def vmax(a, b):
    if _is_t(a, b):
        if not isinstance(a, torch.Tensor):
            return torch.clamp(b, min=a)
        if not isinstance(b, torch.Tensor):
            return torch.clamp(a, min=b)
        return torch.maximum(a, b)
    return np.maximum(a, b)


def vmin(a, b):
    if _is_t(a, b):
        if not isinstance(a, torch.Tensor):
            return torch.clamp(b, max=a)
        if not isinstance(b, torch.Tensor):
            return torch.clamp(a, max=b)
        return torch.minimum(a, b)
    return np.minimum(a, b)


# ------------------------------------------------------------ coeficientes
def ka_coulomb(phi, delta=0.0, beta=0.0, theta=90.0):
    """Ka de Coulomb en la forma AASHTO 3.11.5.3-1/-2 (theta medido desde la
    horizontal, 90 = paramento vertical). Es la fórmula del Excel original."""
    f, d, b, t = phi * RAD, delta * RAD, beta * RAD, theta * RAD
    r = (1 + sqrt(sin(f + d) * sin(f - b) / (sin(t - d) * sin(t + b)))) ** 2
    return sin(t + f) ** 2 / (r * sin(t) ** 2 * sin(t - d))


def kp_rankine(phi):
    return tan((45 + phi / 2) * RAD) ** 2


def kp_coulomb_pasivo(phi, delta_frac=0.5):
    """Kp de Coulomb (teoría de la cuña), cara vertical y relleno horizontal, con δ = delta_frac·φ.
    AASHTO 3.11.5.4 (PDF p. 178, impresa 3-124): con teoría de la cuña "the limiting value of the wall
    friction angle should not be taken larger than one-half the angle of internal friction"; C3.11.5.4:
    las soluciones de cuña son inexactas y no conservadoras con δ grande. Manual MTC 2.4.4.1.5.4 (p. 127)
    repite el texto. Kp = cos²φ / {cosδ·[1 − sqrt(sin(φ+δ)·sinφ / cosδ)]²}."""
    f = phi * RAD
    d = min(float(delta_frac), 0.5) * f
    r = (1 - sqrt(sin(f + d) * sin(f) / cos(d))) ** 2
    return cos(f) ** 2 / (cos(d) * r)


def kp_pasivo(p):
    """Kp usado para el pasivo del dentellón y del suelo frontal. Rankine (original) o Coulomb con
    δ <= φ/2 según DENT["kp_metodo"]. Suelo cohesivo no drenado: Kp = 1 (auditoría A7)."""
    if p.get("tipo_suelo") == "cohesivo":
        return 1.0
    if DENT["kp_metodo"] == "coulomb":
        return kp_coulomb_pasivo(p["phif"], DENT["kp_delta_frac"])
    return kp_rankine(p["phif"])


def kae_mo(phi, delta, kh, kv=0.0, i=0.0, beta_w=0.0):
    """Mononobe-Okabe, AASHTO A11.3.1-1 = Basha (2010a) Ec. 6.
    beta_w: inclinación del paramento respecto de la vertical."""
    th = atan(kh / (1 - kv))
    f, d, ii, bw = phi * RAD, delta * RAD, i * RAD, beta_w * RAD
    arg = sin(f + d) * sin(f - th - ii) / (cos(d + bw + th) * cos(ii - bw))
    arg = clip(arg, 0.0, None)
    return cos(f - th - bw) ** 2 / (cos(th) * cos(bw) ** 2 * cos(d + bw + th) * (1 + sqrt(arg)) ** 2)


# ----------------------------------- pseudoestático modificado (Basha 2010b/c)
def qh_cgd_norm(alpha_deg, tT, kh, f=1.0, H_lambda=0.3):
    """Qh_CGD / (0.5 gamma H^2), Basha & Babu (2010b) Ec. 43 (=2010c Ec. A6)."""
    a = alpha_deg * RAD
    lam_H = 1.0 / H_lambda             # lambda/H
    c1 = lam_H / (2 * math.pi)         # (1/2pi)(lambda/H)
    xi1 = tT - H_lambda
    xi2 = tT
    tp = 2 * math.pi
    term = (f * c1 * np.cos(tp * xi1)
            + c1 ** 2 * ((2 * f - 1) * np.sin(tp * xi1) - np.sin(tp * xi2))
            + 2 * (f - 1) * c1 ** 3 * (np.cos(tp * xi2) - np.cos(tp * xi1)))
    return 2 * kh / np.tan(a) * term


def qh_cgd_norm_num(alpha_deg, tT, kh, f=1.0, H_lambda=0.3, n=4000):
    """Integración numérica directa de la Ec. 42 (control de la Ec. 43). H=1."""
    a = alpha_deg * RAD
    z = (np.arange(n) + 0.5) / n
    lam = 1.0 / H_lambda
    amp = 1 + (1 - z) * (f - 1)
    s = np.sin(2 * math.pi * (tT - (1 - z) / lam))
    integ = np.sum((1 - z) * amp * s) / n
    return kh / np.tan(a) * integ / 0.5


def kae_psm(alpha_deg, tT, kh, phi, delta, f=1.0, H_lambda=0.3):
    """Basha & Babu (2010b) Ec. 11/13 y (2010c) Ec. 12."""
    a = alpha_deg * RAD
    fr, d = phi * RAD, delta * RAD
    num = np.tan(a - fr) / np.tan(a) + qh_cgd_norm(alpha_deg, tT, kh, f, H_lambda)
    return num / (np.cos(d) + np.sin(d) * np.tan(a - fr))


def kae_psm_max(kh, phi, delta, f=1.0, H_lambda=0.3):
    """Maximiza Kae(alpha, t/T) por barrido + refinamiento (en lugar de fminsearch)."""
    al = np.linspace(phi + 0.5, 89.5, 361)
    tt = np.linspace(0.0, 1.0, 201)
    A, T = np.meshgrid(al, tt, indexing="ij")
    K = kae_psm(A, T, kh, phi, delta, f, H_lambda)
    i, j = np.unravel_index(np.nanargmax(K), K.shape)
    a0, t0 = al[i], tt[j]
    al2 = np.linspace(max(phi + 0.1, a0 - 0.5), min(89.9, a0 + 0.5), 201)
    tt2 = np.linspace(max(0, t0 - 0.01), min(1, t0 + 0.01), 201)
    A, T = np.meshgrid(al2, tt2, indexing="ij")
    K = kae_psm(A, T, kh, phi, delta, f, H_lambda)
    i, j = np.unravel_index(np.nanargmax(K), K.shape)
    return float(K[i, j]), float(al2[i]), float(tt2[j])


# --------------------------------------------- capacidad portante (AASHTO/Das)
def bearing_factors(phi):
    """Nq, Nc, Ngamma (Vesic, AASHTO 10.6.3.1.2a / Basha 2010a Ec. 16)."""
    f = phi * RAD
    Nq = exp(math.pi * tan(f)) * tan((45 + phi / 2) * RAD) ** 2
    Nc = (Nq - 1) / tan(f)
    Ng = 2 * (Nq + 1) * tan(f)
    return Nq, Nc, Ng


# ------------------------------------------------------- factores de carga
# AASHTO LRFD Tabla 3.4.1-1 y 3.4.1-2 (= Manual de Puentes MTC 2018), con la
# misma asignación de casos que una guía de diseño.
COMBOS = {
    #            DC    DW    EV    LL    LSy   LSx   EH   EQ   BR   WA
    "RES_Ia":  dict(DC=0.90, DW=0.65, EV=1.00, LL=0.00, LSy=0.00, LSx=1.75, EH=1.50, EQ=0.0, BR=1.75, WA=1.0),
    "RES_Ib":  dict(DC=1.25, DW=1.50, EV=1.35, LL=1.75, LSy=1.75, LSx=1.75, EH=1.50, EQ=0.0, BR=1.75, WA=1.0),
    "EV_I":    dict(DC=1.00, DW=1.00, EV=1.00, LL=0.50, LSy=0.50, LSx=0.50, EH=1.00, EQ=1.0, BR=0.50, WA=1.0),
    # Auditoría A2: AASHTO 10.6.4.2 (p. 10-86): si la carga viva
    # reduce la excentricidad en Evento Extremo I, gamma_EQ = 0 para LL (vertical).
    # BR y LSx se mantienen en 0.5 (conservador, como en Res Ia).
    "EV_I_LL0": dict(DC=1.00, DW=1.00, EV=1.00, LL=0.00, LSy=0.00, LSx=0.50, EH=1.00, EQ=1.0, BR=0.50, WA=1.0),
    "SERV_I":  dict(DC=1.00, DW=1.00, EV=1.00, LL=1.00, LSy=1.00, LSx=1.00, EH=1.00, EQ=0.0, BR=1.00, WA=1.0),
}
UNIT = dict(DC=1, DW=1, EV=1, LL=1, LSy=1, LSx=1, EH=1, EQ=1, BR=1, WA=1)


def combo_no_factorado(cb):
    """Corrección  cargas NO
    factoradas de una combinación, para los factores de inclinación de la
    capacidad portante. AASHTO 10.6.3.1.2a, Ecs. 10.6.3.1.2a-5 a -8 (p. 10-71):
    "H = unfactored horizontal load", "V = unfactored vertical load".
    Cada carga presente en la combinación (γ > 0) entra con γ = 1.0 y las
    ausentes (γ = 0) siguen en 0. En Evento Extremo I (γEQ > 0) la carga viva,
    su sobrecarga y el frenado conservan γEQ (0.5): AASHTO C3.4.1 (p. 3-10) lo
    define como la fracción de la carga viva que coincide con el sismo, es decir,
    la carga de servicio simultánea, no un factor de mayoración. Con esto la
    función de estado límite del Monte Carlo (cargas nominales, LL/LS/BR = 0.5)
    usa exactamente las mismas H y V que el LRFD de EV I."""
    ee = cb.get("EQ", 0.0) > 0
    out = {}
    for t, g in cb.items():
        if g <= 0:
            out[t] = 0.0
        elif ee and t in ("LL", "LSy", "LSx", "BR"):
            out[t] = g
        else:
            out[t] = 1.0
    return out


def heq_aashto(H):
    """AASHTO Tabla 3.11.6.4-1 (estribo perpendicular al tráfico)."""
    return np.interp(H, [1.5, 3.0, 6.0], [1.2, 0.9, 0.6])


# ------------------------------------------------------------------- motor
def empuje_efectivo(g, gw_sub, H, hw):
    """Integral de presión vertical efectiva sobre la altura H con nivel de agua hw
    sobre la base (agua equilibrada a ambos lados): I = int sigma'v dz, y su brazo."""
    hw = vmin(vmax(hw, 0.0), H)
    a1 = g * (H - hw) ** 2 / 2;  y1 = hw + (H - hw) / 3
    a2 = g * (H - hw) * hw;      y2 = hw / 2
    a3 = gw_sub * hw ** 2 / 2;   y3 = hw / 3
    I = a1 + a2 + a3
    return I, (a1 * y1 + a2 * y2 + a3 * y3) / I


def geometria(p):
    """Elementos DC y EV con (área, x, y, gamma) respecto de la punta del sistema de
    cimentación (x=0) y de su base (y=0). Mismos elementos que el Excel de ejemplo
    (1-7, 13 y 8-12) más: 14 dentellón, 15 falsa zapata de concreto ciclópeo
    (ancho B+2·ov, alto hc), 16 y 17 suelo sobre los vuelos del ciclópeo."""
    H, D, B, Lp = p["H"], p["D"], p["B"], p["Lp"]
    tinf, tsup = p["tinf"], p["tsup"]
    bpar, hpar, e1, e2, t1, t2 = p["bpar"], p["hpar"], p["e1"], p["e2"], p["t1"], p["t2"]
    hlosa = p["hlosa"]
    hc = p.get("hc", 0.0)
    ov = p.get("ov", 0.0) if hc > 0 else 0.0     # sin ciclópeo no hay vuelos
    gc, gs = p["gc"], p["gs"]
    gfr, gcc = p.get("gfront", gs), p.get("gcc", 2.30)
    Hs = H - D
    Ltal = B - Lp - tinf
    N = t2 + tsup + t1 - bpar
    xs = Lp + tinf - tsup - t1
    hinc = Hs - hpar - e1 - e2
    hf = p["hf_eff"]                              # suelo frontal sobre la base de la zapata
    X, Y = ov, hc                                 # desplazamiento por el ciclópeo
    dc = {
        1: (bpar * hpar, X + xs + N + bpar / 2, Y + H - hpar / 2, gc),
        2: (e1 * (bpar + N), X + xs + (N + bpar) / 2, Y + H - hpar - e1 / 2, gc),
        3: (e2 * t2 / 2, X + Lp + tinf + t2 / 3, Y + H - hpar - e1 - e2 / 3, gc),
        4: (tsup * (Hs - hpar - e1), X + Lp + tinf - tsup / 2, Y + D + (Hs - hpar - e1) / 2, gc),
        5: (t1 * e2 / 2, X + xs + 2 * t1 / 3, Y + H - hpar - e1 - e2 / 3, gc),
        6: ((tinf - tsup) * hinc / 2, X + Lp + 2 * (tinf - tsup) / 3, Y + D + hinc / 3, gc),
        7: (B * D, X + B / 2, Y + D / 2, gc),
        13: (hlosa * (Ltal - t2), X + Lp + tinf + t2 + (Ltal - t2) / 2, Y + H - hlosa / 2, gc),
        14: (p.get("bdent", 0.0) * p.get("hdent", 0.0), X + Lp + tinf / 2, -p.get("hdent", 0.0) / 2, gc),
        15: ((B + 2 * ov) * hc, (B + 2 * ov) / 2, hc / 2, gcc),
    }
    hft = clip(hf - D, 0.0, None)
    h11 = vmin(hft, hinc)
    w11 = h11 * (tinf - tsup) / hinc
    ev = {
        8: ((Ltal - t2) * (Hs - hlosa), X + Lp + tinf + t2 + (Ltal - t2) / 2, Y + D + (Hs - hlosa) / 2, gs),
        9: (t2 * e2 / 2, X + Lp + tinf + 2 * t2 / 3, Y + D + hinc + e2 / 3, gs),
        10: (t2 * hinc, X + Lp + tinf + t2 / 2, Y + D + hinc / 2, gs),
        11: (w11 * h11 / 2, X + Lp + w11 / 3, Y + D + 2 * h11 / 3, gfr),
        12: (Lp * hft, X + Lp / 2, Y + D + hft / 2, gfr),
        16: (ov * H, X + B + ov / 2, Y + H / 2, gs),
        17: (ov * hf, ov / 2, Y + hf / 2, gfr),
    }
    return dict(dc=dc, ev=ev, Hs=Hs, Ltal=Ltal, N=N, xs=xs, hinc=hinc, hft=hft,
                Ht=H + hc, Bt=B + 2 * ov, X=X, Y=Y)


def _suma(els, keys=None):
    keys = keys if keys is not None else list(els)
    W = sum(els[k][0] * els[k][3] for k in keys)
    Mx = sum(els[k][0] * els[k][3] * els[k][1] for k in keys)
    My = sum(els[k][0] * els[k][3] * els[k][2] for k in keys)
    return W, Mx, My


def cargas(p):
    """Cargas no factoradas por tipo: lista de (tipo, V, x) y (tipo, H, y), referidas a la
    base del sistema de cimentación (zapata, o falsa zapata si hc > 0)."""
    g = geometria(p)
    gs = p["gs"]
    Ht, Bt, X, Y = g["Ht"], g["Bt"], g["X"], g["Y"]
    beta = p.get("beta", 0.0)    # pendiente del relleno desde la horizontal (AASHTO 3.11.5.3)
    theta = p.get("theta", 90.0)  # inclinación del paramento desde la horizontal, 90 = vertical
    Ka = ka_coulomb(p["phi"], p["delta"], beta, theta)
    kh0 = p["Fpga"] * p["PGA"]
    #  (norma): con norma = "MTC2018" el kh de diseño es 1.0·kh0 (Manual de
    # Puentes MTC 2018, Art. 2.8.1.1.14.4, p. 251); con "AASHTO2020" (defecto) kh_fac.
    kh = kh_fac_norma(p) * kh0 if "kh" not in p else p["kh"]
    # kae_mo (AASHTO A11.3.1-1) usa beta_w: inclinación del paramento respecto de la
    # VERTICAL (no de la horizontal como theta de ka_coulomb) -> beta_w = 90 - theta.
    # El ángulo del relleno "i" de kae_mo es la misma magnitud que "beta" de ka_coulomb
    # (ambos medidos desde la horizontal), por lo que se pasa directo sin conversión.
    beta_w = 90.0 - theta
    KAE = kae_mo(p["phi"], p["delta"], kh, 0.0, beta, beta_w)
    Wdc, Mdc, Ydc = _suma(g["dc"])
    Wev, Mev, Yev = _suma(g["ev"])
    Wevh, Mevh, Yevh = _suma(g["ev"], [8, 9, 10, 16])
    xseat = X + g["xs"] + g["N"] / 2
    LSy = p["heq"] * (g["Ltal"] - p["t2"] + X) * gs
    xLSy = X + p["Lp"] + p["tinf"] + p["t2"] + (g["Ltal"] - p["t2"] + X) / 2
    # Corrección  (v2): antes hw = p["hw"] + Y siempre, así que sin agua
    # (hw = 0, p. ej. con_agua=False o NAME bajo la zapata) y con ciclópeo (Y = hc > 0)
    # se aplicaba una subpresión inexistente de altura hc. Ahora la altura del ciclópeo
    # solo se suma cuando hay lámina de agua sobre la base de la zapata.
    if p.get("z_agua") is not None:
        # Auditoría B16: altura de agua sobre la BASE DEL SISTEMA
        # (zapata o ciclópeo) a partir de la cota del agua, sin sumar Y después:
        # cubre el caso del agua entre la base del ciclópeo y la de la zapata.
        hw = vmax(p["z_agua"] - (p["z_base"] - Y), 0.0)
    else:
        hw = where(p["hw"] > 0, p["hw"] + Y, 0.0) if _is_t(p["hw"]) else (p["hw"] + Y if p["hw"] > 0 else 0.0)
    # Auditoría  F7: con el agua por encima de la rasante (hw > Ht) la
    # columna de agua sobre la estructura también la empuja hacia abajo; la
    # subpresión neta es la de la altura sumergida del sistema: U = γw·min(hw, Ht)·Bt.
    U = GW * vmin(hw, Ht) * Bt                    # subpresión (WA)
    V = [("DC", Wdc, Mdc / Wdc), ("DC", p["PDC"], xseat), ("DW", p["PDW"], xseat),
         ("EV", Wev, Mev / Wev), ("LL", p["PLL"], xseat), ("LSy", LSy, xLSy),
         ("WA", -U, Bt / 2)]
    Ieff, yEH = empuje_efectivo(gs, gs - GW, Ht, hw)
    EH = Ka * Ieff
    LSx = Ka * gs * p["heq"] * Ht
    PAE = KAE * Ieff
    PIR = kh * (Wdc + Wevh)
    yPIR = (Ydc + Yevh) / (Wdc + Wevh)
    c1 = PAE + 0.5 * PIR                          # AASHTO 11.6.5.1
    c2 = vmax(0.5 * PAE, EH) + PIR
    caso1 = c1 >= c2
    EQt = where(caso1, PAE - EH, vmax(0.5 * PAE, EH) - EH)
    PIRf = where(caso1, 0.5 * PIR, PIR)
    PEQ = (p["PDC"] + p["PDW"]) * kh0             # AASHTO 3.10.9 (As = Fpga PGA)
    Hh = [("LSx", LSx, Ht / 2), ("EH", EH, yEH), ("EQ", EQt, Ht / 2), ("EQ", PIRf, yPIR),
          ("EQ", PEQ, Y + p["H"] - p["hpar"]), ("BR", p["BR"], Y + p["H"] + p["hBR"])]
    # DENTELLON COMPLETO (opción): empuje activo sobre la cara posterior del dentellón, bajo la base
    # (el suelo detrás del diente se expande cuando el estribo se desplaza hacia la punta). Se agrega AL
    # FINAL de la lista (el índice 4 = PEQ lo usa evaluar() con sin_puente). y < 0: bajo la base.
    if DENT["activo_posterior"] and float(p.get("hdent", 0.0) or 0.0) > 0.0:
        dEA, y_dEA = empuje_activo_dentellon(p, Ht, hw)
        Hh.append(("EH", dEA, -y_dEA))
    return dict(V=V, H=Hh, Ka=Ka, KAE=KAE, kh=kh, kh0=kh0, EH=EH, yEH=yEH, LSx=LSx, PAE=PAE,
                PIR=PIR, PIRf=PIRf, EQt=EQt, PEQ=PEQ, U=U, Wdc=Wdc, Wev=Wev, Wevh=Wevh,
                yPIR=yPIR, caso1=caso1, geo=g, xseat=xseat, LSy=LSy, Ht=Ht, Bt=Bt, hw=hw)


def empuje_activo_dentellon(p, Ht, hw, n=16):
    """DENTELLON COMPLETO. Empuje activo (t/m) sobre la cara posterior del dentellón, entre la base (z = 0)
    y z = h_dent, y altura de su resultante bajo la base. Rankine activo del suelo de cimentación con
    cohesión (corte de tracción): σa(z) = Ka·σ'v(z) − 2c·sqrt(Ka) >= 0, σ'v(z) = σ'v(base) + γ'f·z, con
    σ'v(base) = γs·(Ht − hw) + (γs − γw)·hw (suelo del relleno sobre la base; mismo criterio de agua que
    empuje_efectivo). Sin sobrecarga viva ni incremento sísmico en este tramo [N]. Integración por n
    puntos medios (sirve con tensores)."""
    hd = float(p["hdent"])
    hwc = vmin(vmax(hw, 0.0), Ht)
    sv0 = p["gs"] * (Ht - hwc) + (p["gs"] - GW) * hwc
    Ka = 1.0 if p.get("tipo_suelo") == "cohesivo" else tan((45 - p["phif"] / 2) * RAD) ** 2
    gsubf = p["gfsat"] - GW
    c2 = 2 * p["cf"] * sqrt(Ka)
    F = 0.0
    M = 0.0
    for i in range(n):
        z = (i + 0.5) * hd / n
        s = clip(Ka * (sv0 + gsubf * z) - c2, 0.0, None)
        F = F + s * hd / n
        M = M + s * z * hd / n
    arm = where(F > 1e-12, M / clip(F, 1e-12, None), 0.0)
    return F, arm


def _pasivo(p, z1, z2):
    # Auditoría A7: suelo cohesivo en condición no drenada (phi = 0, Kp = 1, c = Su)
    Kp = kp_pasivo(p)    # DENTELLON COMPLETO: Rankine (original) o Coulomb δ <= φ/2 según DENT
    gsub = p["gfsat"] - GW
    return gsub * Kp * (z2 ** 2 - z1 ** 2) / 2 + 2 * p["cf"] * sqrt(Kp) * (z2 - z1)


def _pasivo_zp(p, z1, z2):
    """DENTELLON COMPLETO. Integral de z·p(z) dz entre z1 y z2 (momento del pasivo respecto de la
    superficie del suelo socavado); el momento respecto de la base es esto − z_base·R."""
    Kp = kp_pasivo(p)
    gsub = p["gfsat"] - GW
    return gsub * Kp * (z2 ** 3 - z1 ** 3) / 3 + 2 * p["cf"] * sqrt(Kp) * (z2 ** 2 - z1 ** 2) / 2


def _h_frontal_sis(p, para_dentellon=False):
    """Altura (m) del suelo frontal remanente sobre la base del SISTEMA tras la socavación
    de la combinación, SIN recortar: negativa si la socavación baja de la base.
    Corrección  antes se usaba max(hf - s, 0) + hc, que con
    la socavación por debajo de la base contaba como suelo el ciclópeo y la parte del
    dentellón ya descubierta (AASHTO 10.6.3.4, p. 10-84: "consideration shall also be given
    to possible future removal of the soil in front of the foundation"; 11.6.3.5, p. 11-24:
    "only the embedment below the greater of these depths shall be considered effective")."""
    hc = p.get("hc", 0.0)
    hfe = p["hf_eff"]
    s = p.get("scour_comb", p.get("scour_used"))
    # DENTELLON COMPLETO: con DENT["socav_ee_dent"] = "total", el pasivo del DENTELLON en Evento Extremo
    # usa la socavación de Resistencia (p_evento_extremo guarda hf_eff_res y scour_res); el resto
    # (suelo sobre la base, capacidad portante) sigue con la de la combinación.
    if para_dentellon and DENT["socav_ee_dent"] == "total" and "hf_eff_res" in p:
        hfe = p["hf_eff_res"]
        s = p.get("scour_res", s)
    if _is_t(hfe) or float(hfe) > 0.0 or "hf" not in p:
        return clip(hfe, 0.0, None) + hc
    if s is None:
        return hc
    return float(p["hf"]) - float(s) + hc


def _hf_sis(p):
    """Suelo frontal remanente sobre la base del sistema (tras socavación), >= 0."""
    return clip(_h_frontal_sis(p), 0.0, None)


def _hf_sis_dent(p):
    """Igual que _hf_sis pero con la socavación que corresponde al pasivo del dentellón (ver DENT)."""
    return clip(_h_frontal_sis(p, para_dentellon=True), 0.0, None)


def resistencia_pasiva(p):
    """Pasivo del suelo frontal remanente sobre el canto del cimiento (zapata y
    ciclópeo), Rankine c-phi con suelo sumergido. Se pierde con la socavación;
    no se usa en el diseño LRFD (AASHTO C10.6.3.4), sí en la confiabilidad."""
    z2 = _hf_sis(p)
    z1 = clip(z2 - p["D"] - p.get("hc", 0.0), 0.0, None)
    return _pasivo(p, z1, z2)


def resistencia_dentellon(p):
    """Pasivo frente al dentellón bajo la base del sistema (AASHTO 10.6.3.4). La base queda bajo la cota de socavación, así que no se pierde."""
    hd = p.get("hdent", 0.0)
    h = _h_frontal_sis(p, para_dentellon=True)
    if not _is_t(h) and float(h) < 0.0:
        # socavación bajo la base del sistema: solo cuenta la parte del dentellón que sigue
        # enterrada; con desplante >= 1.00 m bajo la socavación no ocurre.
        return _pasivo(p, 0.0, max(hd + float(h), 0.0))
    z1 = clip(h, 0.0, None)
    return _pasivo(p, z1, z1 + hd)


def resistencia_dentellon_mom(p):
    """DENTELLON COMPLETO. (R, M): pasivo nominal del dentellón (igual que resistencia_dentellon) y su
    momento respecto del nivel de la base del sistema (brazo = profundidad de la resultante bajo la base):
    M = ∫ z·p dz − z_base·R, con z medido desde el suelo socavado y z_base = z1 (o la altura negativa si
    la socavación baja de la base)."""
    hd = p.get("hdent", 0.0)
    h = _h_frontal_sis(p, para_dentellon=True)
    if not _is_t(h) and float(h) < 0.0:
        za, zb, zref = 0.0, max(hd + float(h), 0.0), float(h)
    else:
        z1 = clip(h, 0.0, None)
        za, zb, zref = z1, z1 + hd, z1
    R = _pasivo(p, za, zb)
    return R, _pasivo_zp(p, za, zb) - zref * R


def capacidad_qn(p, Vtot, Htot, Bp, meyerhof=False):
    """qn (t/m2), AASHTO 10.6.3.1.2a. Factores de inclinación de Vesic con n = 2
    (zapata corrida, carga inclinada en la dirección de B), sin factor de profundidad
    (conservador) y con q' del suelo frontal remanente tras la socavación.
    meyerhof=True: factores de Basha (2010a) Ec. 17.

    Auditoría A7, AASHTO 10.6.3.1.2a (p. 10-70): con
    p["tipo_suelo"] = "cohesivo" se usa el análisis en esfuerzos totales no
    drenados (phi = 0, c = Su): qn = Su·Nc·ic + q', con Nc = 5.14, Nq = 1 e
    ic = 1 - n·H/(Su·B'·Nc) (Ec. 10.6.3.1.2a-5, n = 2 en zapata corrida)."""
    if es_roca(p) and roca_completa(p):
        return capacidad_roca(p)                   # 
    if p.get("tipo_suelo") == "cohesivo":
        q0 = (p["gfsat"] - GW) * _hf_sis(p)
        ic = clip(1 - 2.0 * Htot / (p["cf"] * Bp * 5.14), 0.0, None)
        return p["cf"] * 5.14 * ic + q0
    Nq, Nc, Ng = bearing_factors(p["phif"])
    tf = tan(p["phif"] * RAD)
    gsub = p["gfsat"] - GW
    q0 = gsub * _hf_sis(p)
    if meyerhof:
        om = atan(Htot / Vtot) / RAD
        ic = clip(1 - om / 90.0, 0.0, None) ** 2
        ig = clip(1 - om / p["phif"], 0.0, None) ** 2
        iq = ic
    else:
        n = 2.0
        #  Htot y Vtot son las cargas NO factoradas con H reducida por
        # el dentellón (ver evaluar); la base se acota a [0, 1] (con V <= 0 no hay
        # capacidad que inclinar: el caso lo detecta q_R -> 0 en verificar).
        den = vmax(Vtot + p["cf"] * Bp / tf, 1e-9)
        base = clip(1 - Htot / den, 0.0, 1.0)
        iq = base ** n
        ig = base ** (n + 1)
        ic = clip(iq - (1 - iq) / (Nc * tf), 0.0, None)
    return p["cf"] * Nc * ic + q0 * Nq * iq + 0.5 * gsub * Bp * Ng * ig


#  tope de tan(delta) concreto / roca, AASHTO LRFD 2020 Tabla
# C3.11.5.3-1 (p. 3-124), "Mass concrete on ... Clean sound rock": delta = 35°, tan(delta) = 0.70.
TAN_DELTA_ROCA_MAX = 0.70


def es_roca(p):
    """True si la zapata se apoya en roca (p["suelo_mtc"] == "roca", el material de apoyo del
    EMS que ya usa la Tabla 2.8.1.1.12.6-1 del Manual MTC). Vale con ambas normas."""
    s = p.get("suelo_mtc") if hasattr(p, "get") else None
    return bool(s) and str(s).strip().lower() == "roca"


ROCA_LLAVES = ("roca_qu", "roca_RMR89b", "roca_mi", "roca_D")


def roca_completa(p):
    """True si el caso trae los datos del macizo para Hoek-Brown."""
    return all(p.get(k) is not None for k in ROCA_LLAVES)


def parametros_hoek_brown(p):
    """GSI, mb, s, a del macizo (AASHTO LRFD 2020, 10.4.6.4, pp. 10-24 y 10-25):
        s  = exp[(GSI - 100)/(9 - 3D)]                         (10.4.6.4-2)
        a  = 1/2 + (e^(-GSI/15) - e^(-20/3))/6                  (10.4.6.4-3)
        mb = mi·exp[(GSI - 100)/(28 - 14D)]                     (10.4.6.4-4)
    GSI = RMR89b - 5 (Hoek, Kaiser y Bawden, 1995; RMR de Bieniawski 1989 con agua = 15 y
    sin ajuste por orientación): AASHTO 2020 no da la conversión RMR -> GSI (supuesto declarado)."""
    gsi = float(p["roca_RMR89b"]) - 5.0
    D = float(p["roca_D"])
    s = math.exp((gsi - 100.0) / (9.0 - 3.0 * D))
    a = 0.5 + (math.exp(-gsi / 15.0) - math.exp(-20.0 / 3.0)) / 6.0
    mb = float(p["roca_mi"]) * math.exp((gsi - 100.0) / (28.0 - 14.0 * D))
    return dict(GSI=gsi, s=s, a=a, mb=mb, mi=float(p["roca_mi"]), D=D)


def capacidad_roca(p):
    """q_n (t/m2) de la zapata sobre roca. AASHTO 10.6.3.2.3 (p. 10-83, método
    analítico: "established rock mechanics principles based on the rock mass strength parameters")
    con el criterio de Hoek-Brown del Art. 10.4.6.4, en la forma de cota inferior que AASHTO da en
    la Ec. 10.8.3.5.4c-2/-3 (p. 10-145, Turner y Ramey 2010, roca fracturada):
        A   = sigma'v + qu·(mb·sigma'v/qu + s)^a                 (10.8.3.5.4c-3)
        q_n = A + qu·(mb·A/qu + s)^a                             (10.8.3.5.4c-2)
    con sigma'v = esfuerzo efectivo vertical a la cota de cimentación (suelo frontal remanente tras la
    socavación, sumergido) y el tope q_n <= 2.5·qu (Ec. 10.8.3.5.4c-1, que C10.8.3.5.4c manda usar
    como cota superior). Sin factores de inclinación ni de forma (la norma no los da para roca): la
    carga inclinada se cubre con B' (Meyerhof) y la verificación de deslizamiento."""
    hb = parametros_hoek_brown(p)
    qu = float(p["roca_qu"])
    sv = (p["gfsat"] - GW) * _hf_sis(p)
    A = sv + qu * clip(hb["mb"] * sv / qu + hb["s"], 0.0, None) ** hb["a"]
    qn = A + qu * clip(hb["mb"] * A / qu + hb["s"], 0.0, None) ** hb["a"]
    return vmin(qn, 2.5 * qu) if _is_t(qn) else min(float(qn), 2.5 * qu)


def regla_arcilla(p):
    """True si el deslizamiento usa la regla de arcillas min(c·B', 0.5·V) (AASHTO 10.6.3.4,
    p. 10-85): suelo cohesivo, o c-phi con c > 0, y nunca roca."""
    if es_roca(p):
        return False
    ts = p.get("tipo_suelo", "c-phi")
    if ts == "cohesivo":
        return True
    if ts == "granular":
        return False
    cf = p["cf"]
    return True if _is_t(cf) else float(cf) > 0


def evaluar(p, combo, phis=None, sin_puente=False, pasivo=False):
    """Evalúa una combinación en la base del sistema de cimentación."""
    c = cargas(p)
    cu = combo_no_factorado(combo)
    V = Mv = Hh = Mh = 0.0
    V0 = H0 = 0.0                                  # mismas cargas sin factorar (inclinación)
    for i, (t, v, x) in enumerate(c["V"]):
        if sin_puente and (t in ("DW", "LL") or i == 1):
            continue
        V = V + combo[t] * v
        Mv = Mv + combo[t] * v * x
        V0 = V0 + cu[t] * v
    for i, (t, h, y) in enumerate(c["H"]):
        if sin_puente and (t == "BR" or i == 4):
            continue
        Hh = Hh + combo[t] * h
        Mh = Mh + combo[t] * h * y
        H0 = H0 + cu[t] * h
    B = c["Bt"]
    phis = phis or dict(phi_tau=1.0, phi_b=1.0, phi_ep=0.0)
    Rep = resistencia_pasiva(p)
    if DENT["momento_pasivo"]:                      # DENTELLON COMPLETO: Rd y su momento respecto de la base
        Rd, Md_pas = resistencia_dentellon_mom(p)
    else:
        Rd, Md_pas = resistencia_dentellon(p), 0.0
    ts = p.get("tipo_suelo", "c-phi")

    def _rtau(Bp):
        """Resistencia por fricción/cohesión en la base (sin cambios; ahora función de B' para poder
        recalcularla tras incluir el momento del pasivo)."""
        if es_roca(p):
            # Corrección zapata de concreto vaciada sobre ROCA.
            # La regla de arcillas (min(c·B', 0.5·V), AASHTO 10.6.3.4 p. 10-85) es solo para "footings
            # that rest on clay" y NO se aplica a roca. Rtau = V·tan(delta) (Ec. 10.6.3.4-2, p. 10-84,
            # C = 1.0, concreto vaciado contra el terreno), con tan(delta) = el menor entre:
            #   tan(phi_f): phi del corte directo en roca del EMS, resistencia a lo largo de la
            #     discontinuidad (AASHTO 10.4.6.4, p. 10-26: "direct shear tests on samples should be
            #     performed"); C10.6.3.4 (p. 10-84): gobierna la menor entre la resistencia del terreno
            #     y la de la interfaz;
            #   0.70: tope de la interfaz concreto masivo / roca sana limpia (Tabla C3.11.5.3-1,
            #     p. 3-124: delta = 35°, tan(delta) = 0.70).
            # Sin término de cohesión (la Ec. 10.6.3.4-2 no lo tiene). El RMR / RQD del EMS clasifican el
            # macizo (10.4.6.4, C10.6.3.2.1, p. 10-83); AASHTO 2020 no da correlación RMR -> phi.
            Rtau = V * vmin(tan(p["phif"] * RAD), TAN_DELTA_ROCA_MAX)
        elif ts == "cohesivo":
            # AASHTO 10.6.3.4 (p. 10-85, Fig. 10.6.3.4-1): el menor entre Su·B' y 0.5·sigma'v·B'
            Rtau = vmin(p["cf"] * Bp, 0.5 * V)
        elif ts == "granular":
            Rtau = V * tan(p["phif"] * RAD)            # AASHTO 10.6.3.4: C = 1.0, phi drenado
        else:
            # Corrección (auditoría normativa).
            # Antes: Rtau = V·tan(phi_f) + c·B', fórmula que no está ni en AASHTO
            # ni en el Manual MTC. Ahora, para suelo con cohesión medida (c > 0, "c-phi": arcilla CL
            # de ejemplo con el UU; roca meteorizada o conglomerado cementado), la regla
            # de AASHTO LRFD 2020, Art. 10.6.3.4 (p. 10-85, Fig. 10.6.3.4-1) para zapatas sobre
            # arcilla: "the sliding resistance may be taken as the lesser of: the cohesion of the
            # clay, or one-half the normal stress on the interface between the footing and soil",
            # q_s = el menor entre Su y 0.5·sigma'v -> Rtau = min(c·B', 0.5·V), con Su = c del ensayo.
            # SOLO suelo cohesivo; la roca va por la rama es_roca().
            # El Manual MTC 2018, Art. 2.8.1.1.12.6 (pp. 245-246), tiene el mismo texto. Con c = 0 el
            # suelo es friccionante: V·tan(phi_f) (Ec. 10.6.3.4-2, p. 10-84). La capacidad portante
            # sigue con c y phi (10.6.3.1.2a).
            cf = p["cf"]
            if _is_t(cf):                              # Monte Carlo: c muestreada
                Rtau = where(cf > 0, vmin(cf * Bp, 0.5 * V), V * tan(p["phif"] * RAD))
            else:
                Rtau = vmin(cf * Bp, 0.5 * V) if cf > 0 else V * tan(p["phif"] * RAD)
        return Rtau

    x0 = (Mv - Mh) / V
    e = B / 2 - x0
    # Correccion  (v2): B' = B - 2|e| (AASHTO 10.6.1.4 / 11.6.3.2). Antes
    # B - 2e: con la resultante hacia el talon (e < 0) daba B' > B (no conservador).
    Bp = clip(B - 2 * abs(e), 1e-6, None)
    Mpas = 0.0 * V
    Rmov = 0.0 * V
    if DENT["momento_pasivo"] and float(p.get("hdent", 0.0) or 0.0) > 0.0:
        # DENTELLON COMPLETO (hueco 2 de la auditoría): el pasivo del dentellón es una reacción DEBAJO de la
        # base; con la fuerza horizontal hacia el talón su momento respecto de la punta tiene el MISMO sentido
        # que el de los empujes (volcamiento): x0 = (Mv - Mh - Rmov·brazo)/V. Fuerza movilizada: la que hace
        # falta, min(φep·Rd, max(H - φτ·Rτ, 0)) ("requerido") o min(φep·Rd, H) ("total").
        Rtau0 = _rtau(Bp)
        if DENT["momento_pasivo"] == "total":
            Rmov = vmin(phis["phi_ep"] * Rd, vmax(Hh, 0.0))
        else:
            Rmov = vmin(phis["phi_ep"] * Rd, vmax(Hh - phis["phi_tau"] * Rtau0, 0.0))
        arm = where(Rd > 1e-12, Md_pas / clip(Rd, 1e-12, None), 0.0)
        Mpas = Rmov * arm
        Mh = Mh + Mpas
        x0 = (Mv - Mh) / V
        e = B / 2 - x0
        Bp = clip(B - 2 * abs(e), 1e-6, None)
    Rtau = _rtau(Bp)
    RR = phis["phi_tau"] * Rtau + phis["phi_ep"] * Rd + (phis["phi_ep"] * Rep if pasivo else 0.0)
    q = V / Bp
    if es_roca(p):
        #  fundación en ROCA -> presión linealmente distribuida,
        # AASHTO 11.6.3.2 (pp. 11-21/22, Ecs. 11.6.3.2-2 y -4; 10.6.1.4, p. 10-53) = Manual MTC
        # Art. 2.8.1.1.12.2 (p. 243, Ecs. 2.8.1.1.12.2-2 y -4): sigma_max = (V/B)(1 + 6e/B) si
        # |e| <= B/6; 2V/[3(B/2 - |e|)] si cae fuera del tercio central. (Suelo: V/B', Ec. 11.6.3.2-1.)
        ea = abs(e)
        q = where(ea <= B / 6.0, V / B * (1 + 6 * ea / B), 2 * V / (3 * clip(B / 2 - ea, 1e-6, None)))
    # Corrección  factores de
    # inclinación con las cargas NO factoradas de la combinación (AASHTO
    # 10.6.3.1.2a, p. 10-71) y con la carga horizontal que llega a la base
    # reducida por la resistencia nominal del dentellón, H_inc = H0 - R_d
    # (hipótesis de reparto declarada; AASHTO C10.6.3.1.2a, p. 10-71, reconoce que
    # los factores de inclinación con phi_b pueden ser excesivamente
    # conservadores). La misma función sirve al LRFD y al Monte Carlo.
    # CRITERIO ADOPTADO POR EL AUTOR (sin artículo en AASHTO ni en el Manual MTC; auditoría
    # normativa): restar R_d supone que el dentellón toma su pasivo
    # antes de que la carga inclinada llegue a la base; se declara como hipótesis de modelación.
    H_inc = vmax(H0 - Rd, 0.0)
    qn = capacidad_qn(p, V0, H_inc, Bp)
    qR = phis["phi_b"] * qn
    return dict(V=V, Mv=Mv, H=Hh, Mh=Mh, x0=x0, e=e, Bp=Bp, B=B, RR=RR, Rtau=Rtau, Rep=Rep,
                Rd=Rd, q=q, qn=qn, qR=qR, c=c, V0=V0, H0=H0, H_inc=H_inc, Mpas=Mpas, Rmov=Rmov)


# Auditoría A9: AASHTO 11.5.5 (p. 11-11) remite los estribos a la
# Tabla 11.5.7-1 (p. 11-17), muros de gravedad y semigravedad: phi_b = 0.55,
# phi_tau = 1.0. Antes: Tabla 10.5.5.2.2-1 (0.45 / 0.85 / 0.50).
# CORRECCIÓN DE CITA (verificada en el PDF): la Tabla 11.5.7-1
# (impresa 11-17, PDF p. 1486) NO tiene fila de pasivo para muros de gravedad/semigravedad; el valor
# phi_ep = 0.50 sale de la Tabla 10.5.5.2.2-1 (impresa 10-42, PDF p. 1331: "Passive earth pressure
# component of sliding resistance 0.50"), que el Manual MTC 2018 reproduce en la Tabla 2.8.1.1.12.6-1
# (p. 247). El valor numérico no cambia.
PHI_RES = dict(phi_tau=1.00, phi_b=0.55, phi_ep=0.50)   # phi_tau y phi_b: AASHTO Tabla 11.5.7-1; phi_ep: Tabla 10.5.5.2.2-1
# Auditoría A1: AASHTO 11.5.8 (p. 11-18): en Evento Extremo phi = 1.0, salvo
# capacidad portante de muros de gravedad y semigravedad, phi_b = 0.80.
PHI_EXT = dict(phi_tau=1.00, phi_b=0.80, phi_ep=1.00)   # AASHTO 11.5.8


# ------------------------------------------------------- norma de diseño
#  el programa compara contra DOS normas.
#   "AASHTO2020": AASHTO LRFD Bridge Design Specifications, 9.ª ed. (2020). Es el
#                 DEFECTO del motor (la campaña estadística AASHTO no pasa `norma`):
#                 PHI_RES / PHI_EXT de arriba, kh = kh_fac·kh0, emax_combo().
#   "MTC2018":    Manual de Puentes MTC 2018 (MC-04-16). Diferencias que el motor aplica
#                 (fuente: OCR propio del Manual; página = numeración impresa):
#     1. Resistencia: el Art. 2.8.0.4.2.2 (p. 237) y el Art. 2.8.1.1.12.6 (p. 245) remiten a
#        la Tabla 2.8.1.1.12.6-1 (p. 247, = AASHTO 10.5.5.2.2-1), no a la Tabla 11.5.7-1:
#          concreto vaciado sobre arcilla: phi_tau = 0.85, phi_b = 0.50 (teórico en arcilla)
#          concreto vaciado sobre arena:   phi_tau = 0.80, phi_b = 0.45 (Meyerhof / SPT)
#          roca: phi_b = 0.45 (zapata en roca); la tabla no da phi_tau para roca ->
#                0.80 (el menor de la tabla, criterio conservador declarado)
#          phi_ep = 0.50 (pasivo).
#     2. Evento Extremo: el Art. 2.8.0.4.3.3 (p. 239) da phi = 1.0, pero el Art.
#        2.8.1.1.14.1 (p. 247), específico de muros y estribos, remite a los factores
#        del Art. 11.5.8 de AASHTO (phi_b = 0.80 en muros de gravedad y semigravedad).
#        AMBIGÜEDAD -> se adopta la disposición específica, que además es la
#        conservadora: phi_tau = phi_ep = 1.0 y phi_b = 0.80.
#     3. kh = 1.0·kh0 (Art. 2.8.1.1.14.4, p. 251: estribos y muros que no se desplazan),
#        salvo que el caso traiga p["kh_fac_mtc"] (análisis aprobado por la Entidad,
#        Art. 2.8.1.1.14.2.2, p. 250).
#     4. Excentricidad: estática B/3 en suelo (Art. 2.8.1.1.12.3, p. 244), igual que
#        AASHTO. En sismo el Art. 2.8.1.1.14.1 (p. 247) dice "tercio central" para
#        gamma_EQ = 0 (probable error de traducción de "middle two-thirds", AASHTO
#        11.6.5.1, p. 11-25): se adopta la lectura de AASHTO (2/3 -> 8/10, igual que
#        emax_combo); la lectura literal queda como sensibilidad con
#        p["mtc_e_sismo"] = "literal".
#   Lo demás es igual en ambas: cargas y combinaciones (Tablas 2.4.5.3.1-1/-2, p. 133-134),
#   agua al nivel freático mayor esperado (Art. 2.8.1.1.5, p. 240), desplante >= 1.00 m bajo
#   la socavación (Art. 1.2.4, p. 48; el motor ya lo exige con ambas normas), q_n con
#   factores de inclinación (Art. 2.8.1.3.1.2a, pp. 264-265) y cortante (Sección 5 AASHTO,
#   Art. 2.8.1.1.13, p. 247).
NORMA_AASHTO = "AASHTO2020"
NORMA_MTC = "MTC2018"
NORMAS = (NORMA_MTC, NORMA_AASHTO)
NORMA_DEFECTO = NORMA_AASHTO          # NO cambiar: la campaña AASHTO en curso no pasa `norma`
SUELOS_MTC = ("arcilla", "arena", "roca")
PHI_MTC_RES = {                                            # Manual MTC 2018, Tabla 2.8.1.1.12.6-1 (p. 247)
    "arcilla": dict(phi_tau=0.85, phi_b=0.50, phi_ep=0.50),
    "arena":   dict(phi_tau=0.80, phi_b=0.45, phi_ep=0.50),
    "roca":    dict(phi_tau=0.80, phi_b=0.45, phi_ep=0.50),
}
PHI_MTC_EXT = dict(phi_tau=1.00, phi_b=0.80, phi_ep=1.00)  # Art. 2.8.1.1.14.1 (p. 247) -> AASHTO 11.5.8
KH_FAC_MTC = 1.0                                           # Art. 2.8.1.1.14.4 (p. 251)
ETIQUETA_NORMA = {NORMA_MTC: "Manual de Puentes MTC 2018", NORMA_AASHTO: "AASHTO LRFD 2020"}


def norma_de(p):
    """Norma del caso: p["norma"] (acepta "MTC2018"/"MTC" y "AASHTO2020"/"AASHTO");
    sin la llave, NORMA_DEFECTO (= AASHTO2020)."""
    n = p.get("norma") if hasattr(p, "get") else None
    if n is None or n == "":
        return NORMA_DEFECTO
    k = str(n).upper().replace(" ", "").replace("_", "").replace("-", "")
    if k in ("MTC2018", "MTC", "MANUALMTC2018", "MC0416"):
        return NORMA_MTC
    if k in ("AASHTO2020", "AASHTO", "AASHTOLRFD2020"):
        return NORMA_AASHTO
    raise ValueError(f"norma desconocida: {n!r} (usar {NORMAS})")


def suelo_mtc(p):
    """Material de apoyo para la Tabla 2.8.1.1.12.6-1 del Manual: p["suelo_mtc"]
    ("arcilla" | "arena" | "roca"). Sin la llave: "arcilla" si tipo_suelo = "cohesivo";
    en otro caso "arena" (los factores más bajos de la tabla, conservador)."""
    s = p.get("suelo_mtc") if hasattr(p, "get") else None
    if s:
        s = str(s).strip().lower()
        if s not in SUELOS_MTC:
            raise ValueError(f"suelo_mtc desconocido: {s!r} (usar {SUELOS_MTC})")
        return s
    return "arcilla" if p.get("tipo_suelo") == "cohesivo" else "arena"


def factores_resistencia(p, extremo):
    """phi_tau, phi_b, phi_ep de la norma del caso. Con AASHTO2020 devuelve los
    objetos PHI_EXT / PHI_RES del módulo (comportamiento anterior, bit a bit)."""
    if norma_de(p) == NORMA_MTC:
        return PHI_MTC_EXT if extremo else PHI_MTC_RES[suelo_mtc(p)]
    return PHI_EXT if extremo else PHI_RES


def kh_fac_norma(p):
    """Fracción de kh0 usada como kh: AASHTO2020 -> p["kh_fac"] (0.5 en los datos,
    AASHTO 11.6.5.2.2); MTC2018 -> 1.0 (Art. 2.8.1.1.14.4, p. 251)
    o p["kh_fac_mtc"] si la Entidad aprobó otro valor (Art. 2.8.1.1.14.2.2, p. 250)."""
    if norma_de(p) == NORMA_MTC:
        v = p.get("kh_fac_mtc")
        return KH_FAC_MTC if v is None else v
    return p["kh_fac"]


def emax_norma(k, cb, B, p):
    """Excentricidad admisible según la norma. AASHTO2020 y MTC2018 (interpretación
    adoptada) -> emax_combo. MTC2018 con p["mtc_e_sismo"] = "literal": texto literal
    del Art. 2.8.1.1.14.1 (p. 247), fracción central de 1/3 (gamma_EQ = 0) a 8/10
    (gamma_EQ = 1) -> e_max = fracción·B/2 (solo sensibilidad)."""
    if (k.startswith("EV_I") and norma_de(p) == NORMA_MTC
            and str(p.get("mtc_e_sismo", "")).lower() == "literal"):
        frac = 1.0 / 3.0 + (0.8 - 1.0 / 3.0) * cb["LL"]
        return frac * B / 2.0
    #  fundación sobre ROCA, fuera del sismo: resultante dentro
    # de los 9/10 centrales -> e_max = 0.45·B. AASHTO 11.6.3.3 (p. 11-24): "For foundations on rock,
    # the location of the resultant of the reaction forces shall be within the middle nine-tenths of
    # the base width"; Manual MTC Art. 2.8.1.1.12.3 (p. 244): "dentro de los nueve decimos centrales".
    # En Evento Extremo I no cambia: AASHTO 11.6.5.1 (p. 11-25) y MTC Art. 2.8.1.1.14.1 (p. 247) dan
    # el mismo límite (2/3 a 8/10) "for foundations on soil and rock" / "en suelo y roca".
    if es_roca(p) and not k.startswith("EV_I"):
        return 0.45 * B
    return emax_combo(k, cb, B)


MU_INTERFAZ = 0.60      # concreto vaciado contra concreto endurecido, superficie limpia no rugosa
C_INTERFAZ = 52.7       # t/m2 (0.075 ksi), AASHTO 5.7.4.4, mismo caso


def p_evento_extremo(p):
    """Auditoría A3 y A4. Datos del Evento Extremo I:
    - socavación en sismo (C3.4.1, p. 3-11): la local y la de contracción no se
      combinan con EQ; se usa la degradación (socavación general) o la mitad de
      la total. p["scour_sismo"] (m); si falta, la mitad de la total.
    - agua media (C11.5.6, p. 11-12): p["z_agua_media"] (msnm); si falta, el
      NAME (conservador).
    Corrección  ambas
    reducciones tienen respaldo SOLO en comentarios de AASHTO (C3.4.1, C11.5.6). Con norma =
    "MTC2018" no se aplican: el Manual pide "el nivel freático mayor esperado" (Art. 2.8.1.1.5,
    p. 240) sin excepción para el sismo y no tiene un artículo equivalente para la socavación
    combinada con el sismo; el Evento Extremo usa el NAME y la socavación total, igual que
    Resistencia y Servicio."""
    q = dict(p)
    if norma_de(p) == NORMA_MTC:
        return q
    s_ee = p.get("scour_sismo")
    if s_ee is None:
        s_ee = 0.5 * p.get("scour_used", 0.0)
    q["hf_eff_res"] = p["hf_eff"]               # DENTELLON COMPLETO: lo de Resistencia, para DENT["socav_ee_dent"] = "total"
    q["scour_res"] = p.get("scour_comb", p.get("scour_used"))
    q["scour_comb"] = s_ee                     # socavación de esta combinación (_h_frontal_sis)
    if "hf" in p:
        q["hf_eff"] = max(p["hf"] - s_ee, 0.0)
    if p.get("z_agua_media") is not None:
        q["z_agua"] = p["z_agua_media"]
        q["hw"] = max(p["z_agua_media"] - p["z_base"], 0.0)
    return q


def emax_combo(k, cb, B):
    """Auditoría A2: AASHTO 11.6.5.1 (p. 11-25): en Evento Extremo I la
    resultante dentro de 2/3 centrales (gamma_EQ = 0) a 8/10 (gamma_EQ = 1),
    interpolando: e_max = [1/3 + (0.40 - 1/3)·gamma_EQ]·B; con 0.5 da 11/30·B.
    Resistencia y Servicio: B/3 (11.6.3.3)."""
    if k.startswith("EV_I"):
        return (1.0 / 3.0 + (0.4 - 1.0 / 3.0) * cb["LL"]) * B
    return B / 3.0


def zapata_sola(p):
    """Mismo estribo apoyado en la cara superior de la falsa zapata (sin ciclópeo):
    sirve para la presión de diseño de la punta y el corte en la interfaz."""
    q = dict(p); q["hc"] = 0.0; q["ov"] = 0.0; q["hdent"] = 0.0
    return q


def verificar(p, sin_puente=False):
    """Las cuatro combinaciones con sus límites; relaciones demanda/capacidad (<=1 cumple).
    Deslizamiento y excentricidad: todas. Presiones: Res Ib, EV I y Servicio I
    (AASHTO C11.5.6)."""
    out = {}
    for k, cb in COMBOS.items():
        ee = k.startswith("EV_I")
        ph = factores_resistencia(p, ee)            # según p["norma"] (defecto AASHTO2020)
        if ee and DENT["phi_ep_ext"] is not None:   # DENTELLON COMPLETO: φep fijo en EV I (p. ej. 0.50)
            ph = dict(ph, phi_ep=float(DENT["phi_ep_ext"]))
        pk = p_evento_extremo(p) if ee else p
        r = evaluar(pk, cb, ph, sin_puente=sin_puente)
        B = r["B"]
        emax = emax_norma(k, cb, B, p)
        r["emax"] = emax
        r["DC_e"] = abs(r["e"]) / emax
        r["DC_desl"] = r["H"] / r["RR"]
        #  con la regla de arcillas (min(c·B', 0.5·V)) la
        # resistencia se anula cuando B' -> 0 (resultante fuera de la base); como en F2, el
        # D/C se informa con el centinela 99 ("R_tau ~ 0, no calculable") en vez de 10^6.
        r["desl_nulo"] = bool(float(r["RR"]) <= 0.01 * max(float(r["H"]), 0.0))
        if r["desl_nulo"]:
            r["DC_desl"] = 99.0
        #  con la regla de arcillas Rtau = c·B' cae a ~0 cuando la
        # resultante sale del límite de excentricidad (B' -> 0) y el D/C de deslizamiento (12-24 o el
        # centinela 99 en ejemplo) no mide el deslizamiento sino la excentricidad. En ese caso el
        # deslizamiento se informa "no aplica: gobierna la excentricidad (resultante fuera del límite);
        # deslizamiento no representativo", fuera de la envolvente (valor en DC_desl_calc). La
        # combinación sigue sin cumplir por la excentricidad (D/C_e > 1): no cambia ningún veredicto
        # ni el cálculo de la excentricidad.
        r["DC_desl_calc"] = min(float(r["DC_desl"]), 999.0)
        r["desl_aplica"] = True
        r["desl_motivo"] = ""
        if (regla_arcilla(pk) and float(r["DC_e"]) > 1.0
                and float(pk["cf"]) * float(r["Bp"]) < 0.5 * float(r["V"])):
            r["desl_aplica"] = False
            r["desl_motivo"] = "excentricidad (resultante fuera del límite); deslizamiento no representativo"
        #  la capacidad portante con
        # carga inclinada (AASHTO 10.6.3.1.2a) presupone una base que no desliza y una
        # resultante dentro del núcleo admisible (11.6.3.3). Si la combinación ya falla
        # por deslizamiento o excentricidad, su fila de presión se informa como
        # "no aplica: gobierna ..." (el valor queda en DC_q_calc para trazabilidad) y
        # no entra en la envolvente; el diseño sigue sin cumplir por la falla gobernante.
        # CRITERIO ADOPTADO POR EL AUTOR (sin artículo en AASHTO ni en el Manual MTC; auditoría
        # normativa): solo cambia el reporte y el orden de Deb entre
        # diseños infactibles; nunca convierte un "no cumple" en "cumple".
        motivos = []
        if float(r["DC_desl"]) > 1.0 and r["desl_aplica"]:
            motivos.append("deslizamiento")
        if float(r["DC_e"]) > 1.0:
            motivos.append("excentricidad")
        r["q_aplica"] = not motivos
        r["q_motivo"] = " y ".join(motivos)
        r["qn_nulo"] = False
        if k == "SERV_I":
            dq = r["q"] / p["qadm"]
        elif k == "RES_Ia":
            dq = 0.0 * r["q"]
        else:
            # F2: q_R -> 0 (q_R <= 1 % de q, D/C > 100) se informa como "q_n ~ 0, no
            # calculable" con el valor centinela 99 en vez de cifras de 10^13.
            if float(r["qR"]) <= 0.01 * max(float(r["q"]), 0.0) or float(r["qR"]) <= 0.0:
                r["qn_nulo"] = True
                dq = 99.0
            else:
                dq = r["q"] / r["qR"]
        r["DC_q_calc"] = min(float(dq), 999.0)
        r["DC_q"] = dq
        r["DC_volteo"] = r["Mh"] / r["Mv"]
        if p.get("hc", 0.0) > 0:                    # interfaz zapata / ciclópeo
            rz = evaluar(zapata_sola(pk), cb, ph, sin_puente=sin_puente)
            phis = 1.0 if ee else 0.90
            r["DC_interfaz"] = rz["H"] / (phis * (C_INTERFAZ * rz["Bp"] + MU_INTERFAZ * rz["V"]))
        else:
            r["DC_interfaz"] = 0.0
        out[k] = r
    return out


# ---------------------------------------------------- estado límite (Basha)
def estados_limite_basha(p, pasivo=True):
    """Funciones de desempeño no factoradas (Basha 2010a/b) en sismo (EV I sin
    factores, LL y LS al 50 % como en EV I): g = capacidad/demanda - 1."""
    cb = dict(UNIT)
    cb.update(LL=0.5, LSy=0.5, LSx=0.5, BR=0.5)
    # Auditoría A3/A4: con sismo, mismo escenario que EV I del
    # LRFD (agua media y socavación en sismo) y límite e <= 11/30·B (11.6.5.1).
    sismo = not (isinstance(p.get("PGA"), (int, float)) and float(p.get("PGA")) == 0.0)
    pk = p_evento_extremo(p) if sismo else p
    r = evaluar(pk, cb, dict(phi_tau=1.0, phi_b=1.0, phi_ep=1.0), pasivo=pasivo)
    eta = DENT["mc_mov_pasivo"]                      # DENTELLON COMPLETO: movilización del pasivo (C10.6.3.4: ~0.50)
    g_sli = (r["Rtau"] + eta * r["Rd"] + (eta * r["Rep"] if pasivo else 0.0)) / r["H"] - 1
    # (norma): la función de estado límite usa cargas y resistencias
    # nominales (phi = 1) con ambas normas; lo que cambia con norma = "MTC2018" es el
    # kh medio (1.0·kh0, ver kh_fac_norma y confiabilidad.muestrear) y, solo en la
    # sensibilidad "literal", el límite de excentricidad en sismo (emax_norma).
    g_e = emax_norma("EV_I" if sismo else "RES", cb, r["B"], p) / clip(abs(r["e"]), 1e-9, None) - 1
    g_b = r["qn"] / r["q"] - 1
    g_ot = r["Mv"] / r["Mh"] - 1
    return dict(sli=g_sli, ecc=g_e, bea=g_b, ot=g_ot, r=r)


# ------------------------------------------------------ diseño estructural
def as_flexion(Mu_tm, b_cm, d_cm, fc, fy, phi):
    """As (cm2) por flexión, misma ecuación cuadrática del Excel original."""
    Mu = Mu_tm * 1e5
    k = Mu / (phi * fc * b_cm * d_cm ** 2)
    disc = 1 - 4 * 0.59 * k
    if disc < 0:
        return float("nan")
    w = (1 - math.sqrt(disc)) / (2 * 0.59)
    return w * fc / fy * b_cm * d_cm


def mcr(fc, h_cm, b_cm=100):
    fr = 2.01 * math.sqrt(fc)
    S = b_cm * h_cm ** 2 / 6
    return 1.1 * fr * S / 1e5  # t.m


BARRAS = {"3/8": 0.71, "1/2": 1.27, "5/8": 1.98, "3/4": 2.85, "1": 5.07}
DB = {"3/8": 0.9525, "1/2": 1.27, "5/8": 1.5875, "3/4": 1.905, "1": 2.54}


def espaciamiento(As, barra):
    s = BARRAS[barra] / As if As > 0 else 0.45
    return math.floor(s * 100 / 5) * 5 / 100  # múltiplos de 5 cm (nota del Excel)


def diseno_estructural(p, fc=210.0, fy=4200.0):
    """Pantalla (base), talón (cara superior) y punta (cara inferior). Se evalúa el
    estribo sobre la cara superior de la falsa zapata (las presiones bajo la zapata)."""
    p = zapata_sola(p)
    c = cargas(p)
    g = c["geo"]
    gs, Ka, KAE = p["gs"], c["Ka"], c["KAE"]
    hp = p["H"] - p["D"]
    res = {}
    # Coherencia del nivel de agua: la
    # estabilidad de Evento Extremo I usa el agua media (AASHTO C11.5.6, p. 11-12,
    # p_evento_extremo); el diseño estructural de EV I (pantalla y subpresión del
    # talón) usa ahora el MISMO nivel. Resistencia y Servicio siguen con el NAME
    # (AASHTO 10.6.1.6, p. 10-54). Sin cota de agua media, hw_ee = NAME (igual que antes).
    hw_ee = p_evento_extremo(p)["hw"]
    # ---- pantalla
    LS = Ka * gs * p["heq"] * hp;            yLS = hp / 2
    Ip, yEH = empuje_efectivo(gs, gs - GW, hp, p["hw"] - p["D"])          # NAME (Res, Serv)
    Ip_e, yEH_e = empuje_efectivo(gs, gs - GW, hp, hw_ee - p["D"])        # agua media (EV I)
    EHp = Ka * Ip
    EHp_e = Ka * Ip_e
    EQp_e = (KAE - Ka) * Ip_e;               yEQ = hp / 2
    dcs = [g["dc"][k] for k in (1, 2, 3, 4, 5, 6)]
    Wst = sum(a for a, x, y, _ in dcs) * p["gc"]
    ySt = sum(a * (y - p["D"]) for a, x, y, _ in dcs) * p["gc"] / Wst
    PIRs = c["kh"] * Wst
    # AASHTO 11.6.5.1 aplicado a la pantalla (EV I, con el agua media)
    PAEp = EHp_e + EQp_e
    caso1 = (PAEp + 0.5 * PIRs) >= (max(0.5 * PAEp, EHp_e) + PIRs)
    EQt = EQp_e if caso1 else max(0.5 * PAEp, EHp_e) - EHp_e
    PIRu = 0.5 * PIRs if caso1 else PIRs
    PEQ = c["PEQ"];  yPEQ = hp - p["hpar"]
    BR = p["BR"];    yBR = hp + p["hBR"]
    M = dict(LS=LS * yLS, EH=EHp * yEH, EQ=EQt * yEQ + PIRu * ySt + PEQ * yPEQ, BR=BR * yBR)
    Vv = dict(LS=LS, EH=EHp, EQ=EQt + PIRu + PEQ, BR=BR)
    M_EH_e, V_EH_e = EHp_e * yEH_e, EHp_e
    Mu_res = 1.75 * M["LS"] + 1.5 * M["EH"] + 1.75 * M["BR"]
    Mu_ev = 0.5 * M["LS"] + M_EH_e + M["EQ"] + 0.5 * M["BR"]
    Ms = M["LS"] + M["EH"] + M["BR"]
    Vu = max(1.75 * Vv["LS"] + 1.5 * Vv["EH"] + 1.75 * Vv["BR"],
             0.5 * Vv["LS"] + V_EH_e + Vv["EQ"] + 0.5 * Vv["BR"])
    res["pantalla"] = _seccion(Mu_res, Mu_ev, Ms, Vu, p["tinf"] * 100, 5.0, p.get("barra_pant", "1"), fc, fy)
    # ---- talón: cargas factoradas hacia abajo menos reacción del suelo y subpresión
    #      (AASHTO 10.6.5), en la cara posterior de la pantalla; Res Ia, Res Ib y EV I.
    Lt = g["Ltal"]
    ev = g["ev"]
    xf = p["Lp"] + p["tinf"]
    Wsoil = sum(ev[k][0] for k in (8, 9, 10)) * gs
    xs_ = sum(ev[k][0] * (ev[k][1] - xf) for k in (8, 9, 10)) * gs / Wsoil
    Wtal = Lt * p["D"] * p["gc"]
    Wlos = g["dc"][13][0] * p["gc"]
    xlos = g["dc"][13][1] - xf
    LSy = c["LSy"]
    xLS = (p["t2"] + (Lt - p["t2"]) / 2)
    Mt = dict(); Vt = dict()
    for k in ("RES_Ia", "RES_Ib", "EV_I"):
        cb = COMBOS[k]
        r = evaluar(p_evento_extremo(p) if k == "EV_I" else p, cb, PHI_RES)
        qa, qb, Lc = _presion_tramo(r["V"], r["e"], p["B"], xf, p["B"])
        hw_k = hw_ee if k == "EV_I" else p["hw"]      #  subpresión coherente con evaluar()
        hw_k = min(hw_k, p["H"])                      # F7: altura sumergida (agua sobre la rasante)
        Mup = Lc ** 2 * (qa / 6 + qb / 3) + cb["WA"] * GW * hw_k * Lt ** 2 / 2
        Vup = Lc * (qa + qb) / 2 + cb["WA"] * GW * hw_k * Lt
        Mt[k] = cb["DC"] * (Wtal * Lt / 2 + Wlos * xlos) + cb["EV"] * Wsoil * xs_ + cb["LSy"] * LSy * xLS - Mup
        Vt[k] = cb["DC"] * (Wtal + Wlos) + cb["EV"] * Wsoil + cb["LSy"] * LSy - Vup
    Mu_t = max(Mt["RES_Ia"], Mt["RES_Ib"], 0.0)
    Mu_te = max(Mt["EV_I"], 0.0)
    Vu_t = max(Vt.values())
    rS = evaluar(p, COMBOS["SERV_I"], PHI_RES)
    qa, qb, Lc = _presion_tramo(rS["V"], rS["e"], p["B"], xf, p["B"])
    Ms_t = (Wtal * Lt / 2 + Wlos * xlos) + Wsoil * xs_ + LSy * xLS - Lc ** 2 * (qa / 6 + qb / 3) - GW * min(p["hw"], p["H"]) * Lt ** 2 / 2
    res["talon"] = _seccion(Mu_t, Mu_te, Ms_t, Vu_t, p["D"] * 100, 7.5, p.get("barra_zap", "3/4"), fc, fy)
    res["talon"]["M_por_combo"] = {k: float(v) for k, v in Mt.items()}
    # ---- punta (presión trapecial factorada, Res Ib y EV I; AASHTO 10.6.5)
    best = None
    for k, ph in (("RES_Ib", PHI_RES), ("EV_I", PHI_EXT)):
        r = evaluar(p_evento_extremo(p) if k == "EV_I" else p, COMBOS[k], ph)
        V, e, B = r["V"], r["e"], p["B"]
        q1 = V / B * (1 + 6 * e / B)
        q2 = V / B * (1 - 6 * e / B)
        if e > B / 6:  # distribución triangular
            L3 = 3 * (B / 2 - e)
            q1 = 2 * V / L3; q2 = 0.0
            qx = lambda x: q1 * max(0.0, 1 - x / L3)
        else:
            qx = lambda x: q1 + (q2 - q1) * x / B
        Lp = p["Lp"]
        qc = qx(Lp)
        Mu = Lp ** 2 / 6 * (qc + 2 * q1)
        dv = max(0.9 * (p["D"] * 100 - 7.5 - 1.0), 0.72 * p["D"] * 100) / 100
        qdv = qx(Lp - dv)
        Vu = 0.5 * (q1 + qdv) * max(Lp - dv, 0.0)
        if best is None or Mu > best[0]:
            best = (Mu, Vu, k, q1, q2)
    dv_p = max(0.9 * (p["D"] * 100 - 7.5 - 1.0), 0.72 * p["D"] * 100) / 100
    # AASHTO 5.7.3.4.1: beta = 2 solo en zapatas con la cara a menos de 3·dv
    res["punta"] = _seccion(best[0], 0.0, None, best[1], p["D"] * 100, 7.5, p.get("barra_zap", "3/4"), fc, fy,
                            simplificado=(p["Lp"] < 3 * dv_p))
    res["punta"]["combo"] = best[2]
    return res


def _presion_tramo(V, e, B, x1, x2):
    """Presión de contacto lineal (trapecio o triángulo, AASHTO 10.6.5) en el tramo
    [x1, x2] medido desde la punta: devuelve q(x1), q(x1+Lc) y la longitud con contacto Lc."""
    if e <= B / 6:
        L3 = B
        q1 = V / B * (1 + 6 * e / B); q2 = V / B * (1 - 6 * e / B)
        qx = lambda x: q1 + (q2 - q1) * x / B
    else:
        L3 = 3 * (B / 2 - e)
        q1 = 2 * V / L3
        qx = lambda x: q1 * max(0.0, 1 - x / L3)
    Lc = max(0.0, min(x2, L3) - x1)
    return qx(x1), qx(x1 + Lc), Lc


AG_IN = 0.75   # tamaño máximo del agregado (in), el mismo del Excel del expediente


def cortante_general(Vu_t, Mu_tm, As_cm2, dv_cm, fc, b_cm=100.0, ag_in=AG_IN):
    """Auditoría A6: AASHTO 5.7.3.4.2 (p. 5-70 a 5-72), método
    general sin estribos. Devuelve (Vc en t, beta)."""
    Es = 2.04e6                                   # kg/cm2
    Mu = max(abs(Mu_tm) * 1e5, Vu_t * 1e3 * dv_cm)  # kg·cm, Mu >= Vu·dv
    eps = (Mu / dv_cm + Vu_t * 1e3) / (Es * As_cm2) if As_cm2 > 0 else 6e-3
    eps = min(max(eps, 0.0), 6e-3)
    sx_in = dv_cm / 2.54
    sxe = min(max(sx_in * 1.38 / (ag_in + 0.63), 12.0), 80.0)
    beta = 4.8 / (1 + 750 * eps) * 51.0 / (39.0 + sxe)
    fc_ksi = fc * 0.0142233
    Vc_kip = 0.0316 * beta * math.sqrt(fc_ksi) * (b_cm / 2.54) * (dv_cm / 2.54)
    Vmax_kip = 0.25 * fc_ksi * (b_cm / 2.54) * (dv_cm / 2.54)
    return min(Vc_kip, Vmax_kip) * 0.453592, beta


def _seccion(Mu_res, Mu_ev, Ms, Vu, h_cm, rec, barra, fc, fy, simplificado=False):
    d = h_cm - rec - DB[barra] / 2
    As_res = as_flexion(Mu_res, 100, d, fc, fy, 0.9) if Mu_res > 0 else 0.0
    As_ev = as_flexion(Mu_ev, 100, d, fc, fy, 1.0) if Mu_ev > 0 else 0.0
    Mc = mcr(fc, h_cm)
    Mmin = min(Mc, 1.33 * max(Mu_res, Mu_ev))
    As_min = as_flexion(Mmin, 100, d, fc, fy, 0.9)
    As = max(As_res, As_ev, As_min)
    if not np.isfinite(As) or As <= 0:
        return dict(Mu_res=Mu_res, Mu_ev=Mu_ev, d=d, As_req=float("nan"), barra=barra, s=0.0, As_prov=0.0,
                    phiMn=0.0, Vu=Vu, phiVc=0.0, ok_corte=False, Mcr=Mc, ok_fis=False)
    s = espaciamiento(As, barra)
    s = min(s, 0.45)
    if s < 0.05:
        return dict(Mu_res=Mu_res, Mu_ev=Mu_ev, d=d, As_req=As, barra=barra, s=0.0, As_prov=0.0,
                    phiMn=0.0, Vu=Vu, phiVc=0.0, ok_corte=False, Mcr=Mc, ok_fis=False)
    As_prov = BARRAS[barra] / s
    a = As_prov * fy / (0.85 * fc * 100)
    phiMn = 0.9 * As_prov * fy * (d - a / 2) / 1e5
    dv = max(d - a / 2, 0.9 * d, 0.72 * h_cm)
    if simplificado:
        Vc = 0.53 * math.sqrt(fc) * 100 * dv / 1000      # beta = 2 (AASHTO 5.7.3.4.1)
        beta_v = 2.0
    else:
        Vc, beta_v = cortante_general(Vu, max(Mu_res, Mu_ev), As_prov, dv, fc)
    out = dict(Mu_res=Mu_res, Mu_ev=Mu_ev, d=d, As_req=As, barra=barra, s=s, As_prov=As_prov,
               phiMn=phiMn, Vu=Vu, phiVc=0.9 * Vc, ok_corte=0.9 * Vc >= Vu, Mcr=Mc, beta_corte=beta_v,
               metodo_corte="simplificado (beta = 2, 5.7.3.4.1)" if simplificado else "general (5.7.3.4.2)")
    if Ms is not None and Ms > 0:
        n = round(2.04e6 / (15300 * math.sqrt(fc)))
        Ast = n * As_prov
        y = (-Ast + math.sqrt(Ast ** 2 + 2 * 100 * Ast * d)) / 100
        jd = d - y / 3
        fss = min(Ms * 1e5 / (jd * As_prov), 0.6 * fy)
        dc = rec + DB[barra] / 2
        bs = 1 + dc / (0.7 * (h_cm - dc))
        smax = 125000 * 0.75 / (bs * fss) - 2 * dc
        out.update(Ms=Ms, fss=fss, smax_cm=smax, ok_fis=smax >= s * 100)
    elif Ms is not None:
        # F10: sin tracción en servicio no hay límite de separación por
        # fisuración; centinela finito (999 cm) en vez de inf, con la marca explícita.
        out.update(Ms=Ms, fss=0.0, smax_cm=999.0, sin_traccion=True, ok_fis=True)
    return out


# --------------------------------------------------------------- volúmenes
def volumenes(p, Lest=1.0):
    g = geometria(p)
    Vz = g["dc"][7][0] + g["dc"][14][0]
    Vp = sum(g["dc"][k][0] for k in (1, 2, 3, 4, 5, 6))
    Vcc = g["dc"][15][0]
    return dict(zapata=Vz * Lest, pantalla=Vp * Lest, ciclopeo=Vcc * Lest, total=(Vz + Vp) * Lest)


# ------------------------------------------------- asiento mínimo de la cajuela
def asiento_minimo_N(p):
    """Auditoría B4: AASHTO 4.7.4.4 (p. 4-87/88), Ec. 4.7.4.4-1:
    N = (8 + 0.02·L + 0.08·H)(1 + 0.000125·S²) in, con L la longitud del puente
    (ft), H = 0 en estribos y S el esviaje (°); x 1.5 en zonas sísmicas 2 a 4
    (Tabla 4.7.4.4-1). N disponible = t2 + tsup + t1 - bpar. Devuelve dict o
    None si falta la longitud del puente."""
    L = p.get("L_puente")
    if not L:
        return None
    S = p.get("esviaje", 0.0) or 0.0
    N_in = (8 + 0.02 * (L / 0.3048) + 0.08 * 0.0) * (1 + 0.000125 * S ** 2) * p.get("factor_N", 1.5)
    N_req = N_in * 0.0254
    N_disp = p["t2"] + p["tsup"] + p["t1"] - p["bpar"]
    return dict(N_req=N_req, N_disp=N_disp, DC=N_req / N_disp if N_disp > 0 else 99.0)

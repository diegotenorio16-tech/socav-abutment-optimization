# -*- coding: utf-8 -*-
"""
diseno_estribo.py  -  Rediseño de los estribos y aleros del Puente de ejemplo (L = 14 m)

Ejecutar con:  py -3.11 -P diseno_estribo.py
(desde la carpeta de scripts originales). Reproducible: semillas fijas.

Etapas
  a) Validación con los artículos (validacion_articulos.py)
  b) Diseño del expediente evaluado con los datos corregidos; predimensionamiento
  c) Confiabilidad Monte Carlo (GPU), betas por modo y del sistema
  d) Optimización GA (tipo Jelusic & Zlender 2019, RCGA de Deep et al. 2009) y PSO
  e) Diseño estructural de pantalla, talón y punta
  f) Socavación: beta y capacidad frente a la profundidad de socavación
Salidas: resultados/*.csv, resultados/*.png, resultados/resultados.json
"""
import os, sys, json, math, time, copy
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import motor_estribo as m
import datos_ejemplo as dp
import confiabilidad as cf
import validacion_articulos as va

OUT = os.path.join(HERE, "resultados")
os.makedirs(OUT, exist_ok=True)
BETA_T = 3.0                       # beta objetivo (Basha 2010a, 2010b)
N_MC_FINAL = 1_000_000
N_MC_GA = 50_000
BETA_GA = 3.05                     # margen por error de muestreo del MC con 5e4 muestras

# precios unitarios ILUSTRATIVOS (S/, costos directos); reemplazar por los del proyecto
PU = dict(conc_zap=480.0, conc_pant=500.0, ciclopeo=400.0, acero=8.0,
          enc_pant=65.0, enc_zap=60.0, excav=12.0, elimin=58.0, relleno=155.0)
Z_TERRENO = 3496.00                # cota de terreno (caso de ejemplo, ilustrativa)


# ------------------------------------------------------------------ utilidades
def dc_ratios_completo(p):
    """Envolvente D/C (LRFD) con las filas que aplican y, aparte, las filas de
    capacidad portante que NO aplican: cuando en una
    combinación ya falla el deslizamiento o la excentricidad, su presión se informa
    como "no aplica: gobierna ..." con su valor numérico solo para trazabilidad.
    Devuelve (worst, lab, det, no_aplica) con
    no_aplica = {clave: dict(valor=x, motivo="deslizamiento" | ...)}."""
    worst, lab, det, na = 0.0, "", {}, {}
    for sp in (False, True):
        v = m.verificar(p, sin_puente=sp)
        for k, r in v.items():
            # Auditoría A5: AASHTO 3.10.10 (p. 3-117): el sismo en la
            # etapa constructiva sin tablero no se exige a un estribo que aún no
            # lleva tránsito; queda fuera de la envolvente (el orquestador lo
            # informa aparte con la aceleración dividida por 2).
            if sp and k.startswith("EV_I"):
                continue
            for t in ("DC_e", "DC_desl", "DC_q", "DC_interfaz"):
                x = float(r[t])
                if not np.isfinite(x) or x < 0:
                    x = 99.0
                clave = f"{'SIN' if sp else 'CON'}_{k}_{t}"
                if t == "DC_q" and not r.get("q_aplica", True) and k != "RES_Ia":
                    na[clave] = dict(valor=min(x, 999.0), motivo=r.get("q_motivo", ""),
                                     qn_nulo=bool(r.get("qn_nulo", False)))
                    continue
                #  deslizamiento con la regla de arcillas y la
                # resultante fuera del límite (B' -> 0): "no aplica: gobierna la excentricidad".
                if t == "DC_desl" and not r.get("desl_aplica", True):
                    na[clave] = dict(valor=min(x, 999.0), motivo=r.get("desl_motivo", ""),
                                     qn_nulo=False, desl_no_representativo=True)
                    continue
                det[clave] = x
                if x > worst:
                    worst, lab = x, f"{'sin puente' if sp else 'con puente'} {k} {t}"
    return worst, lab, det, na


def dc_ratios(p):
    """Máxima relación demanda/capacidad (LRFD) de las verificaciones que aplican y
    su etiqueta (ver dc_ratios_completo)."""
    worst, lab, det, _ = dc_ratios_completo(p)
    return worst, lab, det


def estructural(p):
    """Elige la barra más delgada que deja s >= 0.10 m."""
    res = {}
    for sec, key, opts in (("pantalla", "barra_pant", ["3/4", "1"]),
                           ("talon", "barra_zap", ["5/8", "3/4", "1"]),
                           ("punta", "barra_zap", ["5/8", "3/4", "1"])):
        for b in opts:
            q = dict(p); q[key] = b
            r = m.diseno_estructural(q)[sec]
            if r["s"] >= 0.10:
                break
        res[sec] = r
    return res


def as_temp(b_m, h_m, fy=4200.0):
    """Acero de contracción y temperatura por cara y por dirección (cm2/m).
    AASHTO 5.10.6 (p. 5-174/175), Ec. 5.10.6-1: As >= 1.30·b·h/[2(b + h)·fy]
    (in2/ft, b y h en in, fy en ksi <= 75), con 0.11 <= As <= 0.60 in2/ft
    (Ec. 5.10.6-2). En unidades del programa (b, h en cm, fy en kg/cm2):
    As = 1.30·21.167/(2.54·0.0142233)·X/fy = 761.6·X/fy, X = b·h/[2(b + h)].
    Revisión  la versión anterior usaba el coeficiente fijo 0.18
    (= fy 60 ksi = 4219 kg/cm2), dimensionalmente correcta (comprobada con el
    ejemplo de C5.10.6: muro de 30 ft x 1 ft -> 0.126 in2/ft); ahora usa el fy
    del caso (con 4200 kg/cm2 el coeficiente es 0.1813, +0.7 %)."""
    fy_c = min(float(fy), 75.0 / 0.0142233)
    X = b_m * 100 * h_m * 100 / (2 * (b_m * 100 + h_m * 100))
    a = 761.6 * X / fy_c
    return min(max(a, 2.33), 12.7)


# --------------------------------------------------------------- dentellón
# Corrección  antes el costo solo
# cobraba el concreto del diente (b_dent·h_dent) y el óptimo salía siempre con h_dent
# en el tope del espacio. Ahora se cobran también su acero, la excavación de la zanja
# y su eliminación; el encofrado es 0 por defecto (vaciado contra el terreno) y se
# cobra si p["encofrar_dentellon"] = True (o ENCOFRAR_DENTELLON).
ENCOFRAR_DENTELLON = False
DB_DENT = "3/4"            # barra vertical del dentellón (la misma de la zapata, barra_zap)
REC_DENT = 7.5             # cm, recubrimiento (concreto vaciado contra el terreno, como la zapata)


def dentellon_detalle(p):
    """Acero, excavación y encofrado del dentellón por metro de estribo.
    Modelo: voladizo empotrado en la zapata cargado por la presión pasiva que
    moviliza (la misma de motor_estribo.resistencia_dentellon: Rankine c-phi con suelo
    sumergido entre z1 = suelo frontal remanente y z1 + h_dent). La fuerza máxima que
    el suelo puede ejercer sobre el diente es su resistencia pasiva NOMINAL R_d (el LRFD
    cuenta phi_ep·R_d en Resistencia y 1.0·R_d en Evento Extremo), por eso
    Mu = M(R_d) con gamma = 1.0 (supuesto declarado), en el escenario de mayor R_d
    (Resistencia o Evento Extremo, que socava menos). Flexión con phi = 0.90.
    Acero principal (cara traccionada) = max(As por flexión, As mínimo AASHTO 5.6.3.3
    [Mr >= min(1.33 Mu, Mcr)], As de temperatura 5.10.6); cara opuesta y armadura
    horizontal = As de temperatura (AASHTO 5.10.6, Ecs. 5.10.6-1/-2, p. 5-174/175).
    Anclaje en la zapata: gancho estándar de 90° con extensión 12.0·db (AASHTO
    5.10.2.1, p. 5-169/170) y longitud de desarrollo del gancho
    l_dh = 38.0·db/60.0·fy/sqrt(f'c) (in, ksi; Ec. 5.10.8.2.4a-2, p. 5-184, factores de
    modificación = 1.0), no menor que 8·db ni 6 in."""
    hd = float(p.get("hdent", 0.0) or 0.0)
    bd = float(p.get("bdent", 0.0) or 0.0)
    out = dict(hdent=hd, bdent=bd, Rd=0.0, Mu=0.0, As_flex=0.0, As_min=0.0, As_temp=0.0, As_prin=0.0,
               l_dh=0.0, ext_gancho=0.0, L_barra_v=0.0, kg=0.0, V_exc=0.0, enc_m2=0.0, flex_ok=True, dc_corte=0.0,
               ok_fis=True, ok_fis_calculada=True, dc_junta=0.0, anclaje_ok=True, entib_m2=0.0, Vu=0.0, As_prov=0.0, s_barra=0.0)
    if hd <= 0 or bd <= 0:
        return out
    fc = float(p.get("fc", 210.0)); fy = float(p.get("fy", 4200.0))
    cfgd = m.DENT
    Kp = float(m.kp_pasivo(p))                 # DENTELLON COMPLETO: Rankine (original) o Coulomb δ <= φ/2
    gsub = float(p["gfsat"]) - m.GW
    c2 = 2 * float(p["cf"]) * math.sqrt(Kp)
    best = (0.0, 0.0)
    est_ = {}
    for tag, pk in (("res", p), ("ext", m.p_evento_extremo(p))):
        z1 = float(m._hf_sis_dent(pk)); z2 = z1 + hd
        Rd = gsub * Kp * (z2 ** 2 - z1 ** 2) / 2 + c2 * hd
        Md = gsub * Kp * ((z2 ** 3 - z1 ** 3) / 3 - z1 * (z2 ** 2 - z1 ** 2) / 2) + c2 * hd ** 2 / 2
        est_[tag] = (Rd, Md)
        if Md > best[1]:
            best = (Rd, Md)
    Rd, Mu = best
    if cfgd["estructural_completa"]:
        # DENTELLON COMPLETO: γ sobre el pasivo nominal (Resistencia γEH = 1.50 de COMBOS; EV I 1.00) y los
        # máximos de momento y de cortante de cada estado por separado (conservador).
        gR, gE = float(cfgd["gamma_dent_res"]), float(cfgd["gamma_dent_ext"])
        Mu_res, Mu_ev = gR * est_["res"][1], gE * est_["ext"][1]
        Vu_t = max(gR * est_["res"][0], gE * est_["ext"][0])
        Ms_t = est_["res"][1]                    # Servicio I: pasivo nominal de Resistencia, γ = 1.0
        Rd, Mu = max(est_["res"][0], est_["ext"][0]), max(Mu_res, Mu_ev)
    h_cm = bd * 100
    d = h_cm - REC_DENT - m.DB[DB_DENT] / 2
    As_f = m.as_flexion(Mu, 100, d, fc, fy, 0.9) if Mu > 0 else 0.0
    Mmin = min(m.mcr(fc, h_cm), 1.33 * Mu)
    As_m = m.as_flexion(Mmin, 100, d, fc, fy, 0.9) if Mmin > 0 else 0.0
    if not np.isfinite(As_f):              # sección insuficiente: se cobra con 2 % de cuantía (castigo)
        As_f = 0.02 * 100 * d
    As_t = as_temp(bd, hd, fy)
    As_p = max(As_f, As_m if np.isfinite(As_m) else 0.0, As_t)
    db_in = m.DB[DB_DENT] / 2.54
    l_dh_in = max(38.0 * db_in / 60.0 * (fy * 0.0142233) / math.sqrt(fc * 0.0142233), 8 * db_in, 6.0)
    l_dh, ext = l_dh_in * 0.0254, 12.0 * db_in * 0.0254
    Lv = hd + l_dh + ext                   # barra vertical: diente + desarrollo en la zapata + gancho
    kg = 0.785 * 1.10 * ((As_p + As_t) * Lv + 2 * As_t * hd)
    # Verificación estructural del diente: flexión
    # (la cuantía no puede pasar de la que admite la sección: as_flexion sin solución -> falla) y
    # corte en la raíz Vu = R_d con el método general AASHTO 5.7.3.4.2 (igual que la pantalla).
    flex_ok = bool(np.isfinite(m.as_flexion(Mu, 100, d, fc, fy, 0.9))) if Mu > 0 else True
    a_ = As_p * fy / (0.85 * fc * 100)
    dv = max(d - a_ / 2, 0.9 * d, 0.72 * h_cm)
    Vc, _b = m.cortante_general(Rd, Mu, As_p, dv, fc)
    dc_corte = Rd / (0.9 * Vc) if Vc > 0 else 99.0
    ok_fis, dc_junta, anclaje_ok, Vu_o, As_prov_o, s_o = True, 0.0, True, Rd, 0.0, 0.0
    ok_fis_calc = True
    if cfgd["estructural_completa"]:
        # DENTELLON COMPLETO. Sección del dentellón como la pantalla/zapata (m._seccion): acero por flexión en
        # Resistencia (φ 0.90, γ·Rd) y Evento Extremo (φ 1.00), mínimo 5.6.3.3, espaciamiento en múltiplos de
        # 5 cm, cortante general 5.7.3.4.2 y control de fisuración con el momento de Servicio I.
        sec = m._seccion(Mu_res, Mu_ev, Ms_t, Vu_t, h_cm, REC_DENT, DB_DENT, fc, fy)
        flex_ok = bool(flex_ok and sec["s"] >= 0.05 and np.isfinite(sec["As_req"]))
        As_p = max(float(sec["As_prov"]), As_t)
        kg = 0.785 * 1.10 * ((As_p + As_t) * Lv + 2 * As_t * hd)
        dc_corte = Vu_t / sec["phiVc"] if sec["phiVc"] > 0 else 99.0
        ok_fis_calc = bool(sec.get("ok_fis", True))      # la fisuración siempre se calcula (informativa)
        ok_fis = ok_fis_calc if cfgd.get("fisuracion_dent", True) else True   # restringe solo si fisuracion_dent (apagada en el preset completo)
        Vu_o, As_prov_o, s_o = Vu_t, float(sec["As_prov"]), float(sec["s"])
        # cortante por fricción en la junta dentellón-zapata (AASHTO 5.7.4.3-3: Vni = c·Acv + μ·(Avf·fy + Pc),
        # con Pc = 0 por ser conservador; límites K1·f'c·Acv y K2·Acv; φ = 0.90). Valores de 5.7.4.4.
        KSI = 70.307                                   # kg/cm2 por ksi
        c_, mu_, K1, K2 = {"no_rugosa": (0.075, 0.6, 0.2, 0.8), "rugosa": (0.24, 1.0, 0.25, 1.5),
                           "monolitica": (0.40, 1.4, 0.25, 1.5)}[cfgd["junta"]]
        Acv = h_cm * 100.0                              # cm2 por metro de estribo
        fy_j = min(fy, 60.0 * KSI)
        Vni = min(c_ * KSI * Acv + mu_ * As_p * fy_j, K1 * fc * Acv, K2 * KSI * Acv) / 1000.0   # t/m
        dc_junta = Vu_t / (0.9 * Vni) if Vni > 0 else 99.0
        anclaje_ok = bool(l_dh + REC_DENT / 100.0 <= float(p.get("D", 99.0)))
    out.update(Rd=Rd, Mu=Mu, As_flex=As_f, As_min=As_m, As_temp=As_t, As_prin=As_p, l_dh=l_dh, ext_gancho=ext,
               L_barra_v=Lv, kg=kg, V_exc=(bd + 2 * float(cfgd["dent_sobreancho"])) * hd,
               enc_m2=(2 * hd if bool(p.get("encofrar_dentellon", ENCOFRAR_DENTELLON)) else 0.0),
               flex_ok=flex_ok, dc_corte=dc_corte, ok_fis=ok_fis, ok_fis_calculada=ok_fis_calc, dc_junta=dc_junta, anclaje_ok=anclaje_ok,
               entib_m2=2 * hd, Vu=Vu_o, As_prov=As_prov_o, s_barra=s_o)
    return out


def costo(p, est=None):
    """Costo directo por metro de estribo (S/ por m)."""
    g = m.geometria(p)
    est = est or estructural(p)
    Hs = p["H"] - p["D"]
    Vz = p["B"] * p["D"] + p.get("bdent", 0) * p.get("hdent", 0)
    Vp = sum(g["dc"][k][0] for k in (1, 2, 3, 4, 5, 6))
    hc = p.get("hc", 0.0); ov = p.get("ov", 0.0) if hc > 0 else 0.0
    Bt = p["B"] + 2 * ov
    Vcc = Bt * hc
    tp = 0.5 * (p["tinf"] + p["tsup"])
    fy = p.get("fy", 4200.0)
    dent = dentellon_detalle(p)            #  acero, zanja y encofrado del dentellón
    kg = 0.785 * 1.10 * (est["pantalla"]["As_prov"] * Hs + est["talon"]["As_prov"] * p["B"]
                          + est["punta"]["As_prov"] * p["B"] + 2 * as_temp(tp, Hs, fy) * Hs
                          + 2 * as_temp(p["B"], p["D"], fy) * p["B"]) + dent["kg"]
    z_c = p["z_base"] - hc
    Vexc = (Bt + 1.0) * max(Z_TERRENO - z_c, 0) + dent["V_exc"]
    # DENTELLON COMPLETO: partidas propias de la zanja (0 por defecto = igual que antes). [N] sin precio del
    # expediente: dent_excav_factor (>1: excavar bajo agua / en cauce) y dent_entibado_pu (S/ por m2 de pared).
    _cd = m.DENT
    extra_dent = 0.0
    if _cd["dent_excav_factor"] != 1.0:
        extra_dent += dent["V_exc"] * (PU["excav"] + PU["elimin"]) * (float(_cd["dent_excav_factor"]) - 1.0)
    if _cd["dent_entibado_pu"] and dent["V_exc"] > 0:
        extra_dent += dent["entib_m2"] * float(_cd["dent_entibado_pu"])
    Vrel = (g["Ltal"] - p["t2"] + ov) * Hs
    c = dict(concreto_zapata=Vz * PU["conc_zap"], concreto_pantalla=Vp * PU["conc_pant"],
             ciclopeo=Vcc * PU["ciclopeo"], acero=kg * PU["acero"],
             encofrado=2 * Hs * PU["enc_pant"] + (2 * p["D"] + dent["enc_m2"]) * PU["enc_zap"],
             excavacion=Vexc * (PU["excav"] + PU["elimin"]), relleno=Vrel * PU["relleno"])
    if extra_dent:
        c["dentellon_zanja_extra"] = extra_dent
    c["total"] = sum(c.values())
    c["vol_concreto"] = Vz + Vp
    c["vol_ciclopeo"] = Vcc
    c["acero_kg"] = kg
    # informativos, escalares (el orquestador convierte cada valor con float()); ya
    # incluidos en acero / excavacion / encofrado, no se suman otra vez
    c["dentellon_acero_kg"] = dent["kg"]
    c["dentellon_excav_m3"] = dent["V_exc"]
    return c


# ---------------------------------------------------------- espacio de diseño
def espacio(P, muro=False):
    """Espacio de búsqueda (grilla) proporcional a la altura del estribo.

    Cambio  los límites de Lp, D, t_inf, t_sup y h_dent
    estaban fijos en metros, calibrados con un estribo de H = 8 m, y excluían por
    construcción a los estribos muy altos (la pantalla necesita t_inf mayor que el tope fijo). Ahora se multiplican por
    s = max(H/8, 1), con el mismo criterio del predimensionamiento del programa
    (t_inf = D = 0.1H, B = 2H/3, todos proporcionales a H). Con H <= 8 m, s = 1
    y la grilla es IDÉNTICA a la anterior (ejemplo, bit a bit).
    - t_inf: para H > 8 m el tope es 0.25·H (≥ 1.80·s), para que el óptimo no
      quede pegado al borde cuando usa el espesor de la pantalla como peso.
    - B: mismo rango 0.50H-1.60H, pero la grilla arranca en el múltiplo de
      0.05 m inmediatamente superior a 0.50H, así contiene valores redondos
      (valores redondos). Con H = 8 m arranca en 4.00, como antes.
    - b_dent sigue fijo en 0.60 m (decodificar): el diagnóstico mostró que con
      2.10 m el óptimo no cambia (usa h_dent 0.25 o ninguno).
    """
    H = P["H"]
    s = max(H / 8.0, 1.0)                        # límites calibrados con ejemplo (H = 8 m)
    up = lambda x, st=0.05: round(x / st) * st   # redondeo a la grilla
    ceil_g = lambda x, st=0.05: math.ceil(round(x / st, 6)) * st
    tinf_max = up(max(1.80 * s, 0.25 * H)) if s > 1.0 else 1.80
    sp = dict(
        B=np.round(np.arange(ceil_g(0.50 * H), 1.60 * H + 1e-9, 0.05), 2),
        Lp=np.round(np.arange(0.50, up(6.00 * s) + 0.01, 0.05), 2),
        D=np.round(np.arange(0.60, up(1.80 * s) + 0.01, 0.05), 2),
        tinf=np.round(np.arange(0.60, tinf_max + 0.01, 0.05), 2),
        tsup=np.round(np.arange(0.30 if not muro else 0.25, up(0.80 * s) + 0.01, 0.05), 2),
        hc=np.round(np.r_[0.0, np.arange(0.50, 3.01, 0.25)], 2),
        ov=np.round(np.arange(0.0, 2.01, 0.25), 2),
        #  con el costo completo del dentellón el óptimo seguía
        # en el tope h_dent = 2.00·s; por criterio de diseno el tope pasa a
        # max(2.00·s, min(0.30·H, 3.00 m)) redondeado a la grilla de 0.25 m (no se reduce).
        hdent=np.round(np.arange(0.0, max(up(2.00 * s, 0.25), up(min(0.30 * H, 3.00), 0.25)) + 0.01, 0.25), 2),
    )
    #  espacio AMPLIADO opcional
    # (P["espacio_ampliado"] = True; por defecto False, grilla sin cambios): B hasta 2.00·H,
    # h_dent hasta mín(0.40·H, 4.00 m) y ancho del dentellón variable (0.60 a 1.50 m), porque con
    # kh = 1.0·kh0 y el NAME en sismo el deslizamiento solo se corrige con pasivo del dentellón, y
    # con b_dent = 0.60 m el diente no resiste a corte el pasivo que se le pide.
    if P.get("espacio_ampliado", False):
        sp["B"] = np.round(np.arange(ceil_g(0.50 * H), 2.00 * H + 1e-9, 0.05), 2)
        sp["hdent"] = np.round(np.arange(0.0, max(sp["hdent"][-1], up(min(0.40 * H, 4.00), 0.25)) + 0.01, 0.25), 2)
        sp["bdent"] = np.array([0.60, 0.90, 1.20, 1.50])
    #  variante SIN dentellón para comparar (h_dent = 0 fijo)
    if P.get("permitir_dentellon", True) is False:
        sp["hdent"] = np.array([0.0])
        sp.pop("bdent", None)
    return sp


def decodificar(P, sp, idx):
    q = copy.deepcopy(P)
    for (k, vals), i in zip(sp.items(), idx):
        q[k] = float(vals[int(np.clip(round(i), 0, len(vals) - 1))])
    if "bdent" in sp:                              # espacio ampliado: ancho del diente variable
        q["bdent"] = q["bdent"] if q["hdent"] > 0 else 0.0
    else:
        q["bdent"] = 0.60 if q["hdent"] > 0 else 0.0
    if q["hc"] == 0:
        q["ov"] = 0.0
    return q


def evaluar_diseno(q, beta=True, n_mc=N_MC_GA, seed=7):
    """Costo y violación total de restricciones (Deb 2000)."""
    viol = 0.0
    if q["tsup"] > q["tinf"]:
        viol += q["tsup"] - q["tinf"]
    Ltal = q["B"] - q["Lp"] - q["tinf"]
    if Ltal < q["t2"] + 0.50:
        viol += (q["t2"] + 0.50 - Ltal) * 5
    if q["Lp"] > q["B"] / 2:                       # punta <= B/2: la pantalla no queda fuera del tercio
        viol += (q["Lp"] - q["B"] / 2) * 5            # medio-posterior y las puntas no invaden el cauce
    if q["hc"] > 0 and q["ov"] > q["hc"]:          # concreto simple: reparto a 45° (vuelo <= alto)
        viol += (q["ov"] - q["hc"]) * 5
    if viol > 0:
        return 1e9, viol + 10, None
    w, lab, _ = dc_ratios(q)
    viol += max(w - 1.0, 0.0)
    try:
        est = estructural(q)
    except Exception:
        return 1e9, viol + 10, None
    for sec in ("pantalla", "talon", "punta"):
        r = est[sec]
        if r["s"] < 0.10 or not np.isfinite(r["As_req"]):
            viol += 0.5
        if not r["ok_corte"]:
            # F10: con phiVc = 0 (el acero no cabe) se evitaba la división
            # por cero con un aviso de numpy; ahora se castiga directamente.
            viol += float(r["Vu"] / r["phiVc"] - 1.0) if r["phiVc"] > 0 else 10.0
        if "ok_fis" in r and not r["ok_fis"]:
            viol += 0.2
    #  el dentellón también debe resistir el pasivo que se le cuenta
    if q.get("hdent", 0.0) > 0:
        dd = dentellon_detalle(q)
        if not dd["flex_ok"]:
            viol += 0.5
        viol += max(dd["dc_corte"] - 1.0, 0.0)
        if not dd["ok_fis"]:                       # DENTELLON COMPLETO (solo con estructural_completa)
            viol += 0.2
        viol += max(dd["dc_junta"] - 1.0, 0.0)
        if not dd["anclaje_ok"]:
            viol += 0.5
    info = dict(dc=w, dc_lab=lab)
    if beta and viol == 0:
        b = cf.betas(q, n=n_mc, seed=seed, lote=n_mc)
        bmin = min(b["sli"]["beta"], b["ecc"]["beta"], b["bea"]["beta"])
        viol += max(BETA_GA - bmin, 0.0)
        info["betas"] = {k: v["beta"] for k, v in b.items()}
    c = costo(q, est)["total"]
    return c, viol, info


def mejor(a, b):
    """True si a=(costo, viol) es mejor que b (reglas de Deb)."""
    if a[1] == 0 and b[1] == 0:
        return a[0] < b[0]
    if a[1] == 0:
        return True
    if b[1] == 0:
        return False
    return a[1] < b[1]


# ------------------------------------------------------------------------ GA
def ga(P, sp, pop=80, gens=160, stall=50, seed=2024):
    """GA de codificación real para variables enteras (índices de la grilla):
    torneo binario con reglas de Deb, cruce de Laplace y mutación de potencia
    con truncamiento (MI-LXPM, Deep et al. 2009), elitismo de 2 individuos."""
    rng = np.random.default_rng(seed)
    nv = len(sp); ub = np.array([len(v) - 1 for v in sp.values()], float)
    X = rng.uniform(0, ub, size=(pop, nv))
    def fit(x):
        q = decodificar(P, sp, x)
        c, v, info = evaluar_diseno(q)
        return c, v
    F = [fit(x) for x in X]
    hist = []; best = None; sin_mejora = 0
    for gnr in range(gens):
        order = sorted(range(pop), key=lambda i: (F[i][1] > 0, F[i][1], F[i][0]))
        cur = (F[order[0]], X[order[0]].copy())
        if best is None or mejor(cur[0], best[0]):
            best = cur; sin_mejora = 0
        else:
            sin_mejora += 1
        feas = [F[i][0] for i in range(pop) if F[i][1] == 0]
        hist.append(dict(gen=gnr, mejor_costo=best[0][0] if best[0][1] == 0 else np.nan,
                         costo_medio_factibles=float(np.mean(feas)) if feas else np.nan,
                         factibles=len(feas), violacion_mejor=best[0][1]))
        if sin_mejora >= stall:
            break
        newX = [X[order[0]].copy(), X[order[1]].copy()]
        def torneo():
            i, j = rng.integers(0, pop, 2)
            return X[i] if mejor(F[i], F[j]) else X[j]
        while len(newX) < pop:
            a, b = torneo(), torneo()
            if rng.random() < 0.8:      # cruce de Laplace (a=0, b=0.35 para enteros)
                u = rng.random(nv)
                beta = np.where(u <= 0.5, -0.35 * np.log(u + 1e-12), 0.35 * np.log(1 - u + 1e-12))
                c1 = a + beta * np.abs(a - b); c2 = b + beta * np.abs(a - b)
            else:
                c1, c2 = a.copy(), b.copy()
            for c in (c1, c2):          # mutación de potencia (p = 4), prob 1/nv por gen
                for k in range(nv):
                    if rng.random() < 1.0 / nv + 0.05:
                        s = rng.random() ** 4
                        t = (c[k]) / ub[k] if ub[k] > 0 else 0
                        c[k] = c[k] - s * c[k] if rng.random() < t else c[k] + s * (ub[k] - c[k])
                c[:] = np.clip(np.round(c), 0, ub)   # truncamiento a la grilla
                newX.append(c)
        X = np.array(newX[:pop])
        F = [fit(x) for x in X]
    return best, pd.DataFrame(hist)


# ----------------------------------------------------------------------- PSO
def pso(P, sp, n=50, its=160, seed=99):
    """PSO estándar (w = 0.72, c1 = c2 = 1.49) sobre los índices de la grilla,
    redondeados al evaluar; mismas restricciones (reglas de Deb)."""
    rng = np.random.default_rng(seed)
    nv = len(sp); ub = np.array([len(v) - 1 for v in sp.values()], float)
    X = rng.uniform(0, ub, size=(n, nv)); Vv = np.zeros_like(X)
    def fit(x):
        q = decodificar(P, sp, np.round(x)); c, v, _ = evaluar_diseno(q); return (c, v)
    F = [fit(x) for x in X]
    Pb = X.copy(); Fb = list(F)
    gi = min(range(n), key=lambda i: (Fb[i][1] > 0, Fb[i][1], Fb[i][0]))
    G, FG = Pb[gi].copy(), Fb[gi]
    hist = []
    for it in range(its):
        r1, r2 = rng.random((n, nv)), rng.random((n, nv))
        Vv = 0.72 * Vv + 1.49 * r1 * (Pb - X) + 1.49 * r2 * (G - X)
        X = np.clip(X + Vv, 0, ub)
        F = [fit(x) for x in X]
        for i in range(n):
            if mejor(F[i], Fb[i]):
                Pb[i], Fb[i] = X[i].copy(), F[i]
                if mejor(F[i], FG):
                    G, FG = X[i].copy(), F[i]
        hist.append(dict(it=it, mejor_costo=FG[0] if FG[1] == 0 else np.nan, violacion=FG[1]))
    return (FG, np.round(G)), pd.DataFrame(hist)


# ------------------------------------------------------------- figuras
def fig_empujes(p, nombre, fn):
    c = m.cargas(p)
    H = c["Ht"]; hw = c["hw"]; gs = p["gs"]
    z = np.linspace(0, H, 200)               # profundidad desde la corona
    sv = np.where(z <= H - hw, gs * z, gs * (H - hw) + (gs - 1) * (z - (H - hw)))
    eh = c["Ka"] * sv
    ls = np.full_like(z, c["Ka"] * gs * p["heq"])
    eq = np.full_like(z, float(c["EQt"]) / H)
    fig, ax = plt.subplots(figsize=(5.2, 6))
    ax.plot(eh, z, label="EH (Ka, presión efectiva)")
    ax.plot(eh + ls, z, label="EH + LS")
    ax.plot(eh + ls + eq, z, label="EH + LS + EQterr (uniforme equivalente)")
    ax.axhline(H - hw, ls=":", c="b", lw=1); ax.text(0.1, H - hw - 0.1, "NAME", color="b", fontsize=8)
    ax.invert_yaxis(); ax.set_xlabel("presión horizontal (t/m²)"); ax.set_ylabel("profundidad desde la corona (m)")
    ax.set_title(f"{nombre}: Ka = {float(c['Ka']):.3f}, KAE = {float(c['KAE']):.3f}")
    ax.grid(alpha=.3); ax.legend(fontsize=7, loc="lower left")
    fig.tight_layout(); fig.savefig(fn, dpi=160); plt.close(fig)


def fig_esquema(p, nombre, fn, ref=None):
    fig, ax = plt.subplots(figsize=(6.5, 6.2))
    def dibujar(q, col, lab, ls="-"):
        g = m.geometria(q); X, Y = g["X"], g["Y"]
        Lp, B, D, H = q["Lp"], q["B"], q["D"], q["H"]
        ti, ts = q["tinf"], q["tsup"]
        hp, e1, e2, t1, t2, bp = q["hpar"], q["e1"], q["e2"], q["t1"], q["t2"], q["bpar"]
        xs = Lp + ti - ts - t1
        #  el parapeto ahora se cierra hasta la rasante
        # (antes el contorno subia y bajaba por la misma linea y el parapeto
        # no se veia). Misma geometria que motor_estribo.geometria().
        pts = [(0, 0), (B, 0), (B, D), (Lp + ti, D), (Lp + ti, H - hp - e1 - e2), (Lp + ti + t2, H - hp - e1),
               (Lp + ti + t2, H), (Lp + ti + t2 - bp, H),
               (Lp + ti + t2 - bp, H - hp), (xs, H - hp), (xs, H - hp - e1), (Lp + ti - ts, H - hp - e1 - e2),
               (Lp, D), (0, D), (0, 0)]
        pts = [(x + X, y + Y) for x, y in pts]
        xs_, ys_ = zip(*pts)
        ax.plot(xs_, ys_, ls, color=col, lw=1.6, label=lab)
        if q.get("hc", 0) > 0:
            Bt = g["Bt"]
            ax.add_patch(plt.Rectangle((0, 0), Bt, q["hc"], fc="0.85", ec=col, ls=ls))
        if q.get("hdent", 0) > 0:
            ax.add_patch(plt.Rectangle((X + Lp + ti / 2 - 0.3, -q["hdent"]), 0.6, q["hdent"], fc="none", ec=col, ls=ls))
        return g
    g = dibujar(p, "k", "rediseño")
    if ref is not None:
        dibujar(ref, "r", "expediente", "--")
    Yb = g["Y"]
    zf = p["hf"] + Yb; zs = p["hf_eff"] + Yb; zw = p["hw"] + Yb
    ax.axhline(zf, color="saddlebrown", lw=1, ls="-."); ax.text(-0.5, zf + 0.05, f"terreno al pie {p['z_front']:.2f}", fontsize=7)
    ax.axhline(zs, color="orange", lw=1, ls="-."); ax.text(-0.5, zs + 0.05, f"socavación total {p['z_front']-p['scour_used']:.2f}", fontsize=7)
    ax.axhline(zw, color="b", lw=1, ls=":"); ax.text(-0.5, zw + 0.05, "NAME", fontsize=7, color="b")
    t = (f"B={p['B']:.2f}  Lpunta={p['Lp']:.2f}  D={p['D']:.2f}\n"
         f"tinf={p['tinf']:.2f}  tsup={p['tsup']:.2f}  H={p['H']:.2f}\n"
         f"ciclópeo: hc={p.get('hc',0):.2f}, vuelo={p.get('ov',0):.2f}; dentellón h={p.get('hdent',0):.2f}")
    ax.text(0.02, 0.98, t, transform=ax.transAxes, va="top", fontsize=8, family="monospace",
            bbox=dict(fc="w", ec="0.7"))
    ax.set_aspect("equal"); ax.grid(alpha=.25); ax.legend(fontsize=8, loc="lower right")
    ax.set_title(f"{nombre}: esquema (cotas en m; base zapata {p['z_base']:.2f} msnm)")
    fig.tight_layout(); fig.savefig(fn, dpi=170); plt.close(fig)


# -------------------------------------------------------------------- main
def predimensionar(P):
    """Reglas del Excel de ejemplo / guía (B = 2H/3, D = 0.1H, Lpunta = B/3, tsup = H/24,
    tinf = 0.1H), redondeadas hacia arriba a 0.05 m."""
    up = lambda x: math.ceil(round(x / 0.05, 6)) * 0.05
    q = copy.deepcopy(P)
    q.update(B=up(2 * P["H"] / 3), D=up(0.1 * P["H"]), tsup=max(up(P["H"] / 24), 0.30),
             tinf=up(0.1 * P["H"]), hc=0.0, ov=0.0, hdent=0.0, bdent=0.0)
    q["Lp"] = up(q["B"] / 3)
    return q


def resumen_verif(q, etiqueta):
    filas = []
    for sp in (False, True):
        v = m.verificar(q, sin_puente=sp)
        for k, r in v.items():
            filas.append(dict(caso=etiqueta, puente="sin puente" if sp else "con puente", combinacion=k,
                              V=float(r["V"]), H=float(r["H"]), e=float(r["e"]), emax=float(r["emax"]),
                              RR_desl=float(r["RR"]), q=float(r["q"]), qR=float(r["qR"]), qn=float(r["qn"]),
                              DC_exc=float(r["DC_e"]), DC_desl=float(r["DC_desl"]), DC_presion=float(r["DC_q"]),
                              DC_interfaz=float(r["DC_interfaz"])))
    return filas


def curva_socavacion(q, etiqueta, smax=4.5, n=500_000):
    filas = []
    for s in np.round(np.arange(0, smax + 1e-9, 0.25), 2):
        qq = dict(q); qq["scour_used"] = s; qq["hf_eff"] = max(q["hf"] - s, 0.0)
        b = cf.betas(qq, n=n, seed=11)
        w, lab, det = dc_ratios(qq)
        rr = m.evaluar(qq, m.COMBOS["EV_I"], m.PHI_EXT)
        filas.append(dict(caso=etiqueta, socavacion_m=s, cota_fondo=q["z_front"] - s,
                          beta_desl=b["sli"]["beta"], beta_exc=b["ecc"]["beta"], beta_port=b["bea"]["beta"],
                          beta_sis=b["sys"]["beta"], DC_max_LRFD=w, gobierna=lab,
                          qn_EVI=float(rr["qn"]), Rep_pasivo=float(rr["Rep"]),
                          base_bajo_socavacion=(q["z_base"] - q.get("hc", 0)) <= (q["z_front"] - s)))
    return filas


def correr(P, nombre, ref, muro=False, gens=160):
    t0 = time.time()
    R = dict(nombre=nombre)
    Pp = dp.preparar(P)
    # expediente con datos corregidos
    ex = dp.preparar(ref)
    ex.update(hc=0.0, ov=0.0, hdent=0.0, bdent=0.0)
    R["expediente"] = dict(geom={k: ex[k] for k in ("B", "Lp", "D", "tinf", "tsup")},
                           dc=dc_ratios(ex)[:2], costo=costo(ex)["total"])
    pre = predimensionar(Pp)
    R["predim"] = dict(geom={k: pre[k] for k in ("B", "Lp", "D", "tinf", "tsup")},
                       dc=dc_ratios(pre)[:2], costo=costo(pre)["total"])
    sp = espacio(Pp, muro)
    (bf, bx), hist = ga(Pp, sp, gens=gens)
    best = decodificar(Pp, sp, bx)
    (pf, px), hpso = pso(Pp, sp)
    best_pso = decodificar(Pp, sp, px)
    hist.to_csv(os.path.join(OUT, f"GA_convergencia_{nombre}.csv"), index=False)
    hpso.to_csv(os.path.join(OUT, f"PSO_convergencia_{nombre}.csv"), index=False)
    final = best if mejor(bf, pf) else best_pso
    R["GA"] = dict(costo=bf[0], viol=bf[1], geom={k: best[k] for k in sp})
    R["PSO"] = dict(costo=pf[0], viol=pf[1], geom={k: best_pso[k] for k in sp})
    R["final_origen"] = "GA" if final is best else "PSO"
    R["final"] = {k: final[k] for k in list(sp) + ["bdent"]}
    # confiabilidad final, expediente y predimensionamiento
    for lab, q in (("final", final), ("expediente", ex), ("predim", pre)):
        R[f"beta_{lab}_sismo"] = cf.betas(q, n=N_MC_FINAL, seed=2025)
        R[f"beta_{lab}_estatico"] = cf.betas(q, n=N_MC_FINAL, seed=2026, sismo=False)
    R["costo_final"] = costo(final)
    R["costo_expediente"] = costo(ex)
    R["dc_final"] = dc_ratios(final)
    R["estructural_final"] = {k: {a: (float(b) if isinstance(b, (int, float, np.floating, np.bool_)) else b)
                                  for a, b in v.items()} for k, v in estructural(final).items()}
    filas = resumen_verif(ex, "expediente") + resumen_verif(pre, "predimensionamiento") + resumen_verif(final, "rediseño")
    pd.DataFrame(filas).to_csv(os.path.join(OUT, f"verificaciones_{nombre}.csv"), index=False, encoding="utf-8-sig")
    sc = curva_socavacion(final, "rediseño") + curva_socavacion(ex, "expediente")
    pd.DataFrame(sc).to_csv(os.path.join(OUT, f"socavacion_{nombre}.csv"), index=False, encoding="utf-8-sig")
    # figuras
    fig_empujes(final, nombre, os.path.join(OUT, f"fig_empujes_{nombre}.png"))
    fig_esquema(final, nombre, os.path.join(OUT, f"fig_esquema_{nombre}.png"), ref=None if muro else ex)
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot(hist.gen, hist.mejor_costo, "k-", label="GA: mejor factible")
    ax.plot(hist.gen, hist.costo_medio_factibles, "k:", label="GA: media de factibles")
    ax.plot(hpso.it, hpso.mejor_costo, "r-", label="PSO: mejor factible")
    ax.axhline(R["costo_expediente"]["total"], color="0.5", ls="--", label="expediente (no cumple)")
    ax.set_xlabel("generación / iteración"); ax.set_ylabel("costo directo (S/ por m)")
    ax.set_title(f"Convergencia {nombre}"); ax.grid(alpha=.3); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, f"fig_convergencia_{nombre}.png"), dpi=160); plt.close(fig)
    dfs = pd.DataFrame(sc)
    fig, axs = plt.subplots(1, 2, figsize=(10, 4))
    for lab, st in (("rediseño", "-"), ("expediente", "--")):
        d = dfs[dfs.caso == lab]
        for col, cc in (("beta_desl", "C0"), ("beta_exc", "C1"), ("beta_port", "C2"), ("beta_sis", "k")):
            axs[0].plot(d.socavacion_m, d[col], st, color=cc, label=f"{col.replace('beta_','β ')} ({lab})")
        axs[1].plot(d.socavacion_m, d.qn_EVI, st, color="C2", label=f"qn EV I ({lab})")
        axs[1].plot(d.socavacion_m, d.Rep_pasivo, st, color="C3", label=f"pasivo frontal ({lab})")
    axs[0].axhline(BETA_T, color="r", lw=1); axs[0].axvline(P["scour"], color="orange", ls=":")
    axs[0].set_xlabel("profundidad de socavación (m)"); axs[0].set_ylabel("β (sismo, Monte Carlo)")
    axs[0].grid(alpha=.3); axs[0].legend(fontsize=6, ncol=2)
    axs[1].axvline(P["scour"], color="orange", ls=":")
    axs[1].set_xlabel("profundidad de socavación (m)"); axs[1].set_ylabel("t/m² y t/m"); axs[1].grid(alpha=.3)
    axs[1].legend(fontsize=7)
    fig.suptitle(f"{nombre}: efecto de la socavación"); fig.tight_layout()
    fig.savefig(os.path.join(OUT, f"fig_beta_vs_socavacion_{nombre}.png"), dpi=160); plt.close(fig)
    R["tiempo_s"] = time.time() - t0
    return R, final, ex


def a_json(o):
    if isinstance(o, dict):
        return {str(k): a_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [a_json(v) for v in o]
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return o


if __name__ == "__main__":
    t0 = time.time()
    if "--rapido" in sys.argv:
        N_MC_FINAL = 100_000
    print("a) validación con los artículos")
    v1 = va.basha_georisk(); v2, info, f4 = va.basha_psm()
    resultados = dict(validacion=dict(psm=info))
    finales = {}
    casos = [("ESTRIBO_DER", dp.DER, dp.DER, False), ("ESTRIBO_IZQ", dp.IZQ, dp.IZQ, False),
             ("MURO_DER", dp.a_muro(dp.DER), dp.MURO_DER_EXP, True),
             ("MURO_IZQ", dp.a_muro(dp.IZQ), dp.MURO_IZQ_EXP, True)]
    for nombre, P, ref, muro in casos:
        print("==>", nombre)
        R, final, ex = correr(P, nombre, ref, muro)
        resultados[nombre] = R
        finales[nombre] = final
        print(json.dumps(a_json({k: R[k] for k in ("final", "final_origen", "GA", "PSO")}), indent=0)[:900])
        print("   beta final sismo:", {k: round(v["beta"], 2) for k, v in R["beta_final_sismo"].items()},
              " DC max:", R["dc_final"][:2], " t=", round(R["tiempo_s"]), "s")
    with open(os.path.join(OUT, "resultados.json"), "w", encoding="utf-8") as f:
        json.dump(a_json(resultados), f, indent=1, ensure_ascii=False)
    with open(os.path.join(OUT, "disenos_finales.json"), "w", encoding="utf-8") as f:
        json.dump(a_json({k: {kk: vv for kk, vv in v.items() if not hasattr(vv, "shape")} for k, v in finales.items()}),
                  f, indent=1, ensure_ascii=False)
    print("listo en", round(time.time() - t0), "s")

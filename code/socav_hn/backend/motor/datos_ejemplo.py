# -*- coding: utf-8 -*-
"""
datos_ejemplo.py: CASO DE EJEMPLO SINTETICO (estribo generico de un puente corto).

EJEMPLO ILUSTRATIVO: todos los valores son inventados con parametros tipicos para que el
software arranque y pueda probarse. No corresponden a ningun expediente, puente, empresa ni
fecha de presupuesto. No usar para disenar. Los datos reales de los expedientes de la
campana del articulo son de terceros y no se publican (ver README).

Unidades: t, m, grados. Las cotas (msnm) son ilustrativas.
"""
import copy

# --------------------------------------------------------------- comunes (ilustrativos)
DC_TOTAL = 84.0      # t, peso propio total del tablero (ilustrativo)
DW_TOTAL = 6.0       # t, asfalto total (ilustrativo)
R_LL = 38.0          # t, reaccion HL-93 con IM sobre un apoyo, un carril (ilustrativo)
BR_TOTAL = 8.4       # t, frenado (ilustrativo)
M_PRES = 1.2         # factor de presencia multiple, 1 carril (AASHTO 3.6.1.1.2)
L_EST = 7.0          # m, longitud del estribo = ancho del tablero (ilustrativo)

COMUN = dict(
    gc=2.40,                  # t/m3 concreto armado (AASHTO 3.5.1)
    gs=1.90,                  # t/m3 relleno compactado (AASHTO Tabla 3.5.1-1)
    phi=30.0,                 # grados, relleno (supuesto tipico)
    delta=0.0,                # grados, friccion relleno-muro (conservador)
    beta=0.0,                 # grados, pendiente del relleno (horizontal)
    theta=90.0,               # grados, paramento vertical
    PDC=DC_TOTAL / 2 / L_EST,           # t/m
    PDW=DW_TOTAL / 2 / L_EST,           # t/m
    PLL=R_LL * M_PRES / L_EST,          # t/m
    BR=BR_TOTAL / L_EST,                # t/m
    hBR=1.80,                 # m sobre la rasante (AASHTO 3.6.4)
    PGA=0.25, Fpga=1.20,      # ilustrativos
    kh_fac=0.5,               # kh = 0.5 kh0, AASHTO 11.6.5.2.2
    bpar=0.25, hpar=1.10,
    e1=0.40, e2=0.60, t1=0.30, t2=0.30,
    hlosa=0.20,
    gw=1.0,
    fc=210.0, fy=4200.0,
)

NAME = 3494.00      # msnm, nivel de aguas maximas (ilustrativo)
WS500 = 3495.50     # msnm, nivel de la crecida de 500 anos (ilustrativo)

DER = dict(COMUN,
    nombre="Estribo derecho",
    H=7.00, D=0.80, B=4.70, Lp=1.60, tsup=0.35, tinf=0.90,
    z_base=3492.00,           # cota de desplante (ilustrativa)
    z_front=WS500 - 0.50,     # terreno al pie
    scour=2.00,               # socavacion total (general 0.90 + local 1.10)
    tipo_suelo="granular",    # fundacion en grava/arena (ilustrativo)
    phif=35.0, cf=0.0,
    gf=1.90, gfsat=2.10,
    qadm=25.0,                # t/m2
    qR_EMS=30.0,              # t/m2 (solo referencia)
)
IZQ = dict(COMUN,
    nombre="Estribo izquierdo",
    H=6.50, D=0.75, B=4.40, Lp=1.45, tsup=0.35, tinf=0.80,
    z_base=3492.50,
    z_front=WS500 - 0.80,
    scour=1.20,               # general 0.60 + local 0.60
    tipo_suelo="granular",
    phif=34.0, cf=0.0,
    gf=1.90, gfsat=2.10,
    qadm=24.0,
    qR_EMS=28.0,
)


def preparar(p, scour=None, con_agua=True):
    """Completa las magnitudes derivadas (alturas relativas a la base)."""
    q = copy.deepcopy(p)
    s = q["scour"] if scour is None else scour
    q["scour_used"] = s
    q["hf"] = q["z_front"] - q["z_base"]
    q["hf_eff"] = max(q["hf"] - s, 0.0)
    q["hw"] = max(NAME - q["z_base"], 0.0) if con_agua else 0.0
    q["gfront"] = q["gfsat"]
    import motor_estribo as m
    q["heq"] = float(m.heq_aashto(q["H"]))
    return q


def a_muro(p):
    """Alero/muro de contencion: el mismo motor sin elementos de cajuela ni cargas de puente."""
    q = copy.deepcopy(p)
    q.update(bpar=0.0, hpar=0.0, e1=0.0, e2=0.0, t1=0.0, t2=0.0, hlosa=0.0,
             PDC=0.0, PDW=0.0, PLL=0.0, BR=0.0)
    return q


# Geometrias ilustrativas de aleros/muros
MURO_DER_EXP = dict(a_muro(DER), H=7.00, B=4.70, D=0.80, tsup=0.25, tinf=0.90, Lp=1.60)
MURO_IZQ_EXP = dict(a_muro(IZQ), H=6.50, B=4.40, D=0.75, tsup=0.25, tinf=0.80, Lp=1.45)

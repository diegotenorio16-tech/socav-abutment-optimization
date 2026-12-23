# -*- coding: utf-8 -*-
"""
core/memoria_calculo.py
MEMORIA DE CÁLCULO ESTRUCTURAL del estribo en voladizo, en PDF (requisito de
el proyecto). Sirve para los dos modos:
  - Diseñar y optimizar: memoria del diseño óptimo.
  - Verificar un diseño existente: memoria del diseño revisado, con el
    diagnóstico (cumple / sobredimensionado / mal diseñado).

Formato de las hojas de cálculo de los expedientes: datos de entrada con su
fuente, geometría acotada, cargas con sus fórmulas y valores, combinaciones
LRFD con sus factores γ, estabilidad por combinación (excentricidad,
deslizamiento, capacidad portante con B', factores e qn, qR y D/C), desplante
bajo la socavación, diseño estructural de pantalla, talón y punta,
confiabilidad β, cantidades y costo directo, y conclusión. Cada verificación
con su artículo AASHTO LRFD (9.ª ed., 2020) / Manual de Puentes MTC 2018.

REGLA: este módulo NO calcula un resultado propio. Llama a las funciones del
motor (backend/motor/motor_estribo.py y diseno_estribo.py, sin modificarlas)
con el mismo caso preparado que usa backend/orquestador.py; los valores
intermedios que el motor no expone (factores de inclinación, componentes del
momento de la pantalla, presiones bajo la punta, partidas del costo) se
recalculan aquí replicando la fórmula del motor y se COMPRUEBA que el
resultado final coincide con el del motor (sección "Comprobación interna").
"""
from __future__ import annotations

import math
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from core.reporte_estribo import _estilos as _estilos_estribo

NAVY = colors.HexColor("#1B3A6B")
GRIS = colors.HexColor("#555555")
GRIS_LINEA = colors.HexColor("#B0B7C3")
FONDO_OK = colors.HexColor("#E8F6EC")
FONDO_NO = colors.HexColor("#FDECEA")
FONDO_AV = colors.HexColor("#FEF5E7")
ANCHO = 17.0 * cm

NORMA = "AASHTO LRFD Bridge Design Specifications, 9.ª ed. (2020), en la forma del Manual de Puentes MTC 2018"

NOMBRE_COMBO = {
    "RES_Ia": "Resistencia Ia (γ mínimos en cargas estabilizadoras, sin carga viva vertical)",
    "RES_Ib": "Resistencia Ib (γ máximos, carga viva máxima)",
    "EV_I": "Evento Extremo I (sismo, γEQ = 0.5 en carga viva)",
    "EV_I_LL0": "Evento Extremo I sin carga viva vertical (AASHTO 10.6.4.2)",
    "SERV_I": "Servicio I",
}
DESC_DC = {
    1: "Parapeto", 2: "Cajuela (asiento del tablero)", 3: "Cartela posterior (lado del relleno)",
    4: "Pantalla, parte de espesor t_sup", 5: "Cartela anterior (lado del cauce)",
    6: "Pantalla, cuña (t_inf − t_sup)", 7: "Zapata", 13: "Losa de aproximación", 14: "Dentellón",
    15: "Concreto ciclópeo (falsa zapata)",
}
DESC_EV = {
    8: "Relleno sobre el talón", 9: "Relleno bajo la cartela posterior", 10: "Relleno junto a la pantalla (ancho t2)",
    11: "Suelo frontal sobre la cuña de la pantalla", 12: "Suelo frontal sobre la punta",
    16: "Relleno sobre el vuelo posterior del ciclópeo", 17: "Suelo frontal sobre el vuelo anterior del ciclópeo",
}
NOMBRE_V = {0: "DC estribo (elementos 1-7, 13-15)", 1: "DC superestructura PDC", 2: "DW carpeta PDW",
            3: "EV relleno y suelo (8-12, 16, 17)", 4: "LL+IM carga viva PLL", 5: "LS sobrecarga vertical sobre el talón",
            6: "WA subpresión (−U)"}
NOMBRE_H = {0: "LS sobrecarga horizontal", 1: "EH empuje activo", 2: "EQ incremento sísmico del empuje (ΔPAE)",
            3: "EQ inercia del muro y del relleno (PIR)", 4: "EQ fuerza de la superestructura (PEQ)", 5: "BR frenado"}

# Origen de los datos del caso de ejemplo sintetico (core/caso.py, backend/motor/datos_ejemplo.py)
FUENTES_EJEMPLO = {
    "H": "valor ilustrativo", "z_base": "valor ilustrativo", "z_front": "valor ilustrativo",
    "cota_name": "valor ilustrativo", "scour_general": "valor ilustrativo (Lischtvan-Lebediev)",
    "scour_local": "valor ilustrativo (Froehlich)", "cota_terreno": "valor ilustrativo",
    "cota_agua_media": "valor ilustrativo",
    "PDC": "ilustrativo (DC_TOTAL/2/L_EST)", "PDW": "ilustrativo (DW_TOTAL/2/L_EST)",
    "PLL": "ilustrativo (R_LL·M_PRES/L_EST)", "BR": "ilustrativo (BR_TOTAL/L_EST)",
    "phif": "valor ilustrativo", "cf": "valor ilustrativo", "gf": "valor ilustrativo", "gfsat": "valor ilustrativo",
    "qadm": "valor ilustrativo",
    "PGA": "valor ilustrativo", "Fpga": "valor ilustrativo (AASHTO Tabla 3.10.3.2-1)",
    "L_puente": "valor ilustrativo", "esviaje": "valor ilustrativo",
    "fc": "valor ilustrativo", "fy": "valor ilustrativo (grado 60)",
}

ENTRADAS = [
    ("Geometría del puente y cotas del sitio", [
        ("H", "Altura total del estribo", "H", "m", 2), ("z_base", "Cota de desplante de la zapata", "z_base", "msnm", 2),
        ("z_front", "Cota del terreno al pie (lado del cauce)", "z_front", "msnm", 2),
        ("cota_terreno", "Cota del terreno natural (excavación)", "z_ter", "msnm", 2),
        ("cota_name", "Nivel de aguas máximas extraordinarias", "NAME", "msnm", 2),
        ("cota_agua_media", "Nivel de agua medio para el sismo (C11.5.6)", "z_am", "msnm", 2),
        ("L_puente", "Longitud del puente", "L", "m", 2), ("esviaje", "Esviaje del apoyo", "S", "°", 2),
        ("bpar", "Espesor del parapeto", "b_par", "m", 2), ("hpar", "Altura del parapeto", "h_par", "m", 3),
        ("e1", "Altura de la cajuela", "e1", "m", 2), ("e2", "Altura de las cartelas", "e2", "m", 2),
        ("t1", "Vuelo de la cajuela hacia el cauce", "t1", "m", 2),
        ("t2", "Vuelo de la cajuela hacia el relleno", "t2", "m", 2),
        ("hlosa", "Espesor de la losa de aproximación", "h_losa", "m", 2)]),
    ("Socavación", [
        ("scour_general", "Socavación general", "ys,g", "m", 2), ("scour_local", "Socavación local", "ys,l", "m", 2),
        ("scour", "Socavación total de diseño (general + local)", "ys", "m", 2)]),
    ("Suelo de fundación (EMS)", [
        ("phif", "Ángulo de fricción", "φf", "°", 2), ("cf", "Cohesión", "cf", "t/m²", 2),
        ("gf", "Peso unitario natural", "γf", "t/m³", 3), ("gfsat", "Peso unitario saturado", "γf,sat", "t/m³", 3),
        ("qadm", "Presión admisible (Servicio I)", "q_adm", "t/m²", 2)]),
    ("Relleno, materiales y sismo", [
        ("gs", "Peso unitario del relleno", "γs", "t/m³", 3), ("phi", "Ángulo de fricción del relleno", "φ", "°", 2),
        ("delta", "Fricción relleno-muro", "δ", "°", 2), ("beta", "Pendiente del relleno", "β", "°", 2),
        ("theta", "Inclinación del paramento (desde la horizontal)", "θ", "°", 2),
        ("gc", "Peso unitario del concreto armado", "γc", "t/m³", 2), ("gw", "Peso unitario del agua", "γw", "t/m³", 2),
        ("fc", "Resistencia del concreto", "f'c", "kg/cm²", 0), ("fy", "Fluencia del acero", "fy", "kg/cm²", 0),
        ("PGA", "Aceleración máxima en roca", "PGA", "g", 3), ("Fpga", "Factor de sitio", "F_pga", "", 3),
        ("kh_fac", "Fracción de kh0 usada como kh", "kh/kh0", "", 2)]),
    ("Cargas de la superestructura por metro de estribo (dato externo)", [
        ("PDC", "Carga muerta del tablero", "PDC", "t/m", 4), ("PDW", "Carpeta asfáltica", "PDW", "t/m", 4),
        ("PLL", "Carga viva HL-93 + impacto", "PLL+IM", "t/m", 4), ("BR", "Frenado", "BR", "t/m", 4),
        ("hBR", "Altura de BR sobre la rasante", "h_BR", "m", 2)]),
]


# ============================================================ utilidades
def _f(v, d=3):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "-" if v is None else escape(str(v))
    if not math.isfinite(x):
        return "∞" if x > 0 else "-"
    return f"{x:,.{d}f}"


def _estilos():
    est = _estilos_estribo()
    normal, negrita = est["normal"].fontName, est["titulo"].fontName
    est["h1"] = ParagraphStyle("h1", parent=est["h2"], fontSize=13.5, spaceBefore=14, spaceAfter=6, fontName=negrita)
    est["h3"] = ParagraphStyle("h3", parent=est["h2"], fontSize=10.5, spaceBefore=8, spaceAfter=4, fontName=negrita)
    est["formula"] = ParagraphStyle("formula", parent=est["normal"], fontSize=9.2, leading=13, leftIndent=14,
                                    spaceAfter=2, fontName=normal)
    est["ref"] = ParagraphStyle("ref", parent=est["aviso"], fontSize=8.2, textColor=GRIS, leftIndent=14)
    est["portada"] = ParagraphStyle("portada", parent=est["titulo"], fontSize=20, alignment=TA_CENTER,
                                    leading=26, fontName=negrita)
    est["centro"] = ParagraphStyle("centro", parent=est["normal"], alignment=TA_CENTER, fontSize=11, leading=16)
    est["veredicto"] = ParagraphStyle("veredicto", parent=est["normal"], fontSize=11.5, leading=16, fontName=negrita)
    for k in ("tabla", "tabla_header"):
        est[k] = ParagraphStyle(k + "_m", parent=est[k], fontSize=8.4, leading=10.8)
    return est


def _tabla(filas, est, anchos=None, resaltar=None, alinear_der=None):
    """Tabla con cabecera navy. resaltar: {fila: color de fondo}. alinear_der: columnas numéricas."""
    data = []
    for i, fila in enumerate(filas):
        st = est["tabla_header"] if i == 0 else est["tabla"]
        data.append([c if not isinstance(c, str) else Paragraph(c, st) for c in fila])
    t = Table(data, colWidths=anchos, repeatRows=1)
    cmds = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("GRID", (0, 0), (-1, -1), 0.4, GRIS_LINEA),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    for i, col in (resaltar or {}).items():
        cmds.append(("BACKGROUND", (0, i), (-1, i), col))
    t.setStyle(TableStyle(cmds))
    return t


def _estado(dc, limite=1.0):
    if dc is None or not math.isfinite(float(dc)) or float(dc) >= 99.0:
        return "sin datos"
    return "CUMPLE" if float(dc) <= limite + 1e-12 else "NO CUMPLE"


def _fondo(dc):
    s = _estado(dc)
    return FONDO_OK if s == "CUMPLE" else (FONDO_NO if s == "NO CUMPLE" else None)


# ============================================================ caso preparado
def preparar_caso_motor(caso_dict: dict, resultado: dict) -> tuple:
    """Reproduce EXACTAMENTE la preparación de backend/orquestador.py
    (ejecutar_optimizacion / verificar_diseno): mismas llaves meta, mismo
    dp.preparar(), mismo NAME y mismos datos de la auditoría normativa.
    Devuelve (q, info): q = dict del motor con la geometría del resultado."""
    from backend import orquestador as o
    from backend.motor import datos_ejemplo as dp
    cd = o._resolver_caso_dict(caso_dict)
    cd.pop("es_muro", None)
    cd.pop("lado_estribo", None)
    criterio, beta_obj = o._criterio_del_caso(cd)
    cd.pop("permitir_ciclopeo", None)
    cu = cd.pop("costos_unitarios", None)
    cota_terreno = cd.pop("cota_terreno", None)
    sg = cd.pop("scour_general", None)
    sl = cd.pop("scour_local", None)
    cota_name = cd.pop("cota_name", None)
    cota_name = float(dp.NAME if cota_name is None else cota_name)
    if cota_terreno is None:
        cota_terreno = cd.get("z_front")
    meta = {k: cd.pop(k, None) for k in ("cota_agua_media", "socavacion_sismo", "tipo_suelo", "L_puente", "esviaje")}
    P = dp.preparar(cd)
    P["hw"] = max(cota_name - P["z_base"], 0.0)
    avisos = o._datos_auditoria(P, dict(meta, scour_general=sg), cota_name)
    q = dict(P)
    q.update({k: float(v) for k, v in (resultado.get("mejor_diseno") or {}).items()})
    du = resultado.get("datos_usados") or {}
    info = dict(criterio=criterio, beta_obj=beta_obj, cota_terreno=float(du.get("cota_terreno") or cota_terreno),
                cota_name=cota_name, costos=dict(du.get("costos_unitarios") or cu or {}),
                fc=float(du.get("fc", cd.get("fc", 210.0))), fy=float(du.get("fy", cd.get("fy", 4200.0))),
                gw=float(du.get("gw", cd.get("gw", 1.0))), scour_general=sg, scour_local=sl, meta=meta, avisos=avisos)
    return q, info


@contextmanager
def _parches_motor(info):
    """Mismos parches temporales que el orquestador (f'c/fy en el diseño
    estructural, γw, precios y cota de terreno), bajo su mismo candado."""
    from backend import orquestador as o
    de = o.de
    m = de.m
    with o._CANDADO:
        PU0, ZT0, est0, GW0 = dict(de.PU), de.Z_TERRENO, m.diseno_estructural, m.GW
        try:
            if info["costos"]:
                de.PU.update(info["costos"])
            de.Z_TERRENO = info["cota_terreno"]
            m.diseno_estructural = lambda p, fc=None, fy=None: est0(p, fc=info["fc"] if fc is None else fc,
                                                                     fy=info["fy"] if fy is None else fy)
            m.GW = info["gw"]
            yield de, m
        finally:
            de.PU.clear()
            de.PU.update(PU0)
            de.Z_TERRENO = ZT0
            m.diseno_estructural = est0
            m.GW = GW0


# ============================================================ cálculo de detalles
def _capacidad_detalle(m, pk, V, H, Bp):
    """Replica motor_estribo.capacidad_qn (Vesic, n = 2, sin factor de
    profundidad) y devuelve los factores intermedios."""
    tan = math.tan
    RAD = math.pi / 180
    hfs = float(m._hf_sis(pk))
    gsub = pk["gfsat"] - m.GW
    q0 = gsub * hfs
    if m.es_roca(pk) and m.roca_completa(pk):
        #  roca, Hoek-Brown (AASHTO 10.6.3.2.3, 10.4.6.4, Ec. 10.8.3.5.4c-2/-3)
        hb = m.parametros_hoek_brown(pk)
        qu = float(pk["roca_qu"])
        A = q0 + qu * max(hb["mb"] * q0 / qu + hb["s"], 0.0) ** hb["a"]
        qn_hb = A + qu * max(hb["mb"] * A / qu + hb["s"], 0.0) ** hb["a"]
        return dict(modelo="roca", hb=hb, qu=qu, A=A, qn_hb=qn_hb, tope=2.5 * qu, q0=q0, hfs=hfs, gsub=gsub,
                    qn=min(qn_hb, 2.5 * qu))
    if pk.get("tipo_suelo") == "cohesivo":
        ic = max(1 - 2.0 * H / (pk["cf"] * Bp * 5.14), 0.0)
        return dict(modelo="cohesivo", Nc=5.14, Nq=1.0, Ng=0.0, ic=ic, iq=1.0, ig=0.0, q0=q0, hfs=hfs, gsub=gsub,
                    qn=pk["cf"] * 5.14 * ic + q0)
    Nq, Nc, Ng = (float(x) for x in m.bearing_factors(pk["phif"]))
    tf = tan(pk["phif"] * RAD)
    base = min(max(1 - H / max(V + pk["cf"] * Bp / tf, 1e-9), 0.0), 1.0)
    iq, ig = base ** 2, base ** 3
    ic = max(iq - (1 - iq) / (Nc * tf), 0.0)
    qn = pk["cf"] * Nc * ic + q0 * Nq * iq + 0.5 * gsub * Bp * Ng * ig
    return dict(modelo="c-phi", Nq=Nq, Nc=Nc, Ng=Ng, iq=iq, ig=ig, ic=ic, base=base, q0=q0, hfs=hfs, gsub=gsub, qn=qn)


def _pantalla_componentes(m, q):
    """Replica las líneas de motor_estribo.diseno_estructural() para la
    pantalla (momentos por tipo de carga en la base de la pantalla)."""
    p = m.zapata_sola(q)
    c = m.cargas(p)
    g = c["geo"]
    gs, Ka, KAE = p["gs"], float(c["Ka"]), float(c["KAE"])
    hp = p["H"] - p["D"]
    hw_ee = m.p_evento_extremo(p)["hw"]
    LS = Ka * gs * p["heq"] * hp
    Ip, yEH = (float(x) for x in m.empuje_efectivo(gs, gs - m.GW, hp, p["hw"] - p["D"]))
    Ip_e, yEH_e = (float(x) for x in m.empuje_efectivo(gs, gs - m.GW, hp, hw_ee - p["D"]))
    EHp, EHp_e = Ka * Ip, Ka * Ip_e
    EQp_e = (KAE - Ka) * Ip_e
    dcs = [g["dc"][k] for k in (1, 2, 3, 4, 5, 6)]
    Wst = sum(a for a, x, y, _ in dcs) * p["gc"]
    ySt = sum(a * (y - p["D"]) for a, x, y, _ in dcs) * p["gc"] / Wst
    PIRs = float(c["kh"]) * Wst
    PAEp = EHp_e + EQp_e
    caso1 = (PAEp + 0.5 * PIRs) >= (max(0.5 * PAEp, EHp_e) + PIRs)
    EQt = EQp_e if caso1 else max(0.5 * PAEp, EHp_e) - EHp_e
    PIRu = 0.5 * PIRs if caso1 else PIRs
    PEQ = float(c["PEQ"])
    M = dict(LS=LS * hp / 2, EH=EHp * yEH, EQ=EQt * hp / 2 + PIRu * ySt + PEQ * (hp - p["hpar"]),
             BR=p["BR"] * (hp + p["hBR"]))
    Mu_res = 1.75 * M["LS"] + 1.5 * M["EH"] + 1.75 * M["BR"]
    Mu_ev = 0.5 * M["LS"] + EHp_e * yEH_e + M["EQ"] + 0.5 * M["BR"]
    return dict(hp=hp, LS=LS, EHp=EHp, yEH=yEH, EHp_e=EHp_e, yEH_e=yEH_e, EQp_e=EQp_e, Wst=Wst, ySt=ySt, PIRs=PIRs,
                caso1=caso1, EQt=EQt, PIRu=PIRu, PEQ=PEQ, M=M, Ms=M["LS"] + M["EH"] + M["BR"],
                Mu_res=Mu_res, Mu_ev=Mu_ev, hw_ee=hw_ee)


def _punta_presiones(m, q):
    """Replica las presiones de contacto bajo la punta (Res Ib y EV I)."""
    p = m.zapata_sola(q)
    out = {}
    for k, ph in (("RES_Ib", m.PHI_RES), ("EV_I", m.PHI_EXT)):
        r = m.evaluar(m.p_evento_extremo(p) if k == "EV_I" else p, m.COMBOS[k], ph)
        V, e, B = float(r["V"]), float(r["e"]), p["B"]
        if e > B / 6:
            L3 = 3 * (B / 2 - e); q1 = 2 * V / L3; q2 = 0.0
            qx = lambda x, q1=q1, L3=L3: q1 * max(0.0, 1 - x / L3)
        else:
            q1 = V / B * (1 + 6 * e / B); q2 = V / B * (1 - 6 * e / B)
            qx = lambda x, q1=q1, q2=q2: q1 + (q2 - q1) * x / B
        Lp = p["Lp"]
        qc = qx(Lp)
        Mu = Lp ** 2 / 6 * (qc + 2 * q1)
        dv = max(0.9 * (p["D"] * 100 - 7.5 - 1.0), 0.72 * p["D"] * 100) / 100
        Vu = 0.5 * (q1 + qx(Lp - dv)) * max(Lp - dv, 0.0)
        out[k] = dict(V=V, e=e, q1=q1, q2=q2, qc=qc, Mu=Mu, Vu=Vu, dv=dv, triangular=e > B / 6)
    return out


def _costo_detalle(de, m, q, est, info):
    """Replica diseno_estribo.costo(): cantidades × precios unitarios."""
    PU = dict(de.PU)
    g = m.geometria(q)
    Hs = q["H"] - q["D"]
    Vz = q["B"] * q["D"] + q.get("bdent", 0) * q.get("hdent", 0)
    Vp = sum(g["dc"][k][0] for k in (1, 2, 3, 4, 5, 6))
    hc = q.get("hc", 0.0)
    ov = q.get("ov", 0.0) if hc > 0 else 0.0
    Bt = q["B"] + 2 * ov
    Vcc = Bt * hc
    tp = 0.5 * (q["tinf"] + q["tsup"])
    fy_t = q.get("fy", 4200.0)
    Ast_p, Ast_z = de.as_temp(tp, Hs, fy_t), de.as_temp(q["B"], q["D"], fy_t)
    kg_det = [("Pantalla, acero principal", est["pantalla"]["As_prov"], Hs, 1),
              ("Talón, acero principal", est["talon"]["As_prov"], q["B"], 1),
              ("Punta, acero principal", est["punta"]["As_prov"], q["B"], 1),
              ("Pantalla, acero de temperatura (2 caras)", Ast_p, Hs, 2),
              ("Zapata, acero de temperatura (2 caras)", Ast_z, q["B"], 2)]
    #  acero, zanja y encofrado del dentellón (de.dentellon_detalle)
    dent = de.dentellon_detalle(q)
    if dent["kg"] > 0:
        kg_det += [("Dentellón, acero principal (barra vertical con desarrollo y gancho)", dent["As_prin"], dent["L_barra_v"], 1),
                   ("Dentellón, acero de temperatura cara opuesta", dent["As_temp"], dent["L_barra_v"], 1),
                   ("Dentellón, acero horizontal de temperatura (2 caras)", dent["As_temp"], dent["hdent"], 2)]
    kg = 0.785 * 1.10 * sum(a * L * n for _, a, L, n in kg_det)
    z_c = q["z_base"] - hc
    h_exc = max(de.Z_TERRENO - z_c, 0)
    Vexc = (Bt + 1.0) * h_exc + dent["V_exc"]
    Vrel = (g["Ltal"] - q["t2"] + ov) * Hs
    partidas = [
        ("Concreto f'c 210 de zapata (y dentellón)", "m³", Vz, PU["conc_zap"], "B·D + b_dent·h_dent"),
        ("Concreto f'c 210 de pantalla, cajuela y parapeto", "m³", Vp, PU["conc_pant"], "Σ elementos 1 a 6"),
        ("Concreto ciclópeo (falsa zapata)", "m³", Vcc, PU["ciclopeo"], "(B + 2·ov)·hc"),
        ("Acero de refuerzo fy 4200", "kg", kg, PU["acero"], "0.785·1.10·Σ As·L"),
        ("Encofrado de pantalla (2 caras)", "m²", 2 * Hs, PU["enc_pant"], "2·(H − D)"),
        ("Encofrado de zapata (2 bordes) y del dentellón (si se cobra)", "m²", 2 * q["D"] + dent["enc_m2"], PU["enc_zap"],
         "2·D (+ 2·h_dent)"),
        ("Excavación", "m³", Vexc, PU["excav"], "(B + 2·ov + 1)·(z_ter − z_fondo) + b_dent·h_dent"),
        ("Eliminación de material excedente", "m³", Vexc, PU["elimin"], "igual a la excavación"),
        ("Relleno con material de préstamo", "m³", Vrel, PU["relleno"], "(L_talón − t2 + ov)·(H − D)"),
    ]
    total = sum(c * pu for _, _, c, pu, _ in partidas)
    return dict(partidas=partidas, total=total, kg=kg, kg_det=kg_det, Ast_p=Ast_p, Ast_z=Ast_z, tp=tp, Hs=Hs, fy_t=fy_t,
                h_exc=h_exc, z_fondo=z_c, PU=PU)


def calcular_detalles(caso_dict: dict, resultado: dict) -> dict:
    """Todos los valores intermedios para la memoria, tomados del motor."""
    q, info = preparar_caso_motor(caso_dict, resultado)
    with _parches_motor(info) as (de, m):
        pk = m.p_evento_extremo(q)
        c_rs, c_ee = m.cargas(q), m.cargas(pk)
        g = m.geometria(q)
        v_con, v_sin = m.verificar(q, sin_puente=False), m.verificar(q, sin_puente=True)
        dc_max, dc_lab, dc_det, dc_na = de.dc_ratios_completo(q)
        est = de.estructural(q)
        cap = {}
        for sp, vv in (("CON", v_con), ("SIN", v_sin)):
            for k, r in vv.items():
                pkk = pk if k.startswith("EV_I") else q
                #  inclinación con V y H NO factoradas y H − R_d
                cap[(sp, k)] = _capacidad_detalle(m, pkk, float(r["V0"]), float(r["H_inc"]), float(r["Bp"]))
        interfaz = {}
        if q.get("hc", 0.0) > 0:
            for k, cb in m.COMBOS.items():
                ee = k.startswith("EV_I")
                rz = m.evaluar(m.zapata_sola(pk if ee else q), cb, m.factores_resistencia(q, ee))
                interfaz[k] = dict(H=float(rz["H"]), V=float(rz["V"]), Bp=float(rz["Bp"]), phis=1.0 if ee else 0.90)
        pant = _pantalla_componentes(m, q)
        punta = _punta_presiones(m, q)
        costo = _costo_detalle(de, m, q, est, info)
        costo_motor = de.costo(q, est)
        Nasi = m.asiento_minimo_N(q)
        from backend import orquestador as o
        desplante = o.margen_desplante(q)
        Ka_rankine = float(m.kp_rankine(q["phi"])) ** -1
        Kp_f = 1.0 if q.get("tipo_suelo") == "cohesivo" else float(m.kp_rankine(q["phif"]))
        rd_det = dict(hd=q.get("hdent", 0.0), z1=float(m._hf_sis(q)), Kp=Kp_f, gsub=q["gfsat"] - m.GW)
        rd_det_ee = dict(hd=pk.get("hdent", 0.0), z1=float(m._hf_sis(pk)), Kp=Kp_f, gsub=pk["gfsat"] - m.GW)
        th_mo = math.degrees(math.atan(float(c_rs["kh"])))
        COMBOS = dict(m.COMBOS)
        #  factores de la norma del caso (q["norma"]: MTC2018 o AASHTO2020)
        PHI_RES, PHI_EXT = dict(m.factores_resistencia(q, False)), dict(m.factores_resistencia(q, True))
        NORMA = m.norma_de(q)
        C_INT, MU_INT = m.C_INTERFAZ, m.MU_INTERFAZ
    # ---- comprobación interna: lo recalculado aquí = lo del motor / del resultado
    comp = []
    det_res = resultado.get("dc_detalle") or {}
    dif_dc = max((abs(float(dc_det[k]) - float(det_res[k])) for k in dc_det if k in det_res), default=0.0)
    comp.append(("D/C de todas las verificaciones (motor ahora vs. resultado del programa)", dif_dc, 1e-6))
    dif_qn = max(abs(cap[(sp, k)]["qn"] - float(vv[k]["qn"])) for sp, vv in (("CON", v_con), ("SIN", v_sin)) for k in vv)
    comp.append(("Capacidad nominal qn recalculada vs. motor_estribo.capacidad_qn", dif_qn, 1e-6))
    comp.append(("Momento último Resistencia de la pantalla recalculado vs. motor",
                 abs(pant["Mu_res"] - float(est["pantalla"]["Mu_res"])), 1e-6))
    comp.append(("Momento último Evento Extremo de la pantalla recalculado vs. motor",
                 abs(pant["Mu_ev"] - float(est["pantalla"]["Mu_ev"])), 1e-6))
    mu_p = max(v["Mu"] for v in punta.values())
    comp.append(("Momento último de la punta recalculado vs. motor", abs(mu_p - float(est["punta"]["Mu_res"])), 1e-6))
    comp.append(("Costo directo total recalculado vs. diseno_estribo.costo", abs(costo["total"] - float(costo_motor["total"])), 1e-4))
    if resultado.get("costo_desglose"):
        comp.append(("Costo directo total vs. resultado mostrado en pantalla",
                     abs(costo["total"] - float(resultado["costo_desglose"]["total"])), 1e-4))
    comp.append(("Acero de refuerzo (kg) recalculado vs. motor", abs(costo["kg"] - float(costo_motor["acero_kg"])), 1e-6))
    return dict(q=q, pk=pk, info=info, c_rs=c_rs, c_ee=c_ee, g=g, v_con=v_con, v_sin=v_sin, dc_max=dc_max,
                dc_lab=dc_lab, dc_det=dc_det, dc_na=dc_na, est=est, cap=cap, interfaz=interfaz, pant=pant, punta=punta,
                costo=costo, Nasi=Nasi, desplante=desplante, Ka_rankine=Ka_rankine, rd=rd_det, rd_ee=rd_det_ee,
                th_mo=th_mo, COMBOS=COMBOS, PHI_RES=PHI_RES, PHI_EXT=PHI_EXT, NORMA=NORMA, C_INT=C_INT, MU_INT=MU_INT,
                comprobacion=comp)


# ============================================================ figuras
def figura_cargas(D: dict, ruta: str) -> str:
    """Sección con los elementos numerados (centroides del motor) y las
    fuerzas principales (Resistencia/Servicio) con su punto de aplicación."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    q, g, c = D["q"], D["g"], D["c_rs"]
    X, Y = g["X"], g["Y"]
    Lp, B, Dz, H = q["Lp"], q["B"], q["D"], q["H"]
    ti, ts = q["tinf"], q["tsup"]
    hp, e1, e2, t1, t2, bp = q["hpar"], q["e1"], q["e2"], q["t1"], q["t2"], q["bpar"]
    xs = Lp + ti - ts - t1
    pts = [(0, 0), (B, 0), (B, Dz), (Lp + ti, Dz), (Lp + ti, H - hp - e1 - e2), (Lp + ti + t2, H - hp - e1),
           (Lp + ti + t2, H), (Lp + ti + t2 - bp, H), (Lp + ti + t2 - bp, H - hp), (xs, H - hp), (xs, H - hp - e1),
           (Lp + ti - ts, H - hp - e1 - e2), (Lp, Dz), (0, Dz), (0, 0)]
    pts = [(x + X, y + Y) for x, y in pts]
    fig, ax = plt.subplots(figsize=(7.2, 6.6))
    Bt, Ht = g["Bt"], g["Ht"]
    # relleno y suelo frontal
    ax.add_patch(plt.Polygon([(X + Lp + ti, Y + Dz), (Bt + 0.8, Y + Dz), (Bt + 0.8, Ht - q["hlosa"]),
                              (X + Lp + ti + t2, Ht - q["hlosa"]), (X + Lp + ti + t2, Y + H - hp - e1),
                              (X + Lp + ti, Y + H - hp - e1 - e2)], fc="#F3E5C8", ec="none", zorder=0))
    hf = float(q["hf_eff"]) + Y
    if hf > Y:
        ax.add_patch(plt.Rectangle((-0.6, Y + Dz if hf > Y + Dz else Y), X + Lp + 0.6, max(hf - (Y + Dz), 0),
                                   fc="#E9DDC4", ec="none", zorder=0))
    xs_, ys_ = zip(*pts)
    ax.fill(xs_, ys_, fc="#D5D8DC", ec="k", lw=1.4, zorder=1)
    if q.get("hc", 0) > 0:
        ax.add_patch(plt.Rectangle((0, 0), Bt, q["hc"], fc="#BFC5CC", ec="k", hatch="..", zorder=1))
    if q.get("hdent", 0) > 0:
        ax.add_patch(plt.Rectangle((X + Lp + ti / 2 - q["bdent"] / 2, -q["hdent"]), q["bdent"], q["hdent"],
                                   fc="#D5D8DC", ec="k", zorder=1))
    if q.get("hlosa", 0) > 0:
        ax.add_patch(plt.Rectangle((X + Lp + ti + t2, Ht - q["hlosa"]), g["Ltal"] - t2, q["hlosa"],
                                   fc="#AAB7B8", ec="k", lw=0.8, zorder=1))
    for k, (a, x, y, _) in g["dc"].items():
        if float(a) > 1e-9:
            ax.annotate(str(k), (float(x), float(y)), ha="center", va="center", fontsize=7.5, color="#1B3A6B",
                        fontweight="bold", bbox=dict(boxstyle="circle,pad=0.15", fc="w", ec="#1B3A6B", lw=0.6), zorder=5)
    for k, (a, x, y, _) in g["ev"].items():
        if float(a) > 1e-9:
            ax.annotate(str(k), (float(x), float(y)), ha="center", va="center", fontsize=7.5, color="#7E5109",
                        fontweight="bold", bbox=dict(boxstyle="square,pad=0.15", fc="w", ec="#7E5109", lw=0.6), zorder=5)
    xr = Bt + 0.9
    sc = 0.18
    for nom, Hh, yy, col in (("EH", c["EH"], c["yEH"], "#C0392B"), ("LS", c["LSx"], Ht / 2, "#E67E22"),
                             ("BR", q["BR"], Y + H + q["hBR"], "#8E44AD")):
        L = max(float(Hh) * sc, 0.35)
        ax.annotate("", xy=(Bt, float(yy)), xytext=(Bt + L + 0.6, float(yy)),
                    arrowprops=dict(arrowstyle="-|>", color=col, lw=1.6), zorder=6)
        ax.text(Bt + L + 0.65, float(yy), f"{nom} = {float(Hh):.2f} t/m\ny = {float(yy):.2f} m", fontsize=7,
                color=col, va="center")
    xseat = float(c["xseat"])
    ax.annotate("", xy=(xseat, Y + H - hp), xytext=(xseat, Y + H - hp + 1.4),
                arrowprops=dict(arrowstyle="-|>", color="#1B3A6B", lw=1.6), zorder=6)
    ax.text(xseat - 0.1, Y + H - hp + 1.45, f"PDC+PDW+PLL\nx = {xseat:.2f} m", fontsize=7, color="#1B3A6B",
            ha="right", va="bottom")
    zw = float(D["c_rs"]["hw"])
    if zw > 0:
        ax.axhline(zw, color="#2E86C1", ls=":", lw=1)
        ax.text(-0.55, zw + 0.05, f"NAME (hw = {zw:.2f} m)", color="#2E86C1", fontsize=7)
    ax.axhline(hf, color="#D35400", ls="-.", lw=0.9)
    ax.text(-0.55, hf + 0.05, f"nivel socavado (hf = {hf:.2f} m)", color="#D35400", fontsize=7)
    ax.plot([0], [0], "k+", ms=9)
    ax.text(0.05, -0.25, "origen (x = 0, y = 0)", fontsize=6.5)
    ax.set_aspect("equal")
    ax.set_xlim(-0.8, Bt + 4.2)
    ax.set_ylim(-max(q.get("hdent", 0), 0) - 0.6, Ht + 2.3)
    ax.set_xlabel("x desde la punta del cimiento (m)", fontsize=8)
    ax.set_ylabel("y desde la base del cimiento (m)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(alpha=0.25)
    ax.set_title("Elementos (círculo: DC concreto; cuadrado: EV suelo) y fuerzas no factoradas", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(ruta, dpi=170)
    plt.close(fig)
    return ruta


def figura_plano_acotado(D: dict, ruta: str, titulo: str = "") -> str:
    """Sección transversal acotada en fondo blanco (para imprimir), con las
    cotas de nivel: desplante, rasante, NAME, terreno al pie y nivel socavado."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    q, g = D["q"], D["g"]
    X, Y = g["X"], g["Y"]
    Lp, B, Dz, H = q["Lp"], q["B"], q["D"], q["H"]
    ti, ts = q["tinf"], q["tsup"]
    hp, e1, e2, t1, t2, bp = q["hpar"], q["e1"], q["e2"], q["t1"], q["t2"], q["bpar"]
    hc, ov, hd, bd = q.get("hc", 0.0), (q.get("ov", 0.0) if q.get("hc", 0) > 0 else 0.0), q.get("hdent", 0.0), q.get("bdent", 0.0)
    xs = Lp + ti - ts - t1
    pts = [(0, 0), (B, 0), (B, Dz), (Lp + ti, Dz), (Lp + ti, H - hp - e1 - e2), (Lp + ti + t2, H - hp - e1),
           (Lp + ti + t2, H), (Lp + ti + t2 - bp, H), (Lp + ti + t2 - bp, H - hp), (xs, H - hp), (xs, H - hp - e1),
           (Lp + ti - ts, H - hp - e1 - e2), (Lp, Dz), (0, Dz), (0, 0)]
    pts = [(x + X, y + Y) for x, y in pts]
    fig, ax = plt.subplots(figsize=(7.6, 7.4))
    ax.fill(*zip(*pts), fc="#D5D8DC", ec="k", lw=1.5, zorder=2)
    if hc > 0:
        ax.add_patch(plt.Rectangle((0, 0), B + 2 * ov, hc, fc="#E5E7E9", ec="k", hatch="..", lw=1.0, zorder=2))
    if hd > 0:
        ax.add_patch(plt.Rectangle((X + Lp + ti / 2 - bd / 2, -hd), bd, hd, fc="#D5D8DC", ec="k", lw=1.2, zorder=2))
    Ltal = g["Ltal"]
    if q.get("hlosa", 0) > 0:
        ax.add_patch(plt.Rectangle((X + Lp + ti + t2, Y + H - q["hlosa"]), Ltal - t2, q["hlosa"], fc="#AAB7B8",
                                   ec="k", lw=0.8, zorder=2))
    kw = dict(arrowprops=dict(arrowstyle="<->", lw=0.7, color="#1B3A6B", shrinkA=0, shrinkB=0))

    def cota_h(x1, x2, y, txt, dy=0.12, lado=None):
        ax.annotate("", xy=(x1, y), xytext=(x2, y), **kw)
        for x in (x1, x2):
            ax.plot([x, x], [y - 0.08, y + 0.08], color="#1B3A6B", lw=0.6)
        if lado == "izq":
            ax.text(x1 - 0.12, y, txt, ha="right", va="center", fontsize=7, color="#1B3A6B")
        else:
            ax.text((x1 + x2) / 2, y + dy, txt, ha="center", va="bottom", fontsize=7, color="#1B3A6B")

    def cota_v(x, y1, y2, txt, izq=True):
        ax.annotate("", xy=(x, y1), xytext=(x, y2), **kw)
        for y in (y1, y2):
            ax.plot([x - 0.08, x + 0.08], [y, y], color="#1B3A6B", lw=0.6)
        ax.text(x + (-0.1 if izq else 0.1), (y1 + y2) / 2, txt, ha="right" if izq else "left", va="center",
                fontsize=7, color="#1B3A6B", rotation=90 if izq else 0)

    yb = -max(hd, 0) - 0.45
    cota_h(X, X + Lp, yb, f"Lp = {Lp:.2f}")
    cota_h(X + Lp, X + Lp + ti, yb, f"t_inf = {ti:.2f}")
    cota_h(X + Lp + ti, X + B, yb, f"L_tal = {Ltal:.2f}")
    cota_h(X, X + B, yb - 0.55, f"B = {B:.2f} m")
    if hc > 0:
        cota_h(0, B + 2 * ov, yb - 1.1, f"Bt = B + 2·ov = {B + 2 * ov:.2f} (ov = {ov:.2f})")
    cota_h(X + Lp + ti - ts, X + Lp + ti, Y + H - hp - e1 - e2 - 0.35, f"t_sup = {ts:.2f}", lado="izq")
    cota_h(X + Lp + ti + t2 - bp, X + Lp + ti + t2, Y + H + 0.25, f"b_par = {bp:.2f}")
    cota_h(X + xs, X + Lp + ti + t2 - bp, Y + H - hp + 0.25, f"N = {g['N']:.2f}", lado="izq")
    xl = -0.55
    cota_v(xl, Y, Y + Dz, f"D = {Dz:.2f}")
    cota_v(xl, Y + Dz, Y + H, f"Hs = {H - Dz:.2f}")
    cota_v(xl - 0.6, Y, Y + H, f"H = {H:.2f} m")
    if hc > 0:
        cota_v(xl, 0, hc, f"hc = {hc:.2f}")
    if hd > 0:
        cota_v(X + Lp + ti / 2 + bd / 2 + 0.25, -hd, 0 if hc > 0 else Y, f"h_dent = {hd:.2f}", izq=False)
    xr = X + B + 0.35
    cota_v(xr, Y + H - hp, Y + H, f"h_par = {hp:.2f}", izq=False)
    cota_v(xr, Y + H - hp - e1, Y + H - hp, f"e1 = {e1:.2f}", izq=False)
    cota_v(xr, Y + H - hp - e1 - e2, Y + H - hp - e1, f"e2 = {e2:.2f}", izq=False)
    # cotas de nivel
    zb = q["z_base"]
    niveles = [(Y, f"desplante zapata {zb:.2f}", "k"), (Y + H, f"rasante {zb + H:.2f}", "k"),
               (q["z_front"] - zb + Y, f"terreno al pie {q['z_front']:.2f}", "#7E5109"),
               (q["z_front"] - q["scour_used"] - zb + Y, f"nivel socavado {q['z_front'] - q['scour_used']:.2f}", "#D35400")]
    if float(D["c_rs"]["hw"]) > 0:
        niveles.append((D["info"]["cota_name"] - zb + Y, f"NAME {D['info']['cota_name']:.2f}", "#2E86C1"))
    if hc > 0:
        niveles.append((0, f"fondo ciclópeo {zb - hc:.2f}", "k"))
    xn0, xn1 = X + B + 2.4, X + B + 5.6
    for y, txt, col in niveles:
        ax.plot([xn0 - 0.3, xn1], [y, y], color=col, lw=0.7, ls="--" if col != "k" else ":")
        ax.plot([xn0], [y], marker="v", color=col, ms=5)
        ax.text(xn0 + 0.15, y + 0.06, txt + " msnm", fontsize=6.8, color=col, va="bottom")
    ax.set_aspect("equal")
    ax.set_xlim(-1.6, xn1 + 0.2)
    ax.set_ylim(yb - (1.6 if hc > 0 else 1.1), Y + H + 0.9)
    ax.axis("off")
    if titulo:
        ax.set_title(titulo, fontsize=9)
    fig.tight_layout()
    fig.savefig(ruta, dpi=180)
    plt.close(fig)
    return ruta


def figura_presiones(D: dict, ruta: str) -> str:
    """Diagrama de presiones horizontales sobre la altura total (Resistencia)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    q, c = D["q"], D["c_rs"]
    H = float(c["Ht"]); hw = float(c["hw"]); gs = q["gs"]; gw = D["info"]["gw"]
    Ka = float(c["Ka"])
    z = np.linspace(0, H, 300)
    sv = np.where(z <= H - hw, gs * z, gs * (H - hw) + (gs - gw) * (z - (H - hw)))
    eh = Ka * sv
    ls = np.full_like(z, Ka * gs * q["heq"])
    fig, ax = plt.subplots(figsize=(5.0, 4.6))
    ax.plot(eh, z, color="#C0392B", label="EH = Ka·σ'v (relleno sumergido bajo el NAME)")
    ax.plot(eh + ls, z, color="#E67E22", label="EH + LS (Ka·γs·heq)")
    ax.fill_betweenx(z, 0, eh, color="#C0392B", alpha=0.12)
    if hw > 0:
        ax.axhline(H - hw, ls=":", c="#2E86C1", lw=1)
        ax.text(0.02, H - hw - 0.08, "NAME", color="#2E86C1", fontsize=7)
    ax.invert_yaxis()
    ax.set_xlabel("presión horizontal (t/m²)", fontsize=8)
    ax.set_ylabel("profundidad desde la corona (m)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.set_title(f"Ka = {Ka:.4f}; heq = {q['heq']:.3f} m; H total = {H:.2f} m", fontsize=8.5)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=6.8, loc="lower left")
    fig.tight_layout()
    fig.savefig(ruta, dpi=170)
    plt.close(fig)
    return ruta


def figura_convergencia(resultado: dict, ruta: str):
    hist = resultado.get("historial") or []
    if not hist:
        return None
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    xs = [h.get("gen", h.get("it", i)) for i, h in enumerate(hist)]
    ys = [h.get("mejor_costo") for h in hist]
    if not any(y is not None and y == y for y in ys):
        return None
    fig, ax = plt.subplots(figsize=(5.6, 3.0))
    ax.plot(xs, ys, color="#1B3A6B", lw=1.5)
    ax.set_xlabel("generación / iteración", fontsize=8)
    ax.set_ylabel("mejor costo factible (S/ por m)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(alpha=0.3)
    ax.set_title(f"Convergencia {resultado.get('algoritmo', '')}", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)
    return ruta


# ============================================================ PDF
def _encabezado_pie(titulo_corto):
    def dibujar(canvas, doc):
        from core.reporte_estribo import _fuente_unicode
        normal, _ = _fuente_unicode()
        canvas.saveState()
        canvas.setStrokeColor(NAVY)
        canvas.setLineWidth(0.6)
        w, h = A4
        canvas.line(2 * cm, h - 1.35 * cm, w - 2 * cm, h - 1.35 * cm)
        canvas.setFont(normal, 7.5)
        canvas.setFillColor(GRIS)
        canvas.drawString(2 * cm, h - 1.2 * cm, "SOCAV HN · Memoria de cálculo del estribo en voladizo")
        #  el título del caso se recorta para no montarse sobre el texto de la izquierda
        t = titulo_corto if len(titulo_corto) <= 62 else titulo_corto[:59].rstrip() + "…"
        canvas.drawRightString(w - 2 * cm, h - 1.2 * cm, t)
        canvas.line(2 * cm, 1.35 * cm, w - 2 * cm, 1.35 * cm)
        canvas.drawString(2 * cm, 1.0 * cm, NORMA[:110])
        canvas.drawRightString(w - 2 * cm, 1.0 * cm, f"Página {doc.page}")
        canvas.restoreState()
    return dibujar


def generar_memoria_pdf(ruta, caso: dict, resultado: dict, proyecto: dict | None = None,
                        ruta_diagrama: str | None = None, avisos: list | None = None,
                        diagnostico: dict | None = None) -> dict:
    """Genera la memoria de cálculo. caso = CasoDiseno.a_dict(); resultado =
    ejecutar_optimizacion() o verificar_diseno(); diagnostico =
    core.diagnostico.diagnostico_verificacion() (modo verificación).
    Devuelve los detalles calculados (incluida la comprobación interna)."""
    from core.reporte_estribo import NOMBRES_BETA
    from core.valores_defecto import categoria, fuente, TEXTO_CATEGORIA
    D = calcular_detalles(caso, resultado)
    q, info, est_ac = D["q"], D["info"], D["est"]
    es_verif = resultado.get("modo") == "verificacion"
    proyecto = proyecto or {}
    est = _estilos()
    nombre = proyecto.get("proyecto") or caso.get("nombre") or "(sin nombre)"
    lado = caso.get("lado_estribo") or "(sin elegir)"
    ubic = ", ".join(x for x in (proyecto.get("distrito"), proyecto.get("provincia"), proyecto.get("departamento")) if x)
    try:
        from backend.orquestador import caso_validacion, origen_precios
        validacion = caso_validacion(caso)
        origen = origen_precios(info["costos"])
    except Exception:  # noqa: BLE001
        validacion, origen = None, ""
    tmp = tempfile.mkdtemp(prefix="socav_memoria_")
    E = []
    P = lambda t, s="normal": Paragraph(t, est[s])  # noqa: E731
    Fm = lambda t: Paragraph(t, est["formula"])      # noqa: E731
    Rf = lambda t: Paragraph("Referencia: " + t, est["ref"])  # noqa: E731

    # ---------------------------------------------------------- portada
    E.append(Spacer(1, 2.2 * cm))
    E.append(P("MEMORIA DE CÁLCULO ESTRUCTURAL", "portada"))
    E.append(P("ESTRIBO DE CONCRETO ARMADO EN VOLADIZO", "portada"))
    E.append(Spacer(1, 0.8 * cm))
    E.append(P(escape(f"Proyecto: {nombre}"), "centro"))
    E.append(P(escape(f"Estribo {lado}" + (f" · {ubic}" if ubic else "")), "centro"))
    modo_txt = ("Verificación de un diseño existente (las medidas son las del diseño revisado; no se optimizó)"
                if es_verif else f"Diseño optimizado: algoritmo {resultado.get('algoritmo', '')}, costo directo mínimo "
                                 "que cumple todas las verificaciones")
    E.append(P(escape(modo_txt), "centro"))
    E.append(Spacer(1, 0.8 * cm))
    cumple = bool(resultado.get("cumple"))
    if es_verif and diagnostico:
        ver_txt = diagnostico.get("titulo", "")
        col = FONDO_NO if diagnostico.get("estado") == "mal_disenado" else (
            FONDO_AV if diagnostico.get("color") == "warning" else FONDO_OK)
    else:
        ver_txt = ("EL ESTRIBO CUMPLE todas las verificaciones" if cumple else "EL ESTRIBO NO CUMPLE: "
                   + "; ".join(resultado.get("motivos") or []))
        col = FONDO_OK if cumple else FONDO_NO
    if resultado.get("por_norma") and not (es_verif and diagnostico):
        #  norma "Ambas" (core/envolvente_normas.py)
        ver_txt = ("EL ESTRIBO CUMPLE AMBAS NORMAS: Manual de Puentes MTC 2018 y AASHTO LRFD 2020" if cumple
                   else "EL ESTRIBO NO CUMPLE: " + str(resultado.get("veredicto_normas", "")).lower())
        col = FONDO_OK if cumple else FONDO_NO
    tv = Table([[Paragraph(escape(ver_txt), est["veredicto"])]], colWidths=[ANCHO])
    tv.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), col), ("BOX", (0, 0), (-1, -1), 0.8, NAVY),
                            ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    E.append(tv)
    if not es_verif:
        # "Diseño recomendado para sus datos": el
        # mismo resumen del recuadro del Paso 4, en la primera página.
        from core.resumen_diseno import filas_pdf, resumen as _resumen_rec
        E.append(Spacer(1, 0.3 * cm))
        E.append(P("Diseño recomendado para sus datos", "h3"))
        E.append(_tabla([["Dato", "Valor"]] + [[escape(str(a_)), escape(str(b_))] for a_, b_ in
                                                filas_pdf(_resumen_rec(resultado))],
                        est, anchos=[6 * cm, 11 * cm]))
        E.append(Spacer(1, 0.3 * cm))
    else:
        E.append(Spacer(1, 0.8 * cm))
    norma_txt = NORMA
    if resultado.get("por_norma"):
        norma_txt = ("Manual de Puentes MTC 2018 (MC-04-16) y AASHTO LRFD Bridge Design Specifications, 9.ª ed. "
                     "(2020), a la vez: el diseño debe cumplir las dos. El cálculo paso a paso de esta memoria se "
                     "presenta con el Manual MTC 2018; la corroboración con AASHTO LRFD 2020 (mismas cargas y "
                     "combinaciones; cambian los factores φ de la zapata y kh) está en la sección 1.")
    filas = [["Dato", "Valor"],
             ["Normas", escape(norma_txt)],
             ["Unidades", "toneladas-fuerza (t), metros (m), grados (°); fuerzas y momentos por metro de estribo"],
             ["Software", "SOCAV HN, software de apoyo al artículo: motor AASHTO LRFD + confiabilidad Monte Carlo"],
             ["Fecha de cálculo", f"{datetime.now():%d-%m-%Y %H:%M}"]]
    if validacion:
        filas.append(["Caso de ejemplo", "datos sintéticos ilustrativos (no corresponden a ningún expediente)"])
    E.append(_tabla(filas, est, anchos=[4 * cm, 13 * cm]))
    E.append(Spacer(1, 0.5 * cm))
    E.append(P("Contenido: 1. Resumen y conclusión · 2. Datos de entrada y su fuente · 3. Geometría · "
               "4. Cargas no factoradas · 5. Combinaciones de carga LRFD · 6. Estabilidad por combinación · "
               "7. Desplante bajo la socavación y asiento de la cajuela · 8. Diseño estructural · "
               "9. Confiabilidad β · 10. Cantidades de obra y costo directo · 11. "
               + ("Diagnóstico del diseño verificado" if es_verif else "Optimización y restricciones activas")
               + " · 12. Comprobación interna y alcance · Anexo: tabla completa D/C.", "aviso"))
    E.append(PageBreak())

    # ---------------------------------------------------------- 1. resumen
    E.append(P("1. Resumen y conclusión", "h1"))
    bs = resultado.get("betas_sismo") or {}
    dsp = D["desplante"]
    costo = resultado.get("costo")
    filas = [["Magnitud", "Valor", "Estado"],
             [("D/C máximo Manual MTC 2018 (estabilidad)" if resultado.get("por_norma") else
               "D/C máximo AASHTO LRFD (estabilidad)"), _f(D["dc_max"]), _estado(D["dc_max"])],
             ["Verificación que controla", escape(_etq_max(D["dc_lab"])), ""],
             ["Desplante bajo el nivel socavado (mín. 1.00 m)", f"{dsp['margen']:.2f} m",
              "CUMPLE" if dsp["cumple"] else "NO CUMPLE"]]
    for sec, nom in (("pantalla", "Pantalla"), ("talon", "Talón"), ("punta", "Punta")):
        e = est_ac[sec]
        ok = e["s"] >= 0.10 and e.get("ok_corte", False) and e.get("ok_fis", True)
        filas.append([f"{nom}: acero principal y cortante",
                      f"Ø {e['barra']}\" @ {e['s'] * 100:.0f} cm · Vu/φVc = {_f(e['Vu'] / e['phiVc'] if e['phiVc'] else float('nan'), 2)}",
                      "CUMPLE" if ok else "NO CUMPLE"])
    if bs:
        bmin = min(bs.get(k, 99) for k in ("sli", "ecc", "bea"))
        filas.append([f"β mínimo con sismo (objetivo {info['beta_obj']:.1f})", _f(bmin, 2),
                      ("CUMPLE" if bmin >= info["beta_obj"] else ("NO CUMPLE" if info["criterio"] == "confiabilidad"
                                                                  else "informativo"))])
        filas.append(["β del sistema con sismo", _f(bs.get("sys"), 2), "informativo"])
    filas.append(["Costo directo por metro de estribo", f"S/ {D['costo']['total']:,.2f}", ""])
    res = {i: _fondo(1.0 if r[2] == "CUMPLE" else 2.0) for i, r in enumerate(filas) if i and r[2] in ("CUMPLE", "NO CUMPLE")}
    E.append(_tabla(filas, est, anchos=[7 * cm, 6.8 * cm, 3.2 * cm], resaltar=res))
    E.append(Spacer(1, 4))
    dims = resultado.get("mejor_diseno") or {}
    E.append(P(escape(
        "Dimensiones " + ("verificadas" if es_verif else "óptimas") + f": B = {q['B']:.2f} m, Lp = {q['Lp']:.2f} m, "
        f"L talón = {q['B'] - q['Lp'] - q['tinf']:.2f} m, D = {q['D']:.2f} m, t_inf = {q['tinf']:.2f} m, "
        f"t_sup = {q['tsup']:.2f} m, ciclópeo hc = {q.get('hc', 0):.2f} m (vuelo {q.get('ov', 0):.2f} m), "
        f"dentellón h = {q.get('hdent', 0):.2f} m (b = {q.get('bdent', 0):.2f} m).")))
    E.append(P(escape(_conclusion(resultado, D, diagnostico, es_verif, origen)), "normal"))
    if resultado.get("por_norma"):
        E += _seccion_dos_normas(resultado, est)

    # ---------------------------------------------------------- 2. entradas
    E.append(PageBreak())
    E.append(P("2. Datos de entrada y su fuente", "h1"))
    E.append(P("Cada dato indica su fuente. \"Dato del sitio\" = valor propio del puente que el proyectista debe "
               "obtener de sus estudios (topografía, hidrología, EMS, superestructura); \"típico\" = valor por "
               "defecto documentado del programa.", "aviso"))
    for titulo, campos in ENTRADAS:
        filas = [[titulo, "Símbolo", "Valor", "Unidad", "Fuente"]]
        for clave, etq, sim, uni, dec in campos:
            v = caso.get(clave)
            if v is None and clave in ("cota_terreno", "cota_agua_media", "L_puente"):
                vtxt = {"cota_terreno": "= z_front", "cota_agua_media": "= NAME", "L_puente": "no verificado"}[clave]
            else:
                vtxt = _f(v, dec)
            filas.append([escape(etq), escape(sim), vtxt, uni, escape(_fuente_dato(clave, validacion, categoria, fuente,
                                                                                    TEXTO_CATEGORIA))])
        E.append(_tabla(filas, est, anchos=[5.0 * cm, 1.9 * cm, 1.8 * cm, 1.4 * cm, 6.9 * cm]))
        E.append(Spacer(1, 5))
    tipo_s = {"c-phi": "c-φ en esfuerzos totales (triaxial UU)", "cohesivo": "cohesivo no drenado (φ = 0, c = Su)",
              "granular": "granular drenado"}.get(q.get("tipo_suelo"), q.get("tipo_suelo"))
    filas = [["Opción / dato derivado", "Valor", "Fórmula o fuente"],
             ["Tipo de suelo de fundación", escape(tipo_s), "AASHTO 10.6.3.1.2a y 10.6.3.4"],
             ["Criterio de diseño", "AASHTO LRFD + β ≥ %.1f" % info["beta_obj"] if info["criterio"] == "confiabilidad"
              else "Determinista AASHTO LRFD (β informativo)", "Basha y Sivakumar Babu (2010)"],
             ["Altura de suelo frontal sobre la base de la zapata hf", f"{q['hf']:.3f} m", "z_front − z_base"],
             ["Socavación usada (Resistencia y Servicio)", f"{q['scour_used']:.3f} m", "general + local"],
             ["Suelo frontal remanente tras socavación hf,ef", f"{q['hf_eff']:.3f} m", "max(hf − ys, 0)"],
             ["Socavación combinada con el sismo", f"{q.get('scour_sismo', 0):.3f} m",
              escape(f"opción \"{info['meta'].get('socavacion_sismo') or 'mitad'}\", AASHTO C3.4.1")],
             ["Lámina de agua sobre la base (NAME) hw", f"{float(D['c_rs']['hw']):.3f} m", "NAME − (z_base − hc)"],
             ["Lámina de agua en Evento Extremo I", f"{float(D['c_ee']['hw']):.3f} m",
              "agua media − (z_base − hc), AASHTO C11.5.6"],
             ["Altura equivalente de sobrecarga heq", f"{q['heq']:.3f} m", "AASHTO Tabla 3.11.6.4-1 (interpolada con H)"],
             ["Coeficiente sísmico kh0 = F_pga·PGA", f"{float(D['c_rs']['kh0']):.4f}", "AASHTO 11.6.5.2.1"],
             ["Coeficiente sísmico de diseño kh", f"{float(D['c_rs']['kh']):.4f}", "kh = (kh/kh0)·kh0, AASHTO 11.6.5.2.2"]]
    E.append(_tabla(filas, est, anchos=[6.5 * cm, 3.5 * cm, 7 * cm]))
    cu = info["costos"]
    if cu:
        E.append(Spacer(1, 5))
        nom_cu = dict(conc_zap="Concreto de zapata (S/ por m³)", conc_pant="Concreto de pantalla (S/ por m³)",
                      ciclopeo="Concreto ciclópeo (S/ por m³)", acero="Acero de refuerzo (S/ por kg)",
                      enc_pant="Encofrado de pantalla (S/ por m²)", enc_zap="Encofrado de zapata (S/ por m²)",
                      excav="Excavación (S/ por m³)", elimin="Eliminación (S/ por m³)",
                      relleno="Relleno de préstamo (S/ por m³)")
        filas = [["Precio unitario (costo directo)", "S/", "Fuente"]] + [
            [nom_cu.get(k, k), _f(v, 2), escape(origen)] for k, v in cu.items()]
        E.append(_tabla(filas, est, anchos=[6 * cm, 2 * cm, 9 * cm]))

    # ---------------------------------------------------------- 3. geometría
    E.append(PageBreak())
    E.append(P("3. Geometría", "h1"))
    g = D["g"]
    filas = [["Dimensión", "Símbolo", "Valor (m)"],
             ["Ancho de zapata", "B", _f(q["B"], 2)], ["Longitud de la punta", "Lp", _f(q["Lp"], 2)],
             ["Longitud del talón (B − Lp − t_inf)", "L_tal", _f(g["Ltal"], 2)], ["Espesor de zapata", "D", _f(q["D"], 2)],
             ["Espesor inferior de la pantalla", "t_inf", _f(q["tinf"], 2)],
             ["Espesor superior de la pantalla", "t_sup", _f(q["tsup"], 2)],
             ["Altura de la pantalla (H − D)", "Hs", _f(g["Hs"], 2)],
             ["Ancho del asiento de la cajuela (t2 + t_sup + t1 − b_par)", "N", _f(g["N"], 3)],
             ["Concreto ciclópeo: alto / vuelo a cada lado", "hc / ov", f"{q.get('hc', 0):.2f} / {q.get('ov', 0):.2f}"],
             ["Dentellón: alto / ancho", "h_dent / b_dent", f"{q.get('hdent', 0):.2f} / {q.get('bdent', 0):.2f}"],
             ["Altura total del sistema (H + hc)", "Ht", _f(g["Ht"], 2)], ["Ancho del cimiento (B + 2·ov)", "Bt", _f(g["Bt"], 2)]]
    E.append(_tabla(filas, est, anchos=[10 * cm, 3 * cm, 4 * cm]))
    # Figura 1: plano acotado propio en fondo blanco (imprimible). ruta_diagrama
    # (dibujo de la pantalla, fondo oscuro) se acepta por compatibilidad pero no se usa.
    fig1 = figura_plano_acotado(D, os.path.join(tmp, "plano.png"))
    img = Image(fig1)
    w = 15.0 * cm
    img.drawHeight = w * img.imageHeight / img.imageWidth
    img.drawWidth = w
    E.append(Spacer(1, 6))
    E.append(KeepTogether([P("Figura 1. Sección transversal acotada del estribo "
                             + ("verificado" if es_verif else "óptimo") + " (medidas en m, cotas en msnm).",
                             "aviso"), img]))
    fig2 = figura_cargas(D, os.path.join(tmp, "cargas.png"))
    img = Image(fig2)
    w = 14.5 * cm
    img.drawHeight = w * img.imageHeight / img.imageWidth
    img.drawWidth = w
    E.append(CondPageBreak(12 * cm))
    E.append(KeepTogether([P("Figura 2. Elementos de peso propio (numerados como en la tabla 4.1) y fuerzas "
                             "no factoradas de Resistencia/Servicio. Origen en la punta inferior del cimiento.",
                             "aviso"), img]))

    # ---------------------------------------------------------- 4. cargas
    E.append(PageBreak())
    E.append(P("4. Cargas no factoradas (por metro de estribo)", "h1"))
    E.append(P("4.1 Peso propio del estribo (DC) y del relleno y suelo (EV)", "h3"))
    filas = [["N.º", "Elemento", "Área (m²)", "γ (t/m³)", "W (t/m)", "x (m)", "W·x (t·m/m)", "y (m)"]]
    tot = {"DC": [0, 0], "EV": [0, 0]}
    for tipo, els, desc in (("DC", g["dc"], DESC_DC), ("EV", g["ev"], DESC_EV)):
        for k, (a, x, y, gam) in els.items():
            a, x, y = float(a), float(x), float(y)
            if a <= 1e-12:
                continue
            W = a * gam
            tot[tipo][0] += W
            tot[tipo][1] += W * x
            filas.append([f"{tipo} {k}", escape(desc.get(k, "")), _f(a, 4), _f(gam, 3), _f(W, 3), _f(x, 3),
                          _f(W * x, 3), _f(y, 3)])
        filas.append(["", f"<b>Total {tipo}</b>", "", "", f"<b>{_f(tot[tipo][0], 3)}</b>",
                      f"<b>{_f(tot[tipo][1] / tot[tipo][0] if tot[tipo][0] else 0, 3)}</b>",
                      f"<b>{_f(tot[tipo][1], 3)}</b>", ""])
    E.append(_tabla(filas, est, anchos=[1.5 * cm, 5.0 * cm, 1.7 * cm, 1.5 * cm, 1.7 * cm, 1.6 * cm, 2.2 * cm, 1.8 * cm]))
    E.append(P("W = área·γ; x, y = centroide de cada elemento desde la punta y la base del cimiento. El suelo frontal "
               "(11, 12, 17) es el remanente después de la socavación, con γf,sat (la subpresión se cuenta aparte "
               "como WA).", "aviso"))
    E.append(Rf("AASHTO 3.5.1 (DC, EV) y Tabla 3.5.1-1 (pesos unitarios)."))

    c, ce = D["c_rs"], D["c_ee"]
    E.append(P("4.2 Reacciones de la superestructura", "h3"))
    E.append(Fm(f"Se aplican en el centro del asiento: x_seat = X + xs + N/2 = <b>{float(c['xseat']):.3f} m</b>. "
                f"PDC = {q['PDC']:.4f} t/m; PDW = {q['PDW']:.4f} t/m; PLL+IM = {q['PLL']:.4f} t/m; "
                f"BR = {q['BR']:.4f} t/m aplicado a h_BR = {q['hBR']:.2f} m sobre la rasante "
                f"(y = {g['Y'] + q['H'] + q['hBR']:.3f} m)."))
    E.append(Rf("AASHTO 3.6.1 (LL+IM, dato del análisis de la superestructura) y 3.6.4 (BR)."))

    E.append(P("4.3 Empuje activo del relleno (EH), Coulomb", "h3"))
    Ka = float(c["Ka"])
    E.append(Fm("K<sub>a</sub> = sen²(θ+φ) / { sen²θ · sen(θ−δ) · [1 + √( sen(φ+δ)·sen(φ−β) / (sen(θ−δ)·sen(θ+β)) )]² }"))
    E.append(Fm(f"Con φ = {q['phi']:.2f}°, δ = {q['delta']:.2f}°, β = {q.get('beta', 0):.2f}°, "
                f"θ = {q.get('theta', 90):.2f}°: <b>K<sub>a</sub> = {Ka:.4f}</b>"
                + (f" (con δ = 0, β = 0 y θ = 90° coincide con Rankine tan²(45° − φ/2) = {D['Ka_rankine']:.4f})"
                   if abs(q['delta']) < 1e-9 and abs(q.get('beta', 0)) < 1e-9 and abs(q.get('theta', 90) - 90) < 1e-9 else "")))
    Ht, hw = float(c["Ht"]), float(c["hw"])
    gs = q["gs"]
    I_ef = float(c["EH"]) / Ka
    E.append(Fm("Integral de la presión vertical efectiva con el relleno sumergido bajo la lámina de agua hw "
                "(el agua se equilibra a ambos lados): I = γs(H−hw)²/2 + γs(H−hw)·hw + (γs−γw)·hw²/2"))
    E.append(Fm(f"H = Ht = {Ht:.3f} m, hw = {hw:.3f} m, γs = {gs:.3f} t/m³: I = {I_ef:.3f} t/m → "
                f"<b>EH = K<sub>a</sub>·I = {float(c['EH']):.3f} t/m</b>, aplicado a y = {float(c['yEH']):.3f} m."))
    if abs(float(ce["hw"]) - hw) > 1e-9:
        E.append(Fm(f"En Evento Extremo I (agua media, hw = {float(ce['hw']):.3f} m): EH = {float(ce['EH']):.3f} t/m "
                    f"a y = {float(ce['yEH']):.3f} m."))
    fp = figura_presiones(D, os.path.join(tmp, "presiones.png"))
    img = Image(fp)
    w = 9.5 * cm
    img.drawHeight = w * img.imageHeight / img.imageWidth
    img.drawWidth = w
    E.append(img)
    E.append(Rf("AASHTO 3.11.5.3 (Ec. 3.11.5.3-1 y -2) y 3.11.3 (presión del agua)."))

    E.append(P("4.4 Sobrecarga viva (LS)", "h3"))
    E.append(Fm(f"heq = {q['heq']:.3f} m (Tabla 3.11.6.4-1, interpolada con H = {q['H']:.2f} m)."))
    E.append(Fm(f"Horizontal: <b>LS<sub>x</sub> = K<sub>a</sub>·γs·heq·Ht = {Ka:.4f}·{gs:.3f}·{q['heq']:.3f}·{Ht:.3f} = "
                f"{float(c['LSx']):.3f} t/m</b>, a y = Ht/2 = {Ht / 2:.3f} m."))
    E.append(Fm(f"Vertical sobre el talón: <b>LS<sub>y</sub> = heq·(L_tal − t2 + X)·γs = {float(c['LSy']):.3f} t/m</b>."))
    E.append(Rf("AASHTO 3.11.6.4."))

    E.append(P("4.5 Sismo (EQ): Mononobe-Okabe e inercia", "h3"))
    kh, kh0 = float(c["kh"]), float(c["kh0"])
    E.append(Fm(f"kh0 = F_pga·PGA = {q['Fpga']:.3f}·{q['PGA']:.3f} = {kh0:.4f}; "
                f"<b>kh = {kh / kh0 if kh0 else 0.0:.2f}·kh0 = {kh:.4f}</b>; kv = 0; θ<sub>MO</sub> = atan(kh/(1 − kv)) = {D['th_mo']:.3f}°."))
    E.append(Fm("K<sub>AE</sub> = cos²(φ − θ<sub>MO</sub> − β<sub>w</sub>) / { cosθ<sub>MO</sub>·cos²β<sub>w</sub>·"
                "cos(δ + β<sub>w</sub> + θ<sub>MO</sub>)·[1 + √( sen(φ+δ)·sen(φ − θ<sub>MO</sub> − i) / "
                "(cos(δ + β<sub>w</sub> + θ<sub>MO</sub>)·cos(i − β<sub>w</sub>)) )]² }"))
    E.append(Fm(f"Con β<sub>w</sub> = 90° − θ = {90 - q.get('theta', 90):.2f}° e i = β = {q.get('beta', 0):.2f}°: "
                f"<b>K<sub>AE</sub> = {float(c['KAE']):.4f}</b>."))
    filas = [["Magnitud (Evento Extremo I)", "Fórmula", "Valor"],
             ["Empuje sísmico total P<sub>AE</sub>", "K<sub>AE</sub>·I", f"{float(ce['PAE']):.3f} t/m"],
             ["Empuje estático EH (mismo nivel de agua)", "K<sub>a</sub>·I", f"{float(ce['EH']):.3f} t/m"],
             ["Inercia del muro y relleno sobre el talón P<sub>IR</sub>", "kh·(W<sub>DC</sub> + W<sub>EV 8,9,10,16</sub>)",
              f"{float(ce['PIR']):.3f} t/m a y = {float(ce['yPIR']):.3f} m"],
             ["Caso 1: P<sub>AE</sub> + 0.5·P<sub>IR</sub>", "AASHTO 11.6.5.1", f"{float(ce['PAE']) + 0.5 * float(ce['PIR']):.3f} t/m"],
             ["Caso 2: max(0.5·P<sub>AE</sub>, EH) + P<sub>IR</sub>", "AASHTO 11.6.5.1",
              f"{max(0.5 * float(ce['PAE']), float(ce['EH'])) + float(ce['PIR']):.3f} t/m"],
             ["Caso que gobierna", "el mayor", "Caso 1" if bool(ce["caso1"]) else "Caso 2"],
             ["Incremento sísmico del empuje ΔP<sub>AE</sub> (EQ)", "P<sub>AE</sub> − EH (caso 1)",
              f"{float(ce['EQt']):.3f} t/m a Ht/2 = {float(ce['Ht']) / 2:.3f} m"],
             ["Inercia aplicada P<sub>IR,f</sub>", "0.5·P<sub>IR</sub> (caso 1) o P<sub>IR</sub>", f"{float(ce['PIRf']):.3f} t/m"],
             ["Fuerza sísmica de la superestructura P<sub>EQ</sub>", "(PDC + PDW)·kh0, AASHTO 3.10.9",
              f"{float(ce['PEQ']):.3f} t/m a y = {g['Y'] + q['H'] - q['hpar']:.3f} m"]]
    E.append(_tabla(filas, est, anchos=[7 * cm, 5 * cm, 5 * cm]))
    E.append(Rf("AASHTO 11.6.5.1, 11.6.5.2, A11.3.1 (Mononobe-Okabe) y 3.10.9."))

    E.append(P("4.6 Agua: subpresión (WA)", "h3"))
    E.append(Fm(f"U = γw·hw·Bt = {info['gw']:.2f}·{hw:.3f}·{float(c['Bt']):.3f} = <b>{float(c['U']):.3f} t/m</b> "
                f"(Resistencia y Servicio), aplicada a Bt/2 = {float(c['Bt']) / 2:.3f} m; en Evento Extremo I "
                f"U = {float(ce['U']):.3f} t/m."))
    E.append(Rf("AASHTO 3.7.1 y 10.6.1.6 (NAME en Resistencia y Servicio); C11.5.6 (agua media en sismo)."))

    E.append(P("4.7 Resumen de cargas no factoradas", "h3"))
    filas = [["Carga vertical", "V (t/m) Res./Serv.", "x (m)", "V (t/m) Ev. Ext.", "x (m)"]]
    for i, ((t, v, x), (_, v2, x2)) in enumerate(zip(c["V"], ce["V"])):
        filas.append([NOMBRE_V.get(i, t), _f(v, 3), _f(x, 3), _f(v2, 3), _f(x2, 3)])
    filas.append(["<b>Carga horizontal</b>", "<b>H (t/m)</b>", "<b>y (m)</b>", "<b>H (t/m)</b>", "<b>y (m)</b>"])
    for i, ((t, h, y), (_, h2, y2)) in enumerate(zip(c["H"], ce["H"])):
        filas.append([NOMBRE_H.get(i, t), _f(h, 3), _f(y, 3), _f(h2, 3), _f(y2, 3)])
    E.append(_tabla(filas, est, anchos=[6.6 * cm, 2.8 * cm, 2 * cm, 3.4 * cm, 2.2 * cm],
                    resaltar={len(c["V"]) + 1: colors.HexColor("#E5E8EE")}))
    E.append(P("En Resistencia y Servicio el sismo no actúa (γEQ = 0). " + (
        "Con el Manual MTC 2018 la columna de Evento Extremo usa el NAME y la socavación total (Art. 2.8.1.1.5, "
        "p. 240: nivel freático mayor esperado), igual que Resistencia; donde esta memoria dice \"agua media\" "
        "debe leerse NAME." if D.get("NORMA") == "MTC2018" else
        "La columna de Evento Extremo usa el agua media y la socavación combinada con el sismo (AASHTO C11.5.6 y "
        "C3.4.1)."), "aviso"))

    # ---------------------------------------------------------- 5. combinaciones
    E.append(PageBreak())
    E.append(P("5. Combinaciones de carga LRFD y factores", "h1"))
    tipos = ["DC", "DW", "EV", "LL", "LSy", "LSx", "EH", "EQ", "BR", "WA"]
    filas = [["Combinación"] + tipos]
    for k, cb in D["COMBOS"].items():
        filas.append([escape(k)] + [f"{cb[t]:.2f}" for t in tipos])
    E.append(_tabla(filas, est, anchos=[2.6 * cm] + [1.44 * cm] * 10))
    E.append(Spacer(1, 3))
    for k, nom in NOMBRE_COMBO.items():
        E.append(P(escape(f"{k}: {nom}."), "aviso"))
    E.append(Rf("AASHTO Tablas 3.4.1-1 y 3.4.1-2 (= Manual de Puentes MTC 2018, Tabla 2.4.5.3.1-1). "
                "EV_I_LL0: AASHTO 10.6.4.2 (si la carga viva reduce la excentricidad, γEQ = 0 para LL)."))
    #  referencia según la norma del caso
    REF_PHI = ("Manual MTC 2018: Tabla 2.8.1.1.12.6-1 (p. 247); EE: Art. 2.8.1.1.14.1 (p. 247) → AASHTO 11.5.8"
               if D.get("NORMA") == "MTC2018" else "AASHTO 2020: Tabla 11.5.7-1; 11.5.8")
    filas = [["Factor de resistencia", "Resistencia y Servicio", "Evento Extremo", "Referencia"],
             ["φb capacidad portante", _f(D["PHI_RES"]["phi_b"], 2), _f(D["PHI_EXT"]["phi_b"], 2), REF_PHI],
             ["φτ deslizamiento (fricción y cohesión)", _f(D["PHI_RES"]["phi_tau"], 2), _f(D["PHI_EXT"]["phi_tau"], 2),
              REF_PHI],
             ["φep resistencia pasiva (dentellón)", _f(D["PHI_RES"]["phi_ep"], 2), _f(D["PHI_EXT"]["phi_ep"], 2),
              REF_PHI]]
    E.append(_tabla(filas, est, anchos=[6 * cm, 3.5 * cm, 3 * cm, 4.5 * cm]))
    E.append(P("El empuje pasivo del suelo frontal sobre la zapata no se cuenta en el diseño LRFD: se pierde con la "
               "socavación (AASHTO C10.6.3.4). Sí se cuenta el pasivo frente al dentellón, que queda bajo la cota "
               "socavada.", "aviso"))

    # ---------------------------------------------------------- 6. estabilidad
    E.append(PageBreak())
    E.append(P("6. Verificación de estabilidad por combinación (con superestructura)", "h1"))
    E.append(P("Momentos respecto de la punta inferior del cimiento (x = 0). x0 = (ΣMv − ΣMh)/ΣV; e = Bt/2 − x0 "
               "(positiva hacia la punta). B′ = Bt − 2|e| (presión uniforme de Meyerhof). D/C ≤ 1.00 cumple.",
               "aviso"))
    for k in D["COMBOS"]:
        E.extend(_bloque_combo(D, k, "CON", est))
    E.append(P("6.6 Etapa constructiva (estribo sin tablero)", "h3"))
    E.append(P("El estribo se construye antes que el tablero: se verifica sin PDC, PDW, LL, BR ni PEQ. El sismo en esta "
               "etapa no entra en la envolvente (AASHTO 3.10.10); se informa con la aceleración dividida entre 2 en la "
               "tabla del anexo.", "aviso"))
    filas = [["Combinación", "ΣV", "ΣH", "e (m)", "D/C exc.", "D/C desl.", "D/C presión", "D/C interfaz"]]
    for k, r in D["v_sin"].items():
        if k.startswith("EV_I"):
            continue
        dq_s = ("no aplica" if k == "RES_Ia" else
                (_f(r["DC_q"]) if r.get("q_aplica", True) else f"no aplica: gobierna {escape(r.get('q_motivo', ''))}"))
        filas.append([k, _f(r["V"], 2), _f(r["H"], 2), _f(r["e"], 3), _f(r["DC_e"]),
                      (_f(r["DC_desl"]) if r.get("desl_aplica", True) else "no aplica: gobierna la excentricidad"),
                      dq_s, _f(r["DC_interfaz"]) if q.get("hc", 0) > 0 else "-"])
    E.append(_tabla(filas, est, anchos=[2.6 * cm, 1.7 * cm, 1.7 * cm, 1.7 * cm, 2.2 * cm, 2.2 * cm, 2.4 * cm, 2.5 * cm]))

    # ---------------------------------------------------------- 7. desplante y N
    E.append(P("7. Desplante bajo la socavación y asiento de la cajuela", "h1"))
    filas = [["Magnitud", "Fórmula", "Valor"],
             ["Nivel socavado", "z_front − socavación total", f"{q['z_front']:.2f} − {dsp['socavacion_total']:.2f} = "
                                                                f"{dsp['nivel_socavado']:.2f} msnm"],
             ["Fondo de la cimentación", "z_base − hc", f"{dsp['fondo_cimentacion']:.2f} msnm"],
             ["Margen de desplante", "nivel socavado − fondo", f"<b>{dsp['margen']:.2f} m</b>"],
             ["Mínimo exigido", "Manual MTC 2018, Art. 1.2.4", f"{dsp['minimo']:.2f} m"],
             ["Resultado", "margen ≥ mínimo", "CUMPLE" if dsp["cumple"] else "NO CUMPLE"]]
    E.append(_tabla(filas, est, anchos=[4.5 * cm, 6 * cm, 6.5 * cm], resaltar={5: FONDO_OK if dsp["cumple"] else FONDO_NO}))
    E.append(Rf("Manual de Puentes MTC 2018, Art. 1.2.4 (fondo de la cimentación al menos 1.00 m bajo la socavación "
                "máxima) y AASHTO 2.6.4.4.2. El dentellón no se cuenta: si la socavación descalza la zapata el diente "
                "no la sostiene."))
    #  (dominio de validez, Paso 2): modelo, Froehlich (HHD 2011 b.3.2.4) y valor adoptado
    try:
        from core_socavacion.dominio_validez import bloque_memoria
        E.extend(bloque_memoria(est, _tabla, escape, caso.get("scour_local")))
    except Exception:  # noqa: BLE001  -- la memoria no debe fallar por este bloque informativo
        pass
    N = D["Nasi"]
    if N:
        E.append(Spacer(1, 4))
        E.append(Fm(f"Asiento mínimo de la cajuela: N = (8 + 0.02·L + 0.08·H)·(1 + 0.000125·S²)·1.5 [in], con "
                    f"L = {q.get('L_puente') or 0:.2f} m, H = 0 (estribo) y S = {q.get('esviaje', 0):.2f}°: "
                    f"N requerido = {N['N_req']:.3f} m; N disponible = t2 + t_sup + t1 − b_par = {N['N_disp']:.3f} m; "
                    f"<b>D/C = {N['DC']:.3f} → {_estado(N['DC'])}</b>."))
        E.append(Rf("AASHTO 4.7.4.4, Ec. 4.7.4.4-1 y Tabla 4.7.4.4-1 (factor 1.5 en zonas sísmicas 2 a 4)."))
    else:
        E.append(P("Asiento mínimo de la cajuela no verificado: no se indicó la longitud del puente.", "aviso"))

    # ---------------------------------------------------------- 8. estructural
    E.append(PageBreak())
    E.append(P("8. Diseño estructural (por metro de ancho, b = 100 cm)", "h1"))
    E.append(P(f"f'c = {info['fc']:.0f} kg/cm², fy = {info['fy']:.0f} kg/cm². El estribo se analiza apoyado sobre la "
               "cara superior del cimiento (sin ciclópeo ni dentellón) para obtener las presiones bajo la zapata. "
               "El programa prueba barras de 5/8\", 3/4\" y 1\" y elige la más delgada con espaciamiento ≥ 10 cm.",
               "aviso"))
    E.append(P("Fórmulas comunes:", "normal"))
    E.append(Fm("Flexión: A<sub>s</sub> = ω·(f'c/fy)·b·d, con ω = [1 − √(1 − 2.36·M<sub>u</sub>/(φ·f'c·b·d²))]/1.18; "
                "φ = 0.90 (Resistencia), φ = 1.00 (Evento Extremo)."))
    E.append(Fm("Acero mínimo: M<sub>cr</sub> = 1.1·f<sub>r</sub>·S, f<sub>r</sub> = 2.01·√f'c, S = b·h²/6; "
                "A<sub>s,mín</sub> = A<sub>s</sub>(min(M<sub>cr</sub>, 1.33·M<sub>u</sub>)) (AASHTO 5.6.3.3)."))
    E.append(Fm("Espaciamiento s = A<sub>barra</sub>/A<sub>s</sub> redondeado hacia abajo a múltiplos de 5 cm (≤ 45 cm); "
                "φM<sub>n</sub> = 0.9·A<sub>s</sub>·fy·(d − a/2), a = A<sub>s</sub>·fy/(0.85·f'c·b)."))
    E.append(Fm("Cortante sin estribos: φV<sub>c</sub> = 0.9·0.0316·β·√f'c[ksi]·b·d<sub>v</sub> (método general "
                "5.7.3.4.2, β según ε<sub>s</sub> y s<sub>xe</sub>; o β = 2 en zapatas con la cara a menos de 3·d<sub>v</sub>, "
                "5.7.3.4.1)."))
    E.append(Fm("Fisuración (Servicio I): s ≤ 125000·γe/(β<sub>s</sub>·f<sub>ss</sub>) − 2·d<sub>c</sub>, γe = 0.75 "
                "(AASHTO 5.6.7)."))
    pa = D["pant"]
    E.append(P("8.1 Pantalla (sección en la base de la pantalla)", "h3"))
    filas = [["Carga sobre la pantalla", "Fuerza (t/m)", "Brazo (m)", "Momento (t·m/m)"],
             ["LS sobrecarga", _f(pa["LS"]), _f(pa["hp"] / 2), _f(pa["M"]["LS"])],
             ["EH empuje (NAME)", _f(pa["EHp"]), _f(pa["yEH"]), _f(pa["M"]["EH"])],
             ["EH empuje (agua media, Ev. Ext.)", _f(pa["EHp_e"]), _f(pa["yEH_e"]), _f(pa["EHp_e"] * pa["yEH_e"])],
             ["EQ: ΔPAE + P<sub>IR</sub> de la pantalla + PEQ", f"{pa['EQt']:.3f} + {pa['PIRu']:.3f} + {pa['PEQ']:.3f}",
              "Hs/2; y<sub>St</sub>; Hs − h<sub>par</sub>", _f(pa["M"]["EQ"])],
             ["BR frenado", _f(q["BR"]), _f(pa["hp"] + q["hBR"]), _f(pa["M"]["BR"])]]
    E.append(_tabla(filas, est, anchos=[6.5 * cm, 3.5 * cm, 3.5 * cm, 3.5 * cm]))
    E.append(Fm(f"M<sub>u</sub> Resistencia = 1.75·M<sub>LS</sub> + 1.50·M<sub>EH</sub> + 1.75·M<sub>BR</sub> = "
                f"<b>{pa['Mu_res']:.3f} t·m/m</b>; M<sub>u</sub> Ev. Ext. = 0.5·M<sub>LS</sub> + M<sub>EH,e</sub> + "
                f"M<sub>EQ</sub> + 0.5·M<sub>BR</sub> = <b>{pa['Mu_ev']:.3f} t·m/m</b>; M<sub>s</sub> = {pa['Ms']:.3f} t·m/m."))
    E.extend(_tabla_seccion(est_ac["pantalla"], q["tinf"] * 100, 5.0, info, est, "Pantalla"))
    E.append(Rf("AASHTO 5.6.3 (flexión), 5.6.3.3 (mínimo), 5.7.3.4 (cortante), 5.6.7 (fisuración), 11.6.5.1 (sismo)."))

    E.append(P("8.2 Talón (cara posterior de la pantalla)", "h3"))
    mpc = est_ac["talon"].get("M_por_combo") or {}
    E.append(P("Cargas hacia abajo factoradas (peso del talón, losa, relleno sobre el talón, LSy y subpresión) menos "
               "la reacción del suelo con la presión lineal (trapecio o triángulo) de cada combinación (AASHTO 10.6.5).",
               "aviso"))
    filas = [["Combinación", "M en el talón (t·m/m)"]] + [[k, _f(v)] for k, v in mpc.items()]
    E.append(_tabla(filas, est, anchos=[8 * cm, 9 * cm]))
    E.extend(_tabla_seccion(est_ac["talon"], q["D"] * 100, 7.5, info, est, "Talón"))

    E.append(P("8.3 Punta (cara anterior de la pantalla)", "h3"))
    filas = [["Combinación", "V (t/m)", "e (m)", "q1 punta (t/m²)", "q en cara (t/m²)", "Distribución", "Mu (t·m/m)", "Vu a dv (t/m)"]]
    for k, v in D["punta"].items():
        filas.append([k, _f(v["V"], 2), _f(v["e"], 3), _f(v["q1"], 2), _f(v["qc"], 2),
                      "triangular" if v["triangular"] else "trapecial", _f(v["Mu"]), _f(v["Vu"])])
    E.append(_tabla(filas, est, anchos=[1.9 * cm, 1.7 * cm, 1.6 * cm, 2.2 * cm, 2.2 * cm, 2.2 * cm, 2.4 * cm, 2.8 * cm]))
    E.append(Fm("q1 = V/B·(1 + 6e/B) (trapecio, e ≤ B/6) o 2V/[3(B/2 − e)] (triángulo); M<sub>u</sub> = Lp²/6·(q<sub>cara</sub> + 2·q1)."))
    E.extend(_tabla_seccion(est_ac["punta"], q["D"] * 100, 7.5, info, est, "Punta",
                            nota_mu=f"Mu = máximo de Res Ib y EV I (gobierna {est_ac['punta'].get('combo', '')}), diseñado con φ = 0.90 (conservador)"))

    cd = D["costo"]
    E.append(P("8.4 Acero de temperatura y contracción", "h3"))
    E.append(Fm(f"Según el motor: A<sub>s,temp</sub> = 1.30·b·h/[2(b + h)·fy] (Ec. 5.10.6-1, in²/ft) = 761.6·b·h/[2(b + h)·fy] "
                f"(b, h en cm, fy = {cd['fy_t']:.0f} kg/cm²), limitado a 2.33 ≤ A<sub>s</sub> ≤ 12.7 "
                f"cm²/m por cara. Pantalla (b = t medio = {cd['tp']:.2f} m, h = Hs = {cd['Hs']:.2f} m): "
                f"<b>{cd['Ast_p']:.2f} cm²/m</b> por cara; zapata (b = B, h = D): <b>{cd['Ast_z']:.2f} cm²/m</b> por cara."))
    E.append(Rf("AASHTO 5.10.6 (acero de contracción y temperatura)."))

    # ---------------------------------------------------------- 9. beta
    E.append(PageBreak())
    E.append(P("9. Confiabilidad (índice β, Monte Carlo)", "h1"))
    bd_s = resultado.get("betas_sismo_detalle") or {}
    bd_e = resultado.get("betas_estatico_detalle") or {}
    nmc = (resultado.get("parametros") or {}).get("n_mc_beta", 0)
    if bd_s:
        filas = [["Modo de falla", "pf con sismo", "β con sismo", "pf sin sismo", "β sin sismo", f"β ≥ {info['beta_obj']:.1f}"]]
        for k, nom in NOMBRES_BETA.items():
            s, t = bd_s.get(k), bd_e.get(k)
            fb = lambda d: "-" if not d else ((f"≥ {d['beta']:.3f}") if d.get("cota_inferior") else  # noqa: E731
                                              ((f"≤ {d['beta']:.3f}") if d.get("cota_superior") else f"{d['beta']:.3f}"))
            fpf = lambda d: "-" if not d else f"{d['pf']:.2e}"  # noqa: E731
            ok = all(x is None or x["beta"] >= info["beta_obj"] for x in (s, t))
            filas.append([escape(nom), fpf(s), fb(s), fpf(t), fb(t),
                          ("sí" if ok else "NO") if k in ("sli", "ecc", "bea") else "informativo"])
        E.append(_tabla(filas, est, anchos=[5.5 * cm, 2.1 * cm, 2.1 * cm, 2.1 * cm, 2.1 * cm, 3.1 * cm]))
        E.append(Fm(f"β = −Φ<super>−1</super>(pf), pf = fallas/N con N = {nmc:,} simulaciones. \"≥\": ninguna falla en N muestras "
                    "(β es una cota inferior); \"≤\": fallan todas las muestras (pf ≈ 1, β es una cota superior). "
                    "Funciones de desempeño no factoradas g = capacidad/demanda − 1 (Basha y "
                    "Sivakumar Babu, 2010), con el escenario de Evento Extremo I (con AASHTO 2020: agua media y "
                    "socavación en sismo; con el Manual MTC 2018: NAME y socavación total), "
                    "LL y LS al 50 % y el pasivo frontal remanente. La capacidad portante usa la misma fórmula que el "
                    "LRFD: factores de inclinación con las cargas no factoradas y H − R<sub>d</sub> (AASHTO 10.6.3.1.2a)."))
    else:
        E.append(P("β no calculado (el diseño no cumple las restricciones).", "normal"))
    try:
        from backend.motor import confiabilidad as _cf
        filas = [["Variable aleatoria", "Distribución", "COV", "Fuente"]]
        for k, (dist, cov, srcv) in _cf.VARIABLES.items():
            filas.append([k, {"N": "normal", "LN": "lognormal"}.get(dist, dist), f"{cov:.2f}", escape(srcv)])
        E.append(_tabla(filas, est, anchos=[2.2 * cm, 2.4 * cm, 1.4 * cm, 11 * cm]))
    except Exception:  # noqa: BLE001
        pass
    E.append(Rf("Basha, B. M. y Sivakumar Babu, G. L. (2010), confiabilidad de muros de contención en voladizo; "
                "β objetivo = 3.0."))

    # ---------------------------------------------------------- 10. costo
    E.append(P("10. Cantidades de obra y costo directo (por metro de estribo)", "h1"))
    filas = [["Partida", "Cálculo", "Und.", "Cantidad", "P.U. (S/)", "Parcial (S/)"]]
    for nom, und, cant, pu, form in cd["partidas"]:
        filas.append([escape(nom), escape(form), und, _f(cant, 2), _f(pu, 2), _f(cant * pu, 2)])
    filas.append(["<b>TOTAL COSTO DIRECTO</b>", "", "", "", "", f"<b>{cd['total']:,.2f}</b>"])
    E.append(_tabla(filas, est, anchos=[4.7 * cm, 4.6 * cm, 1.0 * cm, 1.9 * cm, 2.1 * cm, 2.7 * cm],
                    resaltar={len(filas) - 1: colors.HexColor("#E5E8EE")}))
    filas = [["Acero (kg/m) = 0.785·1.10·Σ A<sub>s</sub>·L·caras", "A<sub>s</sub> (cm²/m)", "L (m)", "Caras", "kg"]]
    for nom, a, L, n in cd["kg_det"]:
        filas.append([escape(nom), _f(a, 2), _f(L, 2), str(n), _f(0.785 * 1.10 * a * L * n, 1)])
    filas.append(["<b>Total acero</b>", "", "", "", f"<b>{cd['kg']:.1f}</b>"])
    E.append(Spacer(1, 4))
    E.append(_tabla(filas, est, anchos=[7.5 * cm, 2.5 * cm, 2 * cm, 1.8 * cm, 3.2 * cm]))
    E.append(P(escape(f"Excavación desde la cota de terreno {info['cota_terreno']:.2f} msnm hasta el fondo "
                      f"{cd['z_fondo']:.2f} msnm (altura {cd['h_exc']:.2f} m). Costo directo sin gastos generales, "
                      f"utilidad ni IGV; precios {origen}. 0.785 kg por cm²·m de acero; 1.10 = traslapes y desperdicio."),
               "aviso"))

    # ---------------------------------------------------------- 11. diagnóstico / optimización
    E.append(PageBreak())
    if es_verif:
        E.append(P("11. Diagnóstico del diseño verificado", "h1"))
        if diagnostico:
            col = FONDO_NO if diagnostico.get("estado") == "mal_disenado" else (
                FONDO_AV if diagnostico.get("color") == "warning" else FONDO_OK)
            cuerpo = "" if diagnostico.get("estado") == "mal_disenado" else "<br/>" + escape(diagnostico.get("texto", ""))
            t = Table([[Paragraph("<b>" + escape(diagnostico.get("titulo", "")) + "</b>" + cuerpo, est["normal"])]],
                      colWidths=[ANCHO])
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), col), ("BOX", (0, 0), (-1, -1), 0.6, NAVY),
                                   ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            E.append(t)
            if diagnostico.get("costo_opt") and diagnostico.get("geom_opt"):
                go = diagnostico["geom_opt"]
                filas = [["Dimensión (m)", "Diseño verificado", "Óptimo que cumple todo"]]
                for k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent"):
                    filas.append([k, _f(q.get(k, 0), 2), _f(go.get(k, 0), 2)])
                filas.append(["Costo directo (S/ por m)", _f(diagnostico["costo_ver"], 2), _f(diagnostico["costo_opt"], 2)])
                E.append(Spacer(1, 4))
                E.append(_tabla(filas, est, anchos=[6 * cm, 5.5 * cm, 5.5 * cm]))
        else:
            E.append(P("Sin diagnóstico de sobredimensionado: no se comparó con el diseño óptimo.", "normal"))
        if resultado.get("consejos"):
            E.append(P("Hacia dónde corregir:", "h3"))
        for cns in resultado.get("consejos") or []:
            E.append(P(escape("• " + cns), "aviso"))
        E.append(P(escape("Criterio del diagnóstico: mal diseñado = no cumple alguna verificación; sobredimensionado = "
                          "cumple y el diseño óptimo que también cumple todo cuesta 10 % o más menos (con los mismos "
                          "datos del sitio y los mismos precios); si la diferencia es menor, el diseño está ajustado."),
                   "aviso"))
    else:
        E.append(P("11. Optimización y restricciones activas", "h1"))
        prm = resultado.get("parametros") or {}
        E.append(P(escape(
            f"Algoritmo {resultado.get('algoritmo', '')}, población {prm.get('pop')}, iteraciones {prm.get('iteraciones')}, "
            f"semilla {prm.get('seed')}, criterio {info['criterio']}. Variables: B, Lp, D, t_inf, t_sup, hc, ov y h_dent "
            "sobre una grilla de 0.05 m (0.25 m en hc, ov y h_dent) proporcional a H. Objetivo: costo directo mínimo. "
            "Restricciones: todas las D/C ≤ 1.00, acero con s ≥ 10 cm, cortante y fisuración, reglas de forma "
            "(t_sup ≤ t_inf, talón ≥ t2 + 0.50 m, Lp ≤ B/2, ov ≤ hc), desplante ≥ 1.00 m, asiento N y, con "
            "confiabilidad, β ≥ β objetivo + 0.05 en deslizamiento, excentricidad y capacidad portante. "
            "Al final se hace un refinamiento local en la misma grilla."), "normal"))
        activos = sorted(D["dc_det"].items(), key=lambda kv: -kv[1])[:5]
        filas = [["Restricción más cercana al límite (no sobredimensionado)", "Valor", "Límite"]]
        for k, v in activos:
            filas.append([escape(_etq_det(k)), _f(v), "1.000"])
        if bs:
            for k in ("sli", "ecc", "bea"):
                if k in bs:
                    filas.append([f"β {NOMBRES_BETA[k].lower()} con sismo", _f(bs[k], 3), f"≥ {info['beta_obj']:.1f}"])
        E.append(_tabla(filas, est, anchos=[11 * cm, 3 * cm, 3 * cm]))
        E.append(P("El diseño no está sobredimensionado porque reducir cualquier dimensión de la grilla hace que alguna "
                   "de estas restricciones deje de cumplirse o sube el costo de otra partida (óptimo local verificado "
                   "por el refinamiento).", "aviso"))
        fc_ = figura_convergencia(resultado, os.path.join(tmp, "conv.png"))
        if fc_:
            img = Image(fc_)
            w = 11 * cm
            img.drawHeight = w * img.imageHeight / img.imageWidth
            img.drawWidth = w
            E.append(img)

    # ---------------------------------------------------------- 12. comprobación y alcance
    E.append(P("12. Comprobación interna, advertencias y alcance", "h1"))
    filas = [["Comprobación (valor recalculado en esta memoria vs. motor del programa)", "Diferencia", "Estado"]]
    for nom, dif, tol in D["comprobacion"]:
        filas.append([escape(nom), f"{dif:.2e}", "coincide" if dif <= tol else "REVISAR"])
    E.append(_tabla(filas, est, anchos=[11.5 * cm, 2.5 * cm, 3 * cm]))
    for a in list(info["avisos"]) + list(avisos or []):
        E.append(P(escape("• " + a), "aviso"))
    #  verificaciones no implementadas
    E.append(P("No verificado por el programa (debe revisarse aparte): estabilidad global del estribo y del talud "
               "(AASHTO 11.6.3.7 y 10.6.3.5; Manual MTC Art. 2.8.1.1.14.1, que remite a AASHTO 11.6.2.3); "
               "asentamientos en el estado límite de servicio (AASHTO 10.6.2.4); factor de forma del estribo Kf en la "
               "predicción de la socavación local del Paso 2 (Manual HHD MTC 2011, Tabla 27, p. 149); gálibo; "
               "elementos menores (parapeto, losa de aproximación).", "aviso"))
    E.append(P("Criterios adoptados por el autor, sin artículo en AASHTO ni en el Manual MTC: (1) en la capacidad "
               "portante con carga inclinada la carga horizontal se reduce por el pasivo nominal del dentellón "
               "(H − R<sub>d</sub>); (2) la fila de capacidad portante se informa como \"no aplica\" cuando esa "
               "combinación ya falla por deslizamiento o excentricidad; (3) el índice de confiabilidad β ≥ 3.0 "
               "(Basha y Sivakumar Babu, 2010) es un criterio del artículo, no de la norma; (4) en suelo cohesivo, "
               "si la resultante sale del límite de excentricidad, el deslizamiento (regla de arcillas, B′ → 0) se "
               "informa \"no aplica: gobierna la excentricidad\".", "aviso"))
    E.append(P("Zapatas sobre roca: deslizamiento Rτ = V·tanδ con tanδ = mín(tanφf, 0.70) "
               "(AASHTO LRFD 2020, Ec. 10.6.3.4-2, p. 10-84; 10.4.6.4, p. 10-26; Tabla C3.11.5.3-1, p. 3-124; Manual "
               "MTC 2018, Art. 2.8.1.1.12.6, p. 245, y Art. 2.8.1.1.9, p. 241), φf del corte directo en roca del EMS, "
               "sin cohesión; la regla de arcillas min(c·B′, 0.5·V) no se aplica a roca. El RMR / RQD del EMS "
               "clasifican el macizo; AASHTO 2020 no da una correlación RMR → φ. Excentricidad en roca fuera del sismo: "
               "e ≤ 0.45·B (9/10 centrales; AASHTO 11.6.3.3, p. 11-24; MTC Art. 2.8.1.1.12.3, p. 244); en Evento "
               "Extremo el mismo límite que en suelo (11.6.5.1; Art. 2.8.1.1.14.1). Capacidad portante en roca "
               ": Hoek-Brown con GSI = RMR89 básico − 5 (Hoek et al., 1995; supuesto), mi de la "
               "Tabla 10.4.6.4-1, D = 0.5 (supuesto) y la cota inferior de la Ec. 10.8.3.5.4c-2/-3 con tope 2.5·qu "
               "(AASHTO 10.6.3.2.3, 10.4.6.4); φb sin cambio (AASHTO Tabla 11.5.7-1: 0.55; MTC Tabla "
               "2.8.1.1.12.6-1, zapata en roca: 0.45; Evento Extremo 0.80).", "aviso"))
    E.append(P("Las cargas de la superestructura (PDC, PDW, PLL+IM, BR) son datos externos que este programa no "
               "recalcula. El costo es el costo directo por metro de estribo con los precios indicados. Esta memoria "
               "es un apoyo al diseño y debe revisarla y firmarla un ingeniero responsable.", "aviso"))

    # ---------------------------------------------------------- anexo
    E.append(PageBreak())
    E.append(P("Anexo. Tabla completa de razones demanda / capacidad", "h1"))
    filas = [["Verificación (combinación: modo de falla, etapa)", "D/C", "Estado"]]
    for k, v in sorted(D["dc_det"].items(), key=lambda kv: -kv[1]):
        filas.append([escape(_etq_det(k)), _f(v), _estado(v)])
    for k, inf_na in sorted((D.get("dc_na") or {}).items()):
        filas.append([escape(_etq_det(k)) + " (valor solo para trazabilidad)",
                      "q<sub>n</sub> ≈ 0" if inf_na.get("qn_nulo") else f"({_f(inf_na.get('valor'))})",
                      escape(f"no aplica: gobierna {inf_na.get('motivo', '')}")])
    for clave, etq, v, inf in (resultado.get("filas_extra") or []):
        filas.append([escape(etq), _f(v), "informativo" if inf else _estado(v)])
    for k, v in sorted((resultado.get("dc_volteo") or {}).items(), key=lambda kv: -kv[1]):
        filas.append([escape(_etq_det(k)), _f(v), "informativo (se controla por β)"])
    res = {i: _fondo(float(r[1].replace(",", ""))) for i, r in enumerate(filas)
           if i and r[2] in ("CUMPLE", "NO CUMPLE")}
    E.append(_tabla(filas, est, anchos=[12 * cm, 2 * cm, 3 * cm], resaltar=res))

    titulo_corto = f"{nombre} · Estribo {lado}"
    doc = SimpleDocTemplate(str(ruta), pagesize=A4, leftMargin=2.0 * cm, rightMargin=2.0 * cm,
                            topMargin=1.9 * cm, bottomMargin=1.9 * cm,
                            title="Memoria de cálculo del estribo", author="SOCAV HN")
    cb = _encabezado_pie(titulo_corto)
    doc.build(E, onFirstPage=cb, onLaterPages=cb)
    return D


# ============================================================ bloques
def _etq_det(k):
    try:
        from ui.pantalla_optimizacion import etiqueta_dc_humana
        t = etiqueta_dc_humana(k)
        return t.split(" [")[0] if " [" in t else t
    except Exception:  # noqa: BLE001
        return k


def _etq_max(k):
    try:
        from ui.pantalla_optimizacion import _etiqueta_max_humana
        t = _etiqueta_max_humana(k)
        return t.split(" [")[0] if " [" in t else t
    except Exception:  # noqa: BLE001
        return k


def _fuente_dato(clave, validacion, categoria, fuente, TEXTO):
    cat = categoria(clave, "verificar")
    if validacion == "ejemplo" and clave in FUENTES_EJEMPLO:
        return "Caso de ejemplo sintético: " + FUENTES_EJEMPLO[clave]
    if validacion and cat == "sitio":
        return f"Expediente {validacion} (datos_{validacion.lower().replace('í', 'i')}.py)"
    if cat == "sitio":
        return "Dato del sitio ingresado por el proyectista"
    if cat == "calculado":
        return fuente(clave) or "calculado"
    return "Típico: " + (fuente(clave) or TEXTO.get(cat, ""))


def _bloque_combo(D, k, sp, est):
    """Detalle de una combinación: cargas factoradas, sumas, excentricidad,
    deslizamiento, capacidad portante e interfaz, con fórmulas y D/C."""
    q = D["q"]
    ee = k.startswith("EV_I")
    c = D["c_ee"] if ee else D["c_rs"]
    pk = D["pk"] if ee else q
    cb = D["COMBOS"][k]
    ph = D["PHI_EXT"] if ee else D["PHI_RES"]
    r = (D["v_con"] if sp == "CON" else D["v_sin"])[k]
    cap = D["cap"][(sp, k)]
    m_roca = str(q.get("suelo_mtc") or "").strip().lower() == "roca"   #
    out = [CondPageBreak(9 * cm)]
    idx = list(D["COMBOS"]).index(k) + 1
    out.append(Paragraph(escape(f"6.{idx} {k}: {NOMBRE_COMBO.get(k, '')}"), est["h3"]))
    filas = [["Carga", "γ", "Valor (t/m)", "Factorada (t/m)", "Brazo (m)", "Momento (t·m/m)"]]
    for i, (t, v, x) in enumerate(c["V"]):
        if sp == "SIN" and (t in ("DW", "LL") or i == 1):
            continue
        g_ = cb[t]
        filas.append([NOMBRE_V.get(i, t), f"{g_:.2f}", _f(v), _f(g_ * float(v)), _f(x), _f(g_ * float(v) * float(x))])
    filas.append(["<b>Σ verticales</b>", "", "", f"<b>{_f(r['V'])}</b>", "", f"<b>ΣMv = {_f(r['Mv'])}</b>"])
    n_sep = len(filas)
    for i, (t, h, y) in enumerate(c["H"]):
        if sp == "SIN" and (t == "BR" or i == 4):
            continue
        g_ = cb[t]
        if abs(g_) < 1e-12 and t == "EQ":
            continue
        filas.append([NOMBRE_H.get(i, t), f"{g_:.2f}", _f(h), _f(g_ * float(h)), _f(y), _f(g_ * float(h) * float(y))])
    filas.append(["<b>Σ horizontales</b>", "", "", f"<b>{_f(r['H'])}</b>", "", f"<b>ΣMh = {_f(r['Mh'])}</b>"])
    out.append(_tabla(filas, est, anchos=[5.4 * cm, 1.3 * cm, 2.1 * cm, 2.6 * cm, 2.0 * cm, 3.6 * cm],
                      resaltar={n_sep - 1: colors.HexColor("#E5E8EE"), len(filas) - 1: colors.HexColor("#E5E8EE")}))
    V, H, Bt, e, Bp = float(r["V"]), float(r["H"]), float(r["B"]), float(r["e"]), float(r["Bp"])
    emax = float(r["emax"])
    filas = [["Verificación", "Cálculo", "D/C", "Estado"]]
    ref_e = "11.6.5.1" if ee else "11.6.3.3"
    filas.append([f"Excentricidad (AASHTO {ref_e})",
                  f"x0 = ({_f(r['Mv'])} − {_f(r['Mh'])})/{_f(V)} = {_f(r['x0'])} m; e = {Bt:.3f}/2 − x0 = {_f(e)} m; "
                  f"e<sub>máx</sub> = {'(1/3 + (0.40 − 1/3)·γ<sub>LL</sub>)·B' if ee else ('0.45·B (roca, 9/10 centrales: AASHTO 11.6.3.3, p. 11-24; MTC Art. 2.8.1.1.12.3, p. 244)' if m_roca else 'B/3')} = {_f(emax)} m",
                  _f(r["DC_e"]), _estado(r["DC_e"])])
    ts = pk.get("tipo_suelo", "c-phi")
    if str(pk.get("suelo_mtc") or "").strip().lower() == "roca":
        #  zapata vaciada sobre roca, nunca la regla de arcillas
        tphi = math.tan(math.radians(float(pk["phif"])))
        rt = (f"Zapata vaciada sobre ROCA: Rτ = V·tanδ, tanδ = mín(tanφf, 0.70) = mín(tan{float(pk['phif']):.2f}°, 0.70) = "
              f"{min(tphi, 0.70):.3f} → Rτ = {_f(V)}·{min(tphi, 0.70):.3f} = {_f(r['Rtau'])} t/m "
              "(AASHTO 10.6.3.4, Ec. 10.6.3.4-2, p. 10-84, C = 1.0; φf del corte directo en roca del EMS, AASHTO "
              "10.4.6.4, p. 10-26, y Manual MTC Art. 2.8.1.1.9, p. 241: propiedades de ensayos; tope 0.70 = concreto "
              "masivo sobre roca sana, Tabla C3.11.5.3-1, p. 3-124; sin término de cohesión). La regla de arcillas "
              "min(c·B′, 0.5·V) no se aplica a roca.")
    elif ts == "cohesivo":
        rt = f"Rτ = min(Su·B′, 0.5·V) = {_f(r['Rtau'])} t/m"
    elif ts == "granular":
        rt = f"Rτ = V·tanφf = {_f(V)}·tan{pk['phif']:.2f}° = {_f(r['Rtau'])} t/m"
    else:
        #  suelo con cohesión medida -> regla de AASHTO 10.6.3.4 (p. 10-85)
        if float(pk.get("cf", 0.0)) > 0:
            rt = (f"Rτ = min(c·B′, 0.5·V) = min({pk['cf']:.2f}·{_f(Bp)}, 0.5·{_f(V)}) = {_f(r['Rtau'])} t/m "
                  "(AASHTO 10.6.3.4, p. 10-85, y Manual MTC Art. 2.8.1.1.12.6: el menor entre la cohesión y la "
                  "mitad del esfuerzo normal)")
        else:
            rt = f"Rτ = V·tanφf = {_f(V)}·tan{pk['phif']:.2f}° = {_f(r['Rtau'])} t/m"
    rd = D["rd_ee"] if ee else D["rd"]
    if rd["hd"] > 0:
        rt += (f"<br/>Dentellón: R<sub>d</sub> = γ′·Kp·(z2² − z1²)/2 + 2c√Kp·(z2 − z1), z1 = {rd['z1']:.3f}, "
               f"z2 = {rd['z1'] + rd['hd']:.3f} m, Kp = {rd['Kp']:.3f} → {_f(r['Rd'])} t/m")
    rt += (f"<br/>R<sub>R</sub> = φτ·Rτ + φep·R<sub>d</sub> = {ph['phi_tau']:.2f}·{_f(r['Rtau'])} + "
           f"{ph['phi_ep']:.2f}·{_f(r['Rd'])} = {_f(r['RR'])} t/m; ΣH = {_f(H)} t/m")
    if r.get("desl_aplica", True):
        filas.append(["Deslizamiento (AASHTO 10.6.3.4; 11.5.7)", rt, _f(r["DC_desl"]), _estado(r["DC_desl"])])
    else:
        #  regla de arcillas con la resultante fuera del límite (B′ → 0)
        rt += ("<br/><b>No aplica: gobierna la excentricidad (resultante fuera del límite); deslizamiento no "
               f"representativo</b> (con B′ → 0 la regla de arcillas anula Rτ; valor solo para trazabilidad: "
               f"{_f(r.get('DC_desl_calc', r['DC_desl']))}).")
        filas.append(["Deslizamiento (AASHTO 10.6.3.4; 11.5.7)", rt, "no aplica", "gobierna la excentricidad"])
    inc_txt = (f"Inclinación con cargas NO factoradas de la combinación (AASHTO 10.6.3.1.2a, p. 10-71): "
               f"V<sub>0</sub> = {_f(r['V0'])} t/m, H<sub>0</sub> = {_f(r['H0'])} t/m, H<sub>inc</sub> = H<sub>0</sub> − "
               f"R<sub>d</sub> = {_f(r['H0'])} − {_f(r['Rd'])} = {_f(r['H_inc'])} t/m "
               "(la resta de R<sub>d</sub> es un <i>criterio adoptado por el autor</i>, sin artículo en AASHTO ni en el "
               "Manual MTC: supone que el dentellón toma su pasivo antes de que la carga inclinada llegue a la base)")
    if cap["modelo"] == "roca":
        hb = cap["hb"]
        qn_txt = ("<br/>ROCA, Hoek-Brown (AASHTO 10.6.3.2.3, p. 10-83; 10.4.6.4, pp. 10-24/25; Ec. 10.8.3.5.4c-2/-3, "
                  f"p. 10-145; sin factores de inclinación, que la norma no da para roca): GSI = RMR89b − 5 = "
                  f"{hb['GSI']:.0f}, mi = {hb['mi']:.0f}, D = {hb['D']:.2f} → mb = {hb['mb']:.3f}, s = {hb['s']:.5f}, "
                  f"a = {hb['a']:.3f}; qu = {cap['qu']:.1f} t/m²; σ′v = γ′·hf,sis = {cap['q0']:.3f} t/m²<br/>"
                  f"A = σ′v + qu·(mb·σ′v/qu + s)^a = {cap['A']:.2f}; qn = A + qu·(mb·A/qu + s)^a = {cap['qn_hb']:.2f} "
                  f"t/m² (tope 2.5·qu = {cap['tope']:.1f}, Ec. 10.8.3.5.4c-1) → qn = {_f(cap['qn'])} t/m²")
    elif cap["modelo"] == "cohesivo":
        qn_txt = (f"{inc_txt}<br/>ic = 1 − 2·H<sub>inc</sub>/(Su·B′·5.14) = {cap['ic']:.3f}; "
                  f"qn = Su·5.14·ic + q′ = {pk['cf']:.2f}·5.14·{cap['ic']:.3f} + {cap['q0']:.3f} = {_f(cap['qn'])} t/m²")
    else:
        qn_txt = (f"<br/>{inc_txt}<br/>Nq = {cap['Nq']:.3f}, Nc = {cap['Nc']:.3f}, Nγ = {cap['Ng']:.3f}; "
                  f"[1 − H<sub>inc</sub>/(V<sub>0</sub> + c·B′/tanφ)] = {cap['base']:.4f}; iq = {cap['iq']:.4f}, "
                  f"iγ = {cap['ig']:.4f}, ic = {cap['ic']:.4f}<br/>q′ = γ′·hf,sis = {cap['gsub']:.3f}·{cap['hfs']:.3f} = "
                  f"{cap['q0']:.3f} t/m²<br/>qn = c·Nc·ic + q′·Nq·iq + 0.5·γ′·B′·Nγ·iγ = {_f(cap['qn'])} t/m²")
    #  si la combinación ya falla por deslizamiento o
    # excentricidad, la capacidad portante con carga inclinada no aplica.
    na_txt = (f"<br/><b>No aplica: gobierna {escape(r.get('q_motivo', ''))}</b> (la fórmula de capacidad con carga "
              "inclinada presupone una base que no desliza y una resultante dentro del núcleo, AASHTO 10.6.3.1.2a y "
              "11.6.3.3; regla de reporte que es un <i>criterio adoptado por el autor</i>, sin artículo en la norma, y "
              f"que nunca convierte un 'no cumple' en 'cumple'). Valor calculado, solo para trazabilidad: "
              + ("q<sub>n</sub> ≈ 0, no calculable" if r.get("qn_nulo") else f"{_f(r['DC_q_calc'])}") + ".")
    q_ap = bool(r.get("q_aplica", True))
    #  en roca, presión lineal (AASHTO 11.6.3.2-2/-4; MTC 2.8.1.1.12.2-2/-4)
    q_dem = ("q = σ<sub>v,máx</sub> lineal en roca = " + ("(V/B)(1 + 6e/B)" if abs(e) <= Bt / 6 else "2V/[3(B/2 − |e|)]")
             + " (AASHTO 11.6.3.2, p. 11-22; MTC Art. 2.8.1.1.12.2, p. 243)") if m_roca else "q = V/B′"
    if k == "RES_Ia":
        filas.append(["Capacidad portante", f"B′ = {_f(Bp)} m; {q_dem} = {_f(r['q'])} t/m²; {qn_txt}. "
                                            "No se verifica en Res Ia (controla Res Ib, γ máximos).", "-", "no aplica"])
    elif k == "SERV_I":
        filas.append(["Presión de servicio (q ≤ q<sub>adm</sub>)",
                      f"B′ = Bt − 2|e| = {_f(Bp)} m; {q_dem} = {_f(r['q'])} t/m²; q<sub>adm</sub> = {q['qadm']:.2f} t/m²"
                      + ("" if q_ap else na_txt),
                      _f(r["DC_q"]) if q_ap else "-", _estado(r["DC_q"]) if q_ap else "no aplica"])
    else:
        dq_txt = ("q<sub>n</sub> ≈ 0" if r.get("qn_nulo") else _f(r["DC_q"]))
        filas.append([f"Capacidad portante (AASHTO 10.6.3.1.2a; φb = {ph['phi_b']:.2f})",
                      f"B′ = Bt − 2|e| = {_f(Bp)} m; {q_dem} = {_f(r['q'])} t/m²; {qn_txt}; "
                      f"<br/>qR = φb·qn = {_f(r['qR'])} t/m²" + ("" if q_ap else na_txt),
                      dq_txt if q_ap else "-",
                      (("NO CUMPLE" if r.get("qn_nulo") else _estado(r["DC_q"])) if q_ap else "no aplica")])
    if q.get("hc", 0) > 0 and k in D["interfaz"]:
        it = D["interfaz"][k]
        filas.append(["Corte en la interfaz zapata-ciclópeo (AASHTO 5.7.4)",
                      f"H/[φ·(c·B′ + μ·V)] con c = {D['C_INT']:.1f} t/m², μ = {D['MU_INT']:.2f}, φ = {it['phis']:.2f}: "
                      f"{_f(it['H'])}/[{it['phis']:.2f}·({D['C_INT']:.1f}·{_f(it['Bp'])} + {D['MU_INT']:.2f}·{_f(it['V'])})]",
                      _f(r["DC_interfaz"]), _estado(r["DC_interfaz"])])
    filas.append(["Volteo (informativo, se controla por β)", f"ΣMh/ΣMv = {_f(r['Mh'])}/{_f(r['Mv'])}",
                  _f(r["DC_volteo"]), "informativo"])
    res = {i: _fondo(1.0 if f[3] == "CUMPLE" else 2.0) for i, f in enumerate(filas) if i and f[3] in ("CUMPLE", "NO CUMPLE")}
    out.append(Spacer(1, 3))
    out.append(_tabla(filas, est, anchos=[3.6 * cm, 9.8 * cm, 1.5 * cm, 2.1 * cm], resaltar=res))
    return out


def _tabla_seccion(e, h_cm, rec, info, est, nombre, nota_mu=None):
    """Tabla de diseño de una sección con los valores de _seccion() del motor."""
    from backend import orquestador as o
    m = o.de.m
    fc = info["fc"]
    filas = [["Magnitud", "Valor", "Magnitud", "Valor"]]
    d = float(e["d"])
    Mc = float(e.get("Mcr", m.mcr(fc, h_cm)))
    Mu_r, Mu_e = float(e["Mu_res"]), float(e["Mu_ev"])
    Mmin = min(Mc, 1.33 * max(Mu_r, Mu_e))
    As_min = m.as_flexion(Mmin, 100, d, fc, info["fy"], 0.9)
    As_r = m.as_flexion(Mu_r, 100, d, fc, info["fy"], 0.9) if Mu_r > 0 else 0.0
    As_e = m.as_flexion(Mu_e, 100, d, fc, info["fy"], 1.0) if Mu_e > 0 else 0.0
    s = float(e["s"])
    a = float(e["As_prov"]) * info["fy"] / (0.85 * fc * 100) if s > 0 else 0.0
    filas += [
        ["Espesor h", f"{h_cm:.1f} cm", "Recubrimiento", f"{rec:.1f} cm"],
        ["Peralte d = h − rec − db/2", f"{d:.2f} cm", "M<sub>u</sub> Resistencia / Ev. Ext." if not nota_mu else "M<sub>u</sub> de diseño",
         f"{Mu_r:.3f} / {Mu_e:.3f} t·m/m" if not nota_mu else f"{max(Mu_r, Mu_e):.3f} t·m/m"],
        ["A<sub>s</sub>(M<sub>u</sub> Res.) / A<sub>s</sub>(M<sub>u</sub> EE)", f"{As_r:.2f} / {As_e:.2f} cm²/m",
         "M<sub>cr</sub>; A<sub>s,mín</sub>", f"{Mc:.3f} t·m/m; {As_min:.2f} cm²/m"],
        ["<b>A<sub>s</sub> requerido</b>", f"<b>{float(e['As_req']):.2f} cm²/m</b>", "Barra elegida",
         f"Ø {e['barra']}\""],
        ["<b>Espaciamiento</b>", f"<b>{s * 100:.0f} cm</b>" + (" (≥ 10 cm: cumple)" if s >= 0.10 else " (< 10 cm: NO)"),
         "A<sub>s</sub> colocado", f"{float(e['As_prov']):.2f} cm²/m"],
        ["a = A<sub>s</sub>·fy/(0.85·f'c·b)", f"{a:.2f} cm", "φM<sub>n</sub>", f"{float(e['phiMn']):.3f} t·m/m"],
        ["V<sub>u</sub>", f"{float(e['Vu']):.3f} t/m", "φV<sub>c</sub> (β = %.2f)" % float(e.get("beta_corte", 2.0)),
         f"{float(e['phiVc']):.3f} t/m → {'cumple' if e.get('ok_corte') else 'NO cumple'}"],
    ]
    if "fss" in e:
        filas.append(["Fisuración: f<sub>ss</sub> (Servicio I)", f"{float(e['fss']):.0f} kg/cm²", "s<sub>máx</sub>",
                      f"{float(e['smax_cm']):.1f} cm → {'cumple' if e.get('ok_fis') else 'NO cumple'}"
                      if (not e.get("sin_traccion") and math.isfinite(float(e['smax_cm'])))
                      else "sin tracción en servicio"])
    out = [Spacer(1, 3), _tabla(filas, est, anchos=[4.6 * cm, 3.9 * cm, 4.0 * cm, 4.5 * cm])]
    if nota_mu:
        out.append(Paragraph(escape(nota_mu), est["aviso"]))
    out.append(Paragraph(escape(f"{nombre}: usar Ø {e['barra']}\" @ {s * 100:.0f} cm como acero principal; "
                                f"cortante por el método {e.get('metodo_corte', '')}."), est["aviso"]))
    return out


def _seccion_dos_normas(resultado, est) -> list:
    """ corroboración con las dos normas (MTC 2018 y AASHTO LRFD 2020),
    con el D/C de cada verificación, la que gobierna y el veredicto de cada norma."""
    from core import envolvente_normas as en
    por = resultado.get("por_norma") or {}
    rm, ra = por.get(en.MTC) or {}, por.get(en.AASHTO) or {}
    E = [Spacer(1, 6), Paragraph("1.1 Corroboración con las dos normas", est["h3"]),
         Paragraph(escape(
             "El mismo diseño se verificó con el Manual de Puentes MTC 2018 y con AASHTO LRFD 2020. Ambas normas "
             "usan las mismas cargas y combinaciones LRFD; cambian los factores de resistencia de la zapata "
             "(deslizamiento y capacidad portante) y el coeficiente sísmico kh. Un diseño se acepta solo si cumple "
             "las dos: en cada verificación manda la más exigente."), est["normal"])]

    def b(r):
        bs = r.get("betas_sismo") or {}
        vals = [bs[k] for k in ("sli", "ecc", "bea") if k in bs]
        return _f(min(vals), 2) if vals else "-"
    filas = [["Resultado", "MTC 2018", "AASHTO 2020"],
             ["Veredicto", "CUMPLE" if rm.get("cumple") else "NO CUMPLE", "CUMPLE" if ra.get("cumple") else "NO CUMPLE"],
             ["D/C máximo de estabilidad", _f(rm.get("dc_max")), _f(ra.get("dc_max"))],
             ["Verificación que gobierna", escape(en.gobierna(rm)), escape(en.gobierna(ra))],
             ["β mínimo con sismo" + (" (exigido)" if resultado.get("criterio") == "confiabilidad" else
                                      " (informativo)"), b(rm), b(ra)],
             ["Costo directo (S/ por m)", f"{float(rm['costo']):,.2f}" if rm.get("costo") else "-",
              f"{float(ra['costo']):,.2f}" if ra.get("costo") else "-"]]
    res = {1: FONDO_OK if (rm.get("cumple") and ra.get("cumple")) else FONDO_NO}
    E.append(_tabla(filas, est, anchos=[5.6 * cm, 5.7 * cm, 5.7 * cm], resaltar=res))
    E.append(Spacer(1, 4))
    E.append(Paragraph(escape("Veredicto: " + str(resultado.get("veredicto_normas", ""))
                              + (". Costo directo adoptado: el mayor de las dos normas (el acero de la pantalla "
                                 "depende de kh)." if rm.get("costo") and ra.get("costo") else ".")), est["normal"]))
    filas = [["Verificación (combinación LRFD: modo de falla)", "MTC 2018", "AASHTO 2020"]]
    resaltar = {}
    for i, (k, etq, vm, va) in enumerate(en.filas_dos_normas(resultado), start=1):
        filas.append([escape(etq), _f(vm) if vm is not None else "-", _f(va) if va is not None else "-"])
        peor = max(x for x in (vm, va) if x is not None)
        if peor > 1.0 and peor < 99.0:
            resaltar[i] = FONDO_NO
    E.append(Spacer(1, 4))
    E.append(_tabla(filas, est, anchos=[11 * cm, 3 * cm, 3 * cm], resaltar=resaltar))
    if not resultado.get("cumple") and resultado.get("mensaje_sin_solucion"):
        E.append(Spacer(1, 4))
        E.append(Paragraph(escape(resultado["mensaje_sin_solucion"]), est["aviso"]))
    return E


def _conclusion(resultado, D, diagnostico, es_verif, origen):
    q = D["q"]
    est = D["est"]
    acero = "; ".join(f"{n}: Ø {est[s]['barra']}\" @ {est[s]['s'] * 100:.0f} cm"
                      for s, n in (("pantalla", "pantalla"), ("talon", "talón"), ("punta", "punta")))
    base = (f"Con B = {q['B']:.2f} m, Lp = {q['Lp']:.2f} m, D = {q['D']:.2f} m, t_inf = {q['tinf']:.2f} m y "
            f"t_sup = {q['tsup']:.2f} m, el D/C máximo de estabilidad es {D['dc_max']:.3f} y el margen de desplante "
            f"bajo la socavación es {D['desplante']['margen']:.2f} m. Acero principal: {acero}. Costo directo "
            f"S/ {D['costo']['total']:,.2f} por metro de estribo, {origen}.")
    if es_verif:
        if diagnostico:
            return f"Conclusión: {diagnostico.get('titulo', '')}. " + base
        return ("Conclusión: el estribo verificado " + ("CUMPLE" if resultado.get("cumple") else "NO CUMPLE")
                + " las verificaciones. " + base)
    if resultado.get("cumple"):
        normas = (" del Manual de Puentes MTC 2018 y de AASHTO LRFD 2020" if resultado.get("por_norma") else "")
        conf = (" y de confiabilidad" if resultado.get("criterio", "confiabilidad") == "confiabilidad" else
                " (la confiabilidad β se calcula e informa; no se exige)")
        return ("Conclusión: el diseño óptimo CUMPLE todas las verificaciones de estabilidad, estructurales y de "
                f"desplante{normas}{conf}, con el menor costo directo encontrado. " + base)
    return "Conclusión: el optimizador no encontró un diseño que cumpla todo con estos datos. " + base

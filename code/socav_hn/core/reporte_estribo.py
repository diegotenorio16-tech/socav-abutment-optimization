# -*- coding: utf-8 -*-
"""
core/reporte_estribo.py
Reporte PDF del DISEÑO DEL ESTRIBO (pestaña "Exportar PDF" del Paso 3).
Cierre del software,  (punto 4).

Estilo: titulo y encabezados navy, tablas con cabecera navy y grilla gris,
texto justificado (funciones _estilos_base() y _tabla() definidas aqui). Se
usa la fuente Arial (TTF de Windows) porque la Helvetica estandar de
reportlab no tiene los glifos griegos (β, γ, φ, δ, θ) ni "≥".

NO calcula nada nuevo: solo presenta lo que ya devuelve
backend.orquestador.ejecutar_optimizacion() (geometria optima, costo y su
desglose, DC de las verificaciones AASHTO LRFD, volteo informativo, beta
por modo y del sistema) y los datos de entrada del caso.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

NAVY = colors.HexColor("#1B3A6B")
GRIS = colors.HexColor("#5b6472")
NEGRO = colors.HexColor("#111111")
GRIS_LINEA = colors.HexColor("#b9bfc9")


def _estilos_base():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle("titulo", parent=base["Title"], textColor=NAVY, fontSize=18, spaceAfter=4),
        "subtitulo": ParagraphStyle("subtitulo", parent=base["Normal"], textColor=GRIS, fontSize=9, spaceAfter=10),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], textColor=NAVY, fontSize=12,
                             spaceBefore=12, spaceAfter=6),
        "normal": ParagraphStyle("normal", parent=base["Normal"], fontSize=9.5, leading=13.5,
                                 alignment=TA_JUSTIFY),
        "tabla": ParagraphStyle("tabla", parent=base["Normal"], fontSize=9.2, leading=12.5, textColor=NEGRO),
        "tabla_header": ParagraphStyle("tabla_header", parent=base["Normal"], fontSize=9.2, leading=12.5,
                                       textColor=colors.white, fontName="Helvetica-Bold"),
        "aviso": ParagraphStyle("aviso", parent=base["Normal"], fontSize=8.8, leading=12.5,
                                alignment=TA_JUSTIFY, spaceAfter=4),
        "footer": ParagraphStyle("footer", parent=base["Normal"], fontSize=7.5, textColor=GRIS,
                                 alignment=TA_JUSTIFY),
    }


def _tabla(filas, estilos, anchos=None):
    data = []
    for i, fila in enumerate(filas):
        est = estilos["tabla_header"] if i == 0 else estilos["tabla"]
        data.append([Paragraph(str(c), est) for c in fila])
    t = Table(data, colWidths=anchos)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.5, GRIS_LINEA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t

NOMBRES_BETA = {
    "sli": "Deslizamiento",
    "ecc": "Excentricidad (vuelco por resultante fuera del núcleo)",
    "bea": "Capacidad portante",
    "ot": "Volteo",
    "sys": "SISTEMA (cualquier modo, en serie)",
}

# (clave, etiqueta, unidad, decimales)
ENTRADAS = [
    ("Geometría y cotas", [
        ("H", "Altura total del estribo H", "m", 2),
        ("z_base", "Cota de desplante de la zapata", "msnm", 2),
        ("z_front", "Cota del terreno al pie (lado del cauce)", "msnm", 2),
        ("cota_terreno", "Cota del terreno natural para excavación", "msnm", 2),
        ("cota_name", "NAME (nivel de aguas máximas extraordinarias)", "msnm", 2),
        ("bpar", "Espesor del parapeto b_par", "m", 2),
        ("hpar", "Altura del parapeto h_par", "m", 3),
        ("e1", "Altura de la cajuela e1", "m", 2),
        ("e2", "Altura de las cartelas e2", "m", 2),
        ("t1", "Vuelo de la cajuela hacia el cauce t1", "m", 2),
        ("t2", "Vuelo de la cajuela hacia el relleno t2", "m", 2),
        ("hlosa", "Espesor de la losa de aproximación", "m", 2),
    ]),
    ("Socavación", [
        ("scour_general", "Socavación general", "m", 2),
        ("scour_local", "Socavación local (fórmula del expediente o ingresada)", "m", 2),
        ("scour", "Socavación total de diseño (general + local)", "m", 2),
    ]),
    ("Suelo de fundación (EMS)", [
        ("phif", "Ángulo de fricción φ_f", "°", 2),
        ("cf", "Cohesión c_f", "t/m²", 2),
        ("gf", "Peso unitario natural γ_f", "t/m³", 3),
        ("gfsat", "Peso unitario saturado γ_f,sat", "t/m³", 3),
        ("qadm", "Presión admisible q_adm", "t/m²", 2),
        ("qR_EMS", "Presión resistente del EMS (solo referencia, no entra al cálculo)", "t/m²", 2),
    ]),
    ("Relleno, sismo y materiales", [
        ("gs", "Peso unitario del relleno γ_s", "t/m³", 3),
        ("phi", "Ángulo de fricción del relleno φ", "°", 2),
        ("delta", "Fricción relleno-muro δ", "°", 2),
        ("beta", "Pendiente del relleno β", "°", 2),
        ("theta", "Inclinación del paramento θ", "°", 2),
        ("gc", "Peso unitario del concreto γ_c", "t/m³", 2),
        ("gw", "Peso unitario del agua γ_w", "t/m³", 2),
        ("PGA", "PGA", "g", 3),
        ("Fpga", "Factor de sitio F_pga", "", 3),
        ("kh_fac", "Fracción de kh0 usada como kh", "", 2),
        ("fc", "Resistencia del concreto f'c", "kg/cm²", 0),
        ("fy", "Fluencia del acero fy", "kg/cm²", 0),
    ]),
    ("Cargas de la superestructura (dato externo)", [
        ("PDC", "Carga muerta PDC", "t/m", 3),
        ("PDW", "Carpeta asfáltica PDW", "t/m", 3),
        ("PLL", "Carga viva + impacto PLL+IM", "t/m", 3),
        ("BR", "Frenado BR", "t/m", 3),
        ("hBR", "Altura de aplicación de BR", "m", 2),
    ]),
]

DIMENSIONES = [
    ("B", "Ancho de zapata B"), ("Lp", "Longitud de punta Lp"), ("D", "Espesor de zapata D"),
    ("tinf", "Espesor inferior de pantalla t_inf"), ("tsup", "Espesor superior de pantalla t_sup"),
    ("hc", "Altura de concreto ciclópeo hc"), ("ov", "Vuelo del ciclópeo ov"),
    ("hdent", "Altura del diente h_dent"), ("bdent", "Ancho del diente b_dent"),
]

COSTOS = [
    ("concreto_zapata", "Concreto de zapata"), ("concreto_pantalla", "Concreto de pantalla y cajuela"),
    ("ciclopeo", "Concreto ciclópeo"), ("acero", "Acero de refuerzo"), ("encofrado", "Encofrado"),
    ("excavacion", "Excavación y eliminación"), ("relleno", "Relleno"),
]


def _fuente_unicode() -> tuple[str, str]:
    """Registra Arial (Windows) para tener griegas y simbolos; si no existe,
    cae a Helvetica (sin griegas)."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    try:
        if "ArialSOCAV" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("ArialSOCAV", os.path.join(fonts, "arial.ttf")))
            pdfmetrics.registerFont(TTFont("ArialSOCAV-Bold", os.path.join(fonts, "arialbd.ttf")))
        return "ArialSOCAV", "ArialSOCAV-Bold"
    except Exception:  # noqa: BLE001
        return "Helvetica", "Helvetica-Bold"


def _estilos():
    est = _estilos_base()
    normal, negrita = _fuente_unicode()
    for nombre, s in est.items():
        s.fontName = negrita if nombre in ("titulo", "h2", "tabla_header") else normal
    return est


def _f(v, dec=3):
    try:
        return f"{float(v):.{dec}f}"
    except (TypeError, ValueError):
        return "-" if v is None else escape(str(v))


def generar_pdf_estribo(ruta, caso: dict, resultado: dict, proyecto: dict | None = None,
                        ruta_diagrama: str | None = None, avisos: list | None = None) -> None:
    """caso: CasoDiseno.a_dict(); resultado: dict de ejecutar_optimizacion();
    proyecto: datos del Paso 1 (proyecto, departamento, provincia, distrito);
    ruta_diagrama: PNG del dibujo acotado del estribo optimo."""
    from ui.pantalla_optimizacion import etiqueta_dc_humana  # mismas etiquetas que la pantalla

    est = _estilos()
    proyecto = proyecto or {}
    doc = SimpleDocTemplate(str(ruta), pagesize=A4,
                            leftMargin=2.0 * cm, rightMargin=2.0 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm)
    E = []
    es_verif = resultado.get("modo") == "verificacion"
    E.append(Paragraph("SOCAV HN: " + ("Verificación de diseño del estribo" if es_verif
                                         else "Reporte de diseño del estribo"), est["titulo"]))
    nombre = proyecto.get("proyecto") or caso.get("nombre") or "(sin nombre)"
    lado = caso.get("lado_estribo") or "(sin elegir)"
    E.append(Paragraph(escape(f"{nombre} · Estribo {lado}"), est["h2"]))
    ubic = ", ".join(x for x in (proyecto.get("distrito"), proyecto.get("provincia"), proyecto.get("departamento")) if x)
    modo_txt = ("Verificación de un diseño existente (sin optimizar)" if es_verif
                else f"Paso 3 (Diseño por optimización) · algoritmo {resultado.get('algoritmo', '')}")
    E.append(Paragraph(escape(
        f"{modo_txt} · estribo en voladizo"
        + (f" · {ubic}" if ubic else "") + f" · generado {datetime.now():%Y-%m-%d %H:%M}"), est["subtitulo"]))

    try:
        from backend.orquestador import origen_precios
        origen = origen_precios((resultado.get("datos_usados") or {}).get("costos_unitarios") or caso.get("costos_unitarios"))
    except Exception:  # noqa: BLE001
        origen = ""
    # 1. Resumen
    E.append(Paragraph("1. Resumen del resultado", est["h2"]))
    cumple = resultado.get("cumple")
    bs = resultado.get("betas_sismo") or {}
    dsp = resultado.get("desplante") or {}
    costo = resultado.get("costo")
    if es_verif:
        fila_cumple = ["Veredicto", "CUMPLE" if cumple else "NO CUMPLE: " + "; ".join(resultado.get("motivos") or [])]
    else:
        fila_cumple = ["Cumple todas las restricciones",
                       "SÍ" if cumple else f"NO (violación = {_f(resultado.get('violacion'), 4)})"]
    filas = [["Magnitud", "Valor"], [escape(fila_cumple[0]), escape(fila_cumple[1])],
             ["Costo directo por metro de estribo",
              (f"S/ {costo:,.2f} por m ({escape(origen)})" if costo is not None and (cumple or es_verif)
               else "infactible")],
             ["DC máximo (AASHTO LRFD)", f"{_f(resultado.get('dc_max'))} · "
                                         f"{escape(etiqueta_dc_humana_max(resultado.get('dc_max_etiqueta', '')))}"],
             ["β del sistema con sismo (objetivo 3.0)", _f(bs.get("sys")) if bs else "no calculado"]]
    if dsp:
        filas.append(["Desplante bajo la socavación (mínimo 1.00 m)",
                      f"{dsp.get('margen', 0):.2f} m: {'cumple' if dsp.get('cumple') else 'NO cumple'}"])
    if not es_verif:
        prm = resultado["parametros"]
        filas.append(["Población / iteraciones / semilla", escape(f"{prm['pop']} / {prm['iteraciones']} / {prm['seed']}")])
    filas.append(["Tiempo de cálculo", f"{resultado.get('tiempo_s', 0):.1f} s"])
    E.append(_tabla(filas, est, anchos=[7 * cm, 10 * cm]))
    if es_verif and resultado.get("consejos"):
        E.append(Spacer(1, 4))
        E.append(Paragraph("Qué falla y hacia dónde corregir:", est["normal"]))
        for c in resultado["consejos"]:
            E.append(Paragraph(escape("- " + c), est["aviso"]))

    # 2. Datos de entrada
    E.append(Paragraph("2. Datos de entrada", est["h2"]))
    for titulo, campos in ENTRADAS:
        filas = [[titulo, "Valor", "Unidad"]]
        for clave, etq, uni, dec in campos:
            if clave in caso:
                filas.append([escape(etq), _f(caso[clave], dec), uni])
        E.append(_tabla(filas, est, anchos=[10 * cm, 4 * cm, 3 * cm]))
        E.append(Spacer(1, 4))
    cu = (resultado.get("datos_usados") or {}).get("costos_unitarios") or caso.get("costos_unitarios") or {}
    if cu:
        filas = [["Costo unitario", "S/"]] + [[escape(k), _f(v, 2)] for k, v in cu.items()]
        E.append(_tabla(filas, est, anchos=[10 * cm, 7 * cm]))

    # 3. Geometria (resultado principal), cantidades de obra y costo
    E.append(Paragraph("3. " + ("Geometría verificada" if es_verif else "Geometría óptima encontrada"), est["h2"]))
    dims = resultado.get("mejor_diseno") or {}
    filas = [["Dimensión", "Valor (m)"]] + [[escape(e), _f(dims.get(k), 2)] for k, e in DIMENSIONES if k in dims]
    E.append(_tabla(filas, est, anchos=[10 * cm, 7 * cm]))
    cq = resultado.get("cantidades") or {}
    if cq:
        E.append(Spacer(1, 6))
        filas = [["Cantidad de obra por metro de estribo", "Valor"],
                 ["Concreto de zapata", f"{cq['concreto_zapata_m3']:.2f} m³"],
                 ["Concreto de pantalla, cartelas, cajuela y parapeto", f"{cq['concreto_pantalla_m3']:.2f} m³"],
                 ["Concreto ciclópeo", f"{cq['ciclopeo_m3']:.2f} m³"],
                 ["Acero de refuerzo", f"{cq['acero_kg']:.0f} kg"],
                 ["Encofrado de pantalla / de zapata",
                  f"{cq['encofrado_pantalla_m2']:.2f} / {cq['encofrado_zapata_m2']:.2f} m²"],
                 ["Excavación (y eliminación)", f"{cq['excavacion_m3']:.2f} m³"],
                 ["Relleno con material de préstamo", f"{cq['relleno_m3']:.2f} m³"]]
        E.append(_tabla(filas, est, anchos=[10 * cm, 7 * cm]))
        E.append(Paragraph("Las cantidades de obra no dependen de los precios unitarios.", est["aviso"]))
    est_ac = resultado.get("estructural") or {}
    if est_ac:
        E.append(Spacer(1, 6))
        nombres = {"pantalla": "Pantalla", "talon": "Talón", "punta": "Punta"}
        filas = [["Acero principal", "Barra", "Espaciamiento", "As colocado / requerido (cm²/m)"]]
        for sec, e in est_ac.items():
            filas.append([nombres.get(sec, sec), "Ø " + str(e.get("barra", "-")) + " pulg",
                          f"{float(e.get('s', 0)) * 100:.0f} cm",
                          f"{float(e.get('As_prov', 0)):.1f} / {float(e.get('As_req', 0)):.1f}"])
        E.append(_tabla(filas, est, anchos=[4 * cm, 3 * cm, 3.5 * cm, 6.5 * cm]))
    cd = resultado.get("costo_desglose")
    if cd:
        E.append(Spacer(1, 6))
        filas = [["Partida del costo directo", "S/ por m"]] + [[e, f"{cd[k]:,.2f}"] for k, e in COSTOS if k in cd]
        filas.append(["TOTAL costo directo", f"{cd.get('total', 0):,.2f}"])
        E.append(_tabla(filas, est, anchos=[10 * cm, 7 * cm]))
        if origen:
            E.append(Paragraph(escape(f"Costo directo (sin gastos generales, utilidad ni IGV), {origen}."), est["aviso"]))

    if ruta_diagrama and os.path.exists(ruta_diagrama):
        E.append(Spacer(1, 8))
        E.append(Paragraph("Sección transversal acotada del estribo " + ("verificado" if es_verif else "óptimo"), est["h2"]))
        img = Image(ruta_diagrama)
        ancho = 16.5 * cm
        img.drawHeight = ancho * img.imageHeight / img.imageWidth
        img.drawWidth = ancho
        E.append(img)

    # 4. Verificaciones
    E.append(PageBreak())
    E.append(Paragraph("4. Verificaciones AASHTO LRFD (demanda / capacidad, cumple si DC ≤ 1)", est["h2"]))
    det = resultado.get("dc_detalle") or {}
    filas = [["Verificación", "DC", "Estado"]]
    for k, v in sorted(det.items(), key=lambda kv: -kv[1]):
        estado = "sin datos" if v >= 99.0 else ("cumple" if v <= 1.0 else "NO cumple")
        filas.append([escape(etiqueta_dc_humana(k)), _f(v), estado])
    #  portante en combinaciones que ya fallan por
    # deslizamiento o excentricidad: "no aplica", con el valor solo como trazabilidad.
    for k, info in sorted((resultado.get("dc_no_aplica") or {}).items()):
        val = "q_n ≈ 0" if info.get("qn_nulo") else f"({_f(info.get('valor'))})"
        filas.append([escape(etiqueta_dc_humana(k)), val,
                      escape(f"no aplica: gobierna {info.get('motivo', '')}")])
    if dsp:
        filas.append([escape("Profundidad de desplante bajo la socavación: margen mínimo 1.00 m (Manual de "
                             "Puentes MTC 2018, Art. 1.2.4; AASHTO LRFD 2.6.4.4.2)"),
                      f"{dsp.get('margen', 0):.2f} m", "cumple" if dsp.get("cumple") else "NO cumple"])
    for clave, etq, v, info in (resultado.get("filas_extra") or []):
        filas.append([escape(etq), _f(v), "informativo" if info else ("cumple" if v <= 1.0 else "NO cumple")])
    for k, v in sorted((resultado.get("dc_volteo") or {}).items(), key=lambda kv: -kv[1]):
        filas.append([escape(etiqueta_dc_humana(k)), _f(v), "informativo (se controla por β)"])
    E.append(_tabla(filas, est, anchos=[11.5 * cm, 2 * cm, 3.5 * cm]))

    # 5. Confiabilidad
    E.append(Paragraph("5. Confiabilidad (índice β, Monte Carlo)", est["h2"]))
    bd_s = resultado.get("betas_sismo_detalle") or {}
    bd_e = resultado.get("betas_estatico_detalle") or {}
    bobj = resultado.get("beta_objetivo", 3.0)
    if bd_s:
        filas = [["Modo de falla", "β con sismo", "β sin sismo", f"Cumple β ≥ {bobj:.1f}"]]
        for k, e in NOMBRES_BETA.items():
            s = bd_s.get(k); t = bd_e.get(k)
            fmt = lambda d: (f"≥ {d['beta']:.3f}" if d.get("cota_inferior")  # noqa: E731
                             else (f"≤ {d['beta']:.3f}" if d.get("cota_superior") else _f(d["beta"])))
            fs = fmt(s) if s else "-"
            ft = fmt(t) if t else "-"
            ok = all(x is None or x["beta"] >= bobj for x in (s, t))
            filas.append([e, fs, ft, "sí" if ok else "NO"])
        E.append(_tabla(filas, est, anchos=[7.5 * cm, 3 * cm, 3 * cm, 3.5 * cm]))
        E.append(Paragraph(
            f"β objetivo = {bobj:.1f} (Basha y Sivakumar Babu, 2010). \"≥\" indica que no hubo ninguna "
            f"falla en las {resultado['parametros']['n_mc_beta']:,} muestras: β es una cota inferior.",
            est["aviso"]))
    else:
        E.append(Paragraph("No calculado: el diseño encontrado no cumple las restricciones.", est["normal"]))

    # 6. Advertencias
    E.append(Paragraph("6. Advertencias y alcance", est["h2"]))
    for a in (avisos or []):
        E.append(Paragraph(escape("- " + a), est["aviso"]))
    E.append(Paragraph(
        "Las cargas de la superestructura (PDC, PDW, PLL+IM, BR) son datos externos que este software "
        "no recalcula. El costo es el costo directo por metro de estribo (sin gastos generales, utilidad "
        "ni IGV) con los precios unitarios indicados; para un presupuesto actual se deben escribir los "
        "precios del propio presupuesto. El resultado es un apoyo al diseño: debe revisarlo un ingeniero responsable.",
        est["aviso"]))
    E.append(Spacer(1, 12))
    E.append(Paragraph("Generado por SOCAV HN. Software de apoyo al artículo.", est["footer"]))
    doc.build(E)


def etiqueta_dc_humana_max(etq: str) -> str:
    try:
        from ui.pantalla_optimizacion import _etiqueta_max_humana
        return _etiqueta_max_humana(etq)
    except Exception:  # noqa: BLE001
        return etq

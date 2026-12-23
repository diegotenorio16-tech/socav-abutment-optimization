# -*- coding: utf-8 -*-
"""
reporte.py -- Generacion del reporte PDF (via reportlab) de una
prediccion de SOCAV HN. Mismo patron que
otro software (leido solo como referencia de
estructura, nunca copiado literalmente): valores de entrada, resultado,
R2 del modelo y advertencias/limitaciones, en ese orden; sin cajas de
color (solo el encabezado de tabla con el acento navy), texto justificado.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from config_socavacion import N_FILAS_ENTRENAMIENTO, N_PUENTES, R2_DESV_ESTANDAR, R2_PROMEDIO

NAVY = colors.HexColor("#1B3A6B")
GRIS = colors.HexColor("#5b6472")
NEGRO = colors.HexColor("#111111")
GRIS_LINEA = colors.HexColor("#b9bfc9")


def _estilos():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle(
            "titulo", parent=base["Title"], textColor=NAVY, fontSize=18, spaceAfter=4,
        ),
        "subtitulo": ParagraphStyle(
            "subtitulo", parent=base["Normal"], textColor=GRIS, fontSize=9, spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], textColor=NAVY, fontSize=12,
            spaceBefore=12, spaceAfter=6,
        ),
        "normal": ParagraphStyle(
            "normal", parent=base["Normal"], fontSize=9.5, leading=13.5,
            alignment=TA_JUSTIFY,
        ),
        "tabla": ParagraphStyle(
            "tabla", parent=base["Normal"], fontSize=9.2, leading=12.5, textColor=NEGRO,
        ),
        "tabla_header": ParagraphStyle(
            "tabla_header", parent=base["Normal"], fontSize=9.2, leading=12.5,
            textColor=colors.white, fontName="Helvetica-Bold",
        ),
        "aviso": ParagraphStyle(
            "aviso", parent=base["Normal"], fontSize=8.8, leading=12.5,
            alignment=TA_JUSTIFY, spaceAfter=4,
        ),
        "footer": ParagraphStyle(
            "footer", parent=base["Normal"], fontSize=7.5, textColor=GRIS,
            alignment=TA_JUSTIFY,
        ),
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


def generar_pdf(ruta: Path, entradas: dict, resultado, advertencias: list[str]) -> None:
    """Genera el reporte PDF de una prediccion de socavacion.

    entradas: dict con Fr, L_h, d50_h, suelo (texto), metodo, h (o None)
    resultado: ResultadoPrediccion (ver core/predictor.py)
    """
    estilos = _estilos()
    doc = SimpleDocTemplate(
        str(ruta), pagesize=A4,
        leftMargin=2.2 * cm, rightMargin=2.2 * cm,
        topMargin=2.0 * cm, bottomMargin=2.0 * cm,
    )
    elementos = []

    elementos.append(Paragraph(
        # Nombre corregido  "SOCIA" era el nombre del software
        # independiente previo a la fusion; la app se llama SOCAV HN.
        "SOCAV HN: Reporte de predicción de socavación en estribos", estilos["titulo"],
    ))

    puente = (entradas.get("puente") or "").strip()
    estribo = (entradas.get("estribo") or "").strip()
    if puente or estribo:
        partes = []
        if puente:
            partes.append(f"Puente: {puente}")
        if estribo:
            partes.append(f"Estribo: {estribo}")
        elementos.append(Paragraph(" · ".join(partes), estilos["h2"]))

    # "Modulo B" corregido  dentro de SOCAV HN la prediccion de
    # socavacion es el Paso 2 (Modulo A en config_socavacion.py); "Modulo B"
    # es el diseno del estribo.
    elementos.append(Paragraph(
        f"Paso 2 (Socavación) · XGBoost + PSO · generado {datetime.now():%Y-%m-%d %H:%M}",
        estilos["subtitulo"],
    ))

    elementos.append(Paragraph("1. Variables de entrada", estilos["h2"]))
    filas_entrada = [["Variable", "Valor"]]
    if puente:
        filas_entrada.append(["Nombre del puente", puente])
    if estribo:
        filas_entrada.append(["Estribo evaluado", estribo])
    filas_entrada.append(["Número de Froude (Fr)", f"{entradas['Fr']:.4f}"])
    filas_entrada.append(["L / h (estribo / tirante)", f"{entradas['L_h']:.3f}"])
    filas_entrada.append(["d50 / h (grano / tirante)", f"{entradas['d50_h']:.6f}"])
    filas_entrada.append(["Tipo de suelo del cauce", entradas["suelo"]])
    filas_entrada.append(["Método de cálculo del expediente", entradas["metodo"]])
    elementos.append(_tabla(filas_entrada, estilos, anchos=[8 * cm, 8 * cm]))
    #  la ventana del Paso 2 pide solo las 5
    # variables del modelo; K1 y theta son valores fijos del programa y el
    # tirante h llega del Paso 3 (solo para expresar ds en metros).
    filas_fijos = [["Dato complementario (no es variable del modelo)", "Valor"]]
    if entradas.get("k1") is not None:
        filas_fijos.append(["Forma del estribo (Froehlich, K1), valor fijo del programa",
                            f"{entradas.get('forma', '')} (K1 = {entradas['k1']:.2f})"])
        filas_fijos.append(["Ángulo del estribo con la corriente (Froehlich, K2), valor fijo del programa",
                            f"{entradas.get('theta', 90.0):.0f}° (perpendicular a la corriente)"])
    h_rep = entradas.get("h") or (getattr(getattr(resultado, "dominio", None), "h", None))
    filas_fijos.append(["Tirante h para expresar ds en metros (tomado del Paso 3)",
                        f"{h_rep:.3f} m" if h_rep else "no ingresado en el Paso 3 (solo se reporta ds/h)"])
    elementos.append(Spacer(1, 4))
    elementos.append(_tabla(filas_fijos, estilos, anchos=[8 * cm, 8 * cm]))

    elementos.append(Spacer(1, 10))
    ev = getattr(resultado, "dominio", None)
    if ev is None:
        elementos.append(Paragraph("2. Resultado de la predicción", estilos["h2"]))
        filas_resultado = [["Magnitud", "Valor"]]
        filas_resultado.append(["Socavación relativa (ds/h)", f"{resultado.ds_h:.4f}"])
        if resultado.socavacion_absoluta_m is not None:
            filas_resultado.append(
                ["Socavación absoluta (ds)", f"{resultado.socavacion_absoluta_m:.4f} m"]
            )
        elementos.append(_tabla(filas_resultado, estilos, anchos=[8 * cm, 8 * cm]))
    else:
        #  regla de dominio de validez (core_socavacion/dominio_validez.py)
        from core_socavacion.dominio_validez import (CITA_HHD, DS_H_MAX, POR_QUE_FROEHLICH, filas_tabla,
                                                     k_theta, texto_rango_validez)
        f = filas_tabla(ev)
        elementos.append(Paragraph("2. Resultado: modelo, Froehlich y valor adoptado", estilos["h2"]))
        t = _tabla(f["valores"], estilos, anchos=[8 * cm, 4 * cm, 4 * cm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 3), (-1, 3),
                                colors.HexColor("#FFF3CD") if not ev.dentro else colors.HexColor("#D6EAF8"))]))
        elementos.append(t)
        elementos.append(Spacer(1, 4))
        elementos.append(Paragraph(
            f"<b>Valor adoptado: ds/h = {ev.ds_h_adoptado:.4f}"
            + (f", ds = {ev.ds_adoptado_m:.2f} m" if ev.ds_adoptado_m is not None else "")
            + f"</b> ({ev.origen_adoptado}). Es el valor que pasa al diseño del estribo (Paso 3), "
            "donde el usuario puede corregirlo a mano.", estilos["normal"]))
        elementos.append(Paragraph(
            f"Ecuación de Froehlich ({CITA_HHD}): ds/h = 2.27·K1·K2·(L/h)<super>0.43</super>·"
            f"Fr<super>0.61</super> + 1, con K1 = {ev.k1:.2f} ({ev.forma}) y K2 = (ángulo/90)<super>0.13</super> = "
            f"{k_theta(ev.theta):.3f} (ángulo = {ev.theta:.0f}°), valores fijos del programa. Usa los mismos "
            "Fr y L/h del modelo; ds en metros = (ds/h)·h con el tirante del Paso 3. "
            + POR_QUE_FROEHLICH, estilos["aviso"]))

        elementos.append(Spacer(1, 6))
        elementos.append(Paragraph("2.1 Dominio de validez del modelo", estilos["h2"]))
        elementos.append(Paragraph(
            "El modelo solo se considera validado dentro del rango de los datos con que se entrenó "
            f"({N_FILAS_ENTRENAMIENTO} estribos de {N_PUENTES} puentes del conjunto de entrenamiento): {texto_rango_validez()} (máximo del conjunto). Dentro de ese rango se adopta el valor del "
            "modelo y Froehlich queda como referencia; fuera de él se adopta el mayor de los dos.",
            estilos["normal"]))
        t2 = _tabla(f["dominio"], estilos, anchos=[4 * cm, 3 * cm, 6 * cm, 3 * cm])
        for i, fila in enumerate(f["dominio"][1:], start=1):
            if fila[-1] == "FUERA":
                t2.setStyle(TableStyle([("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F8D7DA"))]))
        elementos.append(t2)
        elementos.append(Spacer(1, 4))
        elementos.append(Paragraph("<b>Criterio:</b> " + ev.criterio(), estilos["normal"]))
        for m in ev.motivos_fuera():
            elementos.append(Paragraph(f"- {m}", estilos["aviso"]))

    elementos.append(Spacer(1, 10))
    elementos.append(Paragraph("3. Desempeño del modelo", estilos["h2"]))
    elementos.append(Paragraph(
        f"Validación Leave-One-Bridge-Out (LOBO): R2 = {R2_PROMEDIO:.3f} +/- {R2_DESV_ESTANDAR:.3f} "
        f"(XGBoost + PSO, {N_FILAS_ENTRENAMIENTO} filas de "
        f"{N_PUENTES} puentes del conjunto de entrenamiento).",
        estilos["normal"],
    ))

    elementos.append(Spacer(1, 10))
    elementos.append(Paragraph("4. Advertencias y limitaciones", estilos["h2"]))
    if advertencias:
        for a in advertencias:
            elementos.append(Paragraph(f"- {a}", estilos["aviso"]))
    elementos.append(Paragraph(
        "Este es un modelo ESTADÍSTICO entrenado con solo "
        f"{N_FILAS_ENTRENAMIENTO} casos, NO una medición física ni "
        "un sustituto de un estudio de socavación detallado. Un R2 moderado "
        "significa que el modelo no explica toda la "
        "variabilidad observada: usar el resultado como apoyo "
        "referencial, siempre con criterio ingenieril y verificación con "
        "métodos empíricos (Artamonov, Froehlich, HIRE, "
        "Liu-Chang-Skinner, Melville) y, de ser posible, datos de campo.",
        estilos["aviso"],
    ))

    elementos.append(Spacer(1, 14))
    elementos.append(Paragraph(
        "Generado por SOCAV HN. Software de apoyo al artículo.",
        estilos["footer"],
    ))

    doc.build(elementos)

# -*- coding: utf-8 -*-
"""
core/valores_defecto.py
Valores por defecto de un caso nuevo y su FUENTE.

Modo 1 (diseñar y optimizar): el usuario no debe escribir todo uno por uno. El
caso nuevo arranca con valores típicos documentados (materiales, relleno,
factores normativos, parámetros del algoritmo, precios unitarios de referencia
con su fecha) y el usuario solo revisa los DATOS PROPIOS DEL SITIO (geometría
del puente, H, cargas de la superestructura, suelo, socavación, NAME, sismo).

Este módulo NO cambia ningún valor del motor ni de core/caso.py: solo clasifica
cada campo del Paso 2 y documenta de dónde sale su valor por defecto. Los
valores de un caso nuevo son los de CasoDiseno() (los del estribo derecho de
ejemplo para los datos del sitio, como ejemplo que el usuario debe reemplazar).

Categorías:
  "sitio"     dato propio del sitio o del puente: el usuario DEBE revisarlo
              (el valor que trae es el de ejemplo, solo como ejemplo).
  "tipico"    valor típico documentado: se puede dejar si el proyecto no dice
              otra cosa.
  "optimiza"  dimensión que decide el optimizador en el modo Diseñar (la del
              formulario es solo semilla/referencia). En el modo Verificar es el
              diseño que se revisa y pasa a ser "sitio".
  "calculado" valor calculado por el programa o de solo lectura.
"""
from __future__ import annotations

SITIO, TIPICO, OPTIMIZA, CALCULADO = "sitio", "tipico", "optimiza", "calculado"

# clave -> (categoría, fuente o motivo, ejemplo/nota)
CAMPOS = {
    # ---------------- geometría y cotas del sitio
    "H": (SITIO, "Altura del estribo: rasante del puente menos cota de desplante (planos del proyecto)."),
    "z_base": (SITIO, "Cota de desplante de la zapata (planos / estudio geotécnico del sitio)."),
    "z_front": (SITIO, "Cota del terreno al pie del estribo, lado del cauce (topografía / estudio hidráulico)."),
    "cota_name": (SITIO, "NAME del estudio hidrológico del sitio (Tr de diseño)."),
    "scour_general": (SITIO, "Socavación general del estudio hidráulico del sitio (Lischtvan-Lebediev u otro)."),
    "scour_local": (SITIO, "Socavación local al pie del estribo (fórmula del expediente: Froehlich, HIRE, Artamonov, HEC-18)."),
    "scour": (CALCULADO, "Socavación total = general + local (calculada)."),
    "cota_terreno": (SITIO, "Cota del terreno natural desde donde se excava (topografía del sitio)."),
    "cota_agua_media": (SITIO, "Nivel de agua medio o de estiaje para el sismo (AASHTO C11.5.6), estudio hidrológico."),
    # ---------------- dimensiones que optimiza el programa (semilla)
    "B": (OPTIMIZA, "Ancho de zapata: lo decide el optimizador (semilla B = 2H/3)."),
    "Lp": (OPTIMIZA, "Punta: lo decide el optimizador (semilla B/3)."),
    "D": (OPTIMIZA, "Espesor de zapata: lo decide el optimizador (semilla 0.1H)."),
    "tinf": (OPTIMIZA, "Espesor inferior de pantalla: lo decide el optimizador (semilla 0.1H)."),
    "tsup": (OPTIMIZA, "Espesor superior de pantalla: lo decide el optimizador (semilla H/24 ≥ 0.30 m)."),
    "hc": (OPTIMIZA, "Concreto ciclópeo: lo decide el optimizador si se permite (casilla)."),
    "ov": (OPTIMIZA, "Vuelo del ciclópeo: lo decide el optimizador si se permite."),
    "hdent": (OPTIMIZA, "Dentellón: lo decide el optimizador."),
    "bdent": (OPTIMIZA, "Ancho del dentellón: 0.60 m fijo en la optimización."),
    # ---------------- cajuela y parapeto (dependen del tablero)
    "hpar": (SITIO, "Altura del parapeto = peralte de la viga + apoyo + losa (depende de la superestructura)."),
    "e1": (SITIO, "Altura de la cajuela (asiento del apoyo), según el apoyo de la superestructura."),
    "bpar": (TIPICO, "Parapeto de 0.25 m: espesor usual (0.20 a 0.30 m) en estribos de puentes cortos."),
    "e2": (TIPICO, "Cartelas de 0.60 m bajo la cajuela: proporción usual."),
    "t1": (TIPICO, "Vuelo de la cajuela hacia el cauce 0.30 m: valor usual."),
    "t2": (TIPICO, "Vuelo de la cajuela hacia el relleno 0.30 m: valor usual."),
    "hlosa": (TIPICO, "Losa de aproximación de 0.20 m: espesor mínimo usual (0.20 a 0.30 m)."),
    # ---------------- suelo de fundación (EMS del sitio)
    "phif": (SITIO, "Ángulo de fricción del suelo de fundación (EMS del sitio)."),
    "cf": (SITIO, "Cohesión del suelo de fundación (EMS del sitio)."),
    "gf": (SITIO, "Peso unitario natural del suelo de fundación (EMS del sitio)."),
    "gfsat": (SITIO, "Peso unitario saturado del suelo de fundación (EMS del sitio)."),
    "qadm": (SITIO, "Presión admisible del EMS del sitio (1 kg/cm² = 10 t/m²)."),
    "qR_EMS": (CALCULADO, "Presión resistente del EMS: solo referencia, no entra al cálculo."),
    # ---------------- relleno y materiales (típicos)
    "gs": (TIPICO, "1.92 t/m³ = 120 lb/ft³, suelo compactado (arena, limo o arcilla), AASHTO LRFD Tabla 3.5.1-1."),
    "phi": (TIPICO, "30°: valor conservador usual para relleno granular seleccionado y compactado."),
    "delta": (TIPICO, "0°: sin fricción relleno-muro (conservador; con paramento vertical equivale a Rankine)."),
    "beta": (TIPICO, "0°: relleno horizontal detrás del estribo (losa de aproximación)."),
    "theta": (TIPICO, "90°: paramento posterior vertical."),
    "gc": (TIPICO, "2.40 t/m³ = 150 lb/ft³, concreto armado, AASHTO LRFD Tabla 3.5.1-1."),
    "gw": (TIPICO, "1.00 t/m³, agua dulce (AASHTO LRFD Tabla 3.5.1-1: 62.4 lb/ft³)."),
    "fc": (TIPICO, "f'c = 210 kg/cm²: concreto estructural usual de estribos (Manual de Puentes MTC 2018; E.060)."),
    "fy": (TIPICO, "fy = 4200 kg/cm²: acero corrugado grado 60 (ASTM A615)."),
    # ---------------- sismo (sitio) y su fracción (típica)
    "PGA": (SITIO, "PGA del mapa de isoaceleraciones del Manual de Puentes MTC 2018 (Tr = 1000 años) para el sitio."),
    "Fpga": (SITIO, "Factor de sitio según la clase de sitio del EMS (AASHTO Tabla 3.10.3.2-1)."),
    "kh_fac": (TIPICO, "kh = 0.5·kh0: se admite un desplazamiento lateral de 1 a 2 in (AASHTO 11.6.5.2.2)."),
    # ---------------- cargas de la superestructura (sitio)
    "PDC": (SITIO, "Reacción por carga muerta del tablero por metro de estribo (análisis de la superestructura)."),
    "PDW": (SITIO, "Reacción por carpeta asfáltica por metro de estribo (análisis de la superestructura)."),
    "PLL": (SITIO, "Reacción por carga viva HL-93 + impacto (y peatonal si hay vereda) por metro de estribo."),
    "BR": (SITIO, "Frenado por metro de estribo (AASHTO 3.6.4), del análisis de la superestructura."),
    "hBR": (TIPICO, "1.80 m sobre la rasante: AASHTO LRFD 3.6.4 (6 ft)."),
    "L_puente": (SITIO, "Longitud del puente, para el asiento mínimo N de la cajuela (AASHTO 4.7.4.4)."),
    "esviaje": (SITIO, "Esviaje del apoyo (planos del proyecto); 0° en un puente recto."),
}

# Opciones (combos y casillas) con su valor por defecto y fuente
OPCIONES = [
    ("Criterio de diseño", "AASHTO LRFD + confiabilidad (β ≥ 3.0)",
     "β objetivo 3.0: Basha y Sivakumar Babu (2010); criterio del artículo."),
    ("Socavación en el sismo", "Mitad de la socavación total",
     "AASHTO LRFD C3.4.1: la socavación local no se combina con el sismo."),
    ("Tipo de suelo de fundación", "c-φ en esfuerzos totales (dato del sitio: revíselo)",
     "AASHTO 10.6.3.1.2a y 10.6.3.4; elija según el EMS de su sitio."),
    ("Concreto ciclópeo al optimizar", "No permitido",
     "Opcional; márquelo si el proyecto admite falsa zapata (hc ≤ 1.50 m, ov ≤ 1.00 m)."),
    ("Algoritmo", "GA, población 80, iteraciones 160 (PSO 80 × 160; GWO 50 × 160)",
     "Estudio de sensibilidad de hiperparámetros del artículo."),
    ("Precios unitarios", "Valores ilustrativos (S/), no corresponden a ningún presupuesto",
     "Costos directos (sin GG, utilidad ni IGV) de referencia ilustrativos; reemplácelos "
     "por los de su propio presupuesto si los tiene."),
]

# Factores normativos fijos del motor (no editables, para documentarlos)
FACTORES_NORMATIVOS = [
    ("Factores de carga γ (Resistencia Ia/Ib, Evento Extremo I, Servicio I)",
     "AASHTO LRFD Tablas 3.4.1-1 y 3.4.1-2 (= Manual de Puentes MTC 2018)"),
    ("φ capacidad portante 0.55, φ deslizamiento 1.00, φ pasivo 0.50 (Resistencia)",
     "AASHTO LRFD Tabla 11.5.7-1 (estribos y muros de gravedad / semigravedad)"),
    ("φ = 1.00 en Evento Extremo, salvo capacidad portante φb = 0.80", "AASHTO LRFD 11.5.8"),
    ("Excentricidad máxima B/3 (Resistencia), 11/30·B en sismo con γEQ = 0.5", "AASHTO LRFD 11.6.3.3 y 11.6.5.1"),
    ("Altura equivalente de sobrecarga heq (1.20 / 0.90 / 0.60 m para H = 1.5 / 3 / 6 m)",
     "AASHTO LRFD Tabla 3.11.6.4-1"),
    ("Flexión φ = 0.90; corte φ = 0.90 (método general sin estribos)", "AASHTO LRFD 5.5.4.2 y 5.7.3.4.2"),
    ("Desplante mínimo 1.00 m bajo el nivel socavado", "Manual de Puentes MTC 2018, Art. 1.2.4; AASHTO 2.6.4.4.2"),
    ("β objetivo = 3.0 (deslizamiento, excentricidad, capacidad portante)", "Basha y Sivakumar Babu (2010)"),
]

COLOR_CATEGORIA = {SITIO: "#29B6F6", TIPICO: "#27AE60", OPTIMIZA: "#BB8FCE", CALCULADO: "#AED6F1"}
TEXTO_CATEGORIA = {
    SITIO: "dato de su sitio: DEBE revisarlo",
    TIPICO: "valor típico documentado: puede dejarlo",
    OPTIMIZA: "lo decide el optimizador (semilla)",
    CALCULADO: "calculado / solo referencia",
}


def categoria(clave: str, modo: str = "disenar") -> str:
    """Categoría del campo en el modo dado ('disenar' o 'verificar'). En el
    modo verificar, las dimensiones del estribo son el diseño que se revisa,
    así que pasan a ser datos que el usuario debe escribir."""
    cat = CAMPOS.get(clave, (CALCULADO, ""))[0]
    if modo == "verificar" and cat == OPTIMIZA:
        return SITIO
    return cat


def fuente(clave: str) -> str:
    return CAMPOS.get(clave, ("", ""))[1]


def html_tabla_defectos() -> str:
    """Tabla HTML (para el diálogo de ayuda) con todos los valores por defecto,
    su categoría y su fuente."""
    from core.caso import CasoDiseno
    d = CasoDiseno().a_dict()
    filas = []
    for clave, (cat, src) in CAMPOS.items():
        v = d.get(clave)
        if isinstance(v, float):
            v = f"{v:g}"
        col = COLOR_CATEGORIA[cat]
        filas.append(f"<tr><td><b>{clave}</b></td><td>{v if v is not None else '-'}</td>"
                     f"<td style='color:{col}'><b>■</b> {TEXTO_CATEGORIA[cat]}</td><td>{src}</td></tr>")
    ops = "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td>{c}</td></tr>" for a, b, c in OPCIONES)
    fac = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in FACTORES_NORMATIVOS)
    cu = CasoDiseno().costos_unitarios
    pre = "".join(f"<tr><td>{k}</td><td>{v:.2f}</td></tr>" for k, v in cu.items())
    return (
        "<h3>Valores por defecto de un caso nuevo</h3>"
        "<p>Un caso nuevo ya trae todos los campos llenos. Los marcados con "
        f"<span style='color:{COLOR_CATEGORIA[SITIO]}'><b>■ celeste</b></span> son datos de SU sitio o de SU "
        "puente: el valor que traen es el del estribo derecho de ejemplo solo como ejemplo y debe "
        f"reemplazarlo. Los marcados con <span style='color:{COLOR_CATEGORIA[TIPICO]}'><b>■ verde</b></span> son "
        "valores típicos documentados que puede dejar. Los "
        f"<span style='color:{COLOR_CATEGORIA[OPTIMIZA]}'><b>■ lila</b></span> los decide el optimizador en el "
        "modo Diseñar (en el modo Verificar son las medidas del estribo que se revisa).</p>"
        "<table border='1' cellspacing='0' cellpadding='3'><tr><th>Campo</th><th>Valor</th><th>Categoría</th>"
        "<th>Fuente</th></tr>" + "".join(filas) + "</table>"
        "<h3>Opciones por defecto</h3><table border='1' cellspacing='0' cellpadding='3'>"
        "<tr><th>Opción</th><th>Valor</th><th>Fuente</th></tr>" + ops + "</table>"
        "<h3>Precios unitarios de referencia (S/)</h3><p>Valores ilustrativos de referencia, "
        "costos directos sin gastos generales, utilidad ni IGV.</p>"
        "<table border='1' cellspacing='0' cellpadding='3'><tr><th>Partida</th><th>S/</th></tr>" + pre + "</table>"
        "<h3>Factores normativos fijos</h3><table border='1' cellspacing='0' cellpadding='3'>"
        "<tr><th>Factor</th><th>Referencia</th></tr>" + fac + "</table>"
    )

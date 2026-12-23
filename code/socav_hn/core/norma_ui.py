# -*- coding: utf-8 -*-
"""
core/norma_ui.py

Selector "Norma de diseño" de la interfaz, según la documentacion del proyecto: el
motor recibe la norma dentro del caso (CasoDiseno.norma = "MTC2018" |
"AASHTO2020"). El defecto del dataclass sigue en AASHTO2020 por la campaña
estadística; la INTERFAZ pone MTC2018. Aquí hay textos y una función que anota
en el resultado qué norma se usó (veredicto, tabla D/C, diseño recomendado,
comparación y memoria de cálculo).
"""
from __future__ import annotations

NORMAS = {
    "MTC2018": "Manual de Puentes MTC 2018 (norma peruana)",
    "AASHTO2020": "AASHTO LRFD 2020 (9.ª edición)",
}
#  opción "Ambas" (envolvente de las dos normas, core/envolvente_normas.py),
# POR DEFECTO en la interfaz. NORMAS sigue con las dos normas del motor.
NORMA_AMBAS = "AMBAS"
NORMAS_UI = {
    NORMA_AMBAS: "Ambas: MTC 2018 y AASHTO LRFD 2020 (envolvente)",
    **NORMAS,
}
NORMA_DEFECTO_UI = NORMA_AMBAS

SUELOS_MTC = {
    "arcilla": "Arcilla (concreto vaciado sobre arcilla: φτ = 0.85, φb = 0.50)",
    "arena": "Arena o grava (concreto vaciado sobre arena: φτ = 0.80, φb = 0.45)",
    "roca": ("Roca (φb = 0.45; φτ = 0.80, porque la tabla no lo da; deslizamiento V·tanδ, e ≤ 0.45·B fuera del "
             "sismo y q_n por Hoek-Brown con qu, RMR y mi)"),
}

AYUDA_NORMA = (
    "El programa verifica y optimiza con la norma elegida. El Manual de Puentes del MTC (2018) es la norma que rige "
    "en el Perú. Usa las mismas cargas y combinaciones que AASHTO LRFD, pero para el deslizamiento y la capacidad "
    "portante de la zapata toma los factores de resistencia de cimentaciones superficiales (Tabla 2.8.1.1.12.6-1: "
    "φτ = 0.80 a 0.85, φb = 0.45 a 0.50, según el suelo de apoyo). En sismo usa φb = 0.80 y kh = 1.0·kh0 "
    "(Art. 2.8.1.1.14.4). AASHTO LRFD 2020 usa los factores de muros y estribos (Tabla 11.5.7-1: φτ = 1.00, "
    "φb = 0.55) y en este programa kh = 0.5·kh0. Con la opción \"Ambas\" (recomendada, la de fábrica) cada diseño "
    "se calcula con las dos normas y debe cumplir las dos a la vez: en cada verificación manda la más exigente, y "
    "los resultados muestran las dos columnas.")


def norma_de(caso) -> str:
    """Norma del motor con que se calcula el caso (MTC2018 o AASHTO2020)."""
    n = getattr(caso, "norma", None) or "MTC2018"
    return n if n in NORMAS else "MTC2018"


def texto_norma(clave: str) -> str:
    return "Norma: " + NORMAS.get(clave, clave)


def etiquetar(resultado: dict, caso) -> dict:
    """Anota en el resultado la norma con que se calculó (la del caso)."""
    if resultado.get("por_norma"):          # ambas normas: ya viene anotado
        return resultado
    n = norma_de(caso)
    resultado["norma"] = n
    resultado["norma_texto"] = texto_norma(n)
    return resultado

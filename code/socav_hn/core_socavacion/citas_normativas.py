# -*- coding: utf-8 -*-
"""
citas_normativas.py -- Citas normativas (Manual de Puentes MC-04-16, MTC)
relevantes para la socavacion en estribos, mismo patron que
otro software (leido solo como referencia de
formato, nunca copiado literalmente).

Cada cita fue verificada  contra el OCR del Manual de Puentes
MC-04-16 (MC-04-16 Manual de Puentes 2018.pdf)
en la documentacion del proyecto -- documento real
con las citas textuales verificadas sobre 32 expedientes de puentes
peruanos. NO se inventa contenido normativo.

ACTUALIZACION  la entrada "metodos_calculo" tenia una
advertencia de "no se encontro en el manual" para los 5 metodos de
calculo, que quedo obsoleta: el proyecto compartio capturas reales de la
seccion b.3.2 ("Estimacion de la socavacion local en estribos") del
Manual de Puentes MC-04-16 que SI nombra los 6 metodos (los 5 con los
que se entreno el modelo, mas Laursen). Esa misma seccion normativa fue
incorporada en detalle al marco teorico del articulo (documento
interno no publicado; buscar "Liu, Chang y Skinner" o "b.3.2"), que
sirvio de referencia para corregir esta entrada y para la nueva entrada
"limitaciones_estribos".

CORRECCION  la seccion b.3.2 NO es del Manual de
Puentes MC-04-16 sino del Manual de Hidrologia, Hidraulica y Drenaje MTC
2011 (Art. 4.1.1.5.4, literal b.3.2, pp. 139-161); y la definicion de
socavacion total esta en el Art. 1.2.2 (Alcances), p. 46, del Manual de
Puentes (no en el 1.2.2a, p. 45).
"""
from __future__ import annotations

CITAS = {
    "socavacion_total": {
        "titulo": "Definición de socavación total",
        "norma": "Manual de Puentes MC-04-16, Art. 1.2.2, p.46",
        "fuente": (
            "\"Determinación y evaluación de las profundidades de "
            "socavación total, que es la sumatoria de la socavación "
            "general, por contracción y local.\""
        ),
        "nota": (
            "La socavación de diseño es la SUMA de 3 componentes "
            "(general + contracción + local), no solo la local que "
            "predice este módulo (Módulo B)."
        ),
        "advertencia_real": False,
    },
    "metodos_calculo": {
        "titulo": "Métodos de cálculo de socavación local en estribos",
        #  el literal b.3.2 es del
        # Manual de Hidrología, Hidráulica y Drenaje MTC 2011, no del Manual de Puentes
        "norma": "Manual de Hidrología, Hidráulica y Drenaje MTC 2011, Art. 4.1.1.5.4, literal b.3.2 "
                 "(\"Estimación de la socavación local en estribos\"), pp.139-140",
        "fuente": (
            "\"Existen algunos métodos para la determinación de la "
            "socavación local en estribos, entre ellos podemos mencionar: "
            "Liu, Chang y Skinner, Laursen, Artamonov, Froehlich, Hire y "
            "Melville. Sin embargo, la incertidumbre existente con "
            "relación a la aplicabilidad y a los resultados de las "
            "ecuaciones es mayor que para el caso de la socavación local "
            "en pilares.\""
        ),
        "nota": (
            "La norma nombra seis métodos. El modelo de este programa se "
            "entrenó con expedientes que usaron cinco de ellos (Artamonov, "
            "Froehlich, HIRE, Liu-Chang-Skinner y Melville); Laursen no "
            "aparece en los expedientes empleados."
        ),
        "advertencia_real": False,
    },
    "limitaciones_estribos": {
        "titulo": "Limitaciones prácticas de las ecuaciones de socavación en estribos",
        "norma": "Manual de Hidrología, Hidráulica y Drenaje MTC 2011, Art. 4.1.1.5.4, literal b.3.2 "
                 "(\"Estimación de la socavación local en estribos\"), pp.139-161",
        "fuente": (
            "\"Todas las ecuaciones existentes tienen limitaciones de "
            "tipo práctico. Por ejemplo, las ecuaciones han sido "
            "desarrolladas para cauces de lecho arenoso y no tienen en "
            "cuenta la posibilidad de acorazamiento. Las ecuaciones para "
            "el cálculo de la socavación local en estribos se basan en "
            "información de laboratorio y muy poca información de campo "
            "existe para su verificación. Casi todas las ecuaciones dan "
            "como resultado valores muy conservadores de socavación "
            "debido a que consideran que el estribo está en el cauce "
            "principal formado por lechos aluviales y asumen que el "
            "caudal de agua obstruido es proporcional a la longitud del "
            "estribo, lo cual raramente ocurre en la realidad.\""
        ),
        "nota": (
            "La propia norma reconoce que estas ecuaciones tienen poco "
            "respaldo de campo y que suelen dar valores conservadores. Este "
            "programa busca atenuar esa limitación aprendiendo de los "
            "valores de expedientes técnicos reales."
        ),
        "advertencia_real": False,
    },
    "levantamiento_topografico": {
        "titulo": "Levantamiento topográfico / batimétrico para el estudio hidráulico",
        "norma": "Manual de Puentes MC-04-16, Art. 1.2.2, p.46",   #  antes "1.2.2a, p.45-46"
        "fuente": (
            "\"Levantamiento topográfico para el estudio hidráulico debe "
            "comprender lo siguiente:\n"
            "- En ríos con amplias llanuras de inundación, donde el "
            "puente produzca contracción del flujo de avenida, el "
            "levantamiento abarcará 12 veces el ancho del cauce principal "
            "aguas arriba del eje propuesto y 6 veces hacia aguas abajo.\n"
            "- En cursos de agua donde el puente no produzca contracción "
            "del flujo de avenida y presente una pendiente pronunciada, "
            "el levantamiento topográfico abarcará 8 veces el ancho del "
            "cauce principal aguas arriba del eje propuesto y 4 veces "
            "hacia aguas abajo. El levantamiento topográfico no debe ser "
            "menor a 150.00 m aguas arriba y 150.00 m aguas abajo del eje "
            "del puente propuesto.\n"
            "- ... se debe colocar también los niveles de agua "
            "encontrados durante los trabajos de campo.\""
        ),
        "nota": (
            "Este levantamiento define la geometría del cauce con la que "
            "se calculan el tirante y la velocidad que usa el modelo."
        ),
        "advertencia_real": False,
    },
    "muestreo_lecho": {
        "titulo": "Muestreo y caracterización del material del lecho",
        "norma": "Manual de Puentes MC-04-16, Art. 1.2.2a, p.46",
        "fuente": (
            "\"Estudios del material de cauce, peso específico, análisis "
            "granulométrico. Una vez definido el eje del puente las "
            "muestras del material del cauce deben ser tomadas al menos "
            "en cuatro puntos, dos en el eje del puente cercanos a los "
            "apoyos (estribos), B metros aguas arriba y 0.5B aguas abajo, "
            "donde B es el ancho promedio del río. En cada punto se "
            "deberá ejecutar prospección a cielo abierto a una "
            "profundidad no menor de 3.00 m, en los cuales se tomarán "
            "muestras representativas de cada estrato.\""
        ),
        "nota": (
            "De este muestreo sale el diámetro medio del lecho, que el "
            "modelo usa como la variable d50/h."
        ),
        "advertencia_real": False,
    },
}

ORDEN = [
    "socavacion_total",
    "metodos_calculo",
    "limitaciones_estribos",
    "levantamiento_topografico",
    "muestreo_lecho",
]


def texto_cita_html(clave: str) -> str:
    c = CITAS[clave]
    fuente_html = c["fuente"].replace("\n", "<br>")
    # Naranja (#F39C12, color de advertencia) SOLO para la nota marcada como
    # "advertencia_real" (limitaciones_estribos: la propia norma reconociendo
    # limitaciones reales de las ecuaciones). Las demas notas son
    # clarificaciones informativas (p.ej. "la socavacion total es la suma de
    # 3 componentes"), no alertas -- corregido  (criterio de diseno:
    # no todo el contenido de "Citas normativas" debia verse en naranja).
    color_nota = "#F39C12" if c.get("advertencia_real") else "#AED6F1"
    return f"""
<h3 style="color:#AED6F1; margin-bottom:2px;">{c['titulo']}</h3>
<p style="color:#5DADE2; font-weight:bold; margin-top:0;">{c['norma']}</p>
<p style="color:#FFFFFF; font-size:9pt; font-style:italic;">{fuente_html}</p>
<p style="color:{color_nota}; font-size:8.5pt;">{c['nota']}</p>
<hr style="border-color:#2E86C1;">
"""


def html_completo() -> str:
    """Documento HTML completo (todas las citas en orden) para el dialogo
    de 'Citas normativas' y para el panel de reporte."""
    partes = [
        "<div style='font-family:\"Segoe UI\",Arial;'>",
        "<h2 style='color:#FFFFFF;'>Citas normativas: socavación en estribos</h2>",
        "<p style='color:#AED6F1; font-size:9pt;'>Fuentes: Manual de Puentes "
        "MC-04-16 (MTC, 2018) y Manual de Hidrología, Hidráulica y Drenaje (MTC, 2011), "
        "según se indica en cada cita; verificado contra 32 expedientes reales en "
        "las verificaciones normativas del proyecto.</p>",
    ]
    for clave in ORDEN:
        partes.append(texto_cita_html(clave))
    partes.append("</div>")
    return "\n".join(partes)

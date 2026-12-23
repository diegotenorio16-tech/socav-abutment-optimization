# -*- coding: utf-8 -*-
"""
dataset_info.py -- "Disponibilidad de datos": informacion legible del
dataset de entrenamiento (Modulo B), con un panel de rangos que indica si el caso cae dentro o fuera del rango de entrenamiento. Las "advertencias de extrapolacion" del
predictor (core/predictor.py) usan los mismos RANGOS de config.py --
este modulo solo los presenta de forma visible y permanente, en vez de
mostrarlos unicamente despues de predecir.
"""
from __future__ import annotations

from config_socavacion import METODOS_CALCULO, N_FILAS_ENTRENAMIENTO, N_PUENTES, RANGOS


def fila_rango_html(clave: str) -> str:
    r = RANGOS[clave]
    return (
        f"<tr>"
        f"<td style='color:#FFFFFF; padding:3px 8px;'>{r['etiqueta']}</td>"
        f"<td align='right' style='color:#AED6F1; padding:3px 8px;'>{r['dataset_min']:g}</td>"
        f"<td align='right' style='color:#AED6F1; padding:3px 8px;'>{r['dataset_max']:g}</td>"
        f"</tr>"
    )


def html_completo() -> str:
    filas = "".join(fila_rango_html(c) for c in ("Fr", "L_h", "d50_h"))
    metodos = ", ".join(METODOS_CALCULO)
    return f"""
<div style='font-family:"Segoe UI",Arial;'>
  <h2 style='color:#FFFFFF;'>Disponibilidad de datos: dataset de entrenamiento</h2>
  <p style='color:#AED6F1;'>
    Módulo B: <b>{N_FILAS_ENTRENAMIENTO} filas</b> provenientes de
    <b>{N_PUENTES} puentes</b> (en esta distribución, un ejemplo sintético).
  </p>
  <p style='color:#AED6F1; font-size:9pt;'>
    Verifique si sus valores de entrada caen DENTRO del rango observado.
    Este es el rango con que se validó el modelo. Si alguna variable queda
    fuera, o el modelo da ds/h mayor que el máximo del conjunto de entrenamiento, el programa adopta el mayor valor entre el modelo y
    la ecuación de Froehlich (Manual HHD MTC 2011) y le avisa qué variable
    está fuera.
  </p>
  <table cellspacing="0" cellpadding="2" width="100%" style="border:1px solid #2E86C1;">
    <tr style='color:#5DADE2; font-weight:bold;'>
      <td style='padding:3px 8px;'>Variable</td>
      <td align='right' style='padding:3px 8px;'>Mín. observado</td>
      <td align='right' style='padding:3px 8px;'>Máx. observado</td>
    </tr>
    {filas}
  </table>
  <p style='color:#AED6F1; font-size:9pt; margin-top:10px;'>
    Variables categóricas:<br>
    &nbsp;&nbsp;- Tipo de suelo del cauce: Granular (0) / Cohesivo (1)<br>
    &nbsp;&nbsp;- Método de cálculo del expediente: {metodos}
  </p>
  <p style='color:#F39C12; font-size:8.5pt; margin-top:10px;'>
    Con solo {N_FILAS_ENTRENAMIENTO} filas, el dataset es pequeño:
    el R2 promedio reportado (ver nota de limitaciones) refleja esa
    limitación de tamaño de muestra.
  </p>
</div>
"""

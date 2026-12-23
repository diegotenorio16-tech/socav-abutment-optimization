# -*- coding: utf-8 -*-
"""
ui/spin_decimal.py
QDoubleSpinBox que acepta indistintamente PUNTO o COMA como separador
decimal.

CORRECCION  (prueba de robustez criterio de diseno antes de cerrar
el software): con el QDoubleSpinBox estandar y el locale del sistema
(es_PE: decimal ".", separador de miles ","), escribir "0,5" NO daba 0.5:
Qt tomaba la coma como separador de miles y el campo quedaba en 5 (o en 45
para "0,45"), en silencio y sin ningun aviso. Error real reproducido en
H, phi, gamma_s, q_adm, socavacion, cotas, PGA (Paso 3), Fr, L/h, d50/h, h
(Paso 2) y costos unitarios (Paso 4).

Este spinbox:
  - usa siempre el locale "C" (decimal "."), sin separador de miles, para
    que el resultado no dependa de la configuracion regional de Windows;
  - reemplaza "," por "." al validar/leer el texto, asi "0,5" == "0.5".
El valor numerico que entregan value()/setValue() no cambia: solo se
corrige la lectura del texto escrito a mano.
"""
from __future__ import annotations

from PyQt5.QtCore import QLocale
from PyQt5.QtWidgets import QDoubleSpinBox


def _locale_c() -> QLocale:
    loc = QLocale(QLocale.C)
    loc.setNumberOptions(QLocale.RejectGroupSeparator | QLocale.OmitGroupSeparator)
    return loc


class SpinDecimal(QDoubleSpinBox):
    """QDoubleSpinBox que acepta "0,5" y "0.5" como el mismo numero."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setLocale(_locale_c())

    def validate(self, texto, pos):
        return super().validate(texto.replace(",", "."), pos)

    def valueFromText(self, texto):
        return super().valueFromText(texto.replace(",", "."))

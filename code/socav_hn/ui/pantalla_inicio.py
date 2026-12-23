# -*- coding: utf-8 -*-
"""
ui/pantalla_inicio.py
Pantalla de inicio con los TRES MODOS del programa:
  1. Diseñar y optimizar mi estribo (función principal; caso nuevo con valores por
     defecto documentados; el usuario revisa solo los datos de su sitio)
  2. Verificar un diseño existente (cumple o no, y si está sobredimensionado)
  3. Casos de validación (expedientes reales): biblioteca de puentes
"""
from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from config import UI_COLORS


class PantallaInicio(QWidget):
    modo_elegido = pyqtSignal(str)   # "disenar" | "verificar" | "biblioteca" | "ejemplo"

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(60, 30, 60, 30)
        v.setSpacing(18)
        t = QLabel("¿Qué quiere hacer?")
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet(f"font-size: 22pt; font-weight: bold; color: {UI_COLORS['text_primary']};")
        v.addWidget(t)
        for clave, titulo, texto in (
                ("disenar", "1. Diseñar y optimizar mi estribo (ingeniero que diseña)",
                 "Diseña como cualquier hoja de cálculo, pero NO sobredimensiona: busca las medidas del estribo en "
                 "voladizo de menor costo que cumplen AASHTO LRFD, la confiabilidad β y el desplante bajo la "
                 "socavación. El caso arranca con valores por defecto documentados (materiales, relleno, factores "
                 "normativos, algoritmo y precios de referencia con su fecha); usted solo revisa los datos de su "
                 "sitio, marcados en celeste: geometría del puente, H, cargas del tablero, suelo, socavación, NAME y "
                 "sismo. Al final exporta la memoria de cálculo en PDF."),
                ("verificar", "2. Verificar un diseño existente (ingeniero en obra)",
                 "Escriba las medidas de un estribo ya diseñado (expediente, plano u hoja de cálculo). El programa le "
                 "dice si cumple o no y, si cumple, si está SOBREDIMENSIONADO: compara su costo con el del diseño "
                 "óptimo que también cumple todo. Si no cumple, le dice en qué falla (D/C, β, desplante) y hacia dónde "
                 "corregir. También exporta la memoria de cálculo en PDF."),
                ("biblioteca", "3. Casos de validación (expedientes reales)",
                 "Biblioteca de puentes reales: compara el diseño de cada expediente con el diseño que debió tener "
                 "(óptimo determinista y óptimo con β ≥ 3.0), con sus cantidades, costos y diferencias.")):
            b = QPushButton(titulo)
            b.setObjectName("success" if clave == "disenar" else "info")
            b.setMinimumHeight(56)
            b.setStyleSheet("font-size: 14pt; text-align: left; padding-left: 18px;")
            b.clicked.connect(lambda _c=False, k=clave: self.modo_elegido.emit(k))
            v.addWidget(b)
            lbl = QLabel(texto)
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"color: {UI_COLORS['text_secondary']}; padding-left: 18px;")
            v.addWidget(lbl)
            if clave == "disenar":
                # Caso práctico de ejemplo
                be = QPushButton("Cargar caso práctico de ejemplo (estribo de 8 m)")
                be.setObjectName("info")
                be.setMinimumHeight(40)
                be.setStyleSheet("font-size: 12pt; text-align: left; padding-left: 36px;")
                be.setToolTip("Carga un caso completo y realista (caso de ejemplo sintético, estribo "
                              "derecho, H = 7.00 m) y lo lleva al Paso 2: presione \"Ejecutar optimización\" y "
                              "obtendrá el diseño recomendado, su dibujo y su memoria de cálculo.")
                be.clicked.connect(lambda _c=False: self.modo_elegido.emit("ejemplo"))
                v.addWidget(be)
        v.addStretch(1)

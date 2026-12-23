# -*- coding: utf-8 -*-
"""
ui/pantalla_placeholder.py
Placeholder reutilizable para las pantallas aun no implementadas en esta
fase (confiabilidad, comparacion real vs. optimo, diagrama del estribo,
exportar PDF). Deja la NAVEGACION ya funcionando entre las 6 pantallas
 y documenta, en pantalla, exactamente que
falta para completar cada una -- ver tambien la seccion "Fase 2/3 -- UI" de
material no publicado.
"""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QLabel, QTextEdit, QVBoxLayout, QWidget


class PantallaPlaceholder(QWidget):

    def __init__(self, titulo: str, pendiente_md: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignTop)

        lbl = QLabel(f"{titulo}: EN CONSTRUCCIÓN")
        lbl.setObjectName("placeholder")
        v.addWidget(lbl)

        texto = QTextEdit()
        texto.setReadOnly(True)
        texto.setPlainText(pendiente_md)
        v.addWidget(texto, stretch=1)

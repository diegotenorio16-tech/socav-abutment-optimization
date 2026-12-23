# -*- coding: utf-8 -*-
"""
dialogo_html.py -- Dialogo simple reutilizable para mostrar un bloque de
HTML con scroll (usado por "Disponibilidad de datos" y "Citas
normativas"). Mismo espiritu que los dialogos de apoyo de
un dialogo similar de otro software, pero generico (recibe el HTML ya
construido en vez de una clave fija).
"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout,
)

from config import UI_COLORS


class DialogoHTML(QDialog):
    def __init__(self, titulo: str, html: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.resize(760, 640)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setStyleSheet(
            f"background-color: {UI_COLORS['bg_secondary']}; "
            f"color: {UI_COLORS['text_primary']}; border: 2px solid {UI_COLORS['accent_1']};"
        )
        self.browser.setHtml(html)
        layout.addWidget(self.browser, stretch=1)

        botones = QDialogButtonBox(QDialogButtonBox.Close)
        botones.rejected.connect(self.reject)
        botones.accepted.connect(self.accept)
        botones.button(QDialogButtonBox.Close).clicked.connect(self.accept)
        layout.addWidget(botones)

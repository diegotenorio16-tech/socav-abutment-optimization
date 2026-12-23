# -*- coding: utf-8 -*-
"""
ui/styles.py
Estilos centralizados de PyQt5 -- hoja de estilos de las interfaces.
Misma paleta UI_COLORS (navy oscuro) y mismas
reglas QSS de header/toolbar/botones/paneles/inputs -- lo unico agregado
aqui respecto de la hoja base es QCheckBox, QProgressBar y QTabBar (no existian
en SOCAVACION porque esa app es de una sola pantalla; aqui hay 6 pantallas
navegables mas un indicador de progreso en vivo del GA/PSO/GWO).

Usar `apply_global_theme(app)` en main.py despues de crear QApplication.
Para botones con variantes, asignar `setObjectName(...)` al QPushButton:
   primary | success | danger | warning | info | ghost
"""
from __future__ import annotations

from PyQt5.QtWidgets import QApplication

from config import UI_COLORS

C = UI_COLORS

GLOBAL_QSS = f"""
QMainWindow, QDialog {{
    background-color: {C['bg_primary']};
    color: {C['text_primary']};
}}

QWidget {{
    background-color: {C['bg_primary']};
    color: {C['text_primary']};
    font-family: "Segoe UI", "Arial", sans-serif;
    font-size: 10pt;
}}

/* ========== GROUP BOX ========== */
QGroupBox {{
    border: 2px solid {C['accent_1']};
    border-radius: 4px;
    margin-top: 22px;
    padding: 14px 8px 8px 8px;
    background-color: {C['bg_secondary']};
    color: {C['accent_1']};
    font-weight: bold;
    font-family: "Arial", sans-serif;
    font-size: 11pt;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 8px;
    top: 0px;
    padding: 4px 14px 4px 14px;
    color: #FFFFFF;
    background-color: {C['accent_1']};
    border: 1px solid {C['highlight']};
    border-radius: 2px;
    font-weight: bold;
}}

/* ========== BOTONES ========== */
QPushButton {{
    background-color: {C['bg_tertiary']};
    color: {C['text_primary']};
    border: 2px solid {C['accent_1']};
    border-radius: 3px;
    padding: 7px 14px;
    font-weight: bold;
    font-family: "Arial", sans-serif;
    font-size: 9pt;
    min-width: 70px;
}}
QPushButton:hover {{
    background-color: {C['accent_1']};
    color: #FFFFFF;
    border-color: {C['highlight']};
}}
QPushButton:pressed {{
    background-color: {C['accent_2']};
    color: #FFFFFF;
}}
QPushButton:disabled {{
    background-color: {C['bg_secondary']};
    color: #555;
    border-color: #333;
}}
QPushButton:checked {{
    background-color: {C['accent_2']};
    color: #FFFFFF;
    border-color: {C['highlight']};
}}

QPushButton#primary {{
    background-color: {C['info']};
    color: #FFFFFF;
    border: 2px solid {C['highlight']};
}}
QPushButton#primary:hover {{
    background-color: {C['highlight']};
    color: #FFFFFF;
}}
QPushButton#success {{
    background-color: {C['success']};
    color: #FFFFFF;
    border: 2px solid {C['success']};
}}
QPushButton#success:hover {{
    background-color: #229954;
}}
QPushButton#danger {{
    background-color: {C['danger']};
    color: #FFFFFF;
    border: 2px solid {C['danger']};
}}
QPushButton#danger:hover {{
    background-color: #C0392B;
}}
QPushButton#warning {{
    background-color: {C['warning']};
    color: #FFFFFF;
    border: 2px solid {C['warning']};
}}
QPushButton#warning:hover {{
    background-color: #ff8c00;
}}
QPushButton#info {{
    background-color: {C['info']};
    color: white;
    border: 2px solid {C['info']};
}}
QPushButton#info:hover {{
    background-color: #3d8cff;
}}
QPushButton#nav {{
    background-color: {C['bg_tertiary']};
    color: {C['text_secondary']};
    border: 2px solid {C['accent_1']};
    border-radius: 3px;
    min-width: 110px;
}}
QPushButton#nav:checked {{
    background-color: {C['accent_1']};
    color: #FFFFFF;
    border-color: {C['highlight']};
}}

/* ========== LABELS ========== */
QLabel {{
    color: {C['text_primary']};
    background: transparent;
}}
QLabel#title {{
    color: #FFFFFF;
    font-family: "Arial", sans-serif;
    font-size: 22pt;
    font-weight: bold;
    background: transparent;
}}
QLabel#subtitle {{
    color: {C['text_secondary']};
    font-family: "Arial", sans-serif;
    font-size: 11pt;
    font-weight: bold;
    background: transparent;
}}
QLabel#section_title {{
    color: {C['accent_1']};
    font-size: 11pt;
    font-weight: bold;
}}
QLabel#resultado_valor {{
    color: {C['success']};
    font-family: "Consolas", "Courier New", monospace;
    font-weight: bold;
    font-size: 18pt;
    background-color: {C['bg_tertiary']};
    border: 1px solid {C['accent_1']};
    border-radius: 3px;
    padding: 8px 12px;
}}
QLabel#metricas {{
    color: {C['success']};
    font-family: "Consolas", "Courier New", monospace;
    font-weight: bold;
    font-size: 9pt;
    background-color: {C['bg_tertiary']};
    border: 1px solid {C['accent_1']};
    border-radius: 3px;
    padding: 4px 8px;
}}
QLabel#advertencia {{
    color: {C['warning']};
    font-weight: bold;
    font-size: 9pt;
}}
QLabel#ok {{
    color: {C['success']};
    font-weight: bold;
}}
QLabel#danger_text {{
    color: {C['danger']};
    font-weight: bold;
}}
QLabel#placeholder {{
    color: {C['text_secondary']};
    font-size: 13pt;
    font-style: italic;
}}

/* ========== COMBO BOX ========== */
QComboBox {{
    background-color: {C['bg_secondary']};
    color: {C['text_primary']};
    border: 2px solid {C['accent_1']};
    border-radius: 3px;
    padding: 5px 10px;
    min-width: 160px;
    font-family: "Arial", sans-serif;
    font-weight: bold;
}}
QComboBox:hover {{
    border-color: {C['highlight']};
    background-color: {C['bg_secondary']};
}}
QComboBox::drop-down {{
    border: none;
    background: transparent;
    width: 18px;
}}
QComboBox::down-arrow {{
    image: none;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 7px solid {C['accent_1']};
    margin-right: 6px;
}}
QComboBox QAbstractItemView {{
    background-color: {C['bg_secondary']};
    color: {C['text_primary']};
    selection-background-color: {C['accent_1']};
    selection-color: #FFFFFF;
    border: 2px solid {C['accent_1']};
    outline: none;
}}

/* ========== INPUTS ========== */
QLineEdit, QSpinBox, QDoubleSpinBox {{
    background-color: {C['bg_secondary']};
    color: {C['text_primary']};
    border: 2px solid {C['accent_1']};
    border-radius: 3px;
    padding: 5px 8px;
    font-family: "Consolas", monospace;
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {C['highlight']};
    background-color: {C['bg_tertiary']};
}}

/* ========== CHECKBOX ========== */
QCheckBox {{
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 2px solid {C['accent_1']};
    border-radius: 3px;
    background-color: {C['bg_secondary']};
}}
QCheckBox::indicator:checked {{
    background-color: {C['accent_1']};
}}

/* ========== TEXT EDIT ========== */
QTextEdit, QPlainTextEdit {{
    background-color: {C['bg_secondary']};
    color: {C['text_primary']};
    border: 2px solid {C['accent_1']};
    border-radius: 3px;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 10pt;
    padding: 6px;
    selection-background-color: {C['accent_1']};
    selection-color: #FFFFFF;
}}

/* ========== TABLE ========== */
QTableWidget {{
    background-color: {C['bg_secondary']};
    color: {C['text_primary']};
    gridline-color: {C['accent_1']};
    border: 2px solid {C['accent_1']};
}}
QHeaderView::section {{
    background-color: {C['accent_2']};
    color: #FFFFFF;
    padding: 4px;
    border: 1px solid {C['accent_1']};
    font-weight: bold;
}}

/* ========== PROGRESS BAR ========== */
QProgressBar {{
    background-color: {C['bg_secondary']};
    border: 2px solid {C['accent_1']};
    border-radius: 3px;
    text-align: center;
    color: {C['text_primary']};
    font-weight: bold;
}}
QProgressBar::chunk {{
    background-color: {C['success']};
    border-radius: 2px;
}}

/* ========== CARDS ========== */
QFrame#card {{
    background-color: {C['bg_secondary']};
    border: 2px solid {C['accent_1']};
    border-radius: 4px;
}}

/* ========== HEADER (azul marino con texto blanco) ========== */
QFrame#header {{
    background-color: {C['accent_2']};
    border-bottom: 3px solid {C['accent_1']};
    border-top: 1px solid {C['highlight']};
}}
QFrame#header QLabel {{
    color: #FFFFFF;
    background: transparent;
}}

QFrame#toolbar {{
    background-color: {C['bg_secondary']};
    border-bottom: 2px solid {C['accent_1']};
}}
QFrame#resultado_container {{
    background-color: {C['bg_tertiary']};
    border: 3px solid {C['accent_1']};
    border-radius: 3px;
}}

/* ========== STATUS BAR ========== */
QStatusBar {{
    background-color: {C['bg_secondary']};
    color: {C['text_secondary']};
    border-top: 2px solid {C['accent_1']};
    font-family: "Consolas", monospace;
    font-size: 9pt;
}}
QStatusBar QLabel {{
    color: {C['text_secondary']};
}}

/* ========== MENU ========== */
QMenuBar {{
    background-color: {C['bg_secondary']};
    color: {C['text_primary']};
    border-bottom: 1px solid {C['accent_1']};
    font-weight: bold;
}}
QMenuBar::item {{
    padding: 6px 12px;
    background: transparent;
}}
QMenuBar::item:selected {{
    background-color: {C['accent_1']};
    color: #FFFFFF;
}}
QMenu {{
    background-color: {C['bg_secondary']};
    color: {C['text_primary']};
    border: 2px solid {C['accent_1']};
}}
QMenu::item {{
    padding: 6px 24px;
}}
QMenu::item:selected {{
    background-color: {C['accent_1']};
    color: #FFFFFF;
}}

/* ========== SCROLLBAR ========== */
QScrollBar:vertical {{
    background-color: {C['bg_secondary']};
    width: 12px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background-color: {C['accent_1']};
    border-radius: 6px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background-color: {C['highlight']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    background: none;
    border: none;
    height: 0;
}}
QScrollBar:horizontal {{
    background-color: {C['bg_secondary']};
    height: 12px;
    border: none;
}}
QScrollBar::handle:horizontal {{
    background-color: {C['accent_1']};
    border-radius: 6px;
    min-width: 30px;
}}
QScrollBar::handle:horizontal:hover {{
    background-color: {C['highlight']};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    background: none;
    border: none;
    width: 0;
}}

/* ========== PESTAÑAS ==========
   Estilo explícito para todos los estados: sin esto, según la plataforma de
   Qt, las pestañas no seleccionadas o al pasar el mouse salían blancas con
   texto ilegible. */
QTabWidget::pane {{
    border: 1px solid {C['accent_1']};
    background-color: {C['bg_primary']};
    top: -1px;
}}
QTabBar {{
    background-color: {C['bg_primary']};
}}
QTabBar::tab {{
    background-color: {C['bg_secondary']};
    color: {C['text_secondary']};
    border: 1px solid {C['accent_1']};
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    padding: 6px 14px;
    margin-right: 2px;
    font-weight: bold;
}}
QTabBar::tab:!selected {{
    background-color: {C['bg_secondary']};
    color: {C['text_secondary']};
    margin-top: 3px;
}}
QTabBar::tab:hover {{
    background-color: {C['bg_tertiary']};
    color: {C['text_primary']};
}}
QTabBar::tab:selected {{
    background-color: {C['accent_1']};
    color: {C['text_primary']};
    border-color: {C['accent_3']};
}}
"""


def apply_global_theme(app: QApplication) -> None:
    """Aplica el tema global. Llamar despues de crear QApplication."""
    app.setStyleSheet(GLOBAL_QSS)

# -*- coding: utf-8 -*-
"""
ui/iconos.py
Iconos propios del software (QPainter, sin dependencias externas ni
librerias de iconos de terceros), para reemplazar los emojis que usaban el
header y la barra lateral de ui/main_window.py (y las pestañas del Paso 3)
-- criterio de diseno: "el
header y la barra lateral usan emojis en vez de iconos propios del
software... que no parezca generado por IA sin cuidado".

Cada icono es un dibujo geometrico simple y monocromatico (un solo color,
normalmente UI_COLORS['text_primary'] o UI_COLORS['accent_3']), pensado
para verse bien a tamanos pequenos (18-28 px) sobre el fondo oscuro de la
paleta de la app. Se devuelven como QIcon (para QPushButton.setIcon /
QTabWidget.addTab) o QPixmap (para el logo del header).

Iconos disponibles (parametro `nombre` de `icono()` / `pixmap_icono()`):
  "proyecto"      -- punta de ubicacion (pin de mapa)
  "socavacion"    -- rio ondulado bajo un estribo/pilar (seccion transversal)
  "estribo"       -- muro en voladizo (pantalla + zapata), mismo trazo que
                      ui/diagrama_socavacion.py / ui/diagrama_estribo.py
  "optimizacion"  -- engranaje (seis dientes), dibujado con QPainterPath
  "resultados"    -- barras de un histograma simple
  "confiabilidad" -- dado (seis puntos) esquematico
  "comparacion"   -- balanza de dos platos
  "diagrama"      -- regla + cota (linea con flechas)
  "pdf"           -- hoja de documento con esquina doblada
  "logo"          -- combinacion estribo + onda de rio, usada en el header
"""
from __future__ import annotations

import math

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from config import UI_COLORS


def _nuevo_pixmap(size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    return pm


def _pen(color: str, ancho: float) -> QPen:
    p = QPen(QColor(color))
    p.setWidthF(ancho)
    p.setCapStyle(Qt.RoundCap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


# ------------------------------------------------------------------
def _dibujar_proyecto(p: QPainter, s: float, color: str) -> None:
    """Pin de ubicacion: gota + circulo hueco."""
    cx, cy_gota = s * 0.5, s * 0.40
    radio = s * 0.30
    path = QPainterPath()
    path.moveTo(cx, s * 0.90)
    path.cubicTo(cx - radio * 1.15, s * 0.55, cx - radio, cy_gota - radio * 0.15,
                 cx, cy_gota - radio)
    path.cubicTo(cx + radio, cy_gota - radio * 0.15, cx + radio * 1.15, s * 0.55,
                 cx, s * 0.90)
    path.closeSubpath()
    p.setPen(_pen(color, s * 0.08))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.drawEllipse(QPointF(cx, cy_gota - radio * 0.35), radio * 0.32, radio * 0.32)


def _dibujar_socavacion(p: QPainter, s: float, color: str) -> None:
    """Rio ondulado (nivel de agua) + flecha vertical de profundidad
    (midiendo la socavacion bajo el lecho) -- deliberadamente DISTINTO de
    la silueta del estribo (icono "estribo"), para que no se confundan en
    la barra lateral (Paso 1 vs Paso 2, uno junto al otro)."""
    pen = _pen(color, s * 0.075)
    p.setPen(pen)
    y_agua = s * 0.30
    path = QPainterPath()
    path.moveTo(s * 0.08, y_agua)
    for i in range(1, 7):
        x = s * 0.08 + (s * 0.84) * i / 6.0
        y = y_agua + (s * 0.07 if i % 2 else -s * 0.07)
        path.lineTo(x, y)
    p.drawPath(path)
    # Lecho (linea punteada horizontal)
    pen_lecho = QPen(QColor(color), s * 0.045, Qt.DashLine)
    p.setPen(pen_lecho)
    p.drawLine(QPointF(s * 0.08, s * 0.56), QPointF(s * 0.92, s * 0.56))
    # Flecha vertical de profundidad de socavacion (doble punta)
    pen_flecha = _pen(color, s * 0.07)
    p.setPen(pen_flecha)
    xf = s * 0.5
    p.drawLine(QPointF(xf, s * 0.56), QPointF(xf, s * 0.90))
    p.drawLine(QPointF(xf - s * 0.09, s * 0.78), QPointF(xf, s * 0.90))
    p.drawLine(QPointF(xf + s * 0.09, s * 0.78), QPointF(xf, s * 0.90))


def _dibujar_estribo(p: QPainter, s: float, color: str) -> None:
    """Estribo en voladizo: pantalla trapezoidal + zapata ancha (punta/talon),
    el mismo trazo esquematico que ui/diagrama_socavacion.py."""
    p.setPen(_pen(color, s * 0.05))
    p.setBrush(QColor(color))
    xe = s * 0.52
    pantalla = QPainterPath()
    pantalla.moveTo(xe - s * 0.12, s * 0.12)
    pantalla.lineTo(xe + s * 0.12, s * 0.12)
    pantalla.lineTo(xe + s * 0.20, s * 0.62)
    pantalla.lineTo(xe - s * 0.20, s * 0.62)
    pantalla.closeSubpath()
    p.drawPath(pantalla)
    p.drawRect(QRectF(s * 0.14, s * 0.62, s * 0.74, s * 0.18))
    # linea de base (terreno)
    pen2 = _pen(color, s * 0.045)
    p.setPen(pen2)
    p.drawLine(QPointF(s * 0.06, s * 0.90), QPointF(s * 0.94, s * 0.90))


def _dibujar_optimizacion(p: QPainter, s: float, color: str) -> None:
    """Engranaje de 6 dientes (poligono con muescas), sin emoji."""
    cx, cy = s * 0.5, s * 0.5
    r_ext, r_int, r_agujero = s * 0.42, s * 0.30, s * 0.14
    dientes = 6
    path = QPainterPath()
    paso = math.pi / dientes
    for i in range(dientes * 2):
        ang = i * paso
        r = r_ext if i % 2 == 0 else r_int
        # ensanchar un poco los dientes (muescas trapeizodales en vez de
        # puntiagudas, se ve mas "profesional" / menos afilado)
        if i % 2 == 0:
            ang0, ang1 = ang - paso * 0.22, ang + paso * 0.22
            x0, y0 = cx + r_int * math.cos(ang0), cy + r_int * math.sin(ang0)
            x1, y1 = cx + r_ext * math.cos(ang0), cy + r_ext * math.sin(ang0)
            x2, y2 = cx + r_ext * math.cos(ang1), cy + r_ext * math.sin(ang1)
            x3, y3 = cx + r_int * math.cos(ang1), cy + r_int * math.sin(ang1)
            if path.elementCount() == 0:
                path.moveTo(x0, y0)
            else:
                path.lineTo(x0, y0)
            path.lineTo(x1, y1)
            path.lineTo(x2, y2)
            path.lineTo(x3, y3)
    path.closeSubpath()
    p.setPen(_pen(color, s * 0.02))
    p.setBrush(QColor(color))
    p.drawPath(path)
    p.setBrush(Qt.transparent)
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    p.drawEllipse(QPointF(cx, cy), r_agujero, r_agujero)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)


def _dibujar_resultados(p: QPainter, s: float, color: str) -> None:
    """Barras de histograma simple (3 columnas de distinta altura)."""
    p.setPen(_pen(color, s * 0.04))
    p.setBrush(QColor(color))
    anchos = s * 0.16
    alturas = (s * 0.35, s * 0.55, s * 0.25)
    base = s * 0.85
    for i, alt in enumerate(alturas):
        x = s * 0.15 + i * (anchos + s * 0.10)
        p.drawRect(QRectF(x, base - alt, anchos, alt))
    p.setPen(_pen(color, s * 0.03))
    p.drawLine(QPointF(s * 0.08, base), QPointF(s * 0.92, base))


def _dibujar_confiabilidad(p: QPainter, s: float, color: str) -> None:
    """Dado esquematico (cuadrado redondeado + puntos), representa el
    muestreo Monte Carlo de la confiabilidad (beta)."""
    p.setPen(_pen(color, s * 0.05))
    p.setBrush(Qt.NoBrush)
    rect = QRectF(s * 0.15, s * 0.15, s * 0.70, s * 0.70)
    p.drawRoundedRect(rect, s * 0.10, s * 0.10)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    r = s * 0.055
    for fx, fy in ((0.30, 0.30), (0.70, 0.30), (0.30, 0.70), (0.70, 0.70), (0.50, 0.50)):
        p.drawEllipse(QPointF(s * fx, s * fy), r, r)


def _dibujar_comparacion(p: QPainter, s: float, color: str) -> None:
    """Balanza de dos platos: representa 'real vs. optimo'."""
    pen = _pen(color, s * 0.05)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    cx = s * 0.5
    p.drawLine(QPointF(cx, s * 0.15), QPointF(cx, s * 0.80))
    p.drawLine(QPointF(s * 0.15, s * 0.30), QPointF(s * 0.85, s * 0.30))
    for fx in (0.15, 0.85):
        p.drawLine(QPointF(s * fx, s * 0.30), QPointF(s * (fx - 0.08), s * 0.52))
        p.drawLine(QPointF(s * fx, s * 0.30), QPointF(s * (fx + 0.08), s * 0.52))
        arco = QRectF(s * (fx - 0.12), s * 0.46, s * 0.24, s * 0.16)
        p.drawArc(arco, 0, -180 * 16)
    p.drawLine(QPointF(s * 0.30, s * 0.86), QPointF(s * 0.70, s * 0.86))


def _dibujar_diagrama(p: QPainter, s: float, color: str) -> None:
    """Linea acotada (cota tecnica): flecha-linea-flecha, como en un plano."""
    pen = _pen(color, s * 0.06)
    p.setPen(pen)
    y = s * 0.5
    p.drawLine(QPointF(s * 0.12, y), QPointF(s * 0.88, y))
    for x, signo in ((s * 0.12, 1), (s * 0.88, -1)):
        p.drawLine(QPointF(x, y), QPointF(x + signo * s * 0.12, y - s * 0.10))
        p.drawLine(QPointF(x, y), QPointF(x + signo * s * 0.12, y + s * 0.10))
    p.drawLine(QPointF(s * 0.12, s * 0.20), QPointF(s * 0.12, s * 0.80))
    p.drawLine(QPointF(s * 0.88, s * 0.20), QPointF(s * 0.88, s * 0.80))


def _dibujar_pdf(p: QPainter, s: float, color: str) -> None:
    """Hoja de documento con esquina doblada + lineas de texto."""
    pen = _pen(color, s * 0.05)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    m = s * 0.18
    doblez = s * 0.22
    path.moveTo(m, s * 0.08)
    path.lineTo(s - m - doblez, s * 0.08)
    path.lineTo(s - m, s * 0.08 + doblez)
    path.lineTo(s - m, s * 0.92)
    path.lineTo(m, s * 0.92)
    path.closeSubpath()
    p.drawPath(path)
    path2 = QPainterPath()
    path2.moveTo(s - m - doblez, s * 0.08)
    path2.lineTo(s - m - doblez, s * 0.08 + doblez)
    path2.lineTo(s - m, s * 0.08 + doblez)
    p.drawPath(path2)
    pen2 = _pen(color, s * 0.045)
    p.setPen(pen2)
    for fy in (0.42, 0.58, 0.74):
        p.drawLine(QPointF(m + s * 0.08, s * fy), QPointF(s - m - s * 0.08, s * fy))


_DIBUJANTES = {
    "proyecto": _dibujar_proyecto,
    "socavacion": _dibujar_socavacion,
    "estribo": _dibujar_estribo,
    "optimizacion": _dibujar_optimizacion,
    "resultados": _dibujar_resultados,
    "confiabilidad": _dibujar_confiabilidad,
    "comparacion": _dibujar_comparacion,
    "diagrama": _dibujar_diagrama,
    "pdf": _dibujar_pdf,
}


def pixmap_icono(nombre: str, size: int = 24, color: str | None = None) -> QPixmap:
    """Dibuja el icono `nombre` (ver docstring del modulo) en un QPixmap
    transparente de `size`x`size` px, en el color dado (por defecto,
    UI_COLORS['text_primary'])."""
    color = color or UI_COLORS["text_primary"]
    dibujante = _DIBUJANTES.get(nombre)
    if dibujante is None:
        raise ValueError(f"icono desconocido: {nombre!r}")
    pm = _nuevo_pixmap(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    dibujante(p, float(size), color)
    p.end()
    return pm


def icono(nombre: str, size: int = 24, color: str | None = None) -> QIcon:
    """Version QIcon de pixmap_icono(), lista para
    QPushButton.setIcon()/QTabWidget.addTab()."""
    return QIcon(pixmap_icono(nombre, size=size, color=color))


def pixmap_logo(size: int = 56, color: str | None = None) -> QPixmap:
    """Logo combinado (estribo + onda de rio) para el header de
    ui/main_window.py, reemplazando el emoji "🌉⚙️"."""
    color = color or "#FFFFFF"
    pm = _nuevo_pixmap(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = float(size)
    # onda de rio (parte baja)
    pen = _pen(color, s * 0.05)
    p.setPen(pen)
    path = QPainterPath()
    y0 = s * 0.80
    path.moveTo(s * 0.05, y0)
    path.cubicTo(s * 0.22, y0 - s * 0.12, s * 0.33, y0 + s * 0.12, s * 0.50, y0)
    path.cubicTo(s * 0.67, y0 - s * 0.12, s * 0.78, y0 + s * 0.12, s * 0.95, y0)
    p.drawPath(path)
    # estribo esquematico sobre la onda
    p.setBrush(QColor(color))
    p.setPen(_pen(color, s * 0.03))
    xe = s * 0.5
    pantalla = QPainterPath()
    pantalla.moveTo(xe - s * 0.10, s * 0.10)
    pantalla.lineTo(xe + s * 0.10, s * 0.10)
    pantalla.lineTo(xe + s * 0.16, s * 0.55)
    pantalla.lineTo(xe - s * 0.16, s * 0.55)
    pantalla.closeSubpath()
    p.drawPath(pantalla)
    p.drawRect(QRectF(s * 0.22, s * 0.55, s * 0.56, s * 0.14))
    p.end()
    return pm

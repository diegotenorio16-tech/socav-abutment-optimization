# -*- coding: utf-8 -*-
"""
ui/tabla_normas.py

Tabla D/C con DOS columnas, Manual de Puentes MTC 2018 y AASHTO LRFD 2020,
para los resultados calculados con la opción de norma "Ambas" (envolvente,
core/envolvente_normas.py). La usan la pestaña Resultados y la pestaña
Verificación del Paso 3.
"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHeaderView, QTableWidgetItem

from config import UI_COLORS
from core import envolvente_normas as en

COLUMNAS = ["Verificación (combinación LRFD: modo de falla)", "MTC 2018", "AASHTO 2020"]


def _color(hex_str: str):
    from PyQt5.QtGui import QColor
    return QColor(hex_str)


def _celda_dc(valor, informativa: bool = False) -> QTableWidgetItem:
    from ui.pantalla_optimizacion import DC_CENTINELA
    C = UI_COLORS
    if valor is None:
        it = QTableWidgetItem("-")
        it.setForeground(_color(C["text_secondary"]))
        return it
    if valor >= DC_CENTINELA:
        it = QTableWidgetItem(f"{valor:.3f} (sin datos)")
        it.setForeground(_color(C["text_secondary"]))
        return it
    it = QTableWidgetItem(f"{valor:.3f}" + (" (info)" if informativa else ""))
    if informativa:
        it.setForeground(_color(C["text_secondary"]))
    elif valor > 1.0:
        it.setForeground(_color(C["danger"]))
    elif valor > 0.9:
        it.setForeground(_color(C["warning"]))
    else:
        it.setForeground(_color(C["success"]))
    return it


def preparar_tabla(tabla, dos_normas: bool, columnas_una=None) -> None:
    """Pone 3 columnas (dos normas) o vuelve a las 2 de siempre."""
    if dos_normas:
        tabla.setColumnCount(3)
        tabla.setHorizontalHeaderLabels(COLUMNAS)
        tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2):
            tabla.horizontalHeader().setSectionResizeMode(c, QHeaderView.Fixed)
            tabla.setColumnWidth(c, 165)
        tabla.setWordWrap(True)
        tabla.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    else:
        cols = columnas_una or ["Verificación (combinación AASHTO: modo de falla)", "DC"]
        tabla.setColumnCount(len(cols))
        tabla.setHorizontalHeaderLabels(cols)
        tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        tabla.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)


def llenar(tabla, res: dict) -> None:
    """Llena la tabla con las dos columnas de un resultado de ambas normas."""
    from ui.pantalla_optimizacion import NOTA_VOLTEO, etiqueta_dc_humana, texto_no_aplica
    C = UI_COLORS
    por = res.get("por_norma") or {}
    rm, ra = por.get(en.MTC) or {}, por.get(en.AASHTO) or {}
    preparar_tabla(tabla, True)
    filas = []      # (etiqueta, tooltip, celda_mtc, celda_aashto, gris)

    def fila_dc(k):
        cells = []
        for r in (rm, ra):
            det, na = r.get("dc_detalle") or {}, r.get("dc_no_aplica") or {}
            if k in det:
                cells.append(_celda_dc(float(det[k])))
            elif k in na:
                it = QTableWidgetItem(texto_no_aplica(na[k]))
                it.setForeground(_color(C["text_secondary"]))
                it.setToolTip("No aplica: en esta combinación ya gobierna otra verificación "
                              f"(valor calculado, solo trazabilidad: {float(na[k].get('valor', 0.0)):.3f}).")
                cells.append(it)
            else:
                cells.append(_celda_dc(None))
        return cells

    claves = list(dict.fromkeys(list(rm.get("dc_detalle") or {}) + list(ra.get("dc_detalle") or {})
                                + list(rm.get("dc_no_aplica") or {}) + list(ra.get("dc_no_aplica") or {})))

    def orden(k):
        vals = [float((r.get("dc_detalle") or {}).get(k, -1.0)) for r in (rm, ra)]
        return -max(vals)
    for k in sorted(claves, key=orden):
        cm, ca = fila_dc(k)
        filas.append((etiqueta_dc_humana(k), k, cm, ca, False))

    dsp = res.get("desplante") or {}
    if dsp:
        txt = f"{dsp.get('margen', 0):.2f} m: {'cumple' if dsp.get('cumple') else 'NO cumple'}"
        cells = []
        for _ in range(2):
            it = QTableWidgetItem(txt)
            it.setForeground(_color(C["success"] if dsp.get("cumple") else C["danger"]))
            cells.append(it)
        filas.append(("Profundidad de desplante bajo la socavación: margen mínimo 1.00 m (Manual de Puentes MTC 2018, "
                      "Art. 1.2.4; AASHTO LRFD 2.6.4.4.2)", "desplante", cells[0], cells[1], False))

    extra = {}
    for j, r in enumerate((rm, ra)):
        for clave, etq, valor, informativa in r.get("filas_extra") or []:
            extra.setdefault(clave, [etq, None, None, informativa])
            extra[clave][1 + j] = float(valor)
    for clave, (etq, vm, va, informativa) in extra.items():
        filas.append((etq, clave, _celda_dc(vm, informativa), _celda_dc(va, informativa), informativa))

    vol = {}
    for j, r in enumerate((rm, ra)):
        for k, v in (r.get("dc_volteo") or {}).items():
            vol.setdefault(k, [None, None])[j] = float(v)
    for k, (vm, va) in sorted(vol.items(), key=lambda kv: -max(x or 0 for x in kv[1])):
        filas.append((f"{etiqueta_dc_humana(k)} ({NOTA_VOLTEO})", k, _celda_dc(vm, True), _celda_dc(va, True), True))

    # filas finales: la que gobierna y el veredicto de cada norma
    gob_m, gob_a = en.gobierna(rm), en.gobierna(ra)
    filas.append(("Verificación que gobierna en cada norma", "gobierna", QTableWidgetItem(gob_m),
                  QTableWidgetItem(gob_a), False))
    vm_it = QTableWidgetItem("Cumple" if rm.get("cumple") else "No cumple")
    va_it = QTableWidgetItem("Cumple" if ra.get("cumple") else "No cumple")
    for it, ok in ((vm_it, rm.get("cumple")), (va_it, ra.get("cumple"))):
        it.setForeground(_color(C["success"] if ok else C["danger"]))
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    filas.append(("Veredicto de cada norma", "veredicto", vm_it, va_it, False))

    tabla.setRowCount(len(filas))
    for i, (etq, tip, cm, ca, gris) in enumerate(filas):
        it = QTableWidgetItem(etq)
        it.setToolTip(tip)
        if gris:
            it.setForeground(_color(C["text_secondary"]))
        if tip in ("gobierna", "veredicto"):
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            for c in (cm, ca):
                c.setToolTip(c.text())
        tabla.setItem(i, 0, it)
        tabla.setItem(i, 1, cm)
        tabla.setItem(i, 2, ca)
    tabla.resizeRowsToContents()


def texto_veredicto_html(res: dict) -> str:
    """'Cumple ambas normas' (verde) o el veredicto en rojo, con la D/C máxima de cada norma."""
    C = UI_COLORS
    ok = bool(res.get("cumple"))
    partes = []
    for nom, ver, dc, gob, bmin in en.resumen_normas(res):
        partes.append(f"{nom}: {ver.lower()}, D/C máx = {dc:.3f}" if en.es_finito(dc) else f"{nom}: {ver.lower()}")
    return (f"<b style='color:{C['success'] if ok else C['danger']}'>{res.get('veredicto_normas', '')}</b>"
            f" &nbsp;·&nbsp; " + " &nbsp;·&nbsp; ".join(partes))

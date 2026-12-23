# -*- coding: utf-8 -*-
"""
ui/pantalla_biblioteca.py
Modo 3 "Casos de validación (expedientes reales)".

Biblioteca de los puentes cuyos datos existen como backend/motor/datos_<puente>.py
(se cargan dinámicamente, sin código fijo por puente). Al elegir un puente y un
estribo se muestra, lado a lado:
  E1  el diseño del expediente, recosteado con los precios de SU presupuesto y
      verificado con el mismo motor (cumple o no: D/C, β, desplante);
  E2  el óptimo con criterio determinista AASHTO (sin β);
  E3  el óptimo con β ≥ 3.0;
con la diferencia en % de cantidades y costo, y un mensaje de qué fallaba en el
expediente. Si la campaña estadística ya produjo resultados para ese puente
(resultados_estadisticos/definitivo/resumen.csv), se muestran la media ± desviación
del mejor algoritmo; si no, se puede optimizar ahí mismo. Exportable a PDF.
"""
from __future__ import annotations

import glob
import html
import os
import re
from typing import Optional

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from config import UI_COLORS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def puentes_disponibles() -> list:
    """[(etiqueta, clave_modulo)] de los datos_<puente>.py que cargan sin errores."""
    import sys
    sys.path.insert(0, ROOT)
    from core.caso import CasoDiseno, desde_modulo_datos
    from core.validador import caso_tiene_errores_bloqueantes
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "backend", "motor", "datos_*.py"))):
        mod = os.path.splitext(os.path.basename(f))[0]
        nombre = mod.replace("datos_", "")
        try:
            from core.caso import modulo_fuera_de_alcance
            etq = nombre.replace("_", " ").title().replace("ejemplo", "ejemplo")
            if modulo_fuera_de_alcance(mod):
                continue   # p. ej. estribo con contrafuertes, fuera del alcance
            c = caso_de(mod, "DER")
            if caso_tiene_errores_bloqueantes(c) is None:
                out.append((etq, mod))
        except Exception:  # noqa: BLE001 - módulo incompleto o en preparación
            continue
    return out


def caso_de(mod: str, lado: str):
    from core.caso import CasoDiseno, desde_modulo_datos
    if mod == "datos_ejemplo":
        return CasoDiseno.desde_ejemplo(lado)
    return desde_modulo_datos(mod, lado)


class _Worker(QThread):
    """Corre E1, E2 y E3 UNO DETRÁS DE OTRO en el mismo hilo: el orquestador
    parchea variables de módulo del motor (precios, criterio, beta objetivo)
    durante cada corrida, así que dos corridas simultáneas se interferirían."""
    listo = pyqtSignal(str, dict)
    fallo = pyqtSignal(str)
    paso = pyqtSignal(str)

    def __init__(self, caso, parent=None):
        super().__init__(parent)
        self.caso = caso

    def run(self):
        try:
            from backend import orquestador as o
            self.paso.emit("E1")
            self.listo.emit("E1", o.verificar_diseno(self.caso, calcular_beta_estatico=False))
            for tarea, crit in (("E2", "determinista"), ("E3", "confiabilidad")):
                self.paso.emit(tarea)
                r = o.ejecutar_optimizacion("gwo", self.caso.copiar(criterio=crit), pop=50, iteraciones=160,
                                            calcular_beta_estatico=False)
                self.listo.emit(tarea, r)
        except Exception as exc:  # noqa: BLE001
            self.fallo.emit(str(exc))


class PantallaBiblioteca(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._res: dict = {}
        self._txt_campana = ""
        self._en_curso = None
        self._caso = None
        self._workers = []
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        t = QLabel("Casos de validación: expedientes reales")
        t.setObjectName("section_title")
        v.addWidget(t)
        intro = QLabel(
            "Elija un puente y un estribo. El programa revisa el diseño del expediente con el mismo motor "
            "(con los precios de SU presupuesto) y lo compara con el diseño que debió tener: el óptimo con "
            "criterio determinista AASHTO (sin β) y el óptimo con confiabilidad β ≥ 3.0.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        h = QHBoxLayout()
        h.addWidget(QLabel("Puente:"))
        self.combo_puente = QComboBox()
        h.addWidget(self.combo_puente, stretch=1)
        h.addWidget(QLabel("Estribo:"))
        self.combo_lado = QComboBox()
        self.combo_lado.addItem("Derecho", "DER")
        self.combo_lado.addItem("Izquierdo", "IZQ")
        h.addWidget(self.combo_lado)
        self.btn_eval = QPushButton("Revisar expediente y optimizar (E1, E2 y E3)")
        self.btn_eval.setObjectName("success")
        self.btn_eval.clicked.connect(self._evaluar)
        h.addWidget(self.btn_eval)
        self.btn_pdf = QPushButton("Exportar PDF")
        self.btn_pdf.setObjectName("info")
        self.btn_pdf.setEnabled(False)
        self.btn_pdf.clicked.connect(self._pdf)
        h.addWidget(self.btn_pdf)
        btn_rec = QPushButton("Actualizar lista")
        btn_rec.clicked.connect(self.recargar)
        h.addWidget(btn_rec)
        v.addLayout(h)
        self.lbl_estado = QLabel("")
        self.lbl_estado.setWordWrap(True)
        self.lbl_estado.setTextFormat(Qt.RichText)
        v.addWidget(self.lbl_estado)
        g = QGroupBox("Expediente frente al diseño que debió tener (por metro de estribo)")
        gv = QVBoxLayout(g)
        self.tabla = QTableWidget(0, 6)
        self.tabla.setHorizontalHeaderLabels(["Magnitud", "E1 expediente (verificado)",
                                              "E2 óptimo AASHTO sin β (GWO 50 × 160, 1 corrida)",
                                              "E3 óptimo β ≥ 3.0 (GWO 50 × 160, 1 corrida)",
                                              "E2 frente a E1", "E3 frente a E1"])
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 6):
            self.tabla.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        gv.addWidget(self.tabla)
        self.lbl_campana = QLabel("")
        self.lbl_campana.setWordWrap(True)
        gv.addWidget(self.lbl_campana)
        v.addWidget(g, stretch=1)
        self.recargar()

    # ------------------------------------------------------------
    def recargar(self) -> None:
        self.combo_puente.clear()
        for etq, mod in puentes_disponibles():
            self.combo_puente.addItem(etq, mod)

    def _evaluar(self) -> None:
        mod = self.combo_puente.currentData()
        if not mod:
            return
        self._caso = caso_de(mod, self.combo_lado.currentData())
        self._res = {}
        self._txt_campana = ""
        self.tabla.setRowCount(0)
        self.btn_pdf.setEnabled(False)
        self.btn_eval.setEnabled(False)
        self.lbl_estado.setText("Revisando el expediente y optimizando (E2 y E3 con GWO 50 × 160). Puede tardar "
                                "unos minutos.")
        w = _Worker(self._caso, self)
        w.listo.connect(self._llego)
        w.fallo.connect(self._fallo)
        w.paso.connect(self._paso)
        self._workers.append(w)
        w.start()
        self._mostrar_campana(mod)

    def _fallo(self, m: str) -> None:
        self.btn_eval.setEnabled(True)
        self.lbl_estado.setText("No se pudo completar la revisión: " + html.escape(m))
        QMessageBox.warning(self, "Error", m)

    def _paso(self, tarea: str) -> None:
        """ decir qué se está calculando y qué se muestra."""
        self._en_curso = tarea
        nombres = {"E1": "E1: verificando el diseño del expediente",
                   "E2": "E2: optimizando con criterio AASHTO sin β (GWO 50 × 160, unos minutos)",
                   "E3": "E3: optimizando con β ≥ 3.0 (GWO 50 × 160, unos minutos)"}
        hechos = ", ".join(sorted(self._res)) or "ninguno"
        self.lbl_campana.setText(f"En curso: {nombres.get(tarea, tarea)}. Listos: {hechos}. Las columnas E2 y E3 "
                                 "muestran \"calculando…\" hasta que termina su corrida; luego, el resultado de UNA "
                                 "corrida de GWO 50 × 160 con los precios del expediente (no la media de la campaña).")
        if self._res:
            self._llenar()

    def _llego(self, tarea: str, r: dict) -> None:
        self._res[tarea] = r
        self._llenar()
        if len(self._res) == 3:
            self.btn_eval.setEnabled(True)
            self.btn_pdf.setEnabled(True)
            self.lbl_campana.setText(
                "Columnas E2 y E3: resultado de UNA corrida de GWO 50 × 160 por escenario (semilla por defecto), "
                "con los mismos datos y precios del expediente. " + self._txt_campana)

    def _llenar(self) -> None:
        C = UI_COLORS
        e1, e2, e3 = (self._res.get(k) for k in ("E1", "E2", "E3"))

        def g(r, k):
            return None if not r else (r.get("mejor_diseno") or {}).get(k)

        def q(r, k):
            return None if not r else (r.get("cantidades") or {}).get(k)

        filas = [(n, g(e1, k), g(e2, k), g(e3, k), 2, False) for k, n in (
            ("B", "B: ancho de zapata (m)"), ("Lp", "Lp: punta (m)"), ("D", "D: espesor de zapata (m)"),
            ("tinf", "t_inf (m)"), ("tsup", "t_sup (m)"), ("hc", "hc: ciclópeo (m)"), ("hdent", "h_dent: dentellón (m)"))]
        for k, n, dec in (("concreto_zapata_m3", "Concreto de zapata (m³)", 2), ("concreto_pantalla_m3", "Concreto de pantalla (m³)", 2),
                          ("ciclopeo_m3", "Concreto ciclópeo (m³)", 2), ("acero_kg", "Acero (kg)", 0),
                          ("excavacion_m3", "Excavación (m³)", 2), ("relleno_m3", "Relleno (m³)", 2)):
            filas.append((n, q(e1, k), q(e2, k), q(e3, k), dec, True))
        filas.append(("Costo directo (S/)", *(r.get("costo_sin_filtrar") if r else None for r in (e1, e2, e3)), 2, True))
        filas.append(("D/C máximo", *(r.get("dc_max") if r else None for r in (e1, e2, e3)), 3, False))
        filas.append(("¿Cumple?", *(("sí" if r.get("cumple") else "NO") if r else None for r in (e1, e2, e3)), 0, False))
        self.tabla.setRowCount(len(filas))
        for i, (n, a, b, c, dec, pct) in enumerate(filas):
            self.tabla.setItem(i, 0, QTableWidgetItem(n))
            for j, x in enumerate((a, b, c), 1):
                col = ("E1", "E2", "E3")[j - 1]
                pend = "calculando…" if col not in self._res else "-"
                txt = pend if x is None else (x if isinstance(x, str) else f"{x:,.{dec}f}")
                self.tabla.setItem(i, j, QTableWidgetItem(txt))
            for j, x in ((4, b), (5, c)):
                if pct and isinstance(a, (int, float)) and isinstance(x, (int, float)) and abs(a) > 1e-9:
                    it = QTableWidgetItem(f"{(x - a) / a * 100:+.1f} %")
                    self.tabla.setItem(i, j, it)
        self.tabla.resizeRowsToContents()
        if e1:
            fecha = ""
            try:
                from backend.orquestador import origen_precios
                fecha = origen_precios((e1.get("datos_usados") or {}).get("costos_unitarios"))
            except Exception:  # noqa: BLE001
                pass
            if e1["cumple"]:
                msg = f"<span style='color:{C['success']}'><b>El diseño del expediente cumple.</b></span>"
            else:
                msg = (f"<span style='color:{C['danger']}'><b>El diseño del expediente no cumple:</b></span> "
                       + html.escape("; ".join(e1.get("motivos") or [])) + ".")
            d = e1.get("desplante") or {}
            msg += (f"<br>Desplante bajo la socavación: {d.get('margen', 0):.2f} m (mínimo 1.00 m). Costos directos "
                    f"{html.escape(fecha)}. Los porcentajes comparan diseños con los mismos precios.")
            self.lbl_estado.setText(msg)

    def _mostrar_campana(self, mod: str) -> None:
        f = os.path.join(ROOT, "resultados_estadisticos", "definitivo", "resumen.csv")
        clave = {"datos_ejemplo": "EJ"}.get(mod, mod) + "_" + self.combo_lado.currentData()
        if not os.path.exists(f):
            self._txt_campana = ("La campaña estadística (30 corridas por algoritmo) todavía no tiene resultados "
                                 "para este caso.")
            return
        try:
            import pandas as pd
            df = pd.read_csv(f)
            df = df[(df.caso == clave) & df.escenario.isin(["E2", "E3"])]
            if df.empty:
                raise ValueError
            txt = []
            for esc, g in df.groupby("escenario"):
                b = g.sort_values("media").iloc[0]
                txt.append(f"{esc}: mejor algoritmo {b.algoritmo}, costo {b.media:,.0f} ± {b.desv_est:,.0f} S/ por m "
                           f"({int(b.factibles)}/{int(b.n)} corridas factibles)")
            self._txt_campana = "Campaña estadística (30 corridas): " + " · ".join(txt)
        except Exception:  # noqa: BLE001
            self._txt_campana = "La campaña estadística todavía no tiene resultados para este caso."

    def _pdf(self) -> None:
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar PDF", os.path.expanduser("~/validacion_estribo.pdf"), "PDF (*.pdf)")
        if not ruta:
            return
        self.exportar_pdf(ruta)
        QMessageBox.information(self, "PDF", f"Guardado en:\n{ruta}")

    def exportar_pdf(self, ruta: str) -> None:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.units import cm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
        from core.reporte_estribo import _estilos, _tabla
        est = _estilos()
        doc = SimpleDocTemplate(ruta, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                                topMargin=1.5 * cm, bottomMargin=1.5 * cm)
        E = [Paragraph("SOCAV HN: Caso de validación con expediente real", est["titulo"]),
             Paragraph(html.escape(f"{self._caso.nombre} · Estribo {self._caso.lado_estribo}"), est["h2"]),
             #  unescape antes de escape (el texto del QLabel ya trae &lt;/&gt;
             # y salía literal "&gt;" en el PDF).
             Paragraph(html.escape(html.unescape(re.sub(r"<[^>]+>", " ", self.lbl_estado.text().replace("<br>", " ")))), est["normal"]),
             Spacer(1, 6)]
        filas = [[self.tabla.horizontalHeaderItem(c).text() for c in range(self.tabla.columnCount())]]
        for i in range(self.tabla.rowCount()):
            filas.append([(self.tabla.item(i, c).text() if self.tabla.item(i, c) else "") for c in range(self.tabla.columnCount())])
        E.append(_tabla(filas, est, anchos=[7 * cm, 3.5 * cm, 4 * cm, 4 * cm, 3 * cm, 3 * cm]))
        E.append(Spacer(1, 6))
        E.append(Paragraph(html.escape(html.unescape(re.sub(r"<[^>]+>", " ", self.lbl_campana.text()))), est["aviso"]))
        doc.build(E)

# -*- coding: utf-8 -*-
"""
ui/pantalla_verificacion.py
Pestaña "Verificación de diseño" del Paso 3.

Función COMPLEMENTARIA del programa: la función principal es DISEÑAR
(optimizar el costo cumpliendo la norma); esta pestaña sirve para REVISAR un
estribo ya diseñado por un ingeniero (por ejemplo, el de un Excel de diseño)
y decir si cumple o no, con el mismo motor de cálculo. Muestra el resultado
de backend.orquestador.verificar_diseno(): veredicto CUMPLE / NO CUMPLE, qué
falla y hacia dónde corregir, tabla D/C completa con colores y leyenda,
desplante bajo la socavación, β frente al objetivo 3.0, acero (barra y
espaciamiento por pantalla/talón/punta) y cantidades y costo directo.

 además del
veredicto, DIAGNÓSTICO de sobredimensionado (core/diagnostico.py): si cumple,
se compara su costo con el del diseño óptimo que cumple todo con los mismos
datos (el último del Paso 3 si coincide, o una optimización rápida con el
botón); si no cumple, "Mal diseñado: falla en ..." con hacia dónde corregir.
Botón directo para exportar la MEMORIA DE CÁLCULO en PDF.
"""
from __future__ import annotations

import html
from typing import Optional

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QGroupBox, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton, QScrollArea,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from config import UI_COLORS
from ui.pantalla_optimizacion import (
    DC_CENTINELA, NOTA_VOLTEO, _color, _etiqueta_max_humana, agregar_filas_extra, agregar_filas_no_aplica,
    etiqueta_dc_humana,
)

NOMBRES_BETA = {
    "sli": "Deslizamiento", "ecc": "Excentricidad", "bea": "Capacidad portante",
    "ot": "Volteo (informativo)", "sys": "Sistema (cualquier modo)",
}
NOMBRES_SECCION = {"pantalla": "Pantalla", "talon": "Talón de la zapata", "punta": "Punta de la zapata"}


def _tabla(columnas: list) -> QTableWidget:
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    for i in range(1, len(columnas)):
        t.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents)
    t.verticalHeader().setVisible(False)
    t.setWordWrap(True)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    return t


def _ajustar_alto(t: QTableWidget, max_filas: int = 40) -> None:
    t.resizeRowsToContents()
    alto = t.horizontalHeader().height() + 6
    for i in range(min(t.rowCount(), max_filas)):
        alto += t.rowHeight(i)
    t.setMinimumHeight(alto)
    t.setMaximumHeight(alto)


class _OptRapidaWorker(QThread):
    """Optimización rápida (PSO 30 × 40) para el diagnóstico de sobredimensionado."""
    progreso = pyqtSignal(int, int)
    listo = pyqtSignal(dict)
    fallo = pyqtSignal(str)

    def __init__(self, caso, parent=None) -> None:
        super().__init__(parent)
        self.caso = caso

    def run(self) -> None:
        try:
            from core.diagnostico import optimizacion_rapida
            r = optimizacion_rapida(self.caso, callback=lambda it, tot, info: self.progreso.emit(int(it), int(tot)))
            self.listo.emit(r)
        except Exception as exc:  # noqa: BLE001
            self.fallo.emit(str(exc))


class PantallaVerificacion(QWidget):
    # el usuario quiere optimizar a partir del diseño verificado
    optimizar_desde_aqui = pyqtSignal()
    # diagnóstico (core/diagnostico.py) listo, para la memoria de cálculo
    diagnostico_listo = pyqtSignal(object)
    # el usuario pide exportar la memoria de cálculo en PDF
    solicitar_memoria = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._resultado: Optional[dict] = None
        self._caso = None
        self.diagnostico: Optional[dict] = None
        self._optimos: dict = {}      # firma de los datos del sitio -> (resultado de optimización, rápida?)
        self._worker = None
        v0 = QVBoxLayout(self)
        v0.setContentsMargins(4, 4, 4, 4)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cont = QWidget()
        v = QVBoxLayout(cont)
        v.setSpacing(8)

        self.lbl_intro = QLabel(
            "Modo 2, verificar un diseño existente (por ejemplo, en obra): escriba las medidas del estribo en el "
            "Paso 2 y presione \"Verificar este diseño (sin optimizar)\". El programa dice si cumple o no y, si "
            "cumple, si está sobredimensionado frente al diseño óptimo que también cumple todo."
        )
        self.lbl_intro.setWordWrap(True)
        v.addWidget(self.lbl_intro)

        self.lbl_veredicto = QLabel("Sin verificación todavía.")
        self.lbl_veredicto.setAlignment(Qt.AlignCenter)
        self.lbl_veredicto.setStyleSheet(
            f"font-size: 22pt; font-weight: bold; color: {UI_COLORS['text_secondary']}; padding: 8px;"
        )
        v.addWidget(self.lbl_veredicto)

        self.lbl_resumen = QLabel("")
        self.lbl_resumen.setWordWrap(True)
        self.lbl_resumen.setTextFormat(Qt.RichText)
        v.addWidget(self.lbl_resumen)

        # ---- Diagnóstico: cumple / sobredimensionado / mal diseñado
        g_diag = QGroupBox("Diagnóstico: ¿está bien dimensionado?")
        vd = QVBoxLayout(g_diag)
        self.lbl_diag = QLabel("")
        self.lbl_diag.setWordWrap(True)
        self.lbl_diag.setTextFormat(Qt.RichText)
        vd.addWidget(self.lbl_diag)
        h_d = QHBoxLayout()
        self.btn_comparar = QPushButton("Comparar con el diseño óptimo (optimización rápida, ~30 s)")
        self.btn_comparar.setObjectName("info")
        self.btn_comparar.setToolTip(
            "Busca, con los MISMOS datos del sitio y los mismos precios, el estribo de menor costo que cumple todo "
            "(PSO, población 30, 40 iteraciones) y compara su costo con el del diseño verificado. Si el óptimo cuesta "
            "10 % o más menos, el diseño está sobredimensionado. Como la búsqueda es rápida, el ahorro es \"al menos\" "
            "ese valor; con la optimización completa del Paso 3 puede ser algo mayor.")
        self.btn_comparar.clicked.connect(self._comparar_con_optimo)
        h_d.addWidget(self.btn_comparar)
        self.barra_opt = QProgressBar()
        self.barra_opt.setRange(0, 100)
        self.barra_opt.setMaximumWidth(220)
        self.barra_opt.hide()
        h_d.addWidget(self.barra_opt)
        h_d.addStretch(1)
        self.btn_memoria = QPushButton("Exportar memoria de cálculo (PDF)")
        self.btn_memoria.setObjectName("success")
        self.btn_memoria.setToolTip("Memoria estructural completa paso a paso del diseño verificado, con el diagnóstico.")
        self.btn_memoria.clicked.connect(self.solicitar_memoria.emit)
        h_d.addWidget(self.btn_memoria)
        vd.addLayout(h_d)
        self.g_diag = g_diag
        v.addWidget(g_diag)
        self.g_diag.hide()

        g_cons = QGroupBox("Qué falla y hacia dónde corregir")
        vc = QVBoxLayout(g_cons)
        self.lbl_consejos = QLabel("")
        self.lbl_consejos.setWordWrap(True)
        self.lbl_consejos.setTextFormat(Qt.RichText)
        vc.addWidget(self.lbl_consejos)
        h_btn = QHBoxLayout()
        h_btn.addStretch(1)
        self.btn_optimizar = QPushButton("Optimizar a partir de este diseño")
        self.btn_optimizar.setObjectName("success")
        self.btn_optimizar.setToolTip(
            "Lanza la optimización (Paso 3) con los mismos datos del Paso 2. El optimizador "
            "busca la geometría de menor costo que cumpla todas las verificaciones."
        )
        self.btn_optimizar.clicked.connect(self.optimizar_desde_aqui.emit)
        h_btn.addWidget(self.btn_optimizar)
        vc.addLayout(h_btn)
        self.g_cons = g_cons
        v.addWidget(g_cons)

        fila = QHBoxLayout()
        g_dc = QGroupBox("Razones demanda/capacidad (AASHTO LRFD)")
        self.g_dc = g_dc
        vdc = QVBoxLayout(g_dc)
        self.tabla_dc = _tabla(["Verificación (combinación AASHTO: modo de falla)", "D/C"])
        vdc.addWidget(self.tabla_dc)
        self.lbl_dc_max = QLabel("")
        self.lbl_dc_max.setWordWrap(True)
        vdc.addWidget(self.lbl_dc_max)
        ley = QLabel(
            f"<span style='color:{UI_COLORS['success']}'><b>■ Verde:</b></span> cumple con holgura (D/C ≤ 0.90) · "
            f"<span style='color:{UI_COLORS['warning']}'><b>■ Naranja:</b></span> cumple, pero cerca del límite "
            f"(0.90 &lt; D/C ≤ 1.00), es normal en un diseño de costo mínimo · "
            f"<span style='color:{UI_COLORS['danger']}'><b>■ Rojo:</b></span> no cumple (D/C &gt; 1.00)"
        )
        ley.setWordWrap(True)
        ley.setTextFormat(Qt.RichText)
        vdc.addWidget(ley)
        fila.addWidget(g_dc, stretch=3)

        col = QVBoxLayout()
        g_b = QGroupBox("Confiabilidad β (objetivo 3.0)")
        self.g_b = g_b
        vb = QVBoxLayout(g_b)
        self.tabla_beta = _tabla(["Modo de falla", "β con sismo", "β sin sismo"])
        vb.addWidget(self.tabla_beta)
        col.addWidget(g_b)
        g_a = QGroupBox("Acero de refuerzo (barra más delgada con espaciamiento ≥ 10 cm)")
        va = QVBoxLayout(g_a)
        self.tabla_acero = _tabla(["Elemento", "Barra", "Espaciamiento", "As (cm²/m)", "Corte"])
        va.addWidget(self.tabla_acero)
        col.addWidget(g_a)
        g_c = QGroupBox("Cantidades y costo directo (S/ por m de estribo)")
        vco = QVBoxLayout(g_c)
        self.tabla_costo = _tabla(["Partida", "Valor"])
        vco.addWidget(self.tabla_costo)
        self.lbl_origen = QLabel("")
        self.lbl_origen.setWordWrap(True)
        vco.addWidget(self.lbl_origen)
        col.addWidget(g_c)
        col.addStretch(1)
        fila.addLayout(col, stretch=2)
        v.addLayout(fila)
        v.addStretch(1)

        scroll.setWidget(cont)
        v0.addWidget(scroll)
        self.g_cons.hide()

    # ------------------------------------------------------------
    def registrar_optimizacion(self, caso, r: dict) -> None:
        """Guarda el último óptimo del Paso 3 por firma de datos del sitio,
        para el diagnóstico de sobredimensionado sin volver a optimizar."""
        if r.get("modo") == "verificacion" or not r.get("cumple"):
            return
        from core.diagnostico import firma_datos_sitio
        self._optimos[firma_datos_sitio(caso)] = (r, False)

    def _actualizar_diagnostico(self) -> None:
        from core.diagnostico import diagnostico_verificacion, firma_datos_sitio
        C = UI_COLORS
        r = self._resultado
        if r is None:
            return
        opt, rapida = self._optimos.get(firma_datos_sitio(self._caso), (None, False)) if self._caso else (None, False)
        dg = diagnostico_verificacion(r, opt, opt_rapida=rapida)
        if opt is not None:
            dg["geom_opt"] = dict(opt.get("mejor_diseno") or {})
            dg["algoritmo_opt"] = opt.get("algoritmo")
        self.diagnostico = dg
        col = C.get(dg.get("color", "info"), C["info"])
        self.lbl_diag.setText(
            f"<span style='font-size:14pt; color:{col}'><b>{html.escape(dg['titulo'])}</b></span><br>"
            + (html.escape(dg.get("texto", "")) if dg.get("estado") != "mal_disenado" else
               "Vea abajo \"Qué falla y hacia dónde corregir\"."))
        self.btn_comparar.setVisible(bool(r.get("cumple")))
        self.btn_comparar.setText("Volver a comparar con el diseño óptimo (optimización rápida, ~30 s)"
                                  if opt is not None else "Comparar con el diseño óptimo (optimización rápida, ~30 s)")
        self.g_diag.show()
        self.diagnostico_listo.emit(dg)

    def _comparar_con_optimo(self) -> None:
        if self._caso is None or (self._worker is not None and self._worker.isRunning()):
            return
        self.btn_comparar.setEnabled(False)
        self.barra_opt.setValue(0)
        self.barra_opt.show()
        self._worker = _OptRapidaWorker(self._caso, self)
        self._worker.progreso.connect(lambda it, tot: self.barra_opt.setValue(int(100 * it / max(tot, 1))))
        self._worker.listo.connect(self._on_opt_rapida)
        self._worker.fallo.connect(self._on_opt_fallo)
        self._worker.start()

    def _on_opt_rapida(self, r_opt: dict) -> None:
        from core.diagnostico import firma_datos_sitio
        self.btn_comparar.setEnabled(True)
        self.barra_opt.hide()
        if not r_opt.get("cumple"):
            self.lbl_diag.setText(self.lbl_diag.text() + "<br>La optimización rápida no encontró un diseño que "
                                  "cumpla todo; corra la optimización completa del Paso 3.")
            return
        self._optimos[firma_datos_sitio(self._caso)] = (r_opt, True)
        self._actualizar_diagnostico()

    def _on_opt_fallo(self, msg: str) -> None:
        self.btn_comparar.setEnabled(True)
        self.barra_opt.hide()
        self.lbl_diag.setText(self.lbl_diag.text() + f"<br>No se pudo optimizar: {html.escape(msg)}")

    def mostrar(self, caso, r: dict) -> None:
        self._resultado = r
        self._caso = caso
        C = UI_COLORS
        ambas = bool(r.get("por_norma"))
        if ambas:
            #  verificación con las dos normas lado a lado
            from core import envolvente_normas as en
            cm, ca = r["cumple_por_norma"][en.MTC], r["cumple_por_norma"][en.AASHTO]
            txt = ("CUMPLE AMBAS NORMAS" if (cm and ca) else "CUMPLE SOLO MTC 2018" if cm else
                   "CUMPLE SOLO AASHTO 2020" if ca else "NO CUMPLE")
            col = C["success"] if (cm and ca) else C["danger"]
            self.lbl_veredicto.setText(txt)
            self.lbl_veredicto.setStyleSheet(
                f"font-size: 24pt; font-weight: bold; color: {col}; padding: 8px;"
                f"border: 2px solid {col}; border-radius: 6px;")
        elif r["cumple"]:
            self.lbl_veredicto.setText("CUMPLE")
            self.lbl_veredicto.setStyleSheet(
                f"font-size: 24pt; font-weight: bold; color: {C['success']}; padding: 8px;"
                f"border: 2px solid {C['success']}; border-radius: 6px;")
        else:
            self.lbl_veredicto.setText("NO CUMPLE")
            self.lbl_veredicto.setStyleSheet(
                f"font-size: 24pt; font-weight: bold; color: {C['danger']}; padding: 8px;"
                f"border: 2px solid {C['danger']}; border-radius: 6px;")

        d = r.get("desplante") or {}
        bs = r.get("betas_sismo") or {}
        costo = r.get("costo")
        lado = getattr(caso, "lado_estribo", None) or "(sin elegir)"
        lineas_normas = ""
        if ambas:
            from core import resumen_diseno as rd
            lineas_normas = "".join(
                f"<b>{html.escape(t.split(':', 1)[0])}:</b>{html.escape(t.split(':', 1)[1])}<br>"
                for t in (rd.texto_norma_linea(f, r.get("criterio", "determinista"), r.get("beta_objetivo", 3.0))
                          for f in rd.normas(r)))
        self.lbl_resumen.setText(
            f"<b>Caso:</b> {r.get('caso_nombre', '')} · <b>Estribo:</b> {lado}<br>"
            + (f"<b>{r['norma_texto']}</b><br>" if r.get("norma_texto") else "") + lineas_normas +
            f"<b>D/C máximo{' (envolvente de las dos normas)' if ambas else ''}:</b> {r['dc_max']:.3f} "
            f"({_etiqueta_max_humana(r.get('dc_max_etiqueta', ''))})<br>"
            f"<b>β mínimo (deslizamiento, excentricidad, capacidad portante):</b> {r.get('beta_min', 0):.2f} "
            + (f"(objetivo {r.get('beta_objetivo', 3.0):.1f})<br>" if r.get("criterio") == "confiabilidad"
               else "(se informa; no se exige con el criterio LRFD de la norma)<br>") +
            f"<b>Desplante bajo la socavación:</b> margen = {d.get('margen', 0):.2f} m "
            f"(mínimo {d.get('minimo', 1.0):.2f} m: {'cumple' if d.get('cumple') else 'NO cumple'}). "
            f"Nivel socavado {d.get('nivel_socavado', 0):.2f} msnm = terreno al pie − socavación total "
            f"{d.get('socavacion_total', 0):.2f} m (general + local); fondo de la cimentación "
            f"{d.get('fondo_cimentacion', 0):.2f} msnm.<br>"
            + (f"<b>Costo directo:</b> S/ {costo:,.2f} por m de estribo" if costo else "")
        )

        self._actualizar_diagnostico()
        if r["cumple"]:
            self.g_cons.setVisible(True)
            self.lbl_consejos.setText(
                "Todas las verificaciones cumplen. Para ver el diseño de menor costo que también cumple, con "
                "la optimización completa, use el botón de abajo."
            )
        else:
            items = "".join(f"<li>{html.escape(x)}</li>" for x in (r.get("consejos") or r.get("motivos") or []))
            self.lbl_consejos.setText(
                "<b>No cumple por:</b> " + html.escape("; ".join(r.get("motivos") or [])) + "."
                + (f"<ul>{items}</ul>" if items else "")
            )
            self.g_cons.setVisible(True)

        # D/C
        from ui import tabla_normas as tn
        tn.preparar_tabla(self.tabla_dc, ambas, ["Verificación (combinación AASHTO: modo de falla)", "D/C"])
        self.g_dc.setTitle("Razones demanda/capacidad con las dos normas: Manual de Puentes MTC 2018 y AASHTO LRFD 2020"
                           if ambas else "Razones demanda/capacidad (AASHTO LRFD)")
        det = r.get("dc_detalle") or {}
        vol = r.get("dc_volteo") or {}
        filas = sorted(det.items(), key=lambda kv: -kv[1])
        self.tabla_dc.setRowCount(len(filas) + 1 + len(vol))
        for i, (k, val) in enumerate(filas):
            it = QTableWidgetItem(etiqueta_dc_humana(k))
            it.setToolTip(k)
            self.tabla_dc.setItem(i, 0, it)
            iv = QTableWidgetItem(f"{val:.3f}" + (" (sin datos)" if val >= DC_CENTINELA else ""))
            if val >= DC_CENTINELA:
                iv.setForeground(_color(C["text_secondary"]))
            elif val > 1.0:
                iv.setForeground(_color(C["danger"]))
            elif val > 0.9:
                iv.setForeground(_color(C["warning"]))
            else:
                iv.setForeground(_color(C["success"]))
            self.tabla_dc.setItem(i, 1, iv)
        i = len(filas)
        it = QTableWidgetItem(
            "Profundidad de desplante bajo la socavación: margen mínimo 1.00 m (Manual de Puentes "
            "MTC 2018, Art. 1.2.4; AASHTO LRFD 2.6.4.4.2)")
        self.tabla_dc.setItem(i, 0, it)
        iv = QTableWidgetItem(f"{d.get('margen', 0):.2f} m: {'cumple' if d.get('cumple') else 'NO cumple'}")
        iv.setForeground(_color(C["success"] if d.get("cumple") else C["danger"]))
        self.tabla_dc.setItem(i, 1, iv)
        for j, (k, val) in enumerate(sorted(vol.items(), key=lambda kv: -kv[1])):
            it = QTableWidgetItem(f"{etiqueta_dc_humana(k)} ({NOTA_VOLTEO})")
            it.setForeground(_color(C["text_secondary"]))
            self.tabla_dc.setItem(i + 1 + j, 0, it)
            iv = QTableWidgetItem(f"{val:.3f} (info)")
            iv.setForeground(_color(C["text_secondary"]))
            self.tabla_dc.setItem(i + 1 + j, 1, iv)
        agregar_filas_no_aplica(self.tabla_dc, r.get("dc_no_aplica") or {})
        agregar_filas_extra(self.tabla_dc, r.get("filas_extra") or [])
        self.tabla_dc.resizeRowsToContents()
        self.tabla_dc.setMinimumHeight(420)
        self.lbl_dc_max.setText(
            f"D/C máximo = {r['dc_max']:.3f}: lo controla {_etiqueta_max_humana(r.get('dc_max_etiqueta', ''))}")
        self.lbl_dc_max.setTextFormat(Qt.PlainText)
        if ambas:
            tn.llenar(self.tabla_dc, r)
            self.tabla_dc.setMinimumHeight(420)
            self.lbl_dc_max.setTextFormat(Qt.RichText)
            self.lbl_dc_max.setText(tn.texto_veredicto_html(r))

        # beta
        bd_s = r.get("betas_sismo_detalle") or {}
        bd_e = r.get("betas_estatico_detalle") or {}
        bobj = r.get("beta_objetivo", 3.0)
        exige = r.get("criterio", "confiabilidad") == "confiabilidad"
        self.g_b.setTitle(f"Confiabilidad β (objetivo {bobj:.1f}" + ("" if exige else "; se informa, no se exige") + ")")
        if ambas:
            from core import envolvente_normas as en
            por = r["por_norma"]
            cols = ["Modo de falla", "Sismo MTC", "Sismo AASHTO", "Estático MTC", "Estático AASHTO"]
            self.tabla_beta.setColumnCount(len(cols))
            self.tabla_beta.setHorizontalHeaderLabels(cols)
            self.tabla_beta.setToolTip("β con sismo y sin sismo (estático) calculado con el Manual de Puentes MTC 2018 "
                                       "y con AASHTO LRFD 2020.")
            fuentes = [(por[en.MTC].get("betas_sismo_detalle") or {}), (por[en.AASHTO].get("betas_sismo_detalle") or {}),
                       (por[en.MTC].get("betas_estatico_detalle") or {}),
                       (por[en.AASHTO].get("betas_estatico_detalle") or {})]
        else:
            self.tabla_beta.setColumnCount(3)
            self.tabla_beta.setHorizontalHeaderLabels(["Modo de falla", "β con sismo", "β sin sismo"])
            fuentes = [bd_s, bd_e]
        hh = self.tabla_beta.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, self.tabla_beta.columnCount()):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tabla_beta.setRowCount(len(NOMBRES_BETA))
        for i, (k, nom) in enumerate(NOMBRES_BETA.items()):
            self.tabla_beta.setItem(i, 0, QTableWidgetItem(nom))
            for jj, dd in enumerate(fuentes, start=1):
                x = dd.get(k)
                if not x:
                    self.tabla_beta.setItem(i, jj, QTableWidgetItem("-"))
                    continue
                txt = (f"≥ {x['beta']:.2f}" if x.get("cota_inferior")
                       else (f"≤ {x['beta']:.2f}" if x.get("cota_superior") else f"{x['beta']:.2f}"))
                it = QTableWidgetItem(txt)
                if k in ("sli", "ecc", "bea") and exige:
                    it.setForeground(_color(C["success"] if x["beta"] >= bobj else C["danger"]))
                self.tabla_beta.setItem(i, jj, it)
        _ajustar_alto(self.tabla_beta)

        # acero
        est = r.get("estructural") or {}
        self.tabla_acero.setRowCount(len(est))
        for i, (sec, e) in enumerate(est.items()):
            self.tabla_acero.setItem(i, 0, QTableWidgetItem(NOMBRES_SECCION.get(sec, sec)))
            self.tabla_acero.setItem(i, 1, QTableWidgetItem(f"Ø {e.get('barra', '-')}\""))
            s = float(e.get("s", 0))
            it = QTableWidgetItem(f"{s * 100:.0f} cm")
            it.setForeground(_color(C["success"] if s >= 0.10 else C["danger"]))
            self.tabla_acero.setItem(i, 2, it)
            self.tabla_acero.setItem(i, 3, QTableWidgetItem(
                f"{float(e.get('As_prov', 0)):.1f} (req. {float(e.get('As_req', 0)):.1f})"))
            self.tabla_acero.item(i, 0).setToolTip(
                f"Cortante: Vu = {float(e.get('Vu', 0)):.1f} t, φVc = {float(e.get('phiVc', 0)):.1f} t, "
                f"método {e.get('metodo_corte', '')}, β = {float(e.get('beta_corte', 2.0)):.2f}")
            ok = bool(e.get("ok_corte", True))
            it = QTableWidgetItem("cumple" if ok else "NO cumple")
            it.setForeground(_color(C["success"] if ok else C["danger"]))
            self.tabla_acero.setItem(i, 4, it)
        _ajustar_alto(self.tabla_acero)

        # costo
        cd = r.get("costo_desglose") or {}
        partidas = [
            ("concreto_zapata", "Concreto de zapata"), ("concreto_pantalla", "Concreto de pantalla y cajuela"),
            ("ciclopeo", "Concreto ciclópeo"), ("acero", "Acero de refuerzo"), ("encofrado", "Encofrado"),
            ("excavacion", "Excavación y eliminación"), ("relleno", "Relleno"),
        ]
        filas_c = [(nom, f"S/ {cd[k]:,.2f}") for k, nom in partidas if k in cd]
        if cd:
            filas_c += [
                ("TOTAL costo directo", f"S/ {cd.get('total', 0):,.2f} por m"),
                ("Volumen de concreto (zapata + pantalla)", f"{cd.get('vol_concreto', 0):.2f} m³ por m"),
                ("Volumen de concreto ciclópeo", f"{cd.get('vol_ciclopeo', 0):.2f} m³ por m"),
                ("Acero de refuerzo", f"{cd.get('acero_kg', 0):.0f} kg por m"),
            ]
        self.tabla_costo.setRowCount(len(filas_c))
        for i, (a, b) in enumerate(filas_c):
            self.tabla_costo.setItem(i, 0, QTableWidgetItem(a))
            self.tabla_costo.setItem(i, 1, QTableWidgetItem(b))
        _ajustar_alto(self.tabla_costo)
        try:
            from backend.orquestador import origen_precios
            self.lbl_origen.setText(
                "Costo directo (sin gastos generales, utilidad ni IGV), "
                + origen_precios((r.get("datos_usados") or {}).get("costos_unitarios")) + ".")
        except Exception:  # noqa: BLE001
            self.lbl_origen.setText("")

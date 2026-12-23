# -*- coding: utf-8 -*-
"""
ui/pantallas_paso4.py
Pestañas "Confiabilidad", "Comparación" y "Exportar PDF" del Paso 4
"Optimización". Antes eran
placeholders "EN CONSTRUCCIÓN" (ui/pantalla_placeholder.py).

Ninguna calcula nada nuevo: muestran lo que YA devuelve
backend.orquestador.ejecutar_optimizacion() en cada corrida (betas por modo
y del sistema con y sin sismo, costo, DC, geometria optima). main_window.py
les pasa cada resultado con la señal PantallaOptimizacion.resultado_listo.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Callable, Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QApplication, QFileDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QProgressBar,
    QPushButton, QRadioButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from config import UI_COLORS
from core.reporte_estribo import NOMBRES_BETA

ALGORITMOS = ("GA", "PSO", "GWO")
NO_EJECUTADO = "no ejecutado"


def _item(texto: str, color: Optional[str] = None, negrita: bool = False, centrado: bool = True) -> QTableWidgetItem:
    it = QTableWidgetItem(texto)
    if color:
        it.setForeground(QColor(color))
    if negrita:
        f = it.font(); f.setBold(True); it.setFont(f)
    if centrado:
        it.setTextAlignment(Qt.AlignCenter)
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


def _fmt_beta(det: Optional[dict]) -> str:
    if not det:
        return "-"
    if det.get("cota_superior"):          # F2: todas las muestras fallan
        return f"≤ {det['beta']:.3f}"
    return (f"≥ {det['beta']:.3f}" if det.get("cota_inferior") else f"{det['beta']:.3f}")


# ======================================================================
class PantallaConfiabilidad(QWidget):
    """Tabla de beta por modo de falla y del sistema, con y sin sismo,
    frente al beta objetivo (3.0), con cumple / no cumple."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        self.lbl_titulo = QLabel("Índice de confiabilidad β del diseño óptimo")
        self.lbl_titulo.setObjectName("section_title")
        v.addWidget(self.lbl_titulo)
        self.lbl_estado = QLabel("Sin corridas todavía: ejecute la optimización (Paso 3 → \"Ejecutar optimización\").")
        self.lbl_estado.setWordWrap(True)
        v.addWidget(self.lbl_estado)

        self.tabla = QTableWidget(0, 5)
        self.tabla.setHorizontalHeaderLabels(
            ["Modo de falla", "β con sismo", "β sin sismo (estático)", "β objetivo", "¿Cumple?"])
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 5):
            self.tabla.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tabla.verticalHeader().setVisible(False)
        v.addWidget(self.tabla, stretch=1)

        nota = QLabel(
            "Cómo leer esta tabla: β mide qué tan lejos está el estribo de fallar (más alto = más "
            "seguro). Se calcula con las simulaciones Monte Carlo indicadas arriba (por defecto, un millón) variando el suelo, el "
            "relleno, las cargas y el sismo (Basha y Sivakumar Babu, 2010). Cumple si β ≥ β objetivo. "
            "\"≥\" significa que en ninguna simulación falló ese modo: β es una cota inferior. "
            "El sistema falla si falla cualquiera de los modos (en serie). Con la configuración de fábrica β "
            "se calcula e informa, pero no se exige (la norma no lo pide). Si en el Paso 3 marca \"Exigir "
            "confiabilidad β ≥ 3.0\", el optimizador exige β ≥ 3.05 en deslizamiento, excentricidad y capacidad "
            "portante; el volteo y el sistema se informan."
        )
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        v.addWidget(nota)

    def actualizar(self, caso, resultado: dict) -> None:
        bd_s = resultado.get("betas_sismo_detalle") or {}
        bd_e = resultado.get("betas_estatico_detalle") or {}
        bobj = float(resultado.get("beta_objetivo", 3.0))
        lado = getattr(caso, "lado_estribo", None) or "sin elegir"
        if not bd_s:
            self.tabla.setRowCount(0)
            self.lbl_estado.setText(
                f"{resultado.get('algoritmo', '')} · Estribo {lado}: el diseño no cumple las restricciones, "
                "por eso no se calculó β (ver pestaña Resultados)."
            )
            return
        self.lbl_estado.setText(
            f"{resultado.get('algoritmo', '')} · Estribo {lado} · caso \"{getattr(caso, 'nombre', '')}\" · "
            f"{resultado['parametros']['n_mc_beta']:,} muestras Monte Carlo."
            + (" Con las dos normas (MTC 2018 y AASHTO 2020) se muestra, en cada modo, el β menor de las dos."
               if resultado.get("por_norma") else "")
            + (" β se informa; no se exige con el criterio LRFD de la norma."
               if resultado.get("criterio") == "determinista" else "")
        )
        self.lbl_estado.setWordWrap(True)
        #  con las dos normas, una columna de β por norma; con el criterio LRFD de la
        # norma (β no exigido) la última columna es informativa y no se pinta de rojo.
        exige = resultado.get("criterio", "confiabilidad") == "confiabilidad"
        por = resultado.get("por_norma") or {}
        if por:
            from core import envolvente_normas as en
            fuentes = [(f"β con sismo {en.NOMBRE_CORTO[n]}", (por[n].get("betas_sismo_detalle") or {})) for n in en.ORDEN]
            fuentes += [(f"β sin sismo {en.NOMBRE_CORTO[n]}", (por[n].get("betas_estatico_detalle") or {}))
                        for n in en.ORDEN]
        else:
            fuentes = [("β con sismo", bd_s), ("β sin sismo (estático)", bd_e)]
        cab = ["Modo de falla"] + [t for t, _ in fuentes] + [
            "β objetivo", "¿Cumple?" if exige else "¿Alcanza el objetivo? (informativo)"]
        self.tabla.setColumnCount(len(cab))
        self.tabla.setHorizontalHeaderLabels(cab)
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, len(cab)):
            self.tabla.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tabla.setRowCount(len(NOMBRES_BETA))
        for fila, (k, nombre) in enumerate(NOMBRES_BETA.items()):
            dets = [d.get(k) for _, d in fuentes]
            ok = all(x is None or x["beta"] >= bobj for x in dets)
            es_sis = (k == "sys")
            self.tabla.setItem(fila, 0, _item(nombre, negrita=es_sis, centrado=False))
            for col, det in enumerate(dets, start=1):
                if det is None:
                    color = None
                elif exige:
                    color = UI_COLORS["success"] if det["beta"] >= bobj else UI_COLORS["danger"]
                else:
                    color = UI_COLORS["text_primary"] if "text_primary" in UI_COLORS else None
                self.tabla.setItem(fila, col, _item(_fmt_beta(det), color, negrita=es_sis))
            self.tabla.setItem(fila, len(dets) + 1, _item(f"{bobj:.1f}"))
            if exige:
                self.tabla.setItem(fila, len(dets) + 2, _item("Sí cumple" if ok else "NO cumple",
                                                              UI_COLORS["success"] if ok else UI_COLORS["danger"],
                                                              negrita=True))
            else:
                self.tabla.setItem(fila, len(dets) + 2, _item("sí" if ok else "no (no se exige)",
                                                              UI_COLORS["text_secondary"]))


# ======================================================================
class PantallaComparacion(QWidget):
    """Tabla GA / PSO / GWO con costo, DC maximo, beta y geometria de la
    ULTIMA corrida de cada algoritmo en esta sesion; las que no se
    corrieron aparecen como "no ejecutado"."""

    # Orden: primero la GEOMETRIA (el
    # resultado principal), luego las CANTIDADES de obra (no dependen de los
    # precios) y despues el costo directo (la funcion objetivo).
    FILAS = [
        ("B", "B: ancho de zapata (m)"),
        ("Lp", "Lp: longitud de punta (m)"),
        ("D", "D: espesor de zapata (m)"),
        ("tinf", "t_inf: espesor inferior de pantalla (m)"),
        ("tsup", "t_sup: espesor superior de pantalla (m)"),
        ("hc", "hc: concreto ciclópeo (m)"),
        ("ov", "ov: vuelo del ciclópeo (m)"),
        ("hdent", "h_dent: altura del diente (m)"),
        ("q_conc", "Concreto zapata + pantalla (m³ por m)"),
        ("q_cicl", "Concreto ciclópeo (m³ por m)"),
        ("q_acero", "Acero de refuerzo (kg por m)"),
        ("q_exc", "Excavación (m³ por m)"),
        ("q_rel", "Relleno (m³ por m)"),
        ("costo", "Costo directo (S/ por m)"),
        ("cumple", "¿Cumple restricciones?"),
        ("dc_max", "DC máximo (AASHTO LRFD)"),
        ("beta_sys", "β del sistema con sismo"),
        ("beta_sys_est", "β del sistema sin sismo"),
        ("params", "Población / iteraciones"),
        ("tiempo", "Tiempo de cálculo (s)"),
        ("caso", "Caso / estribo"),
        ("norma", "Norma de verificación"),
    ]

    comparar_tres = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._corridas: dict[str, tuple] = {}
        self._recomendado: Optional[str] = None
        self._estimador: Optional[Callable[[], str]] = None
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        t = QLabel("Comparación de los tres optimizadores (corridas de esta sesión)")
        t.setObjectName("section_title")
        v.addWidget(t)
        # Botón "Comparar los tres algoritmos"
        hb = QHBoxLayout()
        self.btn_tres = QPushButton("Comparar los tres algoritmos (GA, PSO y GWO)")
        self.btn_tres.setObjectName("success")
        self.btn_tres.setToolTip("Ejecuta GA 80 × 160, PSO 80 × 160 y GWO 50 × 160 en secuencia, con los mismos datos "
                                 "del Paso 3 y los costos de la pestaña Resultados, y recomienda el más barato que "
                                 "cumple.")
        self.btn_tres.clicked.connect(self.comparar_tres.emit)
        hb.addWidget(self.btn_tres)
        self.lbl_est_tres = QLabel("")
        self.lbl_est_tres.setWordWrap(True)
        self.lbl_est_tres.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        hb.addWidget(self.lbl_est_tres, stretch=1)
        v.addLayout(hb)
        self.barra_global = QProgressBar()
        self.barra_global.setRange(0, 100)
        self.barra_global.setValue(0)
        self.barra_global.setFormat("Sin comparación en curso")
        v.addWidget(self.barra_global)
        self.lbl_aviso = QLabel(
            "Para comparar, corra el mismo caso con GA, PSO y GWO (botón \"Volver a optimizar\" de la "
            "pestaña Resultados, eligiendo el algoritmo). Se guarda la última corrida de cada uno."
        )
        self.lbl_aviso.setWordWrap(True)
        v.addWidget(self.lbl_aviso)

        self.tabla = QTableWidget(len(self.FILAS), len(ALGORITMOS))
        self.tabla.setHorizontalHeaderLabels(list(ALGORITMOS))
        self.tabla.setVerticalHeaderLabels([e for _, e in self.FILAS])
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        # Celda superior izquierda (esquina) con el mismo fondo que los encabezados
        #.
        self.tabla.setStyleSheet(
            f"QTableCornerButton::section {{ background-color: {UI_COLORS['bg_tertiary']}; "
            f"border: 1px solid {UI_COLORS['bg_secondary']}; }}")
        v.addWidget(self.tabla, stretch=1)

        h = QHBoxLayout()
        h.addStretch(1)
        btn = QPushButton("Limpiar comparación")
        btn.setObjectName("danger")
        btn.clicked.connect(self.limpiar)
        h.addWidget(btn)
        v.addLayout(h)
        self._refrescar()

    @staticmethod
    def _firma(caso) -> str:
        d = dict(caso.a_dict()) if hasattr(caso, "a_dict") else dict(caso)
        d.pop("nombre", None)
        return json.dumps(d, sort_keys=True, default=str)

    def registrar(self, caso, resultado: dict) -> None:
        if resultado.get("modo") == "verificacion":
            return  # la comparacion es solo entre optimizadores
        self._corridas[resultado.get("algoritmo", "?").upper()] = (caso, resultado, self._firma(caso))
        self._refrescar()

    def limpiar(self) -> None:
        self._corridas.clear()
        self._recomendado = None
        self._refrescar()

    def fijar_estimador(self, fn: Callable[[], str]) -> None:
        self._estimador = fn

    def showEvent(self, ev) -> None:  # noqa: N802
        if self._estimador is not None:
            try:
                self.lbl_est_tres.setText(self._estimador())
            except Exception:  # noqa: BLE001
                pass
        super().showEvent(ev)

    def mostrar_progreso(self, pct: int, texto: str) -> None:
        self.barra_global.setValue(int(pct))
        self.barra_global.setFormat(f"{int(pct)} %  ·  {texto}")
        self.btn_tres.setEnabled(pct >= 100 or texto.startswith(("Comparación cancelada", "La comparación se detuvo")))

    def marcar_recomendado(self, resultado) -> None:
        """Resalta la columna del más barato que CUMPLE (el diseño recomendado)."""
        self._recomendado = (resultado or {}).get("algoritmo", "").upper() if (resultado or {}).get("cumple") else None
        self.btn_tres.setEnabled(True)
        self._refrescar()

    def _refrescar(self) -> None:
        from core.resumen_diseno import texto_falta
        costos = {a: r["costo"] for a, (c, r, f) in self._corridas.items() if r.get("cumple")}
        minimo = min(costos.values()) if costos else None
        # empates (p.ej. PSO y GWO llegan al mismo diseño): se marcan todos
        mejores = [a for a in ALGORITMOS if a in costos and costos[a] - minimo < 0.005]
        recomendado = self._recomendado or (mejores[0] if mejores else None)
        for col, alg in enumerate(ALGORITMOS):
            cab = QTableWidgetItem(alg + ("  ★ recomendado" if alg == recomendado else ""))
            if alg == recomendado:
                cab.setForeground(QColor(UI_COLORS["success"]))
                f_ = cab.font(); f_.setBold(True); cab.setFont(f_)
            self.tabla.setHorizontalHeaderItem(col, cab)
            if alg not in self._corridas:
                for fila in range(len(self.FILAS)):
                    self.tabla.setItem(fila, col, _item(NO_EJECUTADO, UI_COLORS["text_secondary"]))
                continue
            caso, r, _ = self._corridas[alg]
            dims = r.get("mejor_diseno") or {}
            bs = r.get("betas_sismo") or {}
            be = r.get("betas_estatico") or {}
            valores = dict(
                costo=(f"{r['costo']:,.2f}" if r.get("cumple") else texto_falta(r.get("violacion"))),
                cumple=("Sí" if r.get("cumple") else texto_falta(r.get("violacion"))),
                dc_max=f"{r.get('dc_max', 0):.3f}",
                beta_sys=(f"{bs['sys']:.3f}" if "sys" in bs else "-"),
                beta_sys_est=(f"{be['sys']:.3f}" if "sys" in be else "-"),
                params=f"{r['parametros']['pop']} / {r['parametros']['iteraciones']}",
                tiempo=f"{r.get('tiempo_s', 0):.1f}",
                caso=f"{getattr(caso, 'nombre', '')} · {getattr(caso, 'lado_estribo', '') or ''}",
                norma=(r.get("norma_texto") or "-").replace("Norma: ", ""),
            )
            for k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent"):
                valores[k] = f"{dims[k]:.2f}" if k in dims else "-"
            cq = r.get("cantidades") or {}
            valores["q_conc"] = (f"{cq['concreto_zapata_m3'] + cq['concreto_pantalla_m3']:.2f}" if cq else "-")
            valores["q_cicl"] = f"{cq['ciclopeo_m3']:.2f}" if cq else "-"
            valores["q_acero"] = f"{cq['acero_kg']:.0f}" if cq else "-"
            valores["q_exc"] = f"{cq['excavacion_m3']:.2f}" if cq else "-"
            valores["q_rel"] = f"{cq['relleno_m3']:.2f}" if cq else "-"
            for fila, (k, _) in enumerate(self.FILAS):
                color = None
                if k == "costo" and alg in mejores:
                    color = UI_COLORS["success"]
                if k == "cumple":
                    color = UI_COLORS["success"] if r.get("cumple") else UI_COLORS["danger"]
                it = _item(valores[k], color, negrita=(k == "costo" and alg in mejores))
                if alg == recomendado:
                    it.setBackground(QColor(UI_COLORS["success"]).darker(380))
                self.tabla.setItem(fila, col, it)

        firmas = {f for (_, _, f) in self._corridas.values()}
        if len(firmas) > 1:
            self.lbl_aviso.setText(
                "⚠ Las corridas guardadas NO usan los mismos datos de entrada (se cambió algo en el "
                "Paso 3 o en los costos entre una y otra): la comparación no es directa. Vuelva a "
                "correr los algoritmos con los mismos datos, o presione \"Limpiar comparación\"."
            )
            self.lbl_aviso.setStyleSheet(f"color: {UI_COLORS['warning']};")
        else:
            ejec = [a for a in ALGORITMOS if a in self._corridas]
            texto = ("Corridas con los mismos datos de entrada: " + ", ".join(ejec) + "." if ejec else
                     "Para comparar, corra el mismo caso con GA, PSO y GWO (botón \"Volver a optimizar\" "
                     "de la pestaña Resultados, eligiendo el algoritmo). Se guarda la última corrida de cada uno.")
            if mejores:
                texto += (f" Menor costo: {' y '.join(mejores)} (en verde"
                          + ("; empatan con el mismo diseño" if len(mejores) > 1 else "") + ").")
            self.lbl_aviso.setText(texto)
            self.lbl_aviso.setStyleSheet("")


# ======================================================================
def renderizar_diagrama_png(params: dict, titulo: str, ruta: str, ancho: int = 1100, alto: int = 820) -> str:
    """Dibuja el estribo (mismo widget DiagramaEstribo de la app) en un PNG."""
    from ui.diagrama_estribo import DiagramaEstribo
    w = DiagramaEstribo()
    w.resize(ancho, alto)
    w.actualizar(params, titulo=titulo)
    w.grab().save(ruta, "PNG")
    w.deleteLater()
    return ruta


class PantallaExportarPDF(QWidget):
    """Exporta el PDF del diseño del estribo de la ULTIMA corrida (diseño
    óptimo) o de la última verificación. Desde 
    el PDF por defecto es la MEMORIA DE CÁLCULO completa
    (core/memoria_calculo.py); el reporte resumido anterior sigue disponible."""

    def __init__(self, obtener_proyecto: Optional[Callable[[], dict]] = None, parent=None) -> None:
        super().__init__(parent)
        self._obtener_proyecto = obtener_proyecto
        self._caso = None
        self._resultado: Optional[dict] = None
        self._diagnostico: Optional[dict] = None
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        t = QLabel("Exportar la memoria de cálculo (PDF) del estribo")
        t.setObjectName("section_title")
        v.addWidget(t)
        g_tipo = QGroupBox("Tipo de documento")
        gt = QVBoxLayout(g_tipo)
        self.rb_memoria = QRadioButton(
            "Memoria de cálculo estructural completa (recomendada, para expediente o revisión)")
        self.rb_memoria.setChecked(True)
        self.rb_resumen = QRadioButton("Reporte resumido (2 a 4 páginas)")
        gt.addWidget(self.rb_memoria)
        gt.addWidget(self.rb_resumen)
        v.addWidget(g_tipo)
        g = QGroupBox("Contenido de la memoria de cálculo")
        gv = QVBoxLayout(g)
        lbl = QLabel(
            "Paso a paso, como la hoja de cálculo de un expediente, con la fórmula, los valores y el "
            "artículo AASHTO LRFD / Manual de Puentes MTC 2018 de cada verificación:<br>"
            "1. Resumen y conclusión (y, en verificación, el diagnóstico: cumple, sobredimensionado o mal diseñado).<br>"
            "2. Datos de entrada con su fuente (dato del sitio, expediente o valor típico documentado) y precios con su fecha.<br>"
            "3. Geometría con plano acotado y cotas de nivel.<br>"
            "4. Cargas: DC y EV por elemento, superestructura, EH (Coulomb), LS, EQ (Mononobe-Okabe, kh, PIR), agua.<br>"
            "5. Combinaciones LRFD y factores γ y φ.<br>"
            "6. Estabilidad por combinación: excentricidad, deslizamiento (con dentellón), capacidad portante con B′, "
            "factores e qn, qR y D/C; etapa constructiva.<br>"
            "7. Desplante bajo la socavación y asiento de la cajuela.<br>"
            "8. Diseño estructural de pantalla, talón y punta: Mu, Vu, As, barra y espaciamiento, temperatura, cortante, fisuración.<br>"
            "9. Confiabilidad β por modo · 10. Cantidades de obra y costo directo · 11. Diagnóstico u optimización · "
            "12. Comprobación interna (cada valor recalculado coincide con el motor) · Anexo: tabla completa D/C."
        )
        lbl.setTextFormat(Qt.RichText)
        lbl.setWordWrap(True)
        gv.addWidget(lbl)
        v.addWidget(g)
        self.lbl_estado = QLabel("Sin corridas todavía: no hay nada que exportar.")
        self.lbl_estado.setWordWrap(True)
        v.addWidget(self.lbl_estado)
        h = QHBoxLayout()
        self.btn = QPushButton("Exportar memoria de cálculo (PDF)")
        self.btn.setObjectName("info")
        self.btn.setEnabled(False)
        self.btn.clicked.connect(self.exportar)
        h.addWidget(self.btn)
        h.addStretch(1)
        v.addLayout(h)
        v.addStretch(1)

    def fijar_diagnostico(self, diagnostico: Optional[dict]) -> None:
        """Diagnóstico del modo Verificar (core/diagnostico.py) para la memoria."""
        self._diagnostico = diagnostico

    def actualizar(self, caso, resultado: dict) -> None:
        self._caso, self._resultado = caso, resultado
        self._diagnostico = None
        lado = getattr(caso, "lado_estribo", None) or "sin elegir"
        estado = (f"cumple, costo directo S/ {resultado['costo']:,.2f} por m" if resultado.get("cumple")
                  else "NO cumple las restricciones")
        self.lbl_estado.setText(
            f"Listo para exportar: {resultado.get('algoritmo', '')} · Estribo {lado} · "
            f"\"{getattr(caso, 'nombre', '')}\" · {estado}."
        )
        self.btn.setEnabled(True)

    def nombre_sugerido(self) -> str:
        def slug(s):
            return "".join(c for c in str(s).replace(" ", "_") if c.isalnum() or c == "_")
        partes = [slug(getattr(self._caso, "nombre", "")), slug(getattr(self._caso, "lado_estribo", "") or ""),
                  slug(self._resultado.get("algoritmo", ""))]
        pref = "Memoria_Calculo_Estribo_" if self.rb_memoria.isChecked() else "Reporte_SOCAV_PERU_Estribo_"
        return pref + "_".join(p for p in partes if p) + ".pdf"

    def generar(self, ruta: str) -> str:
        from core.reporte_estribo import generar_pdf_estribo
        from core.validador import validar_caso
        params = dict(self._caso.a_dict())
        params.update(self._resultado.get("mejor_diseno") or {})
        png = os.path.join(tempfile.gettempdir(), "socav_peru_estribo_pdf.png")
        es_verif = self._resultado.get("modo") == "verificacion"
        renderizar_diagrama_png(
            params, f"{self._resultado.get('algoritmo', '')} · Estribo "
                    f"{getattr(self._caso, 'lado_estribo', '') or ''} · "
                    f"{'diseño verificado' if es_verif else 'diseño óptimo'}", png)
        proyecto = self._obtener_proyecto() if self._obtener_proyecto else {}
        resultado = self._resultado
        if resultado.get("por_norma"):
            #  norma "Ambas": cálculo paso a paso con el Manual MTC 2018 y tabla de
            # corroboración con las dos normas (core/envolvente_normas.py)
            from core.envolvente_normas import resultado_para_memoria
            resultado = resultado_para_memoria(resultado)
        if self.rb_memoria.isChecked():
            from core.memoria_calculo import generar_memoria_pdf
            generar_memoria_pdf(ruta, self._caso.a_dict(), resultado, proyecto, png,
                                validar_caso(self._caso), self._diagnostico)
        else:
            generar_pdf_estribo(ruta, self._caso.a_dict(), resultado, proyecto, png, validar_caso(self._caso))
        return ruta

    def exportar(self) -> None:
        if self._resultado is None:
            QMessageBox.warning(self, "Sin resultado", "Ejecute primero la optimización.")
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar reporte PDF del estribo", str(Path.home() / self.nombre_sugerido()), "PDF (*.pdf)")
        if not ruta:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.generar(ruta)
        except Exception as exc:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Error al generar el PDF", str(exc))
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "PDF generado", f"Documento exportado:\n{ruta}")

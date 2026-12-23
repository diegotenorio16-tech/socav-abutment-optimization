# -*- coding: utf-8 -*-
"""
ui/pantalla_optimizacion.py
Pantalla 2/6: corre backend.orquestador.ejecutar_optimizacion() en un
QThread (GA/PSO/GWO tardan segundos-minutos reales; NO se puede correr en el
hilo principal de Qt sin congelar la ventana, requisito del proyecto).
Muestra progreso EN VIVO (callback_progreso de orquestador.py, iteracion a
iteracion) y, al terminar, el resultado estandarizado: dimensiones optimas,
costo, DC ratios (volteo/deslizamiento/excentricidad/capacidad portante) y
cumple/no cumple.
"""
from __future__ import annotations

from typing import Optional

import time

from PyQt5.QtCore import QPointF, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem,
    QTextEdit, QVBoxLayout, QWidget,
)

from core import resumen_diseno as rd
from core.estimacion_tiempo import texto_duracion

from config import UI_COLORS
from ui.spin_decimal import SpinDecimal

# Especificaciones de "Costos unitarios (S/)" (clave del motor -> etiqueta).
# MOVIDO desde ui/pantalla_entrada.py (Paso 3) a esta pantalla (Paso 4),
# criterio de diseno  tiene mas sentido verlos junto a los
# resultados de la optimizacion. El backend (backend/orquestador.py) sigue
# leyendo estos valores SOLO a traves de CasoDiseno.costos_unitarios (dict),
# nunca del widget directamente -- ver pantalla_entrada.construir_caso(),
# que llama a costos_unitarios() de esta clase.
_ESPECIFICACIONES_COSTOS = [
    ("conc_zap", "Concreto de zapata (S/ por m³)"),
    ("conc_pant", "Concreto de pantalla (S/ por m³)"),
    ("ciclopeo", "Concreto ciclópeo (S/ por m³)"),
    ("acero", "Acero de refuerzo (S/ por kg)"),
    ("enc_pant", "Encofrado de pantalla (S/ por m²)"),
    ("enc_zap", "Encofrado de zapata (S/ por m²)"),
    ("excav", "Excavación (S/ por m³)"),
    ("elimin", "Eliminación de material (S/ por m³)"),
    ("relleno", "Relleno con material de préstamo (S/ por m³)"),
]

ETIQUETAS_DIMENSIONES = {
    "B": "B: ancho de zapata (m)",
    "Lp": "Lp: longitud de punta (m)",
    "D": "D: espesor de zapata (m)",
    "tinf": "t_inf: espesor inferior de pantalla (m)",
    "tsup": "t_sup: espesor superior de pantalla (m)",
    "hc": "hc: altura de concreto ciclópeo (m)",
    "ov": "ov: vuelo del concreto ciclópeo (m)",
    "hdent": "h_dent: altura del diente (m)",
    "bdent": "b_dent: ancho del diente (m)",
    "talon": "Talón = B − Lp − t_inf (m)",
}

NOMBRE_CRITERIO = {
    "confiabilidad": "criterio LRFD de la norma + confiabilidad (β ≥ {b:.1f})",
    "determinista": "criterio LRFD de la norma (β se calcula e informa)",
}

# corridas adicionales con otra semilla si la primera no encuentra un diseño que cumpla
REINTENTOS_SEMILLA = 2

MSJ_BUSCANDO = "Buscando los primeros diseños que cumplan (es normal en las primeras rondas)…"


def texto_parametros(resultado: dict) -> str:
    """'84.7 s · GA 80 × 160 · criterio con confiabilidad (β ≥ 3.0)' (sin el diccionario crudo)."""
    p = resultado.get("parametros") or {}
    crit = NOMBRE_CRITERIO.get(p.get("criterio", resultado.get("criterio", "confiabilidad")),
                               "criterio con confiabilidad (β ≥ {b:.1f})")
    crit = crit.format(b=float(p.get("beta_objetivo", resultado.get("beta_objetivo", 3.0)) or 3.0))
    t = float(resultado.get("tiempo_s", 0) or 0)
    t_txt = f"{t:.1f} s" if t < 60 else f"{t:.1f} s ({texto_duracion(t)})"
    norma = resultado.get("norma_texto")
    return (f"{t_txt} · {resultado.get('algoritmo', '')} {p.get('pop', '?')} × {p.get('iteraciones', '?')} · {crit}"
            + (f" · {norma}" if norma else ""))


def lineas_historial(hist: list) -> list:
    """Historial legible: 'Ronda N: mejor costo S/ …' o 'Ronda N: aún no hay
    diseños que cumplan (falta X %)'. Nunca muestra 'nan'."""
    out = []
    for i, f in enumerate(hist or []):
        n = int(f.get("gen", f.get("it", i))) + 1
        c = f.get("mejor_costo")
        v = f.get("violacion_mejor", f.get("violacion"))
        if c is not None and c == c and (v is None or v == 0):
            out.append(f"Ronda {n}: mejor costo S/ {float(c):,.2f} por m")
        else:
            out.append(f"Ronda {n}: aún no hay diseños que cumplan (falta {rd.falta_pct(v):.2f} %)")
    return out


class GraficaConvergencia(QWidget):
    """Gráfica simple de convergencia (mejor costo por ronda). Las rondas sin
    diseños que cumplan se marcan en gris en el eje."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._hist: list = []
        self.setMinimumHeight(150)

    def fijar(self, hist: list) -> None:
        self._hist = list(hist or [])
        self.update()

    def paintEvent(self, _ev) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(UI_COLORS.get("bg_secondary", "#1E1E1E")))
        ml, mr, mt, mb = 70, 12, 14, 28
        pw, ph = max(w - ml - mr, 10), max(h - mt - mb, 10)
        txt = QColor(UI_COLORS.get("text_secondary", "#AAAAAA"))
        p.setPen(QPen(txt, 1))
        p.drawLine(ml, mt + ph, ml + pw, mt + ph)
        p.drawLine(ml, mt, ml, mt + ph)
        n = len(self._hist)
        pts = []
        for i, f in enumerate(self._hist):
            c = f.get("mejor_costo")
            v = f.get("violacion_mejor", f.get("violacion"))
            if c is not None and c == c and (v is None or v == 0):
                pts.append((i, float(c)))
        if not n:
            p.drawText(ml + 10, mt + ph // 2, "Sin corrida todavía.")
            return
        sx = pw / max(n - 1, 1)
        x_fact = pts[0][0] if pts else n
        if x_fact > 0:   # rondas sin diseños que cumplan
            p.fillRect(int(ml), int(mt + ph - 4), int(sx * x_fact), 4, QColor("#777777"))
        p.drawText(ml, h - 6, "ronda 1")
        p.drawText(ml + pw - 60, h - 6, f"ronda {n}")
        if not pts:
            p.drawText(ml + 10, mt + ph // 2, "Aún no hay diseños que cumplan.")
            return
        cmin, cmax = min(c for _, c in pts), max(c for _, c in pts)
        if cmax - cmin < 1e-9:
            cmax = cmin + 1.0
        fy = lambda c: mt + ph - (c - cmin) / (cmax - cmin) * ph * 0.9 - ph * 0.05  # noqa: E731
        p.drawText(4, int(fy(cmax)) + 4, f"S/ {cmax:,.0f}")
        p.drawText(4, int(fy(cmin)) + 4, f"S/ {cmin:,.0f}")
        p.setPen(QPen(QColor(UI_COLORS.get("success", "#2ECC71")), 2))
        for (i0, c0), (i1, c1) in zip(pts, pts[1:]):
            p.drawLine(QPointF(ml + i0 * sx, fy(c0)), QPointF(ml + i1 * sx, fy(c1)))
        if len(pts) == 1:
            p.drawEllipse(QPointF(ml + pts[0][0] * sx, fy(pts[0][1])), 3, 3)
        p.end()

# ---------------------------------------------------------------------
# Traduccion de los codigos crípticos de dc_detalle (p.ej. "CON_RES_Ia_DC_desl")
# a descripciones humanas. Confirmado leyendo el codigo REAL del motor
# congelado (NO se adivino ningun significado):
#   backend/motor/diseno_estribo.py::dc_ratios() arma cada llave como
#     f"{'SIN' if sin_puente else 'CON'}_{k}_{t}"
#   donde `k` es una de las 4 combinaciones de backend/motor/motor_estribo.py
#   COMBOS (Tabla AASHTO LRFD 3.4.1-1/-2) y `t` uno de los 4 tipos de
#   verificacion que calcula motor_estribo.py::verificar().
# ---------------------------------------------------------------------
ETIQUETAS_PREFIJO_PUENTE = {
    "CON": "Con carga de superestructura (puente)",
    "SIN": "Etapa constructiva: estribo sin tablero (antes de colocar el puente)",
}

ETIQUETAS_COMBINACION = {
    # AASHTO LRFD Tabla 3.4.1-1/-2 (motor_estribo.py::COMBOS)
    "RES_Ia": "Resistencia Ia (carga viva mínima, LL=0)",
    "RES_Ib": "Resistencia Ib (carga viva máxima)",
    "EV_I": "Evento Extremo I (sismo; agua media C11.5.6, socavación en sismo C3.4.1, φb = 0.80 Art. 11.5.8)",
    "EV_I_LL0": "Evento Extremo I con γEQ = 0, sin carga viva vertical (Art. 10.6.4.2)",
    "SERV_I": "Servicio I",
}

ETIQUETAS_TIPO_DC = {
    # motor_estribo.py::verificar()
    "DC_e": "Excentricidad de la resultante (e / e_máx; B/3, 0.45·B en roca (11.6.3.3), o 11/30·B en sismo, Art. 11.6.5.1)",
    "DC_desl": "Deslizamiento (empuje horizontal / resistencia friccionante)",
    "DC_q": "Presión de contacto / capacidad portante del suelo",
    "DC_interfaz": "Corte en la interfaz zapata-concreto ciclópeo",
    "DC_volteo": "Volteo (momento volcador / momento estabilizador)",
}

NOTA_VOLTEO = "informativo: no es restricción del diseño, se controla por β"

# Valor centinela que dc_ratios() asigna cuando la razon demanda/capacidad
# sale no-finita o negativa (division por una resistencia nula/negativa,
# geometria o cargas invalidas) -- ver backend/motor/diseno_estribo.py:
#   "if not np.isfinite(x) or x < 0: x = 99.0"
# NO es un resultado numerico real: es la forma del motor de decir "esta
# verificacion no se pudo evaluar razonablemente con estos datos".
DC_CENTINELA = 99.0


def etiqueta_dc_humana(codigo: str) -> str:
    """Traduce un codigo tipo 'CON_RES_Ia_DC_desl' a una descripcion humana
    completa, con el codigo tecnico original entre parentesis. Si el codigo
    no calza con el patron esperado (motor modificado / llave desconocida),
    se devuelve tal cual, SIN inventar un significado."""
    partes = codigo.split("_", 1)
    if len(partes) != 2 or partes[0] not in ETIQUETAS_PREFIJO_PUENTE:
        return codigo
    prefijo, resto = partes
    for combo in sorted(ETIQUETAS_COMBINACION, key=len, reverse=True):   # EV_I_LL0 antes que EV_I
        if resto.startswith(combo + "_"):
            tipo = resto[len(combo) + 1:]
            if tipo in ETIQUETAS_TIPO_DC:
                return (
                    f"{ETIQUETAS_COMBINACION[combo]}: {ETIQUETAS_TIPO_DC[tipo]} "
                    f"({ETIQUETAS_PREFIJO_PUENTE[prefijo]}) [{codigo}]"
                )
    return codigo


def _etiqueta_max_humana(etiqueta_cruda: str) -> str:
    """Traduce dc_max_etiqueta (formato distinto al de dc_detalle: 'con
    puente RES_Ia DC_desl', separado por espacios en vez de guion bajo --
    ver backend/motor/diseno_estribo.py::dc_ratios()) a texto humano,
    reutilizando los mismos diccionarios que etiqueta_dc_humana()."""
    partes = etiqueta_cruda.split(" ")
    if len(partes) < 4:
        return etiqueta_cruda
    con_sin, combo, tipo = partes[0], partes[2], partes[3]
    prefijo = "CON" if con_sin == "con" else "SIN"
    if combo in ETIQUETAS_COMBINACION and tipo in ETIQUETAS_TIPO_DC:
        return (
            f"{ETIQUETAS_COMBINACION[combo]}: {ETIQUETAS_TIPO_DC[tipo]} "
            f"({ETIQUETAS_PREFIJO_PUENTE[prefijo]}) [{etiqueta_cruda}]"
        )
    return etiqueta_cruda


class _OptimizacionWorker(QThread):
    """Corre ejecutar_optimizacion() en un hilo aparte. El callback de
    progreso se llama DESDE este hilo; reemitirlo como senal Qt (progreso)
    es seguro entre hilos (Qt lo encola automaticamente hacia el hilo
    principal, que es donde vive la pantalla)."""

    progreso = pyqtSignal(int, int, dict)
    terminado = pyqtSignal(dict)
    fallo = pyqtSignal(str)

    def __init__(self, algoritmo: str, caso, pop: Optional[int], iteraciones: Optional[int], parent=None,
                 seed: Optional[int] = None) -> None:
        super().__init__(parent)
        self.algoritmo = algoritmo
        self.caso = caso
        self.pop = pop
        self.iteraciones = iteraciones
        self.seed = seed

    def run(self) -> None:
        try:
            from backend import orquestador
            from core import envolvente_normas as en
            from core.norma_ui import etiquetar
            #  con la norma "Ambas" cada diseño candidato debe cumplir MTC 2018 y AASHTO 2020
            optimizar = en.ejecutar_optimizacion if en.es_ambas(self.caso) else orquestador.ejecutar_optimizacion

            def correr(seed):
                return optimizar(
                    self.algoritmo,
                    self.caso,
                    pop=self.pop,
                    iteraciones=self.iteraciones,
                    seed=seed,
                    callback_progreso=lambda it, tot, info: self.progreso.emit(it, tot, info),
                    #  no parar por estancamiento sin
                    # diseños factibles y, si el mejor queda a una violación mínima,
                    # ajuste final de factibilidad (ver backend/orquestador.py).
                    continuar_sin_factible=True,
                    ajuste_factibilidad=True,
                )
            resultado = correr(self.seed)
            # Si aún no cumple: hasta REINTENTOS_SEMILLA corridas más con otra semilla
            # (otra población inicial); se queda con el más barato que cumple o, si
            # ninguno cumple, con el de menor violación. Solo en la interfaz.
            base = self.seed if self.seed is not None else (2024 if self.algoritmo == "ga" else 99)
            intentos = [resultado]
            for k in range(1, REINTENTOS_SEMILLA + 1):
                if any(r_.get("cumple") for r_ in intentos):
                    break
                self.progreso.emit(0, self.iteraciones or 0, dict(
                    costo=None, violacion=resultado.get("violacion"), factible=False, evaluaciones=None,
                    reintento=k, total_reintentos=REINTENTOS_SEMILLA))
                intentos.append(correr(base + 1000 * k))
            if len(intentos) > 1:
                t_total = sum(float(r_.get("tiempo_s", 0) or 0) for r_ in intentos)
                resultado = elegir_mejor(intentos)
                resultado["reintentos_semilla"] = dict(
                    corridas=len(intentos), semillas=[r_["parametros"]["seed"] for r_ in intentos],
                    cumplen=[bool(r_.get("cumple")) for r_ in intentos])
                resultado["tiempo_s"] = t_total
            etiquetar(resultado, self.caso)
            self.terminado.emit(resultado)
        except ValueError as exc:
            # Error de VALIDACION (p.ej. Poblacion/manada demasiado chica,
            # ver core/validador.py::validar_parametros_optimizador) --
            # mensaje ya pensado para el usuario, sin traceback: no es un
            # fallo inesperado del motor, es un dato de entrada invalido.
            self.fallo.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - se reporta a la UI, no se oculta
            import traceback
            self.fallo.emit(f"{exc}\n\n{traceback.format_exc()}")


class PantallaOptimizacion(QWidget):

    # (caso, resultado) -- emitido al terminar una corrida CUMPLIDA (cumple=True,
    # mejor_diseno disponible); ui/main_window.py lo conecta a la pestaña
    # "Diagrama del estribo" (ui/diagrama_estribo.py) del Paso 4.
    resultado_listo = pyqtSignal(object, dict)
    # algoritmo elegido ('ga'/'pso'/'gwo'): boton "Volver a optimizar" del
    # Paso 4; main_window.py reconstruye el caso del Paso 3 (con los costos
    # de este panel) y relanza la corrida.
    volver_a_optimizar = pyqtSignal(str)
    #  botones del recuadro "Diseño recomendado para sus datos"
    ver_dibujo = pyqtSignal()
    exportar_memoria = pyqtSignal()
    # comparación de los tres algoritmos: (porcentaje 0-100, texto) y fin (mejor resultado o None)
    progreso_global = pyqtSignal(int, str)
    secuencia_terminada = pyqtSignal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._worker: Optional[_OptimizacionWorker] = None
        self._ultimo_resultado: Optional[dict] = None
        self._ultimo_caso = None
        self._spins_costo: dict[str, QDoubleSpinBox] = {}
        # tiempo de la corrida en curso (barra de progreso: transcurrido / restante)
        self._t_inicio: Optional[float] = None
        self._ultimo_it = (0, 0)
        self._t_final_estimado = 0.0       # Monte Carlo final (s), lo fija la pantalla de entrada
        self._continua = False
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tic)
        # cola de la comparación de los tres algoritmos
        self._cola: list = []
        self._resultados_seq: list = []
        self._n_seq = 0
        self._init_ui()

    # ============================================================
    def _init_ui(self) -> None:
        #  la pantalla creció (recuadro del diseño recomendado y
        # gráfica de convergencia): todo va dentro de un área con scroll vertical.
        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        cont = QWidget()
        scroll.setWidget(cont)
        externo.addWidget(scroll)
        layout = QVBoxLayout(cont)
        layout.setSpacing(8)

        # Lo más importante arriba: el diseño
        # recomendado para los datos del usuario, en lenguaje claro.
        layout.addWidget(self._build_recomendado())
        layout.addWidget(self._build_progreso())
        # "Costos unitarios (S/)"
        layout.addWidget(self._build_costos())

        bloque = QHBoxLayout()
        self._bloque_resultados = bloque
        bloque.addWidget(self._build_resumen(), stretch=1)
        bloque.addWidget(self._build_dc_ratios(), stretch=1)
        layout.addLayout(bloque, stretch=1)

        layout.addWidget(self._build_dimensiones())
        layout.addWidget(self._build_historial())

    # ---------- recuadro "Diseño recomendado para sus datos" ----------
    def _build_recomendado(self) -> QWidget:
        grupo = QGroupBox("Diseño recomendado para sus datos")
        grupo.setStyleSheet(f"QGroupBox {{ border: 2px solid {UI_COLORS['success']}; font-weight: bold; }}")
        v = QVBoxLayout(grupo)
        self.lbl_recomendado = QLabel("Todavía no hay resultado: en el Paso 3 presione \"Ejecutar optimización\" "
                                      "(o, en la pestaña Comparación, \"Comparar los tres algoritmos\").")
        self.lbl_recomendado.setTextFormat(Qt.RichText)
        self.lbl_recomendado.setWordWrap(True)
        self.lbl_recomendado.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.lbl_recomendado)
        self.lbl_costo_rec = QLabel("")
        self.lbl_costo_rec.setStyleSheet(f"font-size: 14pt; font-weight: bold; color: {UI_COLORS['success']};")
        v.addWidget(self.lbl_costo_rec)
        h = QHBoxLayout()
        self.btn_ver_dibujo = QPushButton("Ver dibujo acotado")
        self.btn_ver_dibujo.setObjectName("info")
        self.btn_ver_dibujo.setEnabled(False)
        self.btn_ver_dibujo.clicked.connect(self.ver_dibujo.emit)
        self.btn_memoria = QPushButton("Exportar memoria de cálculo (PDF)")
        self.btn_memoria.setObjectName("success")
        self.btn_memoria.setEnabled(False)
        self.btn_memoria.clicked.connect(self.exportar_memoria.emit)
        h.addWidget(self.btn_ver_dibujo)
        h.addWidget(self.btn_memoria)
        h.addStretch(1)
        v.addLayout(h)
        return grupo

    def _mostrar_recomendado(self, resultado: dict, origen: str = "") -> None:
        res = rd.resumen(resultado)
        costo = res.get("costo")
        res_sin_costo = dict(res, costo=None)          # el costo va en su propia línea, grande
        self.lbl_recomendado.setText(rd.html(res_sin_costo, UI_COLORS, origen))
        self.lbl_costo_rec.setText(f"Costo directo: S/ {costo:,.2f} por m de estribo" if costo is not None else "")
        # QLabel con ajuste de línea dentro de un scroll calcula corto el alto: se fija aquí
        ancho = max(self.lbl_recomendado.width(), 900)
        self.lbl_recomendado.setMinimumHeight(self.lbl_recomendado.heightForWidth(ancho) + 12)
        self.btn_ver_dibujo.setEnabled(bool(resultado.get("mejor_diseno")))
        self.btn_memoria.setEnabled(True)

    # ---------- costos unitarios ----------
    def _build_costos(self) -> QWidget:
        grupo = QGroupBox("Costos unitarios (S/)")
        grid = QGridLayout(grupo)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        for i, (clave, etiqueta) in enumerate(_ESPECIFICACIONES_COSTOS):
            fila, col = divmod(i, 2)
            grid.addWidget(QLabel(etiqueta + ":"), fila, col * 2)
            s = SpinDecimal()  # acepta coma o punto decimal (ui/spin_decimal.py)
            s.setDecimals(2)
            s.setRange(0.0, 1e6)
            s.setSingleStep(1.0)
            self._spins_costo[clave] = s
            grid.addWidget(s, fila, col * 2 + 1)
            s.valueChanged.connect(self._actualizar_fuente_precios)
        # Fuente y fecha de los precios: valores
        # por defecto = presupuesto del expediente de ejemplo, costo al 28-08-2024.
        self.lbl_fuente_precios = QLabel("")
        self.lbl_fuente_precios.setWordWrap(True)
        self.lbl_fuente_precios.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        grid.addWidget(self.lbl_fuente_precios, (len(_ESPECIFICACIONES_COSTOS) + 1) // 2, 0, 1, 4)
        return grupo

    def _actualizar_fuente_precios(self, *_a) -> None:
        if not hasattr(self, "lbl_fuente_precios"):
            return
        try:
            from backend.orquestador import origen_precios
            txt = origen_precios(self.costos_unitarios())
        except Exception:  # noqa: BLE001
            txt = ""
        self.lbl_fuente_precios.setText(
            "Costos directos (sin gastos generales, utilidad ni IGV) " + txt + ". Si tiene el presupuesto de su "
            "proyecto, escriba sus precios: las cantidades de obra no dependen de ellos.")

    def costos_unitarios(self) -> dict:
        """Lee los costos unitarios directamente de los spinboxes. Lo llama
        ui/pantalla_entrada.py::construir_caso() (via
        conectar_panel_optimizacion()) para armar el CasoDiseno antes de
        emitir solicitar_optimizacion() -- el backend nunca toca estos
        widgets, solo el dict que resulta de aqui."""
        return {clave: spin.value() for clave, spin in self._spins_costo.items()}

    def cargar_costos(self, costos: dict) -> None:
        """Puebla los spinboxes con los costos de un CasoDiseno (p.ej. al
        presionar "Cargar caso ejemplo" / "Vaciar" en el Paso 3, o al
        enlazar las dos pantallas por primera vez). Claves ausentes en
        `costos` dejan el spinbox en su valor anterior."""
        for clave, spin in self._spins_costo.items():
            if clave in costos:
                spin.setValue(float(costos[clave]))
        self._actualizar_fuente_precios()

    def _build_progreso(self) -> QWidget:
        grupo = QGroupBox("Progreso de la optimización")
        v = QVBoxLayout(grupo)

        h = QHBoxLayout()
        self.lbl_estado = QLabel("Sin corridas todavía. Complete la pantalla de entrada y presione "
                                  "\"Ejecutar optimización\".")
        self.lbl_estado.setWordWrap(True)
        h.addWidget(self.lbl_estado, stretch=1)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setObjectName("danger")
        self.btn_cancelar.setEnabled(False)
        self.btn_cancelar.clicked.connect(self._cancelar)
        h.addWidget(self.btn_cancelar)
        v.addLayout(h)

        # "Volver a optimizar": relanza la
        # corrida con los datos actuales del Paso 3 y los costos de arriba,
        # con el algoritmo elegido aqui (asi se puede correr GA, PSO y GWO
        # seguidos para la pestaña "Comparación" sin volver al Paso 3).
        h_re = QHBoxLayout()
        h_re.addWidget(QLabel("Algoritmo:"))
        self.combo_algoritmo_re = QComboBox()
        self.combo_algoritmo_re.addItem("Algoritmo Genético (GA)", "ga")
        self.combo_algoritmo_re.addItem("Particle Swarm Optimization (PSO)", "pso")
        self.combo_algoritmo_re.addItem("Grey Wolf Optimizer (GWO)", "gwo")
        h_re.addWidget(self.combo_algoritmo_re)
        self.btn_reoptimizar = QPushButton("Volver a optimizar")
        self.btn_reoptimizar.setObjectName("success")
        self.btn_reoptimizar.setToolTip(
            "Vuelve a ejecutar la optimización con los datos actuales del Paso 3 y los "
            "costos unitarios de este panel, con el algoritmo elegido a la izquierda."
        )
        self.btn_reoptimizar.clicked.connect(
            lambda: self.volver_a_optimizar.emit(self.combo_algoritmo_re.currentData())
        )
        h_re.addWidget(self.btn_reoptimizar)
        h_re.addStretch(1)
        v.addLayout(h_re)

        self.barra = QProgressBar()
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        self.barra.setFormat("%p %")
        v.addWidget(self.barra)

        self.lbl_detalle_progreso = QLabel("")
        self.lbl_detalle_progreso.setObjectName("metricas")
        v.addWidget(self.lbl_detalle_progreso)
        return grupo

    def _build_resumen(self) -> QWidget:
        grupo = QGroupBox("Resultado")
        v = QVBoxLayout(grupo)
        self.lbl_algoritmo = QLabel("Algoritmo: (sin corrida)")
        v.addWidget(self.lbl_algoritmo)
        self.lbl_costo = QLabel("Costo directo (S/ por m): (sin calcular)")
        self.lbl_costo.setObjectName("resultado_valor")
        v.addWidget(self.lbl_costo)
        self.lbl_origen_precios = QLabel("")
        self.lbl_origen_precios.setWordWrap(True)
        self.lbl_origen_precios.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        v.addWidget(self.lbl_origen_precios)
        self.lbl_cumple = QLabel("Cumple restricciones: (sin calcular)")
        v.addWidget(self.lbl_cumple)
        self.lbl_tiempo = QLabel("Tiempo de cómputo: (sin calcular)")
        v.addWidget(self.lbl_tiempo)
        self.lbl_betas = QLabel("β (confiabilidad): (sin calcular)")
        self.lbl_betas.setWordWrap(True)
        v.addWidget(self.lbl_betas)
        v.addStretch(1)
        return grupo

    def _build_dc_ratios(self) -> QWidget:
        grupo = QGroupBox("Razones demanda/capacidad (AASHTO LRFD)")
        self.grupo_dc = grupo
        v = QVBoxLayout(grupo)

        self.lbl_dc_datos_incompletos = QLabel("")
        self.lbl_dc_datos_incompletos.setWordWrap(True)
        self.lbl_dc_datos_incompletos.setObjectName("danger_text")
        self.lbl_dc_datos_incompletos.setVisible(False)
        v.addWidget(self.lbl_dc_datos_incompletos)

        self.tabla_dc = QTableWidget(0, 2)
        self.tabla_dc.setHorizontalHeaderLabels(["Verificación (combinación AASHTO: modo de falla)", "DC"])
        self.tabla_dc.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla_dc.setMinimumHeight(280)
        self.tabla_dc.verticalHeader().setVisible(False)
        self.tabla_dc.setWordWrap(True)
        v.addWidget(self.tabla_dc)
        self.lbl_dc_max = QLabel("DC máximo: (sin calcular)")
        self.lbl_dc_max.setObjectName("advertencia")
        v.addWidget(self.lbl_dc_max)
        # Leyenda de colores: en un diseño
        # de costo mínimo es normal que salgan valores cerca de 1.00; el
        # naranja NO significa que falle.
        self.lbl_leyenda_dc = QLabel(
            f"<span style='color:{UI_COLORS['success']}'><b>■ Verde:</b></span> cumple con holgura (D/C ≤ 0.90) · "
            f"<span style='color:{UI_COLORS['warning']}'><b>■ Naranja:</b></span> cumple, pero cerca del límite "
            f"(0.90 &lt; D/C ≤ 1.00), es normal en un diseño de costo mínimo · "
            f"<span style='color:{UI_COLORS['danger']}'><b>■ Rojo:</b></span> no cumple (D/C &gt; 1.00)"
        )
        self.lbl_leyenda_dc.setTextFormat(Qt.RichText)
        self.lbl_leyenda_dc.setWordWrap(True)
        v.addWidget(self.lbl_leyenda_dc)
        return grupo

    def _build_dimensiones(self) -> QWidget:
        grupo = QGroupBox("Dimensiones óptimas encontradas")
        v = QVBoxLayout(grupo)
        self.tabla_dim = QTableWidget(0, 2)
        self.tabla_dim.setHorizontalHeaderLabels(["Variable", "Valor"])
        self.tabla_dim.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla_dim.verticalHeader().setVisible(False)
        self.tabla_dim.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(self.tabla_dim)
        self._ajustar_alto_dim(10)
        return grupo

    def _ajustar_alto_dim(self, filas: int) -> None:
        """Todas las filas visibles, sin scroll."""
        t = self.tabla_dim
        alto_filas = sum(t.rowHeight(i) for i in range(t.rowCount())) if t.rowCount() else (
            t.verticalHeader().defaultSectionSize() * max(filas, 1))
        alto = t.horizontalHeader().sizeHint().height() + alto_filas + 2 * t.frameWidth() + 8
        t.setFixedHeight(max(alto, 120))

    def _build_historial(self) -> QWidget:
        grupo = QGroupBox("Convergencia (mejor costo por ronda)")
        v = QVBoxLayout(grupo)
        self.grafica = GraficaConvergencia()
        v.addWidget(self.grafica)
        self.txt_historial = QTextEdit()
        self.txt_historial.setReadOnly(True)
        self.txt_historial.setMaximumHeight(110)
        v.addWidget(self.txt_historial)
        return grupo

    # ============================================================
    # API publica (llamada por main_window al recibir la senal de
    # pantalla_entrada.solicitar_optimizacion)
    # ============================================================
    def ocupada(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def fijar_tiempo_final_estimado(self, seg: float) -> None:
        """Segundos estimados del Monte Carlo final (lo calcula el Paso 3)."""
        self._t_final_estimado = max(float(seg or 0.0), 0.0)

    def iniciar_secuencia(self, caso, corridas: list) -> None:
        """Comparación de los tres algoritmos:
        corridas = [(algoritmo, pop, iteraciones), ...], en secuencia, con los
        mismos datos. Al final muestra como recomendado el MÁS BARATO QUE CUMPLE."""
        if self.ocupada() or not corridas:
            return
        self._cola = list(corridas)
        self._resultados_seq = []
        self._n_seq = len(corridas)
        self._siguiente_de_cola(caso)

    def _siguiente_de_cola(self, caso) -> None:
        alg, pop, its = self._cola.pop(0)
        k = self._n_seq - len(self._cola)
        self.progreso_global.emit(int(100 * (k - 1) / self._n_seq),
                                  f"Corriendo {alg.upper()} ({k} de {self._n_seq})…")
        self.iniciar(alg, caso, pop=pop, iteraciones=its, _en_secuencia=True)

    def iniciar(self, algoritmo: str, caso, pop=None, iteraciones=None, seed=None, _en_secuencia=False) -> None:
        if self._worker is not None and self._worker.isRunning():
            return  # ya hay una corrida en curso; no se encolan varias
        if not _en_secuencia:
            self._cola, self._resultados_seq, self._n_seq = [], [], 0

        self._ultimo_caso = caso
        self.barra.setValue(0)
        self.barra.setFormat("%p %")
        self._t_inicio = time.time()
        self._ultimo_it = (0, iteraciones or 0)
        self._continua = False
        self._timer.start()
        self.lbl_costo_rec.setText("")
        self.lbl_recomendado.setMinimumHeight(0)
        self.lbl_recomendado.setText(f"Calculando con {algoritmo.upper()}… el diseño recomendado aparecerá aquí "
                                     "al terminar.")
        self.btn_ver_dibujo.setEnabled(False)
        self.btn_memoria.setEnabled(False)
        self.lbl_estado.setText(f"Corriendo {algoritmo.upper()} para \"{caso.nombre}\"...")
        self.lbl_detalle_progreso.setText("")
        self.lbl_costo.setText("Costo directo (S/ por m): (sin calcular)")
        self.lbl_cumple.setText("Cumple restricciones: (sin calcular)")
        self.lbl_tiempo.setText("Tiempo de cómputo: (sin calcular)")
        self.lbl_betas.setText("β (confiabilidad): (sin calcular)")
        self.lbl_algoritmo.setText(f"Algoritmo: {algoritmo.upper()}")
        self.tabla_dc.setRowCount(0)
        self.tabla_dim.setRowCount(0)
        self.txt_historial.clear()
        self.grafica.fijar([])
        self.btn_cancelar.setEnabled(True)

        self._worker = _OptimizacionWorker(algoritmo, caso, pop, iteraciones, parent=self, seed=seed)
        self._worker.progreso.connect(self._on_progreso)
        self._worker.terminado.connect(self._on_terminado)
        self._worker.fallo.connect(self._on_fallo)
        self._worker.finished.connect(self._on_hilo_finalizado)
        self._worker.start()

    def _cancelar(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            # QThread no tiene cancelacion cooperativa aqui (ga()/pso()/gwo()
            # son un bucle cerrado sin hook de cancelacion, ver orquestador.py);
            # terminate() es un ultimo recurso, documentado como tal.
            self._worker.terminate()
            self._timer.stop()
            self._cola = []
            self.lbl_estado.setText("Optimización cancelada por el usuario (forzado).")
            self.btn_cancelar.setEnabled(False)
            if self._n_seq:
                self.progreso_global.emit(0, "Comparación cancelada.")
                self._n_seq = 0

    # ---------- slots ----------
    def _tic(self) -> None:
        """Cada segundo: tiempo transcurrido y restante estimado en la barra."""
        if self._t_inicio is None:
            return
        trans = time.time() - self._t_inicio
        it, total = self._ultimo_it
        txt = f"%p %  ·  transcurrido {texto_duracion(trans)}"
        if total and it >= total:
            txt += "  ·  verificación final y confiabilidad…"
        elif it > 0 and total:
            rest = trans / it * max(total - it, 0) + self._t_final_estimado
            txt += f"  ·  restante ~{texto_duracion(rest)}" + ("" if self._continua else " (o menos, si deja de mejorar)")
        self.barra.setFormat(txt)
        if self._n_seq:
            k = self._n_seq - len(self._cola)
            frac = (it / total) if total else 0.0
            self.progreso_global.emit(int(100 * ((k - 1) + frac) / self._n_seq),
                                      f"Algoritmo {k} de {self._n_seq} · ronda {it} de {total} · "
                                      f"transcurrido {texto_duracion(trans)}")

    def _on_progreso(self, it: int, total: int, info: dict) -> None:
        if total:
            self.barra.setRange(0, total)
            self.barra.setValue(it)
        self._ultimo_it = (it, total)
        costo = info.get("costo")
        viol = info.get("violacion")
        factible = info.get("factible")
        if info.get("reintento"):
            self._continua = True
            self._t_inicio_reintento = time.time()
            self.lbl_detalle_progreso.setText(
                f"No se encontró un diseño que cumpla con la primera población inicial: probando otra "
                f"(intento {info['reintento'] + 1} de {info['total_reintentos'] + 1})…")
            return
        if info.get("reparacion"):
            self._continua = True
            self.lbl_detalle_progreso.setText(
                "La búsqueda terminó cerca de cumplir las dos normas: se prueba una reparación local del mejor "
                "diseño (mismas verificaciones, sin relajar ninguna)…")
            return
        if info.get("segunda_via"):
            self._continua = True
            self.lbl_detalle_progreso.setText(
                f"La búsqueda con las dos normas a la vez no llegó a cumplir: ahora se optimiza con "
                f"{info['segunda_via']} (la que gobierna) y se comprueba su diseño con las dos normas…")
            return
        if info.get("continua"):
            self._continua = True
            self.lbl_detalle_progreso.setText(
                f"Ronda {it}/{total}: el GA dejó de mejorar sin ningún diseño que cumpla; sigue buscando hasta la "
                f"ronda {total} (no se detiene mientras no haya un diseño que cumpla)…")
            return
        if factible and costo is not None:
            self.lbl_detalle_progreso.setText(
                f"Ronda {it}/{total}: mejor diseño que cumple hasta ahora: S/ {costo:,.2f} por m "
                f"({info.get('evaluaciones', '?')} diseños evaluados).")
        else:
            self.lbl_detalle_progreso.setText(
                f"Ronda {it}/{total}: {MSJ_BUSCANDO} Al mejor le falta {rd.falta_pct(viol):.2f} %.")
        self._tic()

    def _on_terminado(self, resultado: dict) -> None:
        self._timer.stop()
        self.barra.setValue(self.barra.maximum())
        self.barra.setFormat(f"100 %  ·  terminado en {texto_duracion(resultado.get('tiempo_s', 0))}")
        if self._n_seq:
            self._resultados_seq.append(resultado)
            # cada corrida se registra (Comparación, Confiabilidad, PDF...)
            self._mostrar_resultado(resultado)
            if self._cola:
                caso = self._ultimo_caso
                QTimer.singleShot(200, lambda: self._siguiente_de_cola(caso))
                return
            mejor = elegir_mejor(self._resultados_seq)
            n = self._n_seq
            self._n_seq = 0
            self._mostrar_resultado(mejor, origen=(
                f"el más barato que cumple de los {n} algoritmos: {mejor['algoritmo']}" if mejor.get("cumple")
                else f"ninguno de los {n} algoritmos encontró un diseño que cumpla"))
            self.progreso_global.emit(100, "Comparación terminada.")
            self.secuencia_terminada.emit(mejor)
            return
        self._mostrar_resultado(resultado)

    def _mostrar_resultado(self, resultado: dict, origen: str = "") -> None:
        self._ultimo_resultado = resultado
        self.lbl_estado.setText(
            f"{resultado['algoritmo']} finalizado para \"{resultado['caso_nombre']}\"."
            + ("" if resultado.get("cumple") else " " + (resultado.get("mensaje_sin_solucion") or rd.TEXTO_SIN_SOLUCION))
        )
        self.lbl_estado.setWordWrap(True)
        self.btn_cancelar.setEnabled(False)
        self._mostrar_recomendado(resultado, origen)
        self.lbl_detalle_progreso.setText(
            f"Terminado: {resultado.get('algoritmo', '')}, " + (
                f"diseño que cumple con costo directo S/ {resultado['costo']:,.2f} por m (después del "
                "refinamiento final)." if resultado.get("cumple") else rd.texto_falta(resultado.get("violacion")) + "."))
        normas_txt = ("MTC 2018 y AASHTO LRFD 2020 a la vez" if resultado.get("por_norma") else
                      (resultado.get("norma_texto") or "").replace("Norma: ", ""))
        if resultado.get("criterio") == "determinista":
            self.lbl_algoritmo.setText(
                f"Algoritmo: {resultado['algoritmo']} · criterio: cumplir LRFD ({normas_txt}); "
                "β se calcula e informa, no se exige")
        else:
            self.lbl_algoritmo.setText(
                f"Algoritmo: {resultado['algoritmo']} · criterio: LRFD ({normas_txt}) + confiabilidad "
                f"(β ≥ {resultado.get('beta_objetivo', 3.0):.1f})")
        self.lbl_algoritmo.setWordWrap(True)

        if resultado["cumple"]:
            try:
                from backend.orquestador import origen_precios
                origen = origen_precios((resultado.get("datos_usados") or {}).get("costos_unitarios"))
            except Exception:  # noqa: BLE001
                origen = ""
            self.lbl_costo.setText(f"Costo directo: S/ {resultado['costo']:,.2f} por m")
            self.lbl_costo.setToolTip(
                f"Costo directo (sin gastos generales, utilidad ni IGV), {origen}. Para un presupuesto "
                "actual, escriba arriba los precios unitarios de su propio presupuesto y vuelva a optimizar.")
            self.lbl_origen_precios.setText(f"Costo directo (sin gastos generales, utilidad ni IGV), {origen}.")
            self.lbl_cumple.setText("Cumple restricciones: SÍ"
                                    + (" · cumple ambas normas (MTC 2018 y AASHTO 2020)"
                                       if resultado.get("por_norma") else ""))
            self.lbl_cumple.setObjectName("ok")
        else:
            self.lbl_costo.setText("Costo directo: no hay diseño que cumpla")
            self.lbl_origen_precios.setText(resultado.get("mensaje_sin_solucion") or rd.TEXTO_SIN_SOLUCION)
            self.lbl_origen_precios.setWordWrap(True)
            if resultado.get("por_norma"):
                self.lbl_cumple.setText(f"Cumple restricciones: NO · {resultado.get('veredicto_normas', '')}")
            else:
                self.lbl_cumple.setText(f"Cumple restricciones: {rd.texto_falta(resultado['violacion'])}")
            self.lbl_cumple.setObjectName("danger_text")
        self.lbl_cumple.setWordWrap(True)
        self.lbl_cumple.setStyleSheet("")  # fuerza reaplicar el QSS por objectName

        self.lbl_tiempo.setText(f"Tiempo de cómputo: {texto_parametros(resultado)}")
        aj = resultado.get("ajuste_factibilidad") or {}
        cont = resultado.get("continuacion_sin_factible") or {}
        notas = []
        rs = resultado.get("reintentos_semilla") or {}
        if rs:
            notas.append(f"{rs['corridas']} corridas con semillas {rs['semillas']} (la primera no encontró un diseño "
                         "que cumpla); se muestra la mejor")
        if cont:
            notas.append(f"el GA dejó de mejorar en la ronda {cont.get('generacion_parada')} sin diseños que cumplan y "
                         f"siguió hasta la ronda {cont.get('generaciones_totales')}")
        if aj and resultado.get("segunda_via") and not aj.get("exito"):
            aj = None          # lo resolvió la reparación con las dos normas (nota de abajo)
        if aj:
            notas.append("ajuste final de factibilidad: " + (
                f"al mejor diseño le faltaba {rd.falta_pct(aj.get('viol_antes')):.3f} % para cumplir; subiendo B, D, "
                f"Lp o t_inf uno o dos pasos se obtuvo el más barato que cumple" if aj.get("exito") else
                "no se encontró una variante cercana que cumpla"))
        if resultado.get("segunda_via"):
            notas.append(resultado["segunda_via"]["texto"])
        if notas:
            self.lbl_tiempo.setText(self.lbl_tiempo.text() + " · " + "; ".join(notas))
        self.lbl_tiempo.setWordWrap(True)

        betas_sismo = resultado.get("betas_sismo")
        betas_estatico = resultado.get("betas_estatico")
        beta_obj = resultado.get("beta_objetivo")
        if resultado.get("por_norma"):
            #  β con cada norma (se calcula siempre; solo se exige si se marcó la casilla)
            from core import envolvente_normas as en
            partes = []
            for n in en.ORDEN:
                bs = (resultado["por_norma"].get(n) or {}).get("betas_sismo") or {}
                if bs:
                    partes.append(f"{en.NOMBRE_CORTO[n]}: " + ", ".join(
                        f"{k}={bs[k]:.2f}" for k in ("sli", "ecc", "bea", "ot", "sys") if k in bs))
            exige = (f"objetivo {beta_obj:.1f}, exigido" if resultado.get("criterio") == "confiabilidad"
                     else "informativo, no exigido")
            self.lbl_betas.setText(f"β con sismo ({exige}). " + " | ".join(partes) if partes
                                   else "β (confiabilidad): no calculado.")
        elif betas_sismo:
            texto = (f"β objetivo = {beta_obj:.2f}. Con sismo: " +
                     ", ".join(f"{k}={v:.3f}" for k, v in betas_sismo.items()))
            if any((d or {}).get("cota_superior") for d in (resultado.get("betas_sismo_detalle") or {}).values()):
                texto += " (en algún modo fallaron todas las muestras: ese β es una cota superior)"
            if betas_estatico:
                texto += " | Sin sismo: " + ", ".join(f"{k}={v:.3f}" for k, v in betas_estatico.items())
            self.lbl_betas.setText(texto)
        else:
            self.lbl_betas.setText("β (confiabilidad): no calculado (diseño infactible).")

        # DC ratios: mostrar el detalle completo (CON/SIN puente x modo x
        # DC_e/DC_desl/DC_q/DC_interfaz), igual que devuelve dc_ratios(), pero
        # con una descripcion humana en vez del codigo crudo (ver
        # etiqueta_dc_humana() arriba -- codigo tecnico entre corchetes).
        from ui import tabla_normas as tn
        # con dos normas la tabla D/C tiene tres columnas: se le da más ancho
        self._bloque_resultados.setStretch(1, 2 if resultado.get("por_norma") else 1)
        tn.preparar_tabla(self.tabla_dc, bool(resultado.get("por_norma")),
                          ["Verificación (combinación AASHTO: modo de falla)", "DC"])
        detalle = resultado.get("dc_detalle") or {}
        valores_lista = list(detalle.values())
        n_centinela = sum(1 for v in valores_lista if v >= DC_CENTINELA)
        # Umbral: la mitad o mas de las verificaciones en el valor centinela
        # (no exigimos el 100% -- en la practica, con cotas z_base/z_front en
        # 0, la mayoria mas no siempre la totalidad de las 32 filas sale en
        # 99.0, segun el diseno que encuentre el optimizador en esa corrida).
        datos_incompletos = bool(valores_lista) and n_centinela >= max(1, len(valores_lista) // 2)

        if datos_incompletos:
            self.lbl_dc_datos_incompletos.setText(
                f"⚠ Datos incompletos: {n_centinela} de {len(valores_lista)} "
                "verificaciones salieron en 99.000; ese es el valor centinela que el motor asigna cuando una razón "
                "demanda/capacidad no se puede calcular (división por una "
                "resistencia nula/negativa), típicamente porque las cotas del "
                "Paso 3 (z_base / z_front, nivel de terreno y de desplante de la "
                "zapata) se dejaron en 0: con ese valor, el nivel de agua de "
                "referencia del motor (NAME, ~3494 msnm en el caso ejemplo) "
                "implica una columna de agua irreal sobre el estribo. "
                "Complete las cotas reales del Paso 3 (o cargue \"Caso ejemplo\") "
                "antes de interpretar este resultado como un diseño real."
            )
            self.lbl_dc_datos_incompletos.setVisible(True)
        else:
            self.lbl_dc_datos_incompletos.setVisible(False)

        self.tabla_dc.setRowCount(len(detalle))
        for fila, (clave, valor) in enumerate(sorted(detalle.items(), key=lambda kv: -kv[1])):
            item_etiqueta = QTableWidgetItem(etiqueta_dc_humana(clave))
            item_etiqueta.setToolTip(clave)
            self.tabla_dc.setItem(fila, 0, item_etiqueta)
            es_centinela = valor >= DC_CENTINELA
            texto_valor = f"{valor:.3f}" + (" (sin datos)" if es_centinela else "")
            item_valor = QTableWidgetItem(texto_valor)
            if es_centinela:
                item_valor.setForeground(_color(UI_COLORS["text_secondary"]))
                item_valor.setToolTip(
                    "Valor centinela (99.0): la verificación no se pudo evaluar "
                    "razonablemente con los datos actuales (ver aviso arriba)."
                )
            elif valor > 1.0:
                item_valor.setForeground(_color(UI_COLORS["danger"]))
            elif valor > 0.9:
                item_valor.setForeground(_color(UI_COLORS["warning"]))
            else:
                item_valor.setForeground(_color(UI_COLORS["success"]))
            self.tabla_dc.setItem(fila, 1, item_valor)
        agregar_filas_no_aplica(self.tabla_dc, resultado.get("dc_no_aplica") or {})

        # Punto 5i: volteo como filas INFORMATIVAS al
        # final. motor_estribo.verificar() ya calcula DC_volteo = Mh/Mv, pero
        # dc_ratios() no lo usa como restriccion: el volteo se controla por
        # el indice de confiabilidad beta ("ot", pestaña Confiabilidad).
        # Desplante bajo la socavacion: restriccion del
        # optimizador, se muestra como fila propia.
        dsp = resultado.get("desplante")
        if dsp:
            base = self.tabla_dc.rowCount()
            self.tabla_dc.setRowCount(base + 1)
            it = QTableWidgetItem(
                "Profundidad de desplante bajo la socavación: margen mínimo 1.00 m (Manual de Puentes "
                "MTC 2018, Art. 1.2.4; AASHTO LRFD 2.6.4.4.2)")
            it.setToolTip(
                f"Nivel socavado = terreno al pie − socavación total ({dsp.get('socavacion_total', 0):.2f} m, "
                f"general + local) = {dsp.get('nivel_socavado', 0):.2f} msnm. Fondo de la cimentación "
                f"(zapata o ciclópeo) = {dsp.get('fondo_cimentacion', 0):.2f} msnm.")
            self.tabla_dc.setItem(base, 0, it)
            iv = QTableWidgetItem(f"{dsp['margen']:.2f} m: {'cumple' if dsp['cumple'] else 'NO cumple'}")
            iv.setForeground(_color(UI_COLORS["success"] if dsp["cumple"] else UI_COLORS["danger"]))
            self.tabla_dc.setItem(base, 1, iv)
        agregar_filas_extra(self.tabla_dc, resultado.get("filas_extra") or [])

        volteo = resultado.get("dc_volteo") or {}
        if volteo:
            base = self.tabla_dc.rowCount()
            self.tabla_dc.setRowCount(base + len(volteo))
            for i, (clave, valor) in enumerate(sorted(volteo.items(), key=lambda kv: -kv[1])):
                it_lbl = QTableWidgetItem(f"{etiqueta_dc_humana(clave)} ({NOTA_VOLTEO})")
                it_lbl.setToolTip(
                    "Fila informativa: el diseño NO se restringe por volteo con DC; el volteo "
                    "se controla por su índice de confiabilidad β (ver pestaña Confiabilidad)."
                )
                it_lbl.setForeground(_color(UI_COLORS["text_secondary"]))
                self.tabla_dc.setItem(base + i, 0, it_lbl)
                it_val = QTableWidgetItem(f"{valor:.3f} (info)")
                it_val.setForeground(_color(UI_COLORS["text_secondary"]))
                self.tabla_dc.setItem(base + i, 1, it_val)

        if resultado.get("norma") == "MTC2018":
            self.grupo_dc.setTitle("Razones demanda/capacidad (Manual de Puentes MTC 2018)")
        elif resultado.get("norma") == "AASHTO2020":
            self.grupo_dc.setTitle("Razones demanda/capacidad (AASHTO LRFD 2020)")
        etiqueta_max_cruda = resultado.get("dc_max_etiqueta", "")
        self.lbl_dc_max.setText(
            f"DC máximo = {resultado['dc_max']:.3f}  "
            f"({_etiqueta_max_humana(etiqueta_max_cruda)})"
            + ("  (ver aviso de datos incompletos arriba)" if datos_incompletos else "")
            + (f"  · {resultado['norma_texto']}" if resultado.get("norma_texto") else "")
        )
        if resultado.get("por_norma"):
            #  dos columnas, MTC 2018 y AASHTO 2020 (ui/tabla_normas.py)
            self.grupo_dc.setTitle("Razones demanda/capacidad con las dos normas: Manual de Puentes MTC 2018 y "
                                   "AASHTO LRFD 2020")
            tn.llenar(self.tabla_dc, resultado)
            self.lbl_dc_max.setTextFormat(Qt.RichText)
            self.lbl_dc_max.setText(tn.texto_veredicto_html(resultado))
        else:
            self.lbl_dc_max.setTextFormat(Qt.PlainText)
        self.lbl_dc_max.setWordWrap(True)

        # Mismos valores (redondeados a 0.05 m) que el recuadro "Diseño recomendado"
        dims = rd.dimensiones(resultado)
        self.tabla_dim.setRowCount(len(dims))
        for fila, (clave, _etq, valor) in enumerate(dims):
            etiqueta = ETIQUETAS_DIMENSIONES.get(clave, clave)
            self.tabla_dim.setItem(fila, 0, QTableWidgetItem(etiqueta))
            self.tabla_dim.setItem(fila, 1, QTableWidgetItem(
                f"{valor:.2f}" if valor is not None else "no requiere"))
        self._ajustar_alto_dim(len(dims))

        hist = resultado.get("historial") or []
        self.grafica.fijar(hist)
        lineas = lineas_historial(hist)
        paso = max(1, len(lineas) // 30)  # no saturar el cuadro de texto
        lineas = [t for i, t in enumerate(lineas) if i % paso == 0 or i == len(lineas) - 1]
        self.txt_historial.setPlainText("\n".join(lineas) if lineas else "(sin historial devuelto)")

        # ---- Notificar a la pestaña "Diagrama del estribo" (Paso 4) -----
        # Se emite siempre (incluso si no cumple o si salio en el valor
        # centinela) para que esa pestaña muestre el dibujo de la MEJOR
        # geometria encontrada en la corrida; el widget decide como
        # advertir si los datos vienen incompletos (igual texto que arriba).
        if self._ultimo_caso is not None:
            self.resultado_listo.emit(self._ultimo_caso, resultado)

    def _on_fallo(self, mensaje: str) -> None:
        self._timer.stop()
        self.barra.setFormat("%p %")
        self.lbl_estado.setText("ERROR durante la optimización (ver detalle abajo).")
        self.btn_cancelar.setEnabled(False)
        if self._n_seq:
            self._cola, self._n_seq = [], 0
            self.progreso_global.emit(0, "La comparación se detuvo por un error (ver pestaña Resultados).")
        self.txt_historial.setPlainText(mensaje)
        # Distingue un error de VALIDACION (mensaje corto, sin traceback --
        # ver _OptimizacionWorker.run()/core.validador.validar_parametros_optimizador)
        # de un fallo inesperado del motor: el primero se muestra como un
        # aviso claro en una ventana; el segundo deja el traceback completo
        # visible en el historial para diagnostico, sin bloquear con un popup.
        if "\n\n" not in mensaje and "Traceback" not in mensaje:
            QMessageBox.warning(self, "No se pudo ejecutar la optimización", mensaje)

    def _on_hilo_finalizado(self) -> None:
        self._worker = None


def elegir_mejor(resultados: list) -> dict:
    """El más barato que CUMPLE; si ninguno cumple, el que tiene menor violación."""
    ok = [r for r in resultados if r.get("cumple") and r.get("costo") is not None]
    if ok:
        return min(ok, key=lambda r: r["costo"])
    return min(resultados, key=lambda r: float(r.get("violacion", float("inf"))))


def _color(hex_str: str):
    from PyQt5.QtGui import QColor
    return QColor(hex_str)



def texto_no_aplica(info: dict) -> str:
    """Texto de una fila de capacidad portante que no aplica."""
    return f"no aplica: gobierna {info.get('motivo') or 'deslizamiento/excentricidad'}"


def agregar_filas_no_aplica(tabla, no_aplica: dict) -> None:
    """Filas de capacidad portante que NO aplican porque en esa combinación ya
    falla el deslizamiento o la excentricidad. El
    valor numérico calculado se deja en el tooltip, solo para trazabilidad."""
    for clave, info in sorted((no_aplica or {}).items()):
        base = tabla.rowCount()
        tabla.setRowCount(base + 1)
        it = QTableWidgetItem(etiqueta_dc_humana(clave))
        it.setToolTip(clave)
        iv = QTableWidgetItem(texto_no_aplica(info))
        val = float(info.get("valor", 0.0))
        if info.get("desl_no_representativo"):
            # 
            iv.setToolTip(
                "Suelo cohesivo: la regla de arcillas min(c·B', 0.5·V) (AASHTO 10.6.3.4) anula la resistencia "
                "cuando la resultante sale del límite de excentricidad (B' -> 0). Gobierna la excentricidad; "
                f"el deslizamiento no es representativo. Valor calculado (solo trazabilidad): {val:.3f}.")
        else:
            iv.setToolTip(
                "La fórmula de capacidad portante con carga inclinada (AASHTO 10.6.3.1.2a) presupone una base que no "
                "desliza y una resultante dentro del núcleo (11.6.3.3). En esta combinación ya falla "
                f"{info.get('motivo', '')}, que es la verificación que gobierna. Valor calculado (solo trazabilidad): "
                + ("q_n ≈ 0, no calculable" if info.get("qn_nulo") else f"{val:.3f}") + ".")
        iv.setForeground(_color(UI_COLORS["text_secondary"]))
        tabla.setItem(base, 0, it)
        tabla.setItem(base, 1, iv)


def agregar_filas_extra(tabla, filas) -> None:
    """Filas de la auditoria normativa: cortante por seccion,
    asiento N y etapa constructiva con sismo (informativa). Mismos colores."""
    for clave, etiqueta, valor, informativa in filas:
        base = tabla.rowCount()
        tabla.setRowCount(base + 1)
        it = QTableWidgetItem(etiqueta)
        it.setToolTip(clave)
        iv = QTableWidgetItem(f"{valor:.3f}" + (" (info)" if informativa else ""))
        if informativa:
            it.setForeground(_color(UI_COLORS["text_secondary"]))
            iv.setForeground(_color(UI_COLORS["text_secondary"]))
        elif valor > 1.0:
            iv.setForeground(_color(UI_COLORS["danger"]))
        elif valor > 0.9:
            iv.setForeground(_color(UI_COLORS["warning"]))
        else:
            iv.setForeground(_color(UI_COLORS["success"]))
        tabla.setItem(base, 0, it)
        tabla.setItem(base, 1, iv)

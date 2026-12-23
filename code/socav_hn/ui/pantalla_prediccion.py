# -*- coding: utf-8 -*-
"""
ui/pantalla_prediccion.py
Pantalla 1/7 de SOCAV-PERÚ: prediccion de la socavacion local (ds/h) con
XGBoost + PSO. Es el ex-MainWindow
(QMainWindow convertido a QWidget (sin header/menu/status bar propios -- esos ahora son
de la ventana unica de SOCAV-PERÚ, ui/main_window.py) para que encaje como la
primera pantalla del QStackedWidget, igual que las 6 pantallas que ya tenia
el Modulo B (entrada/optimizacion/confiabilidad/comparacion/diagrama/pdf).

INTEGRACION CLAVE: al presionar
"Predecir ds/h" se emite la senal `prediccion_lista(float, object, float, str)`
-- (ds_h, ds_abs_m_o_None, h_m_o_0.0, lado_estribo_evaluado_o_"") -- que
ui/main_window.py conecta a
PantallaEntrada.establecer_socavacion_predicha() para poblar AUTOMATICAMENTE
el campo `scour` (socavacion de diseno, en metros) de la Pantalla 2, sin que
el usuario tenga que copiarlo a mano. El campo sigue siendo editable: esto
solo prellena un valor de partida.

Nota de unidades: `scour` en core.caso.CasoDiseno es una profundidad en
METROS. El modelo de este modulo predice ds/h (adimensional).

 esta ventana pide SOLO las 5 variables del
modelo (mas puente y estribo, que no son de calculo). El tirante h ya no se
ingresa aqui: la senal se emite con ds_abs_m = None y h = 0.0, y el Paso 3
(PantallaEntrada.establecer_socavacion_relativa) convierte ds/h a metros con
su campo "Tirante de agua en el estribo h" (ds = h * ds/h, redondeado hacia
arriba a 0.05 m). El resultado vuelve aqui con mostrar_conversion(). K1 y
theta de la referencia de Froehlich son valores fijos (K1 = 1.00, theta = 90).
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from config import UI_COLORS
from config_socavacion import (
    METODOS_CALCULO, N_FILAS_ENTRENAMIENTO, N_PUENTES, R2_DESV_ESTANDAR,
    R2_PROMEDIO, RANGOS,
)
from core_socavacion import citas_normativas, dataset_info
from core_socavacion.predictor import ModeloNoDisponibleError, PredictorSocavacion
from ui.diagrama_socavacion import DiagramaSocavacion
from ui.dialogo_html import DialogoHTML
from ui.spin_decimal import SpinDecimal


# Valores por defecto del Paso 2: caso de ejemplo SINTETICO, estribo derecho (ilustrativo; reemplazar
# por los datos hidraulicos del sitio). Ejemplo: V y h dan Fr = V/sqrt(g h); L = 1.20 m y h = 0.80 m
# dan L/h = 1.50.
DEFAULTS_EJEMPLO_DER = dict(Fr=0.25, L_h=1.50, d50_h=0.0005, cohesivo=0,
                             metodo="Froehlich")
#  el tirante h (ejemplo DER 0.80 m) ya no
# se ingresa en el Paso 2 -- su valor por defecto vive ahora en el campo
# "Tirante de agua en el estribo" del Paso 3 (ui/pantalla_entrada.py,
# TIRANTE_SOCAVACION_DEFECTO). K1 = 1.00 y theta = 90 grados ya no son
# editables: son valores fijos (core_socavacion/dominio_validez.py).

# Colores de categoria del programa (core/valores_defecto.COLOR_CATEGORIA):
# celeste = dato del sitio. El valor adoptado se resalta con el azul brillante
# de la paleta; si los datos estan fuera del dominio, con el naranja de aviso.
COLOR_SITIO = "#29B6F6"


class PantallaPrediccion(QWidget):
    """Flujo: completar formulario -> Predecir -> leer ds/h, diagrama y
    reporte -> el valor pasa automaticamente a la Pantalla 2 (estribo) ->
    opcionalmente exportar PDF de esta prediccion."""

    # (ds_h, ds_abs_m o None, h_m usado o 0.0, lado_estribo evaluado o "")
    prediccion_lista = pyqtSignal(float, object, float, str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.predictor = PredictorSocavacion()
        self._modelo_ok = False
        self._ultimo_resultado = None
        self._ultimas_entradas: dict | None = None

        self._init_ui()
        self._conectar_invalidacion()
        self._verificar_modelo()

    def _conectar_invalidacion(self) -> None:
        """Correccion  (prueba de robustez): si el usuario cambiaba
        Fr, L/h, d50/h, h, suelo, metodo, puente o estribo DESPUES de predecir
        y sin volver a presionar "Predecir ds/h", el boton "Exportar reporte
        PDF" seguia activo y exportaba la prediccion ANTERIOR (con los datos
        viejos), aunque el formulario ya mostrara otros valores. Ahora un
        cambio en cualquier entrada marca el resultado como desactualizado y
        desactiva el PDF hasta volver a predecir."""
        for spin in (self.spin_fr, self.spin_lh, self.spin_d50h):
            spin.valueChanged.connect(self._marcar_desactualizado)
        for combo in (self.combo_suelo, self.combo_metodo, self.combo_estribo):
            combo.currentIndexChanged.connect(self._marcar_desactualizado)
        self.txt_puente.textEdited.connect(self._marcar_desactualizado)

    def _marcar_desactualizado(self, *_args) -> None:
        if self._ultimo_resultado is None or not self.btn_export_pdf.isEnabled():
            return
        self.btn_export_pdf.setEnabled(False)
        self.btn_export_pdf.setToolTip(
            "Los datos cambiaron después de la última predicción: presione "
            "\"Predecir ds/h\" de nuevo para poder exportar el PDF."
        )
        self.lbl_envio_estribo.setText(
            "⚠ Cambió los datos de entrada después de predecir: el resultado mostrado "
            "corresponde a los valores ANTERIORES y no se reenvió al Paso 3. "
            "Presione \"Predecir ds/h\" de nuevo."
        )

    # ============================================================
    # Construccion de la UI
    # ============================================================

    def _init_ui(self) -> None:
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(4, 4, 4, 4)
        layout_principal.setSpacing(6)

        layout_principal.addWidget(self._build_toolbar())

        bloque_central = QWidget()
        hbox = QHBoxLayout(bloque_central)
        hbox.setContentsMargins(0, 0, 0, 0)
        hbox.setSpacing(6)
        # stretch del panel principal subido de 3 a 5 y ancho fijo del panel
        # de reporte lateral reducido de 320 a 280px (correccion 
        # criterio de diseno tras revisar una captura real: "tenemos mucho
        # espacio para poder aprovechar en el primer interfaz, lo mismo pasa
        # para la segunda interfaz") -- asi el diagrama rio-estribo-
        # socavacion (que vive dentro del panel principal) gana mas ancho
        # horizontal disponible sin perder la columna de reporte/normativa.
        #  al agrandar el resultado ds el
        # esquema quedaba cortado abajo (no se veia el hoyo ni la zapata). El
        # panel principal va ahora dentro de un QScrollArea con barra vertical
        # visible, y el esquema conserva su alto minimo (ver abajo), asi se ve
        # entero a cualquier tamaño de ventana.
        scroll_principal = QScrollArea()
        scroll_principal.setWidgetResizable(True)
        scroll_principal.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        scroll_principal.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_principal.setFrameShape(QFrame.NoFrame)
        scroll_principal.setWidget(self._build_panel_principal())
        hbox.addWidget(scroll_principal, stretch=5)
        hbox.addWidget(self._build_panel_reporte())
        layout_principal.addWidget(bloque_central, stretch=1)

        layout_principal.addWidget(self._build_bottom_action_bar())

    # ---------- Toolbar ----------

    def _build_toolbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("toolbar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 6, 8, 6)

        self.btn_datos = QPushButton("Disponibilidad de datos")
        self.btn_datos.setObjectName("info")
        self.btn_datos.setToolTip("Rango de las variables en el dataset de entrenamiento (metadatos del modelo cargado)")
        self.btn_datos.clicked.connect(self._mostrar_disponibilidad_datos)

        self.btn_normativa = QPushButton("Citas normativas")
        self.btn_normativa.setObjectName("info")
        self.btn_normativa.setToolTip("Manual de Puentes MTC 2018: topografía, muestreo del lecho, métodos")
        self.btn_normativa.clicked.connect(self._mostrar_citas_normativas)

        self.btn_predecir = QPushButton("Predecir ds/h")
        self.btn_predecir.setObjectName("success")
        self.btn_predecir.clicked.connect(self._predecir)

        self.btn_limpiar = QPushButton("Limpiar")
        self.btn_limpiar.setObjectName("danger")
        self.btn_limpiar.clicked.connect(self._limpiar)

        for b in (self.btn_datos, self.btn_normativa, self.btn_predecir, self.btn_limpiar):
            layout.addWidget(b)

        layout.addStretch(1)
        return bar

    # ---------- Panel principal ----------

    def _build_panel_principal(self) -> QWidget:
        grupo = QGroupBox("Predicción / Diagrama (Paso 2: Socavación)")
        grupo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout = QVBoxLayout(grupo)
        layout.setContentsMargins(8, 14, 8, 8)
        layout.setSpacing(8)

        layout.addWidget(self._build_formulario())

        contenedor = QFrame()
        contenedor.setObjectName("resultado_container")
        cl = QHBoxLayout(contenedor)
        cl.setContentsMargins(14, 10, 14, 10)
        cl.setSpacing(16)

        bloque_valor = QVBoxLayout()
        self.lbl_identificacion = QLabel("")
        self.lbl_identificacion.setObjectName("section_title")
        self.lbl_identificacion.setAlignment(Qt.AlignCenter)
        self.lbl_identificacion.setVisible(False)
        bloque_valor.addWidget(self.lbl_identificacion)
        #  el Paso 2 ya no pide el tirante,
        # asi que el RESULTADO PRINCIPAL es la socavacion relativa ds/h (en
        # grande). ds en metros se calcula en el Paso 3 con el tirante del
        # puente y se muestra debajo cuando llega de alli.
        lbl_tit_ds = QLabel("SOCAVACIÓN LOCAL RELATIVA ADOPTADA (ds/h = socavación ÷ tirante)")
        lbl_tit_ds.setAlignment(Qt.AlignCenter)
        lbl_tit_ds.setStyleSheet("font-weight: bold; font-size: 13pt;")
        bloque_valor.addWidget(lbl_tit_ds)
        self.lbl_ds_h = QLabel("ds/h = (sin calcular)")
        self.lbl_ds_h.setObjectName("resultado_valor")
        self.lbl_ds_h.setAlignment(Qt.AlignCenter)
        self.lbl_ds_h.setStyleSheet("font-size: 30pt; font-weight: bold;")
        bloque_valor.addWidget(self.lbl_ds_h)
        bloque_valor.addWidget(QLabel("En metros, con el tirante h del Paso 3 (ds = h × ds/h, redondeado "
                                      "hacia arriba a 0.05 m):"))
        self.lbl_ds_abs = QLabel("ds = (sin calcular)")
        self.lbl_ds_abs.setObjectName("metricas")
        self.lbl_ds_abs.setAlignment(Qt.AlignCenter)
        self.lbl_ds_abs.setWordWrap(True)
        bloque_valor.addWidget(self.lbl_ds_abs)
        cl.addLayout(bloque_valor, stretch=1)

        layout.addWidget(contenedor)

        #  regla de dominio de validez. Se muestran SIEMPRE los dos
        # valores (modelo y Froehlich), el adoptado resaltado, y el estado de
        # cada variable respecto al rango con que se validó el modelo.
        self.lbl_comparacion = QLabel("")
        self.lbl_comparacion.setTextFormat(Qt.RichText)
        self.lbl_comparacion.setWordWrap(True)
        self.lbl_comparacion.setVisible(False)
        layout.addWidget(self.lbl_comparacion)
        self.lbl_dominio = QLabel("")
        self.lbl_dominio.setTextFormat(Qt.RichText)
        self.lbl_dominio.setWordWrap(True)
        self.lbl_dominio.setVisible(False)
        layout.addWidget(self.lbl_dominio)

        # Nota: el texto largo de este
        # aviso (antes siempre visible, explicando la integracion con el
        # Paso 3) se acorto -- la version larga quedo en el tooltip y en el
        # menu Ayuda -> "Paso 2: Socavación". El ✔/⚠ dinamico que confirma
        # si el valor SI se envio al Paso 3 (abajo, en _predecir/_limpiar)
        # SI se mantiene visible: es informacion funcional del resultado,
        # no una nota generica.
        self.lbl_envio_estribo = QLabel("Aún no se predijo (ver Ayuda → Paso 2 para el detalle del envío al Paso 3).")
        self.lbl_envio_estribo.setObjectName("advertencia")
        self.lbl_envio_estribo.setWordWrap(True)
        self.lbl_envio_estribo.setToolTip(
            "Al predecir, el ds/h adoptado pasa automáticamente al Paso 3 (Diseño del estribo), "
            "que lo convierte a metros con su campo \"Tirante de agua en el estribo h\" y llena "
            "\"Socavación local\". Allí se suma a la socavación general para obtener la total."
        )
        layout.addWidget(self.lbl_envio_estribo)

        lbl_diagrama = QLabel("Esquema río · estribo · socavación:")
        lbl_diagrama.setObjectName("section_title")
        layout.addWidget(lbl_diagrama)
        self.diagrama = DiagramaSocavacion()
        # stretch=4 (antes 2), y ahora 8 -- correccion  en dos
        # rondas, criterio de diseno: primero "el diagrama se ve muy pequeno,
        # especialmente cuando hay otros controles arriba (formulario de
        # variables de entrada)"; despues, de nuevo en esta sesion, "sigue
        # quedando espacio vertical vacio sin usar en el panel". Junto con
        # el alto minimo del propio widget subido a 640px (ver
        # ui/diagrama_socavacion.py), un stretch mucho mayor que el resto de
        # widgets de este QVBoxLayout (que tienen alto natural fijo: 0
        # implicito) hace que el diagrama absorba casi toda la porcion
        # extra de espacio vertical sobrante del panel principal.
        self.diagrama.setMinimumHeight(max(self.diagrama.minimumHeight(), 640))
        layout.addWidget(self.diagrama, stretch=8)

        return grupo

    def _build_formulario(self) -> QWidget:
        grupo = QGroupBox("Variables de entrada (Socavación)")
        grid = QGridLayout(grupo)
        grid.setContentsMargins(10, 18, 10, 10)
        grid.setSpacing(8)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        grid.addWidget(QLabel("Nombre del proyecto / puente:"), 0, 0)
        self.txt_puente = QLineEdit()
        self.txt_puente.setPlaceholderText("Se copia del Paso 1 (Ej. Puente de ejemplo)")
        self.txt_puente.setToolTip(
            "Mismo nombre del Paso 1 \"Proyecto\": al escribirlo allí se copia "
            "aquí y en el Paso 3. Puede editarlo; se usa en el reporte PDF."
        )
        grid.addWidget(self.txt_puente, 0, 1)

        grid.addWidget(QLabel("Estribo evaluado:"), 0, 2)
        self.combo_estribo = QComboBox()
        self.combo_estribo.addItem("(sin especificar)", "")
        self.combo_estribo.addItem("Izquierdo", "Izquierdo")
        self.combo_estribo.addItem("Derecho", "Derecho")
        self.combo_estribo.setToolTip(
            "Está sincronizado con \"Estribo que se está diseñando\" del Paso 3: "
            "al cambiarlo aquí cambia allá, y viceversa."
        )
        grid.addWidget(self.combo_estribo, 0, 3)

        # Negrita en las 5 etiquetas de las variables de entrada del modelo
        # (criterio de diseno,  revision de capturas en vivo del
        # Paso 2): mismo criterio que Geometria/Suelo/Relleno en el Paso 3
        # (ui/pantalla_entrada.py::_campos_grid, negrita=True) -- solo
        # font().setBold(True), sin tocar tamano ni color.
        def _lbl_bold(texto: str) -> QLabel:
            lbl = QLabel(texto)
            f = lbl.font()
            f.setBold(True)
            lbl.setFont(f)
            # setWordWrap(True) (correccion  mismo motivo que
            # `lbl_tirante` abajo): estas etiquetas largas en una sola linea
            # disparaban el ancho minimo de toda la grilla -- y, con el
            # QScrollArea nuevo del punto 2, ese ancho disparatado se le
            # imponia literalmente al diagrama de abajo.
            lbl.setWordWrap(True)
            return lbl

        grid.addWidget(_lbl_bold("1. Fr: Número de Froude del flujo en el estribo (Fr = V / √(g·h)):"), 1, 0)
        self.spin_fr = SpinDecimal()
        self.spin_fr.setDecimals(4)
        self.spin_fr.setRange(0.0, RANGOS["Fr"]["max"])
        self.spin_fr.setSingleStep(0.01)
        self.spin_fr.setValue(DEFAULTS_EJEMPLO_DER["Fr"])
        grid.addWidget(self.spin_fr, 1, 1)

        grid.addWidget(_lbl_bold("2. L/h: longitud del estribo que se opone al flujo (L, medida perpendicular "
                                 "a la corriente) dividida entre el tirante h:"), 1, 2)
        self.spin_lh = SpinDecimal()
        self.spin_lh.setDecimals(3)
        self.spin_lh.setRange(0.0, RANGOS["L_h"]["max"])
        self.spin_lh.setSingleStep(0.5)
        self.spin_lh.setValue(DEFAULTS_EJEMPLO_DER["L_h"])
        self.spin_lh.setToolTip(
            "L = longitud del estribo y de su terraplén de acceso que se mete en el cauce y "
            "bloquea el paso del agua, proyectada perpendicular a la corriente (L' del Manual "
            "HHD 2011, p. 149). NO es el ancho del cauce ni la luz del puente.\n"
            "Ejemplo: L = 1.20 m y h = 0.80 m → L/h = 1.50.\n"
            "El mismo L/h se usa en el modelo y en la ecuación de Froehlich.\n"
            "Nota: en los expedientes calculados con Artamonov se usó como L el ancho del "
            "cauce; si elige ese método, el resultado del modelo es menos seguro y conviene "
            "compararlo con Froehlich."
        )
        grid.addWidget(self.spin_lh, 1, 3)

        grid.addWidget(_lbl_bold("3. d50/h: Relación entre el diámetro medio del grano del lecho y el tirante de agua:"), 2, 0)
        self.spin_d50h = SpinDecimal()
        self.spin_d50h.setDecimals(6)
        self.spin_d50h.setRange(0.0, RANGOS["d50_h"]["max"])
        self.spin_d50h.setSingleStep(0.0001)
        self.spin_d50h.setValue(DEFAULTS_EJEMPLO_DER["d50_h"])
        grid.addWidget(self.spin_d50h, 2, 1)

        grid.addWidget(_lbl_bold("4. Tipo de suelo del lecho del cauce:"), 2, 2)
        self.combo_suelo = QComboBox()
        self.combo_suelo.addItem("Granular (0)", 0)
        self.combo_suelo.addItem("Cohesivo (1)", 1)
        grid.addWidget(self.combo_suelo, 2, 3)

        grid.addWidget(_lbl_bold("5. Método de cálculo de socavación usado en el expediente técnico:"), 3, 0)
        self.combo_metodo = QComboBox()
        for m in METODOS_CALCULO:
            self.combo_metodo.addItem(m, m)
        self.combo_metodo.setCurrentIndex(max(0, self.combo_metodo.findData(DEFAULTS_EJEMPLO_DER["metodo"])))
        grid.addWidget(self.combo_metodo, 3, 1)

        #  la ventana pide SOLO las 5
        # variables del modelo. El tirante h, K1 y theta ya no se ingresan
        # aqui: h se toma del Paso 3 (campo "Tirante de agua en el estribo")
        # para expresar ds en metros, y K1/theta son valores fijos del
        # programa (core_socavacion/dominio_validez.py, K1_FIJO/THETA_FIJO).
        from core_socavacion.dominio_validez import FORMA_FIJA, K1_FIJO, THETA_FIJO, k_theta
        lbl_fijos = QLabel(
            "<b>Valores fijos del programa (no se ingresan):</b> referencia de Froehlich con "
            f"K1 = {K1_FIJO:.2f} ({FORMA_FIJA.lower()}) y θ = {THETA_FIJO:.0f}° (estribo perpendicular "
            f"a la corriente, K2 = {k_theta(THETA_FIJO):.2f}). El tirante h no se pide aquí: "
            "el resultado es la socavación relativa ds/h y se convierte a metros en el Paso 3 "
            "con el tirante del puente (ds = h × ds/h)."
        )
        lbl_fijos.setTextFormat(Qt.RichText)
        lbl_fijos.setWordWrap(True)
        lbl_fijos.setToolTip(
            "K1 = 1.00 es el mayor coeficiente de forma de la Tabla 27 del Manual HHD MTC 2011 (p. 149) "
            "y da la referencia de Froehlich más conservadora; θ = 90° (K2 = 1, Ec. 93) es el estribo "
            "perpendicular a la corriente, el caso usual. Solo influyen en el valor adoptado cuando los "
            "datos salen del rango de entrenamiento (se adopta el mayor entre el modelo y Froehlich)."
        )
        grid.addWidget(lbl_fijos, 3, 2, 1, 2)

        # celeste = dato del sitio (mismo criterio de colores que el Paso 3)
        for w in (self.spin_fr, self.spin_lh, self.spin_d50h):
            w.setStyleSheet(f"QDoubleSpinBox {{ border: 2px solid {COLOR_SITIO}; background-color: #0B2A3A; }}")
        for w in (self.combo_suelo,):
            w.setStyleSheet(f"QComboBox {{ border: 2px solid {COLOR_SITIO}; background-color: #0B2A3A; }}")
        lbl_ley = QLabel(f"<span style='color:{COLOR_SITIO}'>■ celeste</span> = dato de su sitio, debe revisarlo "
                         "(los valores iniciales son los del estribo derecho del Puente de ejemplo, solo como ejemplo).")
        lbl_ley.setTextFormat(Qt.RichText)
        lbl_ley.setWordWrap(True)
        grid.addWidget(lbl_ley, 4, 0, 1, 4)

        return grupo

    # ---------- Panel reporte derecho ----------

    def _build_panel_reporte(self) -> QWidget:
        contenedor = QFrame()
        contenedor.setObjectName("panel_reporte")
        contenedor.setFixedWidth(280)
        contenedor.setStyleSheet(f"""
            QFrame#panel_reporte {{
                background-color: {UI_COLORS['bg_tertiary']};
                border: 2px solid {UI_COLORS['accent_1']};
                border-radius: 6px;
            }}
        """)

        v = QVBoxLayout(contenedor)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        titulo = QLabel("REPORTE / NORMATIVA")
        f = QFont()
        f.setBold(True)
        f.setPointSize(11)
        titulo.setFont(f)
        titulo.setStyleSheet(f"color: {UI_COLORS['text_primary']}; padding: 4px;")
        titulo.setAlignment(Qt.AlignCenter)
        v.addWidget(titulo)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.lbl_reporte = QLabel()
        self.lbl_reporte.setTextFormat(Qt.RichText)
        self.lbl_reporte.setWordWrap(True)
        self.lbl_reporte.setAlignment(Qt.AlignTop)
        self.lbl_reporte.setStyleSheet(
            f"color: {UI_COLORS['text_primary']}; "
            f"background-color: {UI_COLORS['bg_secondary']}; "
            f"padding: 8px; border-radius: 4px;"
        )
        scroll.setWidget(self.lbl_reporte)
        v.addWidget(scroll, stretch=1)

        self._actualizar_reporte()
        return contenedor

    # ---------- Bottom action bar ----------

    def _build_bottom_action_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("toolbar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 6, 8, 6)

        self.btn_export_pdf = QPushButton("Exportar reporte PDF")
        self.btn_export_pdf.setObjectName("info")
        self.btn_export_pdf.setEnabled(False)
        self.btn_export_pdf.setToolTip("Disponible después de calcular una predicción")
        self.btn_export_pdf.clicked.connect(self.exportar_pdf)
        layout.addWidget(self.btn_export_pdf)
        layout.addStretch(1)
        return bar

    # ============================================================
    # Reporte derecho (HTML, usa UI_COLORS)
    # ============================================================

    def _actualizar_reporte(self) -> None:
        if not hasattr(self, "lbl_reporte"):
            return
        accent = UI_COLORS["accent_1"]
        text_sec = UI_COLORS["text_secondary"]
        bg_panel = UI_COLORS["bg_tertiary"]

        if self._ultimo_resultado is None:
            sec_resultado = (
                f"<p style='color:{text_sec}; font-style:italic;'>"
                f"Presiona \"Predecir ds/h\" para ver el resultado.</p>"
            )
        else:
            r = self._ultimo_resultado
            ev = r.dominio
            abs_html = (
                f"<tr><td style='color:{text_sec};'>Modelo (m):</td>"
                f"<td align='right'>{ev.ds_modelo_m:.2f} m</td></tr>"
                f"<tr><td style='color:{text_sec};'>Froehlich (m):</td>"
                f"<td align='right'>{ev.ds_froehlich_m:.2f} m</td></tr>"
                f"<tr><td style='color:{text_sec};'><b>Adoptado (m):</b></td>"
                f"<td align='right' style='color:{accent};'><b>{ev.ds_adoptado_m:.2f} m</b></td></tr>"
                if ev.ds_adoptado_m is not None else ""
            )
            # Color naranja de "advertencia" SOLO cuando hay advertencias
            # reales (valor fuera del rango de entrenamiento); el mensaje
            # "Ninguna..." es una confirmacion POSITIVA, no una alerta --
            # criterio de diseno  (revision de capturas en vivo del
            # Paso 2), mismo criterio que el cuadro "Zona E.030" del Paso 1.
            avisos = ([] if ev.dentro else [ev.criterio()] + ev.motivos_fuera()) + list(r.advertencias)
            if avisos:
                adv_html = "<br>".join(f"&bull; {a}" for a in avisos)
                color_adv = UI_COLORS["warning"]
            else:
                adv_html = "Datos dentro del rango con que se validó el modelo."
                color_adv = text_sec
            sec_resultado = f"""
<table cellspacing="0" cellpadding="2" width="100%">
  <tr><td style='color:{text_sec};'>ds/h modelo:</td>
      <td align='right'>{ev.ds_h_modelo:.4f}</td></tr>
  <tr><td style='color:{text_sec};'>ds/h Froehlich:</td>
      <td align='right'>{ev.ds_h_froehlich:.4f}</td></tr>
  <tr><td style='color:{text_sec};'><b>ds/h adoptado:</b></td>
      <td align='right' style='color:{accent};'><b>{ev.ds_h_adoptado:.4f}</b></td></tr>
  {abs_html}
</table>
<div style='margin-top:6px; color:{color_adv}; font-size:8.5pt;'>{adv_html}</div>
"""

        sec_metricas = f"""
<div style='margin-top:10px; padding:6px; background:{bg_panel};
            border-left:3px solid {accent}; border-radius:3px;'>
  <div style='color:{accent}; font-weight:bold; margin-bottom:4px;'>
    DESEMPEÑO DEL MODELO
  </div>
  <div style='color:{text_sec}; font-size:9pt;'>
    R2 (LOBO) = {R2_PROMEDIO:.3f} &plusmn; {R2_DESV_ESTANDAR:.3f}<br>
    XGBoost + PSO, {N_FILAS_ENTRENAMIENTO} filas / {N_PUENTES} puentes
  </div>
</div>
"""

        sec_normativa = f"""
<div style='margin-top:10px; padding:6px; background:{bg_panel};
            border-left:3px solid {accent}; border-radius:3px;'>
  <div style='color:{accent}; font-weight:bold; margin-bottom:4px;'>
    NORMATIVA (resumen)
  </div>
  <div style='color:{text_sec}; font-size:8.8pt;'>
    Manual de Puentes MTC 2018: socavación total = general + contracción
    + local; muestreo del lecho en 4 puntos mín. (Art. 1.2.2, p. 46).
    Este modelo predice solo la LOCAL; en el Paso 3 se suma la general.
    Ver botón "Citas normativas" para el detalle verificado.
  </div>
</div>
"""

        # Correccion 3: este panel solo mencionaba que
        # la SOCAVACION se predice con XGBoost+PSO -- faltaba aclarar que
        # el DISEÑO del estribo en si (geometria: zapata, pantalla, etc.)
        # se genera con algoritmos metaheuristicos (GA/PSO/GWO) en el
        # Paso 4, no con el mismo modelo de este paso.
        sec_diseno_estribo = f"""
<div style='margin-top:10px; padding:6px; background:{bg_panel};
            border-left:3px solid {accent}; border-radius:3px;'>
  <div style='color:{accent}; font-weight:bold; margin-bottom:4px;'>
    DISEÑO DEL ESTRIBO
  </div>
  <div style='color:{text_sec}; font-size:8.8pt;'>
    La geometría del estribo (zapata, pantalla, etc.) NO se predice aquí:
    se optimiza con algoritmos metaheurísticos: genético (GA), enjambre
    de partículas (PSO) y lobo gris (GWO). Ver Paso 4 "Optimización" para
    el detalle de la corrida.
  </div>
</div>
"""

        html = f"""
<div style='font-family:"Segoe UI",Arial; font-size:9pt; color:{UI_COLORS['text_primary']};'>
  {sec_resultado}
  {sec_metricas}
  {sec_normativa}
  {sec_diseno_estribo}
</div>
"""
        self.lbl_reporte.setText(html)

    # ============================================================
    # Logica
    # ============================================================

    def _verificar_modelo(self) -> None:
        try:
            self.predictor.cargar()
            self._modelo_ok = True
        except ModeloNoDisponibleError as exc:
            self._modelo_ok = False
            QMessageBox.critical(self, "Modelo no encontrado", str(exc))

    def modelo_disponible(self) -> bool:
        return self._modelo_ok

    def _predecir(self) -> None:
        if not self._modelo_ok:
            QMessageBox.warning(self, "Modelo no disponible",
                                 "El modelo no está cargado. Revise el mensaje de arranque.")
            return

        fr = self.spin_fr.value()
        l_h = self.spin_lh.value()
        d50_h = self.spin_d50h.value()
        cohesivo = self.combo_suelo.currentData()
        metodo = self.combo_metodo.currentData()
        #  K1 y theta fijos; el tirante no se ingresa aqui (llega
        # del Paso 3 despues de predecir, ver mostrar_conversion()).
        from core_socavacion.dominio_validez import K1_FIJO, THETA_FIJO
        k1 = K1_FIJO
        theta = THETA_FIJO
        puente = self.txt_puente.text().strip()
        estribo = self.combo_estribo.currentData() or ""

        try:
            resultado = self.predictor.predecir(
                fr, l_h, d50_h, cohesivo, metodo, None, k1=k1, theta=theta,
                puente=puente, estribo=estribo)
        except Exception as exc:
            QMessageBox.critical(self, "Error al predecir", str(exc))
            return
        ev = resultado.dominio
        from core_socavacion import dominio_validez
        dominio_validez.registrar(ev)

        self._ultimo_resultado = resultado
        self._ultimas_entradas = dict(
            Fr=fr, L_h=l_h, d50_h=d50_h,
            suelo=self.combo_suelo.currentText(),
            metodo=metodo, h=None,   # se completa con el tirante del Paso 3 (mostrar_conversion)
            puente=puente, estribo=estribo,
            k1=k1, theta=theta, forma=ev.forma,
        )

        if puente or estribo:
            partes = []
            if puente:
                partes.append(puente)
            if estribo:
                partes.append(f"Estribo {estribo}")
            self.lbl_identificacion.setText(" · ".join(partes))
            self.lbl_identificacion.setVisible(True)
        else:
            self.lbl_identificacion.setText("")
            self.lbl_identificacion.setVisible(False)

        ds_h_ad = resultado.ds_h_adoptado
        self.lbl_ds_h.setText(f"ds/h = {ds_h_ad:.4f}")
        self.lbl_ds_h.setToolTip(f"Valor adoptado: {ev.origen_adoptado}")
        self.lbl_ds_abs.setText(f"({ev.origen_adoptado}) · ds en metros: falta el tirante h del Paso 3")
        self.lbl_ds_abs.setToolTip("")
        self._mostrar_dominio(resultado)

        self.diagrama.actualizar(
            ds_h=ds_h_ad,
            ds_abs_m=None,
            h_m=None,
            lado_estribo=(estribo or None),
        )

        self._actualizar_reporte()
        self.btn_export_pdf.setEnabled(True)
        self.btn_export_pdf.setToolTip("Exporta la predicción mostrada (datos actuales del formulario).")

        # ---- INTEGRACION: pasar ds/h al Paso 3 (estribo) ----
        #  se envia SIEMPRE el ds/h adoptado; el Paso 3 lo
        # convierte a metros con su tirante y devuelve el resultado a esta
        # pantalla con mostrar_conversion() (via ui/main_window.py).
        if getattr(resultado, "recortado", False):
            # Punto 5l: el predictor ya recorta ds/h < 0
            # a 0; se avisa de forma visible.
            self._aviso_recorte = (
                f"⚠ El modelo dio ds/h = {resultado.ds_h_modelo:.4f} (negativo): fuera del rango "
                "de entrenamiento. Se recortó a 0. Revise las variables de entrada (ver advertencias "
                "en el panel derecho). "
            )
        else:
            self._aviso_recorte = ""
        self.lbl_envio_estribo.setText(
            self._aviso_recorte
            + f"ds/h adoptado = {ds_h_ad:.4f} enviado al Paso 3 (Diseño del estribo), que lo convierte "
            "a metros con el tirante h del puente."
        )
        self.prediccion_lista.emit(ds_h_ad, None, 0.0, estribo)

    def mostrar_conversion(self, h_m: float, ds_m: Optional[float], avisos: str = "") -> None:
        """ llamado por ui/main_window.py cuando el Paso 3 convierte
        el ds/h adoptado a metros con su tirante h (o cuando el usuario cambia
        ese tirante). Actualiza el resultado en metros, el diagrama, el panel
        derecho y la evaluacion registrada (reporte PDF y memoria de calculo)."""
        r = self._ultimo_resultado
        if r is None:
            return
        ev = r.dominio
        from core_socavacion import dominio_validez
        h = float(h_m) if h_m and h_m > 0 else None
        ev.h = h
        dominio_validez.fijar_tirante(h)
        if self._ultimas_entradas is not None:
            self._ultimas_entradas["h"] = h
        ds_h_ad = r.ds_h_adoptado
        if h is not None and ds_m is not None:
            self.lbl_ds_abs.setText(f"ds = {ds_m:.2f} m  (h = {h:.3f} m del Paso 3; {ev.origen_adoptado})")
            self.lbl_ds_abs.setToolTip(
                f"ds = (ds/h) × h = {ds_h_ad:.4f} × {h:.3f} m, redondeado hacia arriba a múltiplos de 5 cm")
            texto = (f"✔ ds/h adoptado = {ds_h_ad:.4f} → ds = {ds_m:.2f} m con el tirante h = {h:.3f} m "
                     "del Paso 3; enviado a \"Socavación local\" (allí se suma a la general; el campo "
                     "sigue siendo editable).")
        else:
            self.lbl_ds_abs.setText(f"({ev.origen_adoptado}) · ds en metros: falta el tirante h del Paso 3")
            self.lbl_ds_abs.setToolTip("")
            texto = (f"⚠ ds/h adoptado = {ds_h_ad:.4f} enviado al Paso 3, pero allí el tirante h está en 0: "
                     "ingrese \"Tirante de agua en el estribo h\" en el Paso 3 para expresarlo en metros, o "
                     "escriba la socavación local a mano.")
        if self.btn_export_pdf.isEnabled():   # no tapar el aviso de "datos cambiados, vuelva a predecir"
            self.lbl_envio_estribo.setText(getattr(self, "_aviso_recorte", "") + texto
                                           + (f" {avisos}" if avisos else ""))
        self.diagrama.actualizar(ds_h=ds_h_ad, ds_abs_m=(ds_m if h is not None else None), h_m=h,
                                 lado_estribo=(ev.estribo or None))
        self._mostrar_dominio(r)
        self._actualizar_reporte()

    def _mostrar_dominio(self, resultado) -> None:
        """Muestra modelo y Froehlich lado a lado (adoptado resaltado) y el
        estado de cada variable frente al rango validado."""
        import html as _h
        from core_socavacion.dominio_validez import DS_H_MAX, POR_QUE_FROEHLICH, k_theta
        ev = resultado.dominio
        fuera = not ev.dentro
        c_ad = COLOR_SITIO  # celeste de resultado, igual dentro o fuera del dominio
        c_aviso = UI_COLORS["warning"]  # el ambar solo en el recuadro de aviso
        c_sec = UI_COLORS["text_secondary"]

        def celda(titulo, dsh, dsm, adoptado, nota):
            m = f"{dsm:.2f} m" if dsm is not None else f"ds/h = {dsh:.4f}"
            if adoptado:
                estilo = f"border:3px solid {c_ad}; background-color:#1A2744;"
                cab = f"<span style='color:{c_ad}; font-weight:bold;'>✔ ADOPTADO · {titulo}</span>"
                val = f"<span style='font-size:17pt; font-weight:bold; color:#FFFFFF;'>{m}</span>"
            else:
                estilo = "border:1px solid #2E86C1;"
                cab = f"<span style='color:{c_sec}; font-weight:bold;'>{titulo} (referencia)</span>"
                val = f"<span style='font-size:14pt; color:{c_sec};'>{m}</span>"
            linea_dsh = f"<span style='color:{c_sec};'>ds/h = {dsh:.4f}</span><br>" if dsm is not None else ""
            return (f"<td width='50%' align='center' style='{estilo} padding:6px;'>{cab}<br>{val}<br>"
                    f"{linea_dsh}"
                    f"<span style='color:{c_sec}; font-size:8pt;'>{nota}</span></td>")

        ad_modelo = not ev.adopta_froehlich
        t1 = celda("Modelo XGBoost + PSO", ev.ds_h_modelo, ev.ds_modelo_m, ad_modelo,
                   "Aprendido del conjunto de entrenamiento")
        t2 = celda("Froehlich (Manual HHD MTC 2011)", ev.ds_h_froehlich, ev.ds_froehlich_m, not ad_modelo,
                   f"K1 = {ev.k1:.2f} ({_h.escape(ev.forma)}), K2 = {k_theta(ev.theta):.3f} (θ = {ev.theta:.0f}°), "
                   "valores fijos")
        self.lbl_comparacion.setText(
            f"<table width='100%' cellspacing='6' cellpadding='0'><tr>{t1}{t2}</tr></table>"
            f"<div style='color:{c_sec}; font-size:8.5pt;'>{_h.escape(POR_QUE_FROEHLICH)} "
            "Puede corregir el valor adoptado a mano en el Paso 3 (campo \"Socavación local\").</div>")
        self.lbl_comparacion.setVisible(True)

        filas = []
        for v in ev.variables:
            est = (f"<span style='color:{UI_COLORS['success']};'>✔ dentro</span>" if v.dentro
                   else f"<span style='color:{UI_COLORS['warning']}; font-weight:bold;'>✖ FUERA</span>")
            filas.append(f"<tr><td>{_h.escape(v.etiqueta)}</td><td align='right'>{v.valor_txt()}</td>"
                         f"<td align='right'>{v.rango_txt()}</td><td>{est}</td></tr>")
        est = (f"<span style='color:{UI_COLORS['success']};'>✔ dentro</span>" if ev.ds_h_dentro
               else f"<span style='color:{UI_COLORS['warning']}; font-weight:bold;'>✖ FUERA</span>")
        filas.append(f"<tr><td>ds/h del modelo</td><td align='right'>{ev.ds_h_modelo:.4f}</td>"
                     f"<td align='right'>hasta {DS_H_MAX:.2f}</td><td>{est}</td></tr>")
        if fuera:
            cab = (f"<div style='color:{UI_COLORS['warning']}; font-weight:bold; font-size:10.5pt;'>⚠ "
                   f"{_h.escape(ev.criterio())}</div>"
                   + "".join(f"<div style='color:{UI_COLORS['warning']};'>&bull; {_h.escape(t)}</div>"
                             for t in ev.motivos_fuera()))
        else:
            cab = (f"<div style='color:{UI_COLORS['success']}; font-weight:bold;'>✔ "
                   f"{_h.escape(ev.criterio())}</div>")
        self.lbl_dominio.setText(
            f"<div>{cab}"
            f"<table cellspacing='0' cellpadding='3' style='color:#FFFFFF; margin-top:4px;'>"
            f"<tr style='color:#5DADE2; font-weight:bold;'><td>Variable</td><td align='right'>Su dato</td>"
            f"<td align='right'>Rango validado (conjunto de entrenamiento)</td><td>Estado</td></tr>{''.join(filas)}</table></div>")
        self.lbl_dominio.setStyleSheet(
            f"QLabel {{ border: 1px solid {c_aviso if fuera else '#2E86C1'}; border-radius:4px; padding:6px; }}")
        self.lbl_dominio.setVisible(True)

    def establecer_nombre_proyecto(self, nombre: str) -> None:
        """Llamado por ui/main_window.py cuando cambia el nombre del Paso 1
        (punto 5c): lo copia aqui y lo recuerda para "Limpiar"."""
        self._nombre_proyecto = nombre
        self.txt_puente.setText(nombre)

    def _limpiar(self) -> None:
        self.txt_puente.setText(getattr(self, "_nombre_proyecto", ""))
        self.combo_estribo.setCurrentIndex(0)
        d = DEFAULTS_EJEMPLO_DER
        self.spin_fr.setValue(d["Fr"])
        self.spin_lh.setValue(d["L_h"])
        self.spin_d50h.setValue(d["d50_h"])
        self.combo_suelo.setCurrentIndex(max(0, self.combo_suelo.findData(d["cohesivo"])))
        self.combo_metodo.setCurrentIndex(max(0, self.combo_metodo.findData(d["metodo"])))
        self.lbl_comparacion.setVisible(False)
        self.lbl_dominio.setVisible(False)
        self._aviso_recorte = ""
        from core_socavacion import dominio_validez
        dominio_validez.registrar(None)
        self.lbl_identificacion.setText("")
        self.lbl_identificacion.setVisible(False)
        self.lbl_ds_h.setText("ds/h = (sin calcular)")
        self.lbl_ds_abs.setText("ds = (sin calcular)")
        self.lbl_envio_estribo.setText(
            "Aún no se predijo (ver Ayuda → Paso 2 para el detalle del envío al Paso 3)."
        )
        self.diagrama.limpiar()
        self._ultimo_resultado = None
        self._ultimas_entradas = None
        self._actualizar_reporte()
        self.btn_export_pdf.setEnabled(False)

    # ---------- Dialogos de apoyo ----------

    def _mostrar_disponibilidad_datos(self) -> None:
        dlg = DialogoHTML(
            "Disponibilidad de datos: dataset de entrenamiento",
            dataset_info.html_completo(), parent=self,
        )
        dlg.exec_()

    def _mostrar_citas_normativas(self) -> None:
        dlg = DialogoHTML(
            "Citas normativas: Manual de Puentes MTC 2018",
            citas_normativas.html_completo(), parent=self,
        )
        dlg.exec_()

    # ============================================================
    # Exportacion
    # ============================================================

    def exportar_pdf(self) -> None:
        if self._ultimo_resultado is None or self._ultimas_entradas is None:
            QMessageBox.warning(
                self, "Falta la predicción",
                "Calcule una predicción (\"Predecir ds/h\") antes de exportar el reporte.",
            )
            return

        from datetime import datetime

        puente = (self._ultimas_entradas.get("puente") or "").strip()
        estribo = (self._ultimas_entradas.get("estribo") or "").strip()
        if puente or estribo:
            def _slug(s: str) -> str:
                s = s.strip().replace(" ", "_")
                return "".join(c for c in s if c.isalnum() or c == "_")
            partes = [p for p in (_slug(puente), _slug(estribo)) if p]
            nombre = "Reporte_SOCAV_PERU_ModuloA_" + "_".join(partes) + ".pdf"
        else:
            nombre = f"reporte_socav_peru_modulo_a_{datetime.now():%Y%m%d_%H%M}.pdf"
        ruta_default = str(Path.home() / nombre)
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar reporte PDF", ruta_default, "PDF (*.pdf)",
        )
        if not ruta:
            return
        try:
            from core_socavacion.reporte import generar_pdf
            generar_pdf(
                Path(ruta), self._ultimas_entradas, self._ultimo_resultado,
                self._ultimo_resultado.advertencias,
            )
        except Exception as e:
            QMessageBox.critical(self, "Error al generar PDF", str(e))
            return

        QMessageBox.information(self, "PDF generado", f"Reporte exportado:\n{ruta}")

    # ============================================================
    # Cierre (detiene el QTimer del diagrama)
    # ============================================================

    def detener_animacion(self) -> None:
        if hasattr(self, "diagrama"):
            self.diagrama.detener_animacion()

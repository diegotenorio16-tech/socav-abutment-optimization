# -*- coding: utf-8 -*-
"""
ui/main_window.py
Ventana principal UNICA de SOCAV HN.

REESTRUCTURACION  (criterio de diseno, segundo cambio
sobre la fusion SOCAV HN): las 7 pantallas que antes se navegaban con una
barra de botones HORIZONTAL arriba (ver git history / versiones previas de
este archivo) ahora se organizan en 4 PASOS principales navegados con una
barra lateral IZQUIERDA con icono + numero, inspirada en el espiritu
visual (no el contenido ni los iconos) de una barra lateral de
"pasos numerados":

  1. Proyecto              (pantalla_proyecto.py)     [NUEVO] -- ubicacion
     (Depto/Prov/Distrito -> Zona E.030 referencial, via core/zonificacion.py)
     + nombre del proyecto/puente.
  2. Socavación             (pantalla_prediccion.py)  -- FUNCIONAL (Modulo A)
     prediccion ds/h, XGBoost+PSO.
  3. Diseño del estribo     (pantalla_entrada.py)     -- FUNCIONAL (Modulo B)
     geometria/suelo/relleno-beta-theta-sismo/cargas; recibe el ds/h del
     Paso 2 automaticamente (scour).
  4. Optimización           (QTabWidget)              -- FUNCIONAL (QThread)
     pestaña "Resultados" = pantalla_optimizacion.py (GA/PSO/GWO); las 4
     pantallas que aun son PLACEHOLDER (Confiabilidad, Comparación,
     Diagrama del estribo, Exportar PDF) viven aqui como pestañas
     adicionales del mismo Paso 4, tal como permitio el proyecto ("pueden quedar
     como sub-pestañas dentro del paso 4").

El ORDEN de los 4 pasos principales (Proyecto -> Socavación -> Estribo ->
Optimización) es ESTRICTO, criterio de diseno. La logica de
integracion ds/h -> scour, y el flujo entrada -> optimizacion, NO
cambiaron: solo cambio el contenedor de navegacion (de QPushButton
horizontal con QButtonGroup a una lista de botones verticales en una barra
lateral, misma paleta UI_COLORS, estilos nuevos definidos en este archivo
sin tocar ui/styles.py ya que esa es la hoja de estilos COMPARTIDA con el
resto de widgets).
"""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QCloseEvent
from PyQt5.QtWidgets import (
    QAction, QButtonGroup, QFrame, QGroupBox, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QPushButton, QStackedWidget, QStatusBar, QTabWidget,
    QVBoxLayout, QWidget,
)

from config import APP_NAME, MODULO_NOMBRE, UI_COLORS

from ui.diagrama_estribo import DiagramaEstribo
from ui.iconos import icono, pixmap_logo
from ui.pantalla_proyecto import PantallaProyecto
from ui.pantalla_prediccion import PantallaPrediccion
from ui.pantalla_entrada import PantallaEntrada
from ui.pantalla_optimizacion import PantallaOptimizacion
from ui.pantallas_paso4 import PantallaComparacion, PantallaConfiabilidad, PantallaExportarPDF
from ui.pantalla_verificacion import PantallaVerificacion
from ui.dialogo_html import DialogoHTML
from ui.ayuda import AYUDA_POR_PASO

PENDIENTE_CONFIABILIDAD = """\
Pendiente para completar esta pestaña (Fase 4 del plan, heredado del
Modulo B):

- Mostrar los betas por modo de falla (deslizamiento "sli", excentricidad
  "ecc", capacidad portante "bea") y el beta del sistema, con y sin sismo,
  con y sin empuje pasivo; backend.orquestador.ejecutar_optimizacion() ya
  devuelve betas_sismo / betas_sismo_detalle / betas_estatico en el
  resultado (ver pantalla_optimizacion.py, que ya los muestra en texto
  plano en el resumen).
- Graficar beta vs. beta objetivo (3.0, AASHTO/Basha 2010a/2010b) con un
  semaforo de color (success/warning/danger de UI_COLORS), igual criterio
  que el semaforo de DC ratios ya implementado en pantalla_optimizacion.py.
- Permitir variar sismo=True/False y pasivo=True/False (parametros ya
  existentes de backend.motor.confiabilidad.betas()) desde la UI, no solo
  los defaults que usa el orquestador para el resultado final.
"""

PENDIENTE_COMPARACION = """\
Pendiente para completar esta pestaña (Fase 4 del plan, heredado del
Modulo B):

- Tabla de dimensiones (B, Lp, D, tinf, tsup, hc, ov, hdent) y costo:
  diseño del expediente real (MURO_DER_EXP / MURO_IZQ_EXP / DER / IZQ en
  backend/motor/datos_ejemplo.py) vs. el óptimo GA/PSO/GWO ya calculado en
  la pestaña "Resultados" de este mismo Paso 4.
- Beta del diseño real (correr backend.motor.confiabilidad.betas() sobre la
  geometría real del expediente, no la óptima) vs. beta del óptimo.
- Solo se activa si el usuario cargó "Cargar caso ejemplo" en el Paso 3
  (datos reales disponibles) o ingresó manualmente una geometría real a
  comparar.
"""

PENDIENTE_DIAGRAMA = """\
IMPLEMENTADO (punto 6 de la revision de capturas reales): esta pestaña YA dibuja la seccion transversal ACOTADA del estribo
(ui/diagrama_estribo.py, QPainter): zapata con punta/talon/B/D, pantalla
con grosor variable (t_inf/t_sup), cajuela (escalon e1) y parapeto
(bpar x hpar), con lineas de cota, con el mismo nivel de detalle que el
Excel de ejemplo. Se actualiza sola, con la geometria
OPTIMA, cada vez que termina una corrida en la pestaña "Resultados" (senal
PantallaOptimizacion.resultado_listo); antes de la primera corrida muestra
la geometria de referencia/semilla del caso (igual criterio que el estado
"vacio" de ui/diagrama_socavacion.py en el Paso 2).

Pendiente (documentado, no implementado por tiempo):

- El escalon fino t1/t2 DENTRO de e2 (la sub-geometria mas fina del tope
  sismico/cajuela) no se dibuja por separado; se dibuja el escalon
  principal e1 (ancho N+bpar) y el parapeto, que son los elementos que
  dominan visualmente el dibujo del Excel real.
- NO se superponen flechas de empuje activo / pasivo / sísmico (Coulomb /
  Mononobe-Okabe) sobre la geometría resultante; quedaria como una
  segunda capa sobre el mismo dibujo ya acotado.
- El paramento inclinado segun theta y el relleno inclinado segun beta
  (ambos con valor 0.0/90.0 "quemado" en casi todos los casos reales, ver
  nota de la Pantalla 3) no se representan con la inclinacion real: el
  dibujo asume paramento vertical (theta=90) como en ejemplo.
- Tomar como entrada el dict `mejor_diseno` que ya devuelve
  ejecutar_optimizacion() (la pestaña "Resultados" de este Paso 4 ya lo
  tiene disponible en self._ultimo_resultado tras una corrida).
"""

PENDIENTE_PDF = """\
Pendiente para completar esta pestaña (Fase 5 del plan, heredado del
Modulo B):

- core/reporte.py (reportlab) PROPIO del estribo (distinto del
  core_socavacion/reporte.py que ya exporta el PDF del Paso 2
  "Socavación"): entradas del caso, resultados de la optimización
  (dimensiones, costo, DC ratios), confiabilidad (beta vs. beta objetivo),
  comparación vs. real si existe, y las advertencias de core/validador.py.
- Botón "Exportar reporte PDF" con QFileDialog.getSaveFileName(), igual
  patrón que ui/pantalla_prediccion.py::exportar_pdf().
- Idealmente: un reporte COMBINADO (socavación + estribo) cuando el caso
  vino de una predicción del Paso 2, para que el documento final muestre
  la trazabilidad completa ds/h -> diseño óptimo.
"""


class MainWindow(QMainWindow):
    """Flujo (ESTRICTO en este orden): 1. Proyecto (ubicación/contexto)
    -> 2. Socavación (predicción ds/h) [pasa automático a scour] ->
    3. Diseño del estribo (entrada de datos) -> 4. Optimización (ejecutar
    GA/PSO/GWO -> Resultados, y las pestañas Confiabilidad / Comparación /
    Diagrama / Exportar PDF, aun placeholders)."""

    PASOS = [
        # (numero, icono (nombre en ui/iconos.py), etiqueta, clave)
        # Tres modos: "Inicio" elige el modo;
        # el modo 3 es la biblioteca de casos de validacion.
        (None, "proyecto", "Inicio: elegir modo", "inicio"),
        (1, "proyecto", "Proyecto", "proyecto"),
        (2, "socavacion", "Socavación", "socavacion"),
        (3, "estribo", "Diseño del estribo", "estribo"),
        (4, "optimizacion", "Optimización", "optimizacion"),
        # Paso 5 ( criterio de diseno, confirmado varias
        # veces): comparar el estribo con las dimensiones OPTIMAS (resultado
        # de la optimizacion del Paso 4) contra el estribo REAL del
        # expediente de ejemplo -- por ahora solo contra ejemplo, el unico
        # expediente con datos geometricos reales completos.
        (5, "comparacion", "Estribo optimizado", "estribo_optimizado"),
        (None, "confiabilidad", "Casos de validación", "biblioteca"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._botones_nav: dict[str, QPushButton] = {}
        self._indices: dict[str, int] = {}
        self._init_ui()

    # ============================================================
    def _init_ui(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.resize(1550, 1000)
        self.setMinimumSize(1250, 800)

        self._build_menu_bar()
        self._build_status_bar()

        central = QWidget()
        self.setCentralWidget(central)
        layout_v = QVBoxLayout(central)
        layout_v.setContentsMargins(6, 6, 6, 6)
        layout_v.setSpacing(6)

        layout_v.addWidget(self._build_header())

        cuerpo = QWidget()
        layout_h = QHBoxLayout(cuerpo)
        layout_h.setContentsMargins(0, 0, 0, 0)
        layout_h.setSpacing(6)

        layout_h.addWidget(self._build_sidebar_pasos())

        self.stack = QStackedWidget()
        layout_h.addWidget(self.stack, stretch=1)

        layout_v.addWidget(cuerpo, stretch=1)

        self._agregar_pasos()
        self._mostrar("inicio")

    def _build_menu_bar(self) -> None:
        menu = self.menuBar()
        m_ayuda = menu.addMenu("A&yuda")

        # Ayuda por pantalla: los cuadros
        # de texto naranja largos que antes saturaban el flujo principal
        # (Zona E.030 solo referencia, beta/theta quemados, etc.) se
        # movieron aqui (y a tooltips sobre cada campo) en vez de perderse.
        # Ver ui/ayuda.py para el contenido completo por pantalla.
        etiquetas_ayuda = {
            "proyecto": "Paso 1: Proyecto",
            "socavacion": "Paso 2: Socavación",
            "estribo": "Paso 3: Diseño del estribo",
            "optimizacion": "Paso 4: Optimización",
            "estribo_optimizado": "Paso 5: Estribo optimizado",
        }
        for clave, etiqueta in etiquetas_ayuda.items():
            act = QAction(f"Ayuda del {etiqueta}...", self)
            act.triggered.connect(lambda _checked, c=clave: self._mostrar_ayuda_paso(c))
            m_ayuda.addAction(act)

        m_ayuda.addSeparator()
        act_acerca = QAction("&Acerca de...", self)
        act_acerca.triggered.connect(self._mostrar_acerca)
        m_ayuda.addAction(act_acerca)

    def _build_status_bar(self) -> None:
        sb = QStatusBar()
        self.setStatusBar(sb)
        self.lbl_estado = QLabel("Listo.")
        sb.addWidget(self.lbl_estado, stretch=1)

    # ---------- Header ----------
    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("header")
        header.setFixedHeight(90)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(16, 6, 16, 6)
        layout.setSpacing(12)

        logo_icono = QLabel()
        logo_icono.setPixmap(pixmap_logo(56))
        logo_icono.setFixedSize(56, 56)
        layout.addWidget(logo_icono)

        logo = QLabel(APP_NAME)
        logo.setObjectName("title")
        logo.setStyleSheet(
            "color: #FFFFFF; background: transparent;"
            "font-family: Arial; font-size: 26pt; font-weight: bold;"
        )
        layout.addWidget(logo)

        izq = QVBoxLayout()
        izq.setSpacing(0)
        titulo = QLabel(f"{MODULO_NOMBRE}: XGBoost+PSO y GA/PSO/GWO")
        titulo.setStyleSheet(
            "color: #FFFFFF; background: transparent;"
            "font-family: Arial; font-size: 12pt; font-weight: bold;"
        )
        subtitulo = QLabel(
            "Software de apoyo al artículo · caso de ejemplo sintético incluido"
        )
        subtitulo.setObjectName("subtitle")
        izq.addWidget(titulo)
        izq.addWidget(subtitulo)
        layout.addLayout(izq, stretch=1)
        return header

    # ---------- Barra lateral de pasos (reemplaza la toolbar horizontal) ----------
    def _build_sidebar_pasos(self) -> QWidget:
        C = UI_COLORS
        panel = QFrame()
        panel.setObjectName("sidebar")
        panel.setFixedWidth(230)
        panel.setStyleSheet(f"""
            QFrame#sidebar {{
                background-color: {C['bg_secondary']};
                border-right: 2px solid {C['accent_1']};
            }}
            QPushButton#paso {{
                background-color: transparent;
                color: {C['text_secondary']};
                border: none;
                border-left: 4px solid transparent;
                border-radius: 0px;
                text-align: left;
                padding: 14px 10px;
                font-family: "Arial", sans-serif;
                font-size: 11pt;
                font-weight: bold;
                min-width: 200px;
            }}
            QPushButton#paso:hover {{
                background-color: {C['bg_tertiary']};
                color: {C['text_primary']};
            }}
            QPushButton#paso:checked {{
                background-color: {C['bg_tertiary']};
                color: #FFFFFF;
                border-left: 4px solid {C['accent_3']};
            }}
        """)

        v = QVBoxLayout(panel)
        v.setContentsMargins(0, 14, 0, 14)
        v.setSpacing(4)

        titulo = QLabel("FLUJO DE TRABAJO")
        titulo.setStyleSheet(
            f"color: {C['accent_3']}; font-weight: bold; font-size: 9pt; "
            "padding: 0px 14px 8px 14px;"
        )
        v.addWidget(titulo)

        self._grupo_nav = QButtonGroup(self)
        self._grupo_nav.setExclusive(True)
        for numero, nombre_icono, etiqueta, clave in self.PASOS:
            btn = QPushButton(f"{numero}. {etiqueta}" if numero else etiqueta)
            btn.setObjectName("paso")
            btn.setIcon(icono(nombre_icono, size=20, color=C["text_secondary"]))
            btn.setIconSize(QSize(20, 20))
            btn.setCheckable(True)
            btn.clicked.connect(lambda _checked, c=clave: self._mostrar(c))
            self._grupo_nav.addButton(btn)
            self._botones_nav[clave] = btn
            v.addWidget(btn)

        v.addStretch(1)

        nota = QLabel(
            "Tres modos (ver Inicio): diseñar, verificar o casos de validación. Pasos 1→5 en orden. Las pestañas Resultados, Confiabilidad, "
            "Comparación, Diagrama y Exportar PDF están dentro del Paso 4 "
            "\"Optimización\". El Paso 5 \"Estribo optimizado\" compara el "
            "resultado con el diseño de referencia del propio caso (para "
            "ejemplo, el estribo real del expediente)."
        )
        nota.setWordWrap(True)
        nota.setStyleSheet(
            f"color: {C['text_secondary']}; font-size: 8pt; padding: 8px 14px;"
        )
        v.addWidget(nota)
        return panel

    # ---------- Pasos / pantallas ----------
    def _agregar_pasos(self) -> None:
        self.pantalla_proyecto = PantallaProyecto()
        self.pantalla_prediccion = PantallaPrediccion()
        self.pantalla_entrada = PantallaEntrada()
        self.pantalla_optimizacion = PantallaOptimizacion()
        # Enlaza el panel "Costos unitarios (S/)" -- ahora vive en el Paso 4
        # (ui/pantalla_optimizacion.py) -- con el Paso 3 (criterio de diseno,
        # ), para que construir_caso() siga pudiendo leer/escribir
        # esos valores aunque el widget ya no este en esta misma pantalla.
        self.pantalla_entrada.conectar_panel_optimizacion(self.pantalla_optimizacion)
        # Cierre  (punto 4): las 3 pestañas que eran placeholders
        # "EN CONSTRUCCIÓN" ahora estan implementadas en ui/pantallas_paso4.py
        # con los resultados que ya calcula el orquestador.
        self.pantalla_confiabilidad = PantallaConfiabilidad()
        self.pantalla_comparacion = PantallaComparacion()
        self.pantalla_diagrama = self._build_pantalla_diagrama_estribo()
        self.pantalla_pdf = PantallaExportarPDF(obtener_proyecto=self.pantalla_proyecto.datos_proyecto)
        self.pantalla_estribo_optimizado = self._build_pantalla_estribo_optimizado()
        # Funcion complementaria: verificar un diseño existente
        self.pantalla_verificacion = PantallaVerificacion()

        # ---- Paso 4 "Optimización": pestañas (Resultados + 4 placeholders) ----
        self.tabs_optimizacion = QTabWidget()
        self.tabs_optimizacion.setIconSize(QSize(16, 16))
        self.tabs_optimizacion.addTab(self.pantalla_optimizacion, icono("resultados", size=16), "Resultados")
        self.tabs_optimizacion.addTab(self.pantalla_confiabilidad, icono("confiabilidad", size=16), "Confiabilidad")
        self.tabs_optimizacion.addTab(self.pantalla_comparacion, icono("comparacion", size=16), "Comparación")
        self.tabs_optimizacion.addTab(self.pantalla_diagrama, icono("diagrama", size=16), "Diagrama del estribo")
        self.tabs_optimizacion.addTab(self.pantalla_pdf, icono("pdf", size=16), "Exportar PDF")
        self.tabs_optimizacion.addTab(self.pantalla_verificacion, icono("confiabilidad", size=16),
                                      "Verificación de diseño")

        # Contenedor del Paso 4 con un encabezado FIJO que siempre muestra
        # cual estribo se esta calculando (Derecho/Izquierdo) -- requisito de
        # el proyecto  que nunca quede ambiguo, en ninguna pestaña de
        # este paso, cual de los dos estribos corresponde al resultado.
        paso4 = QWidget()
        v4 = QVBoxLayout(paso4)
        v4.setContentsMargins(0, 0, 0, 0)
        v4.setSpacing(4)
        self.lbl_estribo_actual = QLabel("Estribo en cálculo: sin elegir (elíjalo en el Paso 3)")
        self.lbl_estribo_actual.setObjectName("subtitle")
        self.lbl_estribo_actual.setStyleSheet(
            f"color: {UI_COLORS['accent_3']}; font-weight: bold; font-size: 11pt; "
            f"padding: 4px 8px; background-color: {UI_COLORS['bg_tertiary']}; "
            f"border: 1px solid {UI_COLORS['accent_1']}; border-radius: 3px;"
        )
        v4.addWidget(self.lbl_estribo_actual)
        v4.addWidget(self.tabs_optimizacion, stretch=1)

        from ui.pantalla_inicio import PantallaInicio
        from ui.pantalla_biblioteca import PantallaBiblioteca
        self.pantalla_inicio = PantallaInicio()
        self.pantalla_inicio.modo_elegido.connect(self._on_modo)
        self.pantalla_biblioteca = PantallaBiblioteca()
        orden = [
            ("inicio", self.pantalla_inicio),
            ("proyecto", self.pantalla_proyecto),
            ("socavacion", self.pantalla_prediccion),
            ("estribo", self.pantalla_entrada),
            ("optimizacion", paso4),
            ("estribo_optimizado", self.pantalla_estribo_optimizado),
            ("biblioteca", self.pantalla_biblioteca),
        ]
        for clave, widget in orden:
            self._indices[clave] = self.stack.addWidget(widget)

        # ---- INTEGRACION CLAVE: ds/h (Paso 2) -> scour (Paso 3) ----
        self.pantalla_prediccion.prediccion_lista.connect(self._on_prediccion_lista)
        #  ds/h -> metros con el tirante del Paso 3, y de vuelta al Paso 2
        self.pantalla_entrada.socavacion_convertida.connect(self._on_socavacion_convertida)
        self.pantalla_entrada.solicitar_optimizacion.connect(self._on_solicitar_optimizacion)
        self.pantalla_entrada.solicitar_verificacion.connect(self._on_solicitar_verificacion)
        self.pantalla_verificacion.optimizar_desde_aqui.connect(self.pantalla_entrada._on_ejecutar)
        # ---- Resultado de la optimización -> dibujo acotado del estribo (punto 6) ----
        self.pantalla_optimizacion.resultado_listo.connect(self._on_resultado_listo)
        self.pantalla_optimizacion.resultado_listo.connect(self.pantalla_confiabilidad.actualizar)
        self.pantalla_optimizacion.resultado_listo.connect(self.pantalla_comparacion.registrar)
        self.pantalla_optimizacion.resultado_listo.connect(self.pantalla_pdf.actualizar)
        self.pantalla_optimizacion.volver_a_optimizar.connect(self._on_volver_a_optimizar)
        #  diagnóstico de sobredimensionado (modo Verificar) y memoria de cálculo
        self.pantalla_optimizacion.resultado_listo.connect(self.pantalla_verificacion.registrar_optimizacion)
        self.pantalla_verificacion.diagnostico_listo.connect(self.pantalla_pdf.fijar_diagnostico)
        self.pantalla_verificacion.solicitar_memoria.connect(self.pantalla_pdf.exportar)
        #  recuadro "Diseño recomendado" y comparación de los tres algoritmos
        self.pantalla_optimizacion.ver_dibujo.connect(
            lambda: self.tabs_optimizacion.setCurrentWidget(self.pantalla_diagrama))
        self.pantalla_optimizacion.exportar_memoria.connect(self.pantalla_pdf.exportar)
        self.pantalla_comparacion.comparar_tres.connect(self._on_comparar_tres)
        self.pantalla_optimizacion.progreso_global.connect(self.pantalla_comparacion.mostrar_progreso)
        self.pantalla_optimizacion.secuencia_terminada.connect(self.pantalla_comparacion.marcar_recomendado)
        self.pantalla_comparacion.fijar_estimador(self._estimar_comparacion)

        # ---- Punto 5c: un solo nombre de proyecto ----
        # El nombre del Paso 1 se copia al Paso 2 ("Nombre del proyecto /
        # puente") y al Paso 3 ("Nombre del proyecto / puente" del caso).
        self.pantalla_proyecto.txt_proyecto.textChanged.connect(self._on_nombre_proyecto)
        # ---- y un solo estribo: Paso 2 "Estribo evaluado" <-> Paso 3
        # "Estribo que se está diseñando", sincronizados en ambos sentidos.
        self._sincronizando_lado = False
        self.pantalla_prediccion.combo_estribo.currentIndexChanged.connect(self._on_lado_paso2)
        self.pantalla_entrada.combo_lado_estribo.currentIndexChanged.connect(self._on_lado_paso3)

        # NOTA: el dibujo "Vista
        # previa de geometria" que antes se replicaba en el Paso 1 (conectado
        # aqui a PantallaEntrada.geometria_referencia_cambiada) se QUITO de
        # ui/pantalla_proyecto.py -- el proyecto decidio que ese diagrama solo debe
        # aparecer en el Paso 3 "Diseño del estribo" (ui/pantalla_entrada.py),
        # que es donde viven los campos de geometria que lo alimentan; en el
        # Paso 1 resultaba confuso porque siempre mostraba los mismos valores
        # semilla sin relacion clara con lo que el usuario ingresa despues.
        # El Paso 1 conserva solo el diagrama rio-estribo-socavacion.

    # ---------- Sincronizacion de nombre y lado (punto 5c) ----------
    def _on_nombre_proyecto(self, texto: str) -> None:
        self.pantalla_prediccion.establecer_nombre_proyecto(texto.strip())
        self.pantalla_entrada.establecer_nombre_proyecto(texto)

    def _copiar_lado(self, combo_destino, lado) -> None:
        if self._sincronizando_lado or not lado:
            return
        idx = combo_destino.findData(lado)
        if idx < 0 or idx == combo_destino.currentIndex():
            return
        self._sincronizando_lado = True
        try:
            combo_destino.setCurrentIndex(idx)
        finally:
            self._sincronizando_lado = False

    def _on_lado_paso2(self, _idx: int) -> None:
        self._copiar_lado(self.pantalla_entrada.combo_lado_estribo,
                          self.pantalla_prediccion.combo_estribo.currentData())

    def _on_lado_paso3(self, _idx: int) -> None:
        self._copiar_lado(self.pantalla_prediccion.combo_estribo,
                          self.pantalla_entrada.combo_lado_estribo.currentData())

    # ---------- "Volver a optimizar" (Paso 4) ----------
    def _on_volver_a_optimizar(self, algoritmo: str) -> None:
        pe = self.pantalla_entrada
        idx = pe.combo_algoritmo.findData(algoritmo)
        if idx >= 0 and idx != pe.combo_algoritmo.currentIndex():
            pe.combo_algoritmo.setCurrentIndex(idx)   # precarga pop/iteraciones de produccion
        if not pe.combo_lado_estribo.currentData():
            QMessageBox.warning(
                self, "Falta elegir el estribo",
                "Elija \"Derecho\" o \"Izquierdo\" en el Paso 3 antes de volver a optimizar.")
            self._mostrar("estribo")
            return
        pe._on_ejecutar()

    # ---------- Pestaña "Diagrama del estribo" (Paso 4) ----------
    def _build_pantalla_diagrama_estribo(self) -> QWidget:
        contenedor = QWidget()
        v = QVBoxLayout(contenedor)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(6)
        nota = QLabel("Sección transversal acotada del estribo:")
        nota.setObjectName("section_title")
        nota.setToolTip(
            "Mismo nivel de detalle que el Excel de ejemplo: parapeto, cajuela, "
            "pantalla t_sup/t_inf, zapata con punta/talón, B, D, H. Se actualiza "
            "sola con la geometría ÓPTIMA cada vez que termina una corrida en la "
            "pestaña \"Resultados\" de este mismo paso. Ver menú Ayuda → "
            "\"Paso 4: Optimización\" para más detalle."
        )
        v.addWidget(nota)
        self.diagrama_estribo = DiagramaEstribo()
        v.addWidget(self.diagrama_estribo, stretch=1)
        return contenedor

    def _on_resultado_listo(self, caso, resultado: dict) -> None:
        params = dict(caso.a_dict())
        params.update(resultado.get("mejor_diseno") or {})
        lado = getattr(caso, "lado_estribo", None) or "sin elegir"
        estado = "cumple" if resultado.get("cumple") else "NO cumple (ver pestaña Resultados)"
        titulo = (
            f"{resultado.get('algoritmo', '')} · Estribo {lado} · \"{caso.nombre}\" · {estado}"
        )
        self.diagrama_estribo.actualizar(params, titulo=titulo)
        self._actualizar_paso5_estribo_optimizado(params, lado, titulo, caso=caso, resultado=resultado)

    # ---------- Pantalla "Estribo optimizado" (Paso 5) ----------
    def _build_pantalla_estribo_optimizado(self) -> QWidget:
        """Paso 5: compara, lado a lado, el estribo con las dimensiones
        OPTIMAS encontradas por el algoritmo (mismos valores que la pestaña
        "Diagrama del estribo" del Paso 4) contra el estribo REAL tal como
        esta en el expediente de ejemplo (backend/motor/datos_ejemplo.py,
        DER/IZQ segun el lado elegido en el Paso 3). requisito de
        el proyecto, confirmado varias veces: la comparacion es SOLO contra
        ejemplo por ahora -- es el unico expediente con datos geometricos
        reales completos."""
        contenedor = QWidget()
        v = QVBoxLayout(contenedor)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(6)

        #  la referencia ya NO es siempre
        # ejemplo. Es el diseño de referencia del PROPIO caso (las
        # dimensiones del Paso 3), evaluado con el mismo motor. Para
        # ejemplo esas dimensiones son las del expediente (validacion).
        self.lbl_titulo_p5 = QLabel(
            "Óptimo vs. diseño de referencia ingresado en el Paso 3 "
            "(los dos dibujos están a la misma escala)."
        )
        nota = self.lbl_titulo_p5
        nota.setObjectName("section_title")
        nota.setWordWrap(True)
        nota.setToolTip(
            "Izquierda: dimensiones ÓPTIMAS encontradas por GA/PSO/GWO. "
            "Derecha: el diseño de referencia del propio caso (las "
            "dimensiones B, Lp, D, t_sup, t_inf, etc. escritas en el Paso 3), "
            "evaluado con el mismo motor, los mismos precios unitarios y las "
            "mismas verificaciones. Si se cargó el caso ejemplo, la "
            "referencia es el estribo real del expediente (validación)."
        )
        v.addWidget(nota)

        cuerpo = QHBoxLayout()

        panel_opt = QGroupBox("Estribo óptimo (resultado del algoritmo)")
        pv_opt = QVBoxLayout(panel_opt)
        self.diagrama_optimo_p5 = DiagramaEstribo()
        pv_opt.addWidget(self.diagrama_optimo_p5, stretch=1)
        self.lbl_opt_p5_resumen = QLabel("")
        self.lbl_opt_p5_resumen.setWordWrap(True)
        self.lbl_opt_p5_resumen.setTextFormat(Qt.RichText)
        pv_opt.addWidget(self.lbl_opt_p5_resumen)
        cuerpo.addWidget(panel_opt, stretch=1)

        panel_real = QGroupBox("Diseño de referencia (Paso 3)")
        self.panel_real_p5 = panel_real
        pv_real = QVBoxLayout(panel_real)
        self.diagrama_real_p5 = DiagramaEstribo()
        self.lbl_real_p5_resumen = QLabel("")
        self.lbl_real_p5_resumen.setWordWrap(True)
        self.lbl_real_p5_resumen.setTextFormat(Qt.RichText)
        self.lbl_real_p5_no_disponible = QLabel(
            "Todavía no hay nada que comparar: elija el estribo "
            "(Derecho/Izquierdo) en el Paso 3 y ejecute la optimización en "
            "el Paso 4."
        )
        self.lbl_real_p5_no_disponible.setWordWrap(True)
        self.lbl_real_p5_no_disponible.setAlignment(Qt.AlignCenter)
        self.lbl_real_p5_no_disponible.setStyleSheet(
            f"color: {UI_COLORS['text_secondary']}; font-style: italic; padding: 24px;"
        )
        pv_real.addWidget(self.diagrama_real_p5, stretch=1)
        pv_real.addWidget(self.lbl_real_p5_resumen)
        pv_real.addWidget(self.lbl_real_p5_no_disponible)
        self.diagrama_real_p5.hide()
        cuerpo.addWidget(panel_real, stretch=1)

        v.addLayout(cuerpo, stretch=3)

        # Tabla comparativa: primero la
        # GEOMETRIA (resultado principal), luego las CANTIDADES de obra (no
        # dependen de los precios) y al final el costo directo (S/ y %).
        from PyQt5.QtWidgets import QHeaderView, QTableWidget
        g_tab = QGroupBox("Comparación: geometría, cantidades de obra y costo directo (por metro de estribo)")
        vt = QVBoxLayout(g_tab)
        self.tabla_p5 = QTableWidget(0, 4)
        self.tabla_p5.setHorizontalHeaderLabels(["Magnitud", "Óptimo", "Referencia", "Diferencia (óptimo − referencia)"])
        self.tabla_p5.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            self.tabla_p5.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tabla_p5.verticalHeader().setVisible(False)
        self.tabla_p5.setEditTriggers(QTableWidget.NoEditTriggers)
        vt.addWidget(self.tabla_p5)
        self.lbl_nota_p5 = QLabel(
            "Las cantidades de obra no dependen de los precios. Los dos diseños se costean con los mismos "
            "precios unitarios, así que el porcentaje de ahorro es la medida comparable entre puentes y en "
            "el tiempo; los soles solo valen para los precios usados.")
        self.lbl_nota_p5.setWordWrap(True)
        self.lbl_nota_p5.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        vt.addWidget(self.lbl_nota_p5)
        v.addWidget(g_tab, stretch=2)
        return contenedor

    def _llenar_tabla_p5(self, resultado: dict, ref: dict) -> None:
        from PyQt5.QtGui import QColor
        from PyQt5.QtWidgets import QTableWidgetItem
        C = UI_COLORS
        go, gr = resultado.get("mejor_diseno") or {}, ref.get("mejor_diseno") or {}
        qo, qr = resultado.get("cantidades") or {}, ref.get("cantidades") or {}
        filas = []
        for k, nom in (("B", "B: ancho de zapata (m)"), ("Lp", "Lp: punta (m)"), ("D", "D: espesor de zapata (m)"),
                       ("tinf", "t_inf: pantalla abajo (m)"), ("tsup", "t_sup: pantalla arriba (m)"),
                       ("hc", "hc: concreto ciclópeo (m)"), ("ov", "ov: vuelo del ciclópeo (m)"),
                       ("hdent", "h_dent: dentellón (m)")):
            filas.append((nom, go.get(k), gr.get(k), 2, False))
        if qo and qr:
            filas += [
                ("Concreto de zapata (m³)", qo["concreto_zapata_m3"], qr["concreto_zapata_m3"], 2, True),
                ("Concreto de pantalla, cajuela y parapeto (m³)", qo["concreto_pantalla_m3"], qr["concreto_pantalla_m3"], 2, True),
                ("Concreto ciclópeo (m³)", qo["ciclopeo_m3"], qr["ciclopeo_m3"], 2, True),
                ("Acero de refuerzo (kg)", qo["acero_kg"], qr["acero_kg"], 0, True),
                ("Encofrado (m²)", qo["encofrado_pantalla_m2"] + qo["encofrado_zapata_m2"],
                 qr["encofrado_pantalla_m2"] + qr["encofrado_zapata_m2"], 2, True),
                ("Excavación (m³)", qo["excavacion_m3"], qr["excavacion_m3"], 2, True),
                ("Relleno (m³)", qo["relleno_m3"], qr["relleno_m3"], 2, True),
            ]
        filas.append(("Costo directo (S/)", resultado.get("costo"), ref.get("costo"), 2, True))
        self.tabla_p5.setRowCount(len(filas))
        for i, (nom, vo, vr, dec, pct) in enumerate(filas):
            self.tabla_p5.setItem(i, 0, QTableWidgetItem(nom))
            fo = "-" if vo is None else f"{vo:,.{dec}f}"
            fr = "-" if vr is None else f"{vr:,.{dec}f}"
            self.tabla_p5.setItem(i, 1, QTableWidgetItem(fo))
            self.tabla_p5.setItem(i, 2, QTableWidgetItem(fr))
            if vo is None or vr is None:
                txt = "-"
            else:
                dif = vo - vr
                txt = f"{dif:+,.{dec}f}"
                if pct and abs(vr) > 1e-9:
                    txt += f" ({dif / vr * 100:+.1f} %)"
            it = QTableWidgetItem(txt)
            if pct and vo is not None and vr is not None and abs(vo - vr) > 1e-9:
                it.setForeground(QColor(C["success"] if vo < vr else C["warning"]))
            self.tabla_p5.setItem(i, 3, it)
        self.tabla_p5.resizeRowsToContents()

    def _actualizar_paso5_estribo_optimizado(self, params: dict, lado: str, titulo: str,
                                             caso=None, resultado: Optional[dict] = None) -> None:
        self.diagrama_optimo_p5.actualizar(params, titulo=f"Óptimo: {titulo}")
        C = UI_COLORS
        resultado = resultado or {}

        # Resumen del optimo (costo directo, D/C, beta)
        if resultado:
            if resultado.get("cumple"):
                bs = resultado.get("betas_sismo") or {}
                bmin = min((bs[k] for k in ("sli", "ecc", "bea") if k in bs), default=None)
                self.lbl_opt_p5_resumen.setText(
                    f"<b>Costo directo:</b> S/ {resultado['costo']:,.2f} por m · "
                    f"<b>D/C máx:</b> {resultado['dc_max']:.3f}"
                    + (f" · <b>β mín:</b> {bmin:.2f}" if bmin is not None else "")
                    + f" · <span style='color:{C['success']}'><b>cumple</b></span>"
                )
            else:
                self.lbl_opt_p5_resumen.setText(
                    f"<span style='color:{C['danger']}'><b>El óptimo no cumple</b></span> "
                    f"(violación = {resultado.get('violacion', 0):.4g}); revise el Paso 4."
                )

        if lado in ("Derecho", "Izquierdo") and caso is not None:
            from backend import orquestador as _orq
            import html as _html
            validacion = _orq.caso_validacion(caso)   # "ejemplo" o None
            if validacion:
                self.lbl_titulo_p5.setText(
                    f"Óptimo vs. estribo real del expediente de {validacion} (validación). "
                    "Los dos dibujos están a la misma escala."
                )
                self.panel_real_p5.setTitle(f"Estribo real (expediente {validacion})")
                titulo_ref = f"Real (expediente {validacion}): Estribo {lado}"
            else:
                self.lbl_titulo_p5.setText(
                    "Óptimo vs. diseño de referencia ingresado en el Paso 3. "
                    "Los dos dibujos están a la misma escala."
                )
                self.panel_real_p5.setTitle("Diseño de referencia (Paso 3)")
                titulo_ref = f"Referencia del Paso 3: Estribo {lado} · \"{caso.nombre}\""
            datos_ref = dict(caso.a_dict())   # incluye hc/ov/h_dent opcionales del Paso 3 (0 = no tiene)
            self.diagrama_real_p5.actualizar(datos_ref, titulo=titulo_ref)
            try:
                ev = _orq.evaluar_diseno_referencia(caso)
                self._llenar_tabla_p5(resultado, ev)
                d_ref = ev.get("desplante") or {}
                base_txt = (
                    f"<b>D/C máx:</b> {ev['dc_max']:.3f} · <b>β mín:</b> {ev['beta_min']:.2f} · "
                    f"<b>desplante:</b> {d_ref.get('margen', 0):.2f} m · "
                    f"<b>costo directo:</b> S/ {ev['costo']:,.2f} por m" if ev.get("costo") else ""
                )
                opt_ok = bool(resultado.get("cumple")) and resultado.get("costo")
                dif = ((resultado["costo"] - ev["costo"]) / ev["costo"] * 100) if (opt_ok and ev.get("costo")) else None
                if ev["cumple"]:
                    texto_ref = base_txt + f" · <span style='color:{C['success']}'><b>cumple</b></span>"
                    if dif is not None:
                        texto_ref += (f"<br>El óptimo cuesta {-dif:.1f} % menos que esta referencia, con los "
                                      "mismos precios unitarios." if dif <= 0 else
                                      f"<br><span style='color:{C['warning']}'>Atención: la referencia cumple y es "
                                      f"{dif:.1f} % más barata que el óptimo. Pruebe más población/iteraciones u "
                                      "otro algoritmo.</span>")
                else:
                    texto_ref = (
                        f"<span style='color:{C['danger']}'><b>El diseño de referencia no cumple:</b></span> "
                        + _html.escape("; ".join(ev["motivos"] or [f"D/C máx = {ev['dc_max']:.3f}"]))
                        + ".<br>" + base_txt
                    )
                    if dif is not None:
                        texto_ref += (
                            "<br>El óptimo es el diseño de menor costo que cumple todas las verificaciones "
                            f"({dif:+.1f} % frente a la referencia, que no cumple)."
                        )
            except Exception as exc:  # noqa: BLE001
                texto_ref = f"No se pudo evaluar el diseño de referencia: {exc}"
            self.lbl_real_p5_resumen.setText(texto_ref)
            # Punto 5h: MISMA escala en los dos dibujos.
            # Antes cada uno se ajustaba a su propio tamaño, asi que el real
            # (B = 5.35 m) se veia tan grande como el optimo (B ~ 9 m).
            # Ambos widgets tienen el mismo tamaño (stretch 1/1) y se les fija
            # la misma extension (la mayor de las dos).
            bo, ho = self.diagrama_optimo_p5.extension_propia()
            br, hr = self.diagrama_real_p5.extension_propia()
            ext = (max(bo, br), max(ho, hr))
            self.diagrama_optimo_p5.fijar_extension(*ext)
            self.diagrama_real_p5.fijar_extension(*ext)
            self.diagrama_real_p5.show()
            self.lbl_real_p5_no_disponible.hide()
        else:
            self.diagrama_optimo_p5.fijar_extension(None, None)
            self.diagrama_real_p5.hide()
            self.lbl_real_p5_resumen.setText("")
            self.lbl_real_p5_no_disponible.setText(
                "No hay diseño de referencia para comparar: el estribo "
                f"\"{lado}\" no corresponde a Derecho/Izquierdo (elija uno "
                "en el Paso 3)."
            )
            self.lbl_real_p5_no_disponible.show()

    def _on_modo(self, modo: str) -> None:
        """Tres modos del programa."""
        from core.caso import CasoDiseno
        if modo == "ejemplo":
            self.pantalla_entrada.cargar_caso_practico()
            self._mostrar("estribo")
            self.lbl_estado.setText("Caso práctico de ejemplo cargado: presione \"Ejecutar optimización\" (Normal) o, "
                                    "en el Paso 4 → Comparación, \"Comparar los tres algoritmos\".")
            return
        if modo == "disenar":
            # caso nuevo, sin referencias a ningun expediente
            self.pantalla_entrada._cargar_caso(CasoDiseno())
            self.pantalla_entrada.aplicar_modo("disenar")
            self._mostrar("proyecto")
            self.lbl_estado.setText("Modo 1: Diseñar y optimizar. Recorra los Pasos 1 a 5; en el Paso 3 revise "
                                    "solo los campos marcados en celeste (datos de su sitio).")
        elif modo == "verificar":
            self.pantalla_entrada._cargar_caso(CasoDiseno())
            self.pantalla_entrada.aplicar_modo("verificar")
            self._mostrar("estribo")
            self.pantalla_entrada.lbl_advertencias.setText(
                "Modo 2: Verificar un diseño existente. Escriba las medidas de su estribo (y, si tiene, ciclópeo y "
                "dentellón) y los datos de su sitio (campos en celeste), elija el estribo y presione \"Verificar "
                "este diseño (sin optimizar)\". El programa dice si cumple y si está sobredimensionado.")
        else:
            self.pantalla_biblioteca.recargar()
            self._mostrar("biblioteca")

    def _mostrar(self, clave: str) -> None:
        self.stack.setCurrentIndex(self._indices[clave])
        if clave in self._botones_nav:
            self._botones_nav[clave].setChecked(True)
        nombre_bonito = next(((f"{n}. {e}" if n else e) for n, _, e, c in self.PASOS if c == clave), clave)
        self.lbl_estado.setText(f"Paso activo: {nombre_bonito}")

    # ---------- Flujo Paso 2 (Socavación) -> Paso 3 (Estribo), paso automatico ----------
    def _on_prediccion_lista(self, ds_h: float, ds_abs_m: Optional[float], h_m: float,
                              lado_estribo: str = "") -> None:
        # Sincroniza tambien el diagrama rio-estribo-socavacion del Paso 1
        #: ese widget es una
        # instancia SEPARADA de DiagramaSocavacion (vive en
        # PantallaProyecto, no en PantallaPrediccion), asi que sin esto se
        # quedaba siempre en el estado vacio "Presiona 'Predecir ds/h'...",
        # aunque el usuario ya hubiera predicho en el Paso 2. Tambien se le
        # pasa `lado_estribo` para que resalte el mismo estribo evaluado.
        self._lado_ultima_prediccion = lado_estribo or None
        if hasattr(self.pantalla_proyecto, "diagrama"):
            self.pantalla_proyecto.diagrama.actualizar(
                ds_h=ds_h, ds_abs_m=None, h_m=None, lado_estribo=(lado_estribo or None),
            )
        if ds_h < 0:
            # Correccion  (prueba de robustez): un ds/h negativo no
            # se envia al Paso 3 (el predictor ya lo recorta a 0).
            self.lbl_estado.setText(
                f"ds/h = {ds_h:.4f} es negativo (sin sentido físico): NO se envió "
                "al Paso 3. Revise las variables de entrada del Paso 2."
            )
            return
        #  el Paso 2 ya no pide el tirante h;
        # se envia el ds/h adoptado y el Paso 3 lo convierte a metros con su
        # campo "Tirante de agua en el estribo h". El resultado vuelve por
        # PantallaEntrada.socavacion_convertida -> _on_socavacion_convertida.
        self.pantalla_entrada.sincronizar_lado_desde_prediccion(lado_estribo)
        self.pantalla_entrada.establecer_socavacion_relativa(ds_h)

    def _on_socavacion_convertida(self, ds_h: float, ds_m: Optional[float], h_m: float,
                                  avisos: str = "") -> None:
        """ el Paso 3 convirtio el ds/h a metros con su tirante."""
        self.pantalla_prediccion.mostrar_conversion(h_m, ds_m, avisos)
        if hasattr(self.pantalla_proyecto, "diagrama"):
            self.pantalla_proyecto.diagrama.actualizar(
                ds_h=ds_h, ds_abs_m=ds_m, h_m=(h_m if h_m > 0 else None),
                lado_estribo=getattr(self, "_lado_ultima_prediccion", None),
            )
        if ds_m is not None:
            self.lbl_estado.setText(
                f"ds/h = {ds_h:.4f} × h = {h_m:.3f} m (Paso 3) → ds = {ds_m:.2f} m en \"Socavación local\" "
                "del Paso 3 (la total = general + local)."
            )
        else:
            self.lbl_estado.setText(
                f"ds/h = {ds_h:.4f} enviado al Paso 3, pero falta el \"Tirante de agua en el estribo h\" "
                "del Paso 3 para expresarlo en metros."
            )

    # ---------- Flujo Paso 3 (Estribo) -> Paso 4 (Optimización) ----------
    def _on_solicitar_optimizacion(self, algoritmo: str, caso) -> None:
        params = self.pantalla_entrada.parametros_algoritmo()
        self._mostrar("optimizacion")
        self.tabs_optimizacion.setCurrentWidget(self.pantalla_optimizacion)
        lado = getattr(caso, "lado_estribo", None) or "sin elegir"
        self.lbl_estribo_actual.setText(
            f"Estribo en cálculo: {lado} · caso \"{caso.nombre}\" · algoritmo {algoritmo.upper()}"
        )
        self.lbl_estado.setText(
            f"Ejecutando {algoritmo.upper()} para \"{caso.nombre}\" en segundo plano "
            "(QThread, la interfaz no se congela)..."
        )
        try:
            self.pantalla_optimizacion.fijar_tiempo_final_estimado(self.pantalla_entrada.segundos_final_estimados())
            self.pantalla_optimizacion.iniciar(
                algoritmo, caso, pop=params.get("pop"), iteraciones=params.get("iteraciones"),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error al iniciar la optimización", str(exc))

    # ---------- Comparar los tres algoritmos ----------
    def _estimar_comparacion(self) -> str:
        from core.estimacion_tiempo import texto_duracion
        pe = self.pantalla_entrada
        seg = None
        if pe._medida:
            seg = sum(pe.segundos_estimados(p, i) or 0 for p, i in ((80, 160), (80, 160), (50, 160)))
        return (f"Tiempo estimado de las tres corridas: ~{texto_duracion(seg)} en esta PC (como máximo)."
                if seg else "Tiempo estimado: se calcula en el Paso 3 (mida una vez abriendo ese paso).")

    def _on_comparar_tres(self) -> None:
        pe = self.pantalla_entrada
        if self.pantalla_optimizacion.ocupada():
            QMessageBox.information(self, "Optimización en curso", "Espere a que termine la corrida actual.")
            return
        if not pe.combo_lado_estribo.currentData():
            QMessageBox.warning(self, "Falta elegir el estribo",
                                "Elija \"Derecho\" o \"Izquierdo\" en el Paso 3 antes de comparar.")
            self._mostrar("estribo")
            return
        try:
            caso = pe.construir_caso()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error en los datos", f"No se pudo construir el caso:\n{exc}")
            return
        from core.validador import caso_tiene_errores_bloqueantes
        err = caso_tiene_errores_bloqueantes(caso)
        if err:
            QMessageBox.warning(self, "Datos del caso inválidos", err)
            return
        from ui.pantalla_entrada import PARAMETROS_PRODUCCION
        corridas = [(a, PARAMETROS_PRODUCCION[a]["pop"], PARAMETROS_PRODUCCION[a]["iteraciones"])
                    for a in ("ga", "pso", "gwo")]
        self.pantalla_comparacion.limpiar()
        self.pantalla_optimizacion.fijar_tiempo_final_estimado(pe.segundos_final_estimados())
        lado = getattr(caso, "lado_estribo", None) or "sin elegir"
        self.lbl_estribo_actual.setText(f"Estribo en cálculo: {lado} · caso \"{caso.nombre}\" · GA, PSO y GWO")
        self.pantalla_optimizacion.iniciar_secuencia(caso, corridas)

    # ---------- Modo verificacion ----------
    def _on_solicitar_verificacion(self, caso) -> None:
        from PyQt5.QtWidgets import QApplication
        from backend import orquestador as _orq
        self._mostrar("optimizacion")
        self.tabs_optimizacion.setCurrentWidget(self.pantalla_verificacion)
        lado = getattr(caso, "lado_estribo", None) or "sin elegir"
        self.lbl_estribo_actual.setText(
            f"Verificación de diseño: Estribo {lado} · caso \"{caso.nombre}\" (sin optimizar)"
        )
        self.lbl_estado.setText("Verificando el diseño del Paso 3...")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        from core.norma_ui import etiquetar
        from core import envolvente_normas as en
        try:
            QApplication.processEvents()
            if self.pantalla_entrada.verificar_ambas_normas():
                #  las dos normas lado a lado (core/envolvente_normas.py); la pestaña
                # Verificación muestra las dos columnas y el veredicto de cada norma
                caso = en.marcar(caso, True)
                r = en.verificar_diseno(caso)
            else:
                r = _orq.verificar_diseno(caso)
                etiquetar(r, caso)
        except Exception as exc:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "No se pudo verificar el diseño", str(exc))
            return
        QApplication.restoreOverrideCursor()
        self.pantalla_pdf.actualizar(caso, r)          # antes de mostrar(): mostrar() emite el diagnóstico
        self.pantalla_verificacion.mostrar(caso, r)
        params = dict(caso.a_dict())
        params.update(r.get("mejor_diseno") or {})
        estado = "CUMPLE" if r["cumple"] else "NO CUMPLE"
        if r.get("por_norma"):
            estado = r.get("veredicto_normas", estado)
        self.diagrama_estribo.actualizar(
            params, titulo=f"Verificación · Estribo {lado} · \"{caso.nombre}\" · {estado}")
        self.lbl_estado.setText(f"Verificación terminada: {estado} (D/C máx = {r['dc_max']:.3f}).")

    def _mostrar_dos_normas(self, r1: dict, r2: dict) -> None:
        """Resultado de la verificación con ambas normas, lado a lado."""
        from core.resumen_diseno import texto_falta
        from ui.dialogo_html import DialogoHTML

        def col(r):
            bs = r.get("betas_sismo") or {}
            bmin = min((bs[k] for k in ("sli", "ecc", "bea") if k in bs), default=None)
            return [("Norma", (r.get("norma_texto") or "").replace("Norma: ", "")),
                    ("Veredicto", "CUMPLE" if r.get("cumple") else texto_falta(r.get("violacion"))),
                    ("D/C máxima", f"{r.get('dc_max', float('nan')):.3f}"),
                    ("Verificación que controla", str(r.get("dc_max_etiqueta", ""))),
                    ("β mínimo con sismo", f"{bmin:.2f}" if bmin is not None else "-")]
        a, b = col(r1), col(r2)
        filas = "".join(f"<tr><td><b>{x[0]}</b></td><td>{x[1]}</td><td>{y[1]}</td></tr>" for x, y in zip(a, b))
        DialogoHTML("Verificación con ambas normas",
                    f"<table border='1' cellpadding='6' cellspacing='0'>{filas}</table>", parent=self).exec_()

    # ---------- Ayuda por pantalla ----------
    def _mostrar_ayuda_paso(self, clave: str) -> None:
        titulo, html = AYUDA_POR_PASO[clave]
        DialogoHTML(titulo, html, parent=self).exec_()

    # ---------- Acerca de ----------
    def _mostrar_acerca(self) -> None:
        QMessageBox.information(
            self, "Acerca de",
            f"{APP_NAME}: Predicción de la socavación local y diseño del "
            "estribo mediante algoritmos de aprendizaje automático y "
            "optimización metaheurística\n\n"
            "Software de apoyo al artículo.\n\n"
            "Flujo de 5 pasos: 1. Proyecto (ubicación) → 2. Socavación local "
            "(XGBoost + PSO; métricas en los metadatos del modelo cargado) → 3. Diseño del estribo "
            "(AASHTO LRFD: empujes Coulomb / Mononobe-Okabe, capacidad "
            "portante, confiabilidad Monte Carlo) → 4. Optimización "
            "(GA/PSO/GWO, con Resultados / Confiabilidad / Comparación / "
            "Diagrama / Exportar PDF como pestañas) → 5. Estribo optimizado "
            "(óptimo frente al diseño de referencia del propio caso, a la "
            "misma escala). El método se validó con el expediente del "
            "Puente de ejemplo (Ayacucho).\n\n"
            "La socavación local predicha en el Paso 2 pasa automáticamente "
            "al Paso 3, donde se suma a la socavación general para obtener "
            "la socavación total de diseño (editable)."
        )

    # ---------- Cierre ----------
    def closeEvent(self, event: QCloseEvent) -> None:
        """Detiene explicitamente el QTimer de la animacion del agua del
        diagrama del Paso 2 antes de cerrar."""
        if hasattr(self, "pantalla_prediccion"):
            self.pantalla_prediccion.detener_animacion()
        if hasattr(self, "pantalla_proyecto"):
            self.pantalla_proyecto.detener_animacion()
        event.accept()

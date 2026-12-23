# -*- coding: utf-8 -*-
"""
ui/pantalla_entrada.py
Pantalla 1/6: formulario de entrada de datos del caso de diseno del estribo.
Cada campo corresponde 1:1 a un atributo de core.caso.CasoDiseno (ver ese
archivo para el detalle normativo de cada variable). Ningun campo viene
precargado a ejemplo por defecto salvo que el usuario presione el boton
"Cargar caso de validacion ejemplo" (criterio adoptado,  entrada
de proposito general, ver material no publicado
seccion 6.1) -- EXCEPTO las 4 cargas de la superestructura (PDC, PDW,
PLL+IM, BR, bloque "Cargas de la superestructura"), que SI arrancan con el
valor real de ejemplo desde  (criterio de diseno: evitar
que cada prueba del software obligue a tipear esos 4 numeros a mano; ver
core/caso.py y _build_cargas() para el detalle y la fuente).

La geometria (H, D, B, Lp, tsup, tinf, ...) que se ingresa aqui es solo
SEMILLA / referencia para el reporte "real vs. optimo": GA/PSO/GWO redisenan
por completo la geometria dentro del espacio de busqueda que
backend/motor/diseno_estribo.espacio(P, muro) deriva automaticamente de H
(ver ese archivo) -- esta pantalla no expone rangos de busqueda editables
porque el motor congelado no los parametriza por caso, solo por H/muro.

Emite la senal `solicitar_optimizacion(str, object)` (algoritmo, CasoDiseno)
cuando el usuario presiona "Ejecutar optimizacion"; main_window.py la conecta
a pantalla_optimizacion.iniciar() y cambia de pantalla.

 el Paso 2 ya no pide el tirante h; envia el ds/h adoptado y este
paso lo convierte a metros con su campo "Tirante de agua en el estribo h"
(establecer_socavacion_relativa -> establecer_socavacion_predicha).

INTEGRACION CON LA PANTALLA 1: el metodo
publico `establecer_socavacion_predicha(valor_m, ds_h, texto_origen)` lo
llama ui/main_window.py cuando PantallaPrediccion.prediccion_lista se
emite -- puebla `self._spins["scour"]` con el valor en metros predicho por
el Modulo A y actualiza `self.lbl_origen_scour` para que quede visible de
donde vino. El campo scour SIGUE siendo editable a mano despues (no se
deshabilita el QDoubleSpinBox): esto solo prellena un valor de partida, el
usuario puede sobrescribirlo (p.ej. al presionar "Cargar caso ejemplo",
que trae su propio scour real del expediente y pisa el valor predicho).
"""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QThread, QTimer, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from config import UI_COLORS
from core.caso import NOTA_CARGA_PEATONAL, CasoDiseno
from core.validador import (
    MAX_ITERACIONES, MAX_POBLACION, MIN_ITERACIONES, MIN_POBLACION,
    caso_tiene_errores_bloqueantes, validar_caso, validar_parametros_optimizador,
)
from ui.diagrama_estribo import DiagramaEstribo
from ui.spin_decimal import SpinDecimal

# Claves de geometria que alimentan el diagrama de referencia (punto 6,
# ): las mismas que usa ui/diagrama_estribo.py::DiagramaEstribo,
# ya presentes como spinboxes 1:1 en esta pantalla (ver _build_geometria()).
_CLAVES_DIAGRAMA = (
    "H", "D", "B", "Lp", "tinf", "tsup", "bpar", "hpar", "e1", "e2", "t1", "t2", "hlosa",
    "hc", "ov", "hdent", "bdent",
)

# Valores de PRODUCCION ya validados por el estudio de sensibilidad de
# hiperparametros (el proyecto, ; ver
# material no publicado): GA
# pop=80/gens=160, PSO n=50-80/its=160 (se usa 50, el valor "de fabrica" de
# diseno_estribo.py, documentado como ya suficiente). GWO comparte los
# defaults de PSO en backend/orquestador.py (mismo presupuesto, sin un
# estudio de sensibilidad propio documentado todavia). Antes, estos campos
# arrancaban vacios/"(default)" -- ambiguo y, si el usuario escribia 1, el
# motor se rompia (ver core/validador.py::MIN_POBLACION). Ahora se precargan
# con un valor YA PROBADO para que el usuario parta de ahi, no de un numero
# arbitrario.
# Presets de velocidad: (población, iteraciones).
# "Normal" = valores de producción del estudio de sensibilidad (GWO 50 x 160).
PRESETS_VELOCIDAD = {
    "rapida": ("Rápida (30 × 50)", {"ga": (30, 50), "pso": (30, 50), "gwo": (30, 50)}),
    "normal": ("Normal (80 × 160; GWO 50 × 160)", {"ga": (80, 160), "pso": (80, 160), "gwo": (50, 160)}),
    "precisa": ("Precisa (150 × 300)", {"ga": (150, 300), "pso": (150, 300), "gwo": (150, 300)}),
}


class _MedidorTiempo(QThread):
    """Mide UNA evaluación de prueba del motor en segundo plano (la primera
    vez carga torch y puede tardar unos segundos; no congela la ventana)."""
    listo = pyqtSignal(object)

    def __init__(self, caso, parent=None) -> None:
        super().__init__(parent)
        self.caso = caso

    def run(self) -> None:
        try:
            from core.estimacion_tiempo import medir_evaluacion
            self.listo.emit(medir_evaluacion(self.caso))
        except Exception:  # noqa: BLE001
            self.listo.emit(None)


#  tirante para convertir el ds/h del Paso 2 a metros. Valor por
# defecto = ejemplo, estribo DERECHO (h = 0.80 m; fila
# ejemplo/Der del dataset de entrenamiento), el mismo caso que traen por
# defecto el Paso 2 y este Paso 3 (CasoDiseno() = ejemplo DER). Antes vivia
# en el Paso 2 (DEFAULTS_EJEMPLO_DER["h"]).
TIRANTE_SOCAVACION_DEFECTO = 0.80


PARAMETROS_PRODUCCION = {
    "ga": dict(pop=80, iteraciones=160),
    # PSO 80 (antes 50): con 50 particulas el estribo IZQ de ejemplo quedaba
    # en D/C = 1.00001 con dos semillas distintas; con 80 cumple.
    "pso": dict(pop=80, iteraciones=160),
    "gwo": dict(pop=50, iteraciones=160),
}


# Limites DUROS de cada spinbox:
# antes todos los campos aceptaban de -1e6 a 1e6, asi que se podia escribir
# un peso unitario, una carga, una socavacion o un angulo NEGATIVO sin
# ningun aviso. Estos limites solo excluyen lo FISICAMENTE IMPOSIBLE
# (negativos, angulos fuera de 0-90/0-180 grados); el rango "razonable"
# (advertencia no bloqueante) sigue en core/validador.py::RANGOS, sin cambios.
# Campos no listados (cotas z_base / z_front, en msnm) quedan sin limite.
_LIMITES_SPIN = {
    "phi": (0.0, 89.9), "phif": (0.0, 89.9), "delta": (0.0, 89.9),
    "beta": (-89.9, 89.9), "theta": (0.1, 179.9),
}
_CLAVES_NO_NEGATIVAS = (
    "H", "scour", "scour_general", "scour_local", "D", "B", "Lp", "tsup", "tinf", "bpar", "hpar", "e1", "e2",
    "t1", "t2", "hlosa", "hc", "ov", "hdent", "bdent", "L_puente", "cf", "gf", "gfsat", "qadm", "qR_EMS", "gs", "gc",
    "gw", "PDC", "PDW", "PLL", "BR", "hBR", "PGA", "Fpga", "kh_fac", "fc", "fy",
)


def _limites_de(clave: str) -> tuple[float, float]:
    if clave in _LIMITES_SPIN:
        return _LIMITES_SPIN[clave]
    if clave in _CLAVES_NO_NEGATIVAS:
        return (0.0, 1e6)
    return (-1e6, 1e6)


def _spin(decimals=3, minimo=-1e6, maximo=1e6, paso=0.1, valor=0.0) -> QDoubleSpinBox:
    # SpinDecimal: acepta "0,5" y "0.5" (antes "0,5" se leia como 5, ver
    # ui/spin_decimal.py)
    s = SpinDecimal()
    s.setDecimals(decimals)
    s.setRange(minimo, maximo)
    s.setSingleStep(paso)
    s.setValue(valor)
    return s


class PantallaEntrada(QWidget):

    solicitar_optimizacion = pyqtSignal(str, object)  # (algoritmo, CasoDiseno)
    solicitar_verificacion = pyqtSignal(object)       # CasoDiseno (modo verificacion)
    # Emitida cada vez que cambia la geometria de referencia (ver
    # _actualizar_diagrama_referencia). criterio de diseno  este
    # dibujo "Vista previa de geometria (valores del formulario)" se probo
    # replicar tambien en el Paso 1 "Proyecto" (ui/pantalla_proyecto.py),
    # pero el proyecto decidio quitarlo de ahi:
    # en el Paso 1 resultaba confuso porque siempre mostraba los mismos
    # valores semilla sin relacion clara con lo que el usuario ingresa
    # despues en este Paso 3. La señal queda disponible por si otra
    # pantalla la necesita, pero ya no tiene listener en main_window.py.
    geometria_referencia_cambiada = pyqtSignal(dict)
    #  (ds_h, ds_m o None, h_m o 0.0, avisos) cada vez que el ds/h
    # recibido del Paso 2 se convierte a metros con el tirante de este paso
    # (al recibirlo o al cambiar el tirante). main_window.py lo devuelve al
    # Paso 2 (PantallaPrediccion.mostrar_conversion) y al diagrama del Paso 1.
    socavacion_convertida = pyqtSignal(float, object, float, str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spins: dict[str, QDoubleSpinBox] = {}
        # etiquetas de cada campo
        self._etiquetas: dict[str, tuple] = {}
        self._modo = "disenar"
        # "Costos unitarios (S/)" ahora vive en pantalla_optimizacion.py
        # (Paso 4). Mientras no se conecte esa pantalla (ver
        # conectar_panel_optimizacion()), se guarda aqui el ultimo dict
        # cargado como respaldo, para que construir_caso() siempre tenga un
        # valor valido.
        self._panel_optimizacion = None
        self._costos_actuales: dict[str, float] = {}
        # Punto 5k: valores de cargas de puente / cajuela guardados al
        # marcar "Es alero / muro", para restaurarlos al desmarcar.
        self._valores_antes_muro: Optional[dict] = None
        # Punto 5a: ultima socavacion local recibida del Paso 2 (None = no
        # se predijo en esta sesion); sirve para avisar si un "Cargar caso
        # ejemplo" la va a reemplazar.
        self._socavacion_predicha: Optional[float] = None
        #  ultimo ds/h adoptado recibido del Paso 2 (None = no se
        # predijo); se convierte a metros con self.spin_tirante_socav.
        self._ds_h_predicho: Optional[float] = None
        self._lado_estribo = None
        self._init_ui()
        self._cargar_caso(CasoDiseno())  # defaults = semilla ejemplo DER, editable
        self._actualizar_boton_ejecutar()
        self.aplicar_modo("disenar")

    # ---------- marcas: dato del sitio / valor típico ----------
    def norma_ambas(self) -> bool:
        """True si la norma elegida es "Ambas: MTC 2018 y AASHTO LRFD 2020 (envolvente)"."""
        return bool(getattr(self, "combo_norma", None) is not None and self.combo_norma.currentData() == "AMBAS")

    def verificar_ambas_normas(self) -> bool:
        return self.norma_ambas() or bool(getattr(self, "chk_ambas_normas", None) is not None
                                          and self.chk_ambas_normas.isChecked())

    def aplicar_modo(self, modo: str = "disenar") -> None:
        """Marca cada campo según core/valores_defecto.py: naranja = dato de su
        sitio que DEBE revisar; verde = valor típico documentado; lila = lo
        decide el optimizador (solo en el modo Diseñar; en Verificar las medidas
        del estribo pasan a celeste porque son el diseño que se revisa)."""
        import html as _html
        from core.valores_defecto import (CALCULADO, COLOR_CATEGORIA, SITIO, TEXTO_CATEGORIA, categoria,
                                          fuente)
        self._modo = modo
        if hasattr(self, "chk_ambas_normas"):
            self.chk_ambas_normas.setVisible(modo == "verificar")
        if hasattr(self, "btn_predim"):
            self.btn_predim.setVisible(modo == "disenar")
            self.lbl_predim.setVisible(modo == "disenar")
        for clave, (lbl, texto) in self._etiquetas.items():
            cat = categoria(clave, modo)
            if cat == CALCULADO:
                continue
            col = COLOR_CATEGORIA[cat]
            lbl.setTextFormat(Qt.RichText)
            lbl.setText(f"<span style='color:{col}'>■</span> {_html.escape(texto)}:")
            extra = f"{TEXTO_CATEGORIA[cat][0].upper()}{TEXTO_CATEGORIA[cat][1:]}. {fuente(clave)}"
            lbl.setToolTip(extra)
            spin = self._spins.get(clave)
            if spin is None:
                continue
            base = spin.property("tip_base")
            if base is None:
                base = spin.toolTip() or ""
                spin.setProperty("tip_base", base)
            spin.setToolTip((base + "\n\n" if base else "") + extra)
            if cat == SITIO:
                spin.setStyleSheet(f"QDoubleSpinBox {{ border: 2px solid {col}; background-color: #0B2A3A; }}")
            else:
                spin.setStyleSheet(f"QDoubleSpinBox {{ border: 1px solid {col}; }}")
        if hasattr(self, "combo_tipo_suelo"):
            self.combo_tipo_suelo.setStyleSheet(
                f"QComboBox {{ border: 2px solid {COLOR_CATEGORIA[SITIO]}; background-color: #0B2A3A; }}")
        if hasattr(self, "lbl_leyenda"):
            txt_opt = ("<span style='color:{c}'>■</span> lo decide el optimizador (B, Lp, D, t_inf, t_sup, hc, ov, "
                       "h_dent)").format(c=COLOR_CATEGORIA["optimiza"]) if modo == "disenar" else (
                       "las medidas del estribo (B, Lp, D, t_inf, t_sup, ciclópeo, dentellón) van en "
                       "<span style='color:{c}'>■ celeste</span>: escriba las de su diseño").format(c=COLOR_CATEGORIA[SITIO])
            self.lbl_leyenda.setText(
                f"<b>{'Modo Diseñar' if modo == 'disenar' else 'Modo Verificar'}:</b> "
                f"<span style='color:{COLOR_CATEGORIA[SITIO]}'>■ celeste</span> = dato de su sitio, debe revisarlo · "
                f"<span style='color:{COLOR_CATEGORIA['tipico']}'>■ verde</span> = valor típico documentado, puede "
                "dejarlo · " + txt_opt + ".")

    def _mostrar_valores_defecto(self) -> None:
        from core.valores_defecto import html_tabla_defectos
        from ui.dialogo_html import DialogoHTML
        DialogoHTML("Valores por defecto y su fuente", html_tabla_defectos(), parent=self).exec_()

    # ---------- enlace con el panel "Costos unitarios" del Paso 4 ----------
    def conectar_panel_optimizacion(self, pantalla_optimizacion) -> None:
        """Llamado por ui/main_window.py justo despues de crear ambas
        pantallas: enlaza esta pantalla con el panel de costos unitarios que
        ahora vive en pantalla_optimizacion.py (punto 3, criterio de diseno
        ). A partir de aqui, construir_caso() lee los costos
        directamente de ese panel, y _cargar_caso() (botones "Cargar caso
        ejemplo" / "Vaciar") empuja los valores del caso hacia el."""
        self._panel_optimizacion = pantalla_optimizacion
        self._panel_optimizacion.cargar_costos(self._costos_actuales)

    # ============================================================
    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

        layout.addWidget(self._build_barra_casos())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        # El scroll VERTICAL sigue disponible (el formulario es largo), pero
        # el HORIZONTAL se desactiva: con las etiquetas en word-wrap
        # (ver _campos_grid) el contenido ya cabe en el ancho disponible, asi
        # que una barra horizontal solo apareceria rota/cortada por el layout
        #.
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        contenedor = QWidget()
        form = QVBoxLayout(contenedor)
        form.setSpacing(8)

        form.addWidget(self._build_identificacion())
        form.addWidget(self._build_geometria())
        form.addWidget(self._build_suelo())
        form.addWidget(self._build_relleno_sismo())
        form.addWidget(self._build_cargas())
        # "Costos unitarios (S/)" se MOVIO al Paso 4 "Optimización" (requisito de
        # el proyecto,  tiene mas sentido verlos junto a los resultados
        # de la optimizacion, no aqui). El widget ahora vive en
        # ui/pantalla_optimizacion.py; esta pantalla solo guarda una
        # REFERENCIA a el (ver conectar_panel_optimizacion() mas abajo) para
        # poder leer/escribir costos_unitarios sin duplicar el modelo de
        # datos. El backend (backend/orquestador.py) nunca lee el widget
        # directamente: siempre pasa por CasoDiseno.costos_unitarios (dict),
        # asi que mover la presentacion visual no afecta como se calcula.
        form.addStretch(1)

        scroll.setWidget(contenedor)

        # ---- Punto 6: diagrama de geometria
        # DE REFERENCIA junto al formulario, no solo en resultados -- igual
        # que el dibujo acotado del Excel real de ejemplo. Reutiliza
        # ui/diagrama_estribo.py (ya existente para el Paso 4) mostrando los
        # valores SEMILLA que el usuario va llenando en este formulario,
        # actualizandose en vivo (ver _conectar_diagrama_referencia()). No
        # espera a que haya una optimizacion corrida.
        cuerpo = QHBoxLayout()
        cuerpo.addWidget(scroll, stretch=3)

        panel_diagrama = QGroupBox("Vista previa de geometría (valores del formulario)")
        pv = QVBoxLayout(panel_diagrama)
        self.diagrama_referencia = DiagramaEstribo()
        self.diagrama_referencia.setToolTip(
            "Geometría DE REFERENCIA: los valores semilla que usted ingresó "
            "arriba, dibujados a escala para ubicar visualmente cada campo "
            "(B, D, Lp, t_sup, t_inf, bpar, hpar, e1, e2, t1, t2, h_losa). "
            "GA/PSO/GWO rediseñan la geometría por completo; este dibujo NO "
            "es el resultado óptimo (ver pestaña \"Diagrama del estribo\" "
            "del Paso 4 para ese otro dibujo, con el mismo widget)."
        )
        pv.addWidget(self.diagrama_referencia, stretch=1)
        cuerpo.addWidget(panel_diagrama, stretch=2)

        layout.addLayout(cuerpo, stretch=1)

        layout.addWidget(self._build_barra_ejecutar())

        self._conectar_diagrama_referencia()

    # ---------- barra superior: casos de ejemplo ----------
    def _build_barra_casos(self) -> QWidget:
        # Punto 5d: antes todo iba en UNA sola fila
        # (nombre + casilla larga + combo + 3 botones) y, aun a 1600 px, el
        # campo "Nombre del caso" quedaba aplastado y los botones cortados.
        # Ahora son dos filas: (1) nombre + estribo; (2) casilla de muro +
        # botones de carga.
        grupo = QGroupBox("Caso de diseño")
        v = QVBoxLayout(grupo)
        v.setSpacing(6)
        h = QHBoxLayout()
        h2 = QHBoxLayout()
        v.addLayout(h)
        v.addLayout(h2)

        h.addWidget(QLabel("Nombre del proyecto / puente:"))
        self.txt_nombre = QLineEdit("Caso nuevo")
        self.txt_nombre.setMinimumWidth(320)
        self.txt_nombre.setToolTip(
            "Se copia del Paso 1 \"Proyecto\" (mismo nombre en los Pasos 1, 2 y 3). "
            "Puede editarlo; se usa en los resultados y en el reporte PDF."
        )
        h.addWidget(self.txt_nombre, stretch=1)

        self.chk_es_muro = QCheckBox("Es alero / muro de contención (sin cajuela ni cargas de puente)")
        self.chk_es_muro.setToolTip(
            "Al marcarla, PDC, PDW, PLL+IM y BR se ponen en 0 y la cajuela/parapeto "
            "(b_par, h_par, e1, e2, t1, t2, h_losa) se anula. Al desmarcarla se "
            "restauran los valores anteriores."
        )
        self.chk_es_muro.toggled.connect(self._on_toggle_muro)
        # criterio adoptado: el alcance del programa es SOLO
        # estribos en voladizo. Un alero / muro de contencion necesita otros
        # criterios (no recibe las cargas ni el sismo que transmite el
        # puente), asi que la casilla ya no se muestra y el caso siempre se
        # arma con es_muro=False (ver construir_caso / _cargar_caso). El
        # widget se conserva oculto para no tocar el resto de la logica.
        self.chk_es_muro.setVisible(False)
        self.chk_es_muro.setEnabled(False)

        h.addSpacing(16)
        h.addWidget(QLabel("Estribo que se está diseñando:"))
        self.combo_lado_estribo = QComboBox()
        self.combo_lado_estribo.addItem("(Seleccione)", None)
        self.combo_lado_estribo.addItem("Derecho", "Derecho")
        self.combo_lado_estribo.addItem("Izquierdo", "Izquierdo")
        self.combo_lado_estribo.setToolTip(
            "Obligatorio: indique si el cálculo es para el estribo derecho o "
            "izquierdo del puente. No se puede ejecutar la optimización sin "
            "elegir uno (evita confundir qué estribo se calculó)."
        )
        self.combo_lado_estribo.currentIndexChanged.connect(self._on_cambio_lado_estribo)
        self.combo_lado_estribo.setMinimumWidth(140)
        h.addWidget(self.combo_lado_estribo)

        h2.addStretch(1)

        btn_der = QPushButton("Cargar caso ejemplo (DER)")
        btn_der.setObjectName("info")
        btn_der.clicked.connect(lambda: self._cargar_caso(CasoDiseno.desde_ejemplo("DER"), desde_boton=True))
        h2.addWidget(btn_der)

        btn_izq = QPushButton("Cargar caso ejemplo (IZQ)")
        btn_izq.setObjectName("info")
        btn_izq.clicked.connect(lambda: self._cargar_caso(CasoDiseno.desde_ejemplo("IZQ"), desde_boton=True))
        h2.addWidget(btn_izq)

        btn_ej = QPushButton("Caso práctico de ejemplo (estribo de 7 m)")
        btn_ej.setObjectName("success")
        btn_ej.setToolTip("Carga un caso completo y realista para probar el programa de punta a punta: los datos del "
                          "caso de ejemplo sintético, estribo derecho (H = 7.00 m), con el predimensionamiento "
                          "clásico como geometría de partida. Luego presione \"Ejecutar optimización\" (Normal).")
        btn_ej.clicked.connect(self.cargar_caso_practico)
        h2.addWidget(btn_ej)

        btn_limpiar = QPushButton("Vaciar / por defecto")
        btn_limpiar.setObjectName("danger")
        btn_limpiar.clicked.connect(lambda: self._cargar_caso(CasoDiseno(), desde_boton=True))
        h2.addWidget(btn_limpiar)
        for b in (btn_der, btn_izq, btn_ej, btn_limpiar):
            b.setMinimumWidth(b.sizeHint().width())

        # Leyenda de marcas: qué campos son datos del sitio y cuáles típicos
        h3 = QHBoxLayout()
        self.lbl_leyenda = QLabel("")
        self.lbl_leyenda.setWordWrap(True)
        self.lbl_leyenda.setTextFormat(Qt.RichText)
        h3.addWidget(self.lbl_leyenda, stretch=1)
        btn_def = QPushButton("Valores por defecto y su fuente...")
        btn_def.setObjectName("info")
        btn_def.setToolTip("Tabla de todos los valores con que arranca un caso nuevo, su categoría (dato del sitio "
                           "o típico) y su fuente normativa o documental, más los precios y factores normativos.")
        btn_def.clicked.connect(self._mostrar_valores_defecto)
        h3.addWidget(btn_def)
        v.addLayout(h3)
        return grupo

    # ---------- identificacion / algoritmo ----------
    def _build_identificacion(self) -> QWidget:
        grupo = QGroupBox("Algoritmo de optimización")
        v_id = QVBoxLayout(grupo)
        h = QHBoxLayout()
        v_id.addLayout(h)
        h_norma = QHBoxLayout()          # segunda fila: norma y material de apoyo
        v_id.addLayout(h_norma)
        h_suelo = QHBoxLayout()          # tercera fila: material de apoyo (Manual MTC 2018)
        v_id.addLayout(h_suelo)
        h_beta = QHBoxLayout()           # cuarta fila: casilla opcional de β
        v_id.addLayout(h_beta)
        h.addWidget(QLabel("Algoritmo:"))
        self.combo_algoritmo = QComboBox()
        self.combo_algoritmo.addItem("Algoritmo Genético (GA)", "ga")
        self.combo_algoritmo.addItem("Particle Swarm Optimization (PSO)", "pso")
        self.combo_algoritmo.addItem("Grey Wolf Optimizer (GWO)", "gwo")
        self.combo_algoritmo.currentIndexChanged.connect(self._on_cambio_algoritmo)
        h.addWidget(self.combo_algoritmo)

        #  Población/manada e Iteraciones se muestran en la
        # barra inferior, junto al botón "Ejecutar optimización" (ver _build_barra_ejecutar).
        self.lbl_pop = QLabel(f"Población/manada ({MIN_POBLACION}-{MAX_POBLACION}):")
        self.spin_pop = QSpinBox()
        # Rango = [MIN_POBLACION, MAX_POBLACION] (core/validador.py):
        # - Minimo: GA/PSO/GWO necesitan una poblacion minima para operar
        #   (con pop=1 el motor congelado revienta con "list index out of
        #   range" -- bug real reportado por el proyecto, ver backend/orquestador.py).
        # - Maximo: valores mayores a 160 no mejoran el resultado (estudio de
        #   sensibilidad de hiperparametros) y el proyecto pidio un tope para que
        #   un error de tipeo (un cero de mas) no deje la app corriendo horas
        #   sin que el usuario se de cuenta.
        # El spinbox ya NO deja salir de ese rango desde la UI.
        self.spin_pop.setRange(MIN_POBLACION, MAX_POBLACION)
        self.spin_pop.setToolTip(
            f"Tamaño de la población (GA) o del enjambre/manada (PSO/GWO). "
            f"Mínimo {MIN_POBLACION}: por debajo de eso el algoritmo no tiene "
            f"suficiente diversidad para cruzar/mutar y, con valores muy "
            f"chicos (p.ej. 1), el motor falla internamente. Máximo "
            f"{MAX_POBLACION}: valores mayores no mejoran el resultado según "
            f"el estudio de sensibilidad de hiperparámetros y solo consumen "
            f"tiempo de cómputo adicional (riesgo de un error de tipeo, p.ej. "
            f"un cero de más). Se precarga con el valor de producción validado "
            f"por ese mismo estudio al elegir el algoritmo."
        )
        self.lbl_iter = QLabel(f"Iteraciones ({MIN_ITERACIONES}-{MAX_ITERACIONES}):")
        self.spin_iter = QSpinBox()
        self.spin_iter.setRange(MIN_ITERACIONES, MAX_ITERACIONES)
        self.spin_iter.setToolTip(
            f"Número de generaciones (GA) o iteraciones (PSO/GWO). Mínimo "
            f"{MIN_ITERACIONES}: con menos, el algoritmo apenas se mueve del "
            f"punto inicial. Máximo {MAX_ITERACIONES}: el estudio de "
            f"sensibilidad de hiperparámetros muestra que el costo final no "
            f"cambia entre 80, 160, 240 y 320 iteraciones (el optimizador ya "
            f"convergió antes); valores mayores solo consumen tiempo "
            f"innecesario. Se precarga con el valor de producción validado "
            f"por ese estudio al elegir el algoritmo."
        )
        h.addWidget(QLabel("(población e iteraciones: abajo ↓)"))

        # Criterio de diseño: con
        # confiabilidad (por defecto) o solo determinista AASHTO, sin beta.
        #  (criterio por defecto = cumplir LRFD de la norma; β se calcula y se
        # muestra siempre, pero solo se exige si el usuario marca la casilla). El combo
        # se conserva oculto porque el resto de la pantalla lee su valor.
        self.combo_criterio = QComboBox()
        self.combo_criterio.addItem("Cumplir LRFD de la norma (β se calcula e informa)", "determinista")
        self.combo_criterio.addItem("LRFD de la norma + confiabilidad β ≥ 3.0", "confiabilidad")
        self.combo_criterio.setCurrentIndex(0)
        self.combo_criterio.setVisible(False)
        h.addWidget(self.combo_criterio)
        self.chk_beta = QCheckBox("Exigir confiabilidad β ≥ 3.0 (criterio adicional, no exigido por la norma)")
        self.chk_beta.setChecked(False)
        self.chk_beta.setToolTip(
            "Desmarcada (recomendado): el diseño debe cumplir las verificaciones LRFD de la norma elegida "
            "(D/C ≤ 1, acero, reglas de forma y desplante bajo la socavación), como pide la norma; el índice de "
            "confiabilidad β se calcula y se muestra siempre. Marcada: además exige β ≥ 3.0 en deslizamiento, "
            "excentricidad y capacidad portante; es un criterio adicional que la norma no pide y suele encarecer "
            "el diseño.")
        self.chk_beta.toggled.connect(
            lambda on: self.combo_criterio.setCurrentIndex(
                self.combo_criterio.findData("confiabilidad" if on else "determinista")))
        self.combo_criterio.currentIndexChanged.connect(
            lambda _i: self.chk_beta.setChecked(self.combo_criterio.currentData() == "confiabilidad"))
        h_beta.addWidget(self.chk_beta)
        h_beta.addStretch(1)

        # Norma de diseño
        from core.norma_ui import AYUDA_NORMA, NORMA_DEFECTO_UI, NORMAS_UI, SUELOS_MTC
        h_norma.addWidget(QLabel("Norma de diseño:"))
        self.combo_norma = QComboBox()
        for clave, texto in NORMAS_UI.items():
            self.combo_norma.addItem(texto, clave)
        self.combo_norma.setCurrentIndex(self.combo_norma.findData(NORMA_DEFECTO_UI))
        self.combo_norma.setToolTip(AYUDA_NORMA)
        self.combo_norma.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.combo_norma.setMinimumContentsLength(44)
        h_norma.addWidget(self.combo_norma)
        self.lbl_suelo_mtc = QLabel("Material de apoyo (Tabla 2.8.1.1.12.6-1):")
        h_suelo.addWidget(self.lbl_suelo_mtc)
        self.combo_suelo_mtc = QComboBox()
        for clave, texto in SUELOS_MTC.items():
            self.combo_suelo_mtc.addItem(texto, clave)
        self.combo_suelo_mtc.setCurrentIndex(self.combo_suelo_mtc.findData("arena"))
        self.combo_suelo_mtc.setToolTip("Elija el material sobre el que se vacía la zapata según el estudio de suelos. "
                                        "Si no lo sabe, deje Arena o grava: da los factores más bajos de la tabla.")
        h_suelo.addWidget(self.combo_suelo_mtc, stretch=1)
        h_norma.addStretch(1)
        self.combo_norma.currentIndexChanged.connect(self._on_cambio_norma)

        h.addStretch(1)
        self._on_cambio_algoritmo()  # precarga con los valores de produccion de GA (item inicial)
        return grupo

    def _on_cambio_algoritmo(self) -> None:
        """Al elegir GA/PSO/GWO, precarga Población/manada e Iteraciones con
        los valores de PRODUCCIÓN ya validados (ver PARAMETROS_PRODUCCION
        arriba), en vez de dejar el campo vacío/en un default ambiguo. El
        usuario puede seguir editando el número a mano después."""
        alg = self.combo_algoritmo.currentData() or "ga"
        prod = PARAMETROS_PRODUCCION.get(alg, PARAMETROS_PRODUCCION["ga"])
        self.spin_pop.setValue(prod["pop"])
        self.spin_iter.setValue(prod["iteraciones"])

    # ---------- geometria de referencia ----------
    def _build_geometria(self) -> QWidget:
        grupo = QGroupBox("Geometría del cauce / cota / semilla de referencia")
        grid = QGridLayout(grupo)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        especificaciones = [
            ("H", "H: Altura total del estribo, desde la base de la zapata hasta la rasante (m)", 2, 0.05),
            ("z_base", "Cota de desplante de la zapata del estribo (msnm)", 2, 0.5),
            ("z_front", "Cota del terreno natural al pie del estribo, lado del cauce (msnm)", 2, 0.5),
            ("cota_name", "NAME: Nivel de aguas máximas extraordinarias del río (msnm)", 2, 0.5),
            ("scour_general", "Socavación general del cauce (m)", 2, 0.05),
            ("scour_local", "Socavación local en el estribo (m; la predice el Paso 2 o la escribe usted desde su estudio)", 2, 0.05),
            ("scour", "Socavación total de diseño = general + local (m; calculada, no editable)", 2, 0.1),
            ("D", "D: Espesor (altura) de la zapata, dimensión semilla de referencia (m)", 2, 0.05),
            ("B", "B: Ancho total de la zapata, dimensión semilla de referencia (m)", 2, 0.05),
            ("Lp", "Lp: Longitud de la punta de la zapata (lado del cauce), dimensión semilla de referencia (m)", 2, 0.05),
            ("tsup", "t_sup: Espesor superior de la pantalla del estribo, dimensión semilla de referencia (m)", 2, 0.05),
            ("tinf", "t_inf: Espesor inferior de la pantalla del estribo, dimensión semilla de referencia (m)", 2, 0.05),
            # Punto 5j: etiquetas aclaradas, mismas
            # variables. PARAPETO = muro delgado vertical en el borde
            # posterior, que contiene el relleno detras del tablero.
            # CAJUELA = bloque ancho bajo el parapeto donde se apoya la viga
            # (alto e1), con cartelas inferiores (alto e2) que vuelan t1
            # hacia el cauce y t2 hacia el relleno. El sentido de t1/t2 es
            # el de backend/motor/motor_estribo.geometria(): la cajuela va
            # de x = Lp+tinf-tsup-t1 (cauce) a x = Lp+tinf+t2 (relleno); las
            # etiquetas anteriores tenian t1/t2 invertidos.
            ("bpar", "b_par: Espesor del PARAPETO, el muro delgado que contiene el relleno detrás del tablero (m)", 2, 0.05),
            ("hpar", "h_par: Altura del PARAPETO, desde el asiento de la cajuela hasta la rasante (m)", 3, 0.01),
            ("e1", "e1: Altura de la CAJUELA, el bloque donde se apoya la viga, bajo el parapeto (m)", 2, 0.05),
            ("e2", "e2: Altura de las cartelas (chaflanes) bajo la cajuela (m)", 2, 0.05),
            ("t1", "t1: Vuelo de la cajuela hacia el cauce, más allá de la pantalla (m)", 2, 0.05),
            ("t2", "t2: Vuelo de la cajuela hacia el relleno, más allá de la pantalla (m)", 2, 0.05),
            ("hlosa", "h_losa: Espesor de la losa de aproximación (m)", 2, 0.01),
            ("cota_terreno", "Cota del terreno natural para el cálculo de excavación (msnm; 0 = usa la cota de terreno al pie, z_front)", 2, 0.5),
            # Auditoria normativa A4: agua media en Evento Extremo I
            ("cota_agua_media", "Cota del nivel de agua medio para el sismo (msnm; NAMO o estiaje, AASHTO C11.5.6; 0 = usa el NAME)", 2, 0.5),
            # Opcionales: cimentacion
            # especial del diseño de referencia. 0 = no existe.
            ("hc", "hc: Altura de concreto ciclópeo bajo la zapata (m; opcional, 0 = no tiene)", 2, 0.25),
            ("ov", "ov: Vuelo del concreto ciclópeo a cada lado de la zapata (m; opcional)", 2, 0.25),
            ("hdent", "h_dent: Altura del dentellón bajo la zapata (m; opcional, 0 = no tiene)", 2, 0.25),
            ("bdent", "b_dent: Ancho del dentellón (m; opcional, 0.60 si no se indica)", 2, 0.05),
        ]
        self._campos_grid(grid, especificaciones, negrita=True)

        # Total = general + local, calculado (punto 5a)
        total = self._spins["scour"]
        total.setReadOnly(True)
        total.setButtonSymbols(QDoubleSpinBox.NoButtons)
        total.setFocusPolicy(Qt.NoFocus)
        total.setStyleSheet(f"color: {UI_COLORS['accent_3']}; font-weight: bold;")
        total.setToolTip(
            "Socavación TOTAL de diseño = socavación general + socavación local "
            "(Manual de Puentes MC-04-16; la contracción en los estribos de ejemplo es 0). "
            "Es la que usa el motor. No se edita aquí: cambie la general o la local."
        )
        self._spins["scour_general"].setToolTip(
            "Socavación general del cauce (Lischtvan-Lebediev u otro método del estudio "
            "hidráulico; incluya aquí la de contracción si la hay). ejemplo: 0.90 m "
            "."
        )
        self._spins["scour_local"].setToolTip(
            "Socavación local al pie del estribo. Si predice en el Paso 2, el valor se "
            "copia aquí solo; pero el campo es libre: para verificar un diseño existente "
            "puede escribir la socavación local de su propio estudio (por ejemplo, la "
            "calculada con Froehlich o HEC-18). ejemplo DER: 1.10 m (Froehlich)."
        )
        self._spins["cota_agua_media"].setToolTip(
            "AASHTO C11.5.6 (p. 11-12): en Evento Extremo I (sismo) no se usa el nivel máximo del agua sino el "
            "nivel medio. Escriba la cota del nivel medio (NAMO) o de estiaje. ejemplo: 3492.80 msnm, fondo "
            "mínimo del cauce, usado como aproximación del nivel en estiaje. En 0 se usa el NAME "
            "(conservador). En Resistencia y Servicio se usa siempre el NAME.")
        for clave, tip in (
            ("hc", "Opcional. Concreto ciclópeo bajo la zapata en el diseño que se quiere verificar. "
                   "0 = no tiene. La optimización decide hc por su cuenta."),
            ("ov", "Opcional. Cuánto sobresale el ciclópeo a cada lado de la zapata (no mayor que hc)."),
            ("hdent", "Opcional (muchos diseños no lo usan). Dentellón: diente bajo la zapata que ayuda "
                      "contra el deslizamiento. 0 = no tiene. La optimización decide si conviene."),
            ("bdent", "Opcional. Ancho del dentellón; si h_dent > 0 y se deja en 0, se usa 0.60 m "
                      "(el mismo ancho que usa la optimización)."),
        ):
            self._spins[clave].setToolTip(tip)
        self._spins["cota_name"].setToolTip(
            "Cota del nivel de aguas máximas extraordinarias (NAME) del estudio "
            "hidrológico. Fija el nivel de agua para la subpresión y los empujes: "
            "hw = NAME - cota de desplante. ejemplo (ilustrativo): 3494.00 msnm."
        )
        self._spins["cota_terreno"].setToolTip(
            "Cota del terreno natural desde donde se excava (volumen de excavación del "
            "costo). ejemplo: 3496.00 msnm. "
            "Si se deja en 0 se usa la cota de terreno al pie (z_front)."
        )
        for clave in ("scour_general", "scour_local"):
            self._spins[clave].valueChanged.connect(self._actualizar_scour_total)

        # ----  tirante para convertir el
        # ds/h del Paso 2 a metros. Antes se pedia en el Paso 2 (spin_h); el
        # Paso 2 ahora pide solo las 5 variables del modelo. NO entra al
        # motor del estribo ni a CasoDiseno: solo convierte ds/h -> ds. Es el
        # tirante del flujo junto al estribo en la crecida de diseño (el mismo
        # h con que se calcularon Fr, L/h y d50/h), no NAME - cota de desplante. ----
        fila_tirante = (len(especificaciones) + 1) // 2
        lbl_tir = QLabel("Tirante de agua en el estribo h para la socavación local (m; convierte el ds/h "
                         "del Paso 2 a metros: ds = h × ds/h):")
        lbl_tir.setWordWrap(True)
        f_t = lbl_tir.font(); f_t.setBold(True); lbl_tir.setFont(f_t)
        grid.addWidget(lbl_tir, fila_tirante, 0)
        self.spin_tirante_socav = _spin(decimals=3, minimo=0.0, maximo=50.0, paso=0.05)
        self.spin_tirante_socav.setSpecialValueText("(no ingresado)")
        self.spin_tirante_socav.setValue(TIRANTE_SOCAVACION_DEFECTO)
        self.spin_tirante_socav.setStyleSheet(
            "QDoubleSpinBox { border: 2px solid #29B6F6; background-color: #0B2A3A; }")
        self.spin_tirante_socav.setToolTip(
            "Tirante del flujo junto al estribo en la crecida de diseño, del estudio hidráulico: el mismo h "
            "con que se calcularon Fr = V/√(g·h), L/h y d50/h en el Paso 2. Sirve solo para expresar en metros "
            "la socavación local predicha (ds = h × ds/h, redondeado hacia arriba al múltiplo de 0.05 m); no "
            "entra al diseño del estribo. No es NAME − cota de desplante.\n"
            "Ejemplo: h = 0.80 m y ds/h = 1.50 dan ds = 1.20 m.\n"
            "Si lo cambia después de predecir, la socavación local se recalcula (salvo que la haya "
            "escrito a mano).")
        self.spin_tirante_socav.valueChanged.connect(self._on_tirante_socav_cambiado)
        grid.addWidget(self.spin_tirante_socav, fila_tirante, 1)

        # Nota: el cuadro naranja largo
        # que explicaba que esta geometria es solo semilla/referencia se
        # quito del flujo principal; la misma informacion sigue disponible
        # como tooltip del grupo y en el menu Ayuda -> "Paso 3" (ver
        # ui/ayuda.py).
        grupo.setToolTip(
            "Estas dimensiones son solo la geometría de REFERENCIA/semilla "
            "(para el reporte óptimo vs. real). GA/PSO/GWO rediseñan B, Lp, D, "
            "t_inf, t_sup, hc, ov y h_dent por completo dentro de un espacio de "
            "búsqueda que el motor deriva automáticamente de H (no es editable "
            "aquí). Ver menú Ayuda → \"Paso 3: Diseño del estribo\" para más "
            "detalle."
        )

        # ---- origen del valor de "scour" (fusion SOCAV-PERÚ): deja explicito
        # si el numero en el campo vino de la Pantalla 1 (prediccion ds/h,
        # Modulo A) o de un caso cargado/editado a mano -- esto SI es
        # informacion funcional/dinamica (cambia segun lo que hizo el
        # usuario), no una nota estatica, asi que se mantiene visible. ----
        self.lbl_origen_scour = QLabel(
            "Socavación: valores por defecto / editados manualmente "
            "(aún no se predijo la socavación local en el Paso 2 de esta sesión)."
        )
        self.lbl_origen_scour.setWordWrap(True)
        self.lbl_origen_scour.setObjectName("advertencia")
        grid.addWidget(self.lbl_origen_scour, (len(especificaciones) + 1) // 2 + 1, 0, 1, 4)
        # Auditoria normativa A3: socavacion que se combina con el sismo
        h_ss = QHBoxLayout()
        lbl_ss = QLabel("Socavación que se combina con el sismo (Evento Extremo I):")
        f_ss = lbl_ss.font(); f_ss.setBold(True); lbl_ss.setFont(f_ss)
        h_ss.addWidget(lbl_ss)
        self.combo_socav_sismo = QComboBox()
        self.combo_socav_sismo.addItem("Mitad de la socavación total (AASHTO C3.4.1)", "mitad")
        self.combo_socav_sismo.addItem("Solo la socavación general o degradación (AASHTO C3.4.1)", "general")
        self.combo_socav_sismo.addItem("Socavación total (más conservador que AASHTO)", "total")
        self.combo_socav_sismo.setToolTip(
            "AASHTO C3.4.1 (p. 3-11): la socavación local y por contracción no se combina con el sismo; se "
            "considera la degradación del cauce o, como alternativa, la mitad de la socavación total. En "
            "Resistencia y Servicio se usa siempre la socavación total."
        )
        h_ss.addWidget(self.combo_socav_sismo, stretch=1)
        grid.addLayout(h_ss, (len(especificaciones) + 1) // 2 + 2, 0, 1, 4)
        # Ciclopeo opcional
        self.chk_ciclopeo = QCheckBox(
            "Permitir mejoramiento de la cimentación con concreto ciclópeo (falsa zapata) al optimizar")
        f_c = self.chk_ciclopeo.font(); f_c.setBold(True); self.chk_ciclopeo.setFont(f_c)
        self.chk_ciclopeo.setToolTip(
            "El concreto ciclópeo es una capa de concreto simple con piedra grande que se vacía bajo la zapata. "
            "Se usa para llegar a un suelo más resistente o al nivel de desplante bajo la socavación sin "
            "profundizar la zapata de concreto armado. Se presupuesta como una partida de mejoramiento de zapata con concreto ciclópeo "
            "(f'c = 175 kg/cm2 con 50 % de piedra). "
            "Marcada: el optimizador puede usarlo, con alto hc de hasta 1.50 m y vuelo ov de hasta 1.00 m (o lo "
            "que use el expediente, si es más). Desmarcada: hc = ov = 0, la zapata se apoya directamente en el "
            "suelo. Viene marcada solo en los casos cuyo expediente tiene ciclópeo (si el caso lo trae).")
        grid.addWidget(self.chk_ciclopeo, (len(especificaciones) + 1) // 2 + 3, 0, 1, 2)
        h_dt = QHBoxLayout()
        self.chk_dentellon = QCheckBox("Permitir dentellón")
        self.chk_dentellon.setChecked(True)
        self.chk_dentellon.setToolTip("Si la desmarca, el optimizador diseña sin dentellón (h_dent = 0). Sirve para "
                                      "comparar el costo con y sin dentellón.")
        self.chk_encofrar_dent = QCheckBox("Cobrar encofrado del dentellón")
        self.chk_encofrar_dent.setToolTip("Por defecto el diente se vacía contra el terreno y no lleva encofrado.")
        h_dt.addWidget(self.chk_dentellon)
        h_dt.addWidget(self.chk_encofrar_dent)
        self.chk_ampliado = QCheckBox("Ampliar el espacio de búsqueda")
        self.chk_ampliado.setChecked(True)
        self.chk_ampliado.setToolTip(
            "Marcado (por defecto): B hasta 2.00H, dentellón más alto (hasta 0.40H o 4.00 m) y de ancho variable, "
            "de 0.60 a 1.50 m; así el optimizador tiene más opciones para cumplir las dos normas (por ejemplo, con "
            "sismo fuerte y el NAME en el Evento Extremo). Desmarcado: B de 0.50H a 1.60H y dentellón de 0.60 m "
            "de ancho.")
        h_dt.addWidget(self.chk_ampliado)
        h_dt.addStretch(1)
        grid.addLayout(h_dt, (len(especificaciones) + 1) // 2 + 3, 2, 1, 2)
        # Predimensionamiento clásico: llena los
        # campos lila con la regla que usa el propio motor
        # (backend/motor/diseno_estribo.predimensionar, la del Excel del expediente).
        h_pre = QHBoxLayout()
        self.btn_predim = QPushButton("Sugerir predimensionamiento")
        self.btn_predim.setObjectName("info")
        self.btn_predim.setToolTip(
            "Llena B, Lp, D, t_inf y t_sup con el predimensionamiento clásico a partir de H (B = 2H/3, D = 0.1H, "
            "Lp = B/3, t_inf = 0.1H, t_sup = H/24 con mínimo 0.30 m; redondeado hacia arriba a 0.05 m), la misma "
            "regla clásica de predimensionamiento de estribos. "
            "Ciclópeo y dentellón quedan en 0. Es solo un punto de partida: el optimizador busca las dimensiones "
            "definitivas.")
        self.btn_predim.clicked.connect(lambda: self.sugerir_predimensionamiento(preguntar=False))
        h_pre.addWidget(self.btn_predim)
        self.lbl_predim = QLabel("")
        self.lbl_predim.setWordWrap(True)
        self.lbl_predim.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        h_pre.addWidget(self.lbl_predim, stretch=1)
        grid.addLayout(h_pre, (len(especificaciones) + 1) // 2 + 4, 0, 1, 4)
        self._predim_usado = False
        self._predim_H = None
        self._spins["H"].editingFinished.connect(self._on_H_editado)
        return grupo

    # ---------- predimensionamiento clásico ----------
    def predimensionamiento(self, H: float) -> dict:
        """Llama a la regla del motor tal cual (diseno_estribo.predimensionar)."""
        from backend.motor.diseno_estribo import predimensionar
        q = predimensionar({"H": float(H)})
        return {k: round(float(q[k]), 2) for k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")}

    def sugerir_predimensionamiento(self, preguntar: bool = False, mostrar: bool = True) -> Optional[dict]:
        H = self._spins["H"].value()
        if H <= 0:
            QMessageBox.warning(self, "Falta H", "Escriba primero la altura total del estribo H (m).")
            return None
        pre = self.predimensionamiento(H)
        for k, v in pre.items():
            if k in self._spins:
                self._spins[k].setValue(v)
        self._predim_usado = True
        self._predim_H = H
        msj = (f"Predimensionamiento clásico para H = {H:.2f} m: B = {pre['B']:.2f} m, Lp = {pre['Lp']:.2f} m, "
               f"D = {pre['D']:.2f} m, t_inf = {pre['tinf']:.2f} m, t_sup = {pre['tsup']:.2f} m. Es solo un punto "
               "de partida: el optimizador buscará las dimensiones definitivas.")
        self.lbl_predim.setText(msj)
        if mostrar:
            QMessageBox.information(self, "Predimensionamiento sugerido", msj)
        self._programar_estimacion()
        return pre

    def _on_H_editado(self) -> None:
        """Si ya se usó la sugerencia y cambia H, ofrece actualizarla."""
        H = self._spins["H"].value()
        if not self._predim_usado or self._modo != "disenar" or self._predim_H is None:
            return
        if abs(H - self._predim_H) < 1e-9 or H <= 0:
            return
        r = QMessageBox.question(
            self, "H cambió", f"H cambió de {self._predim_H:.2f} m a {H:.2f} m. ¿Actualizar el predimensionamiento "
            "(B, Lp, D, t_inf, t_sup) para la nueva altura?", QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if r == QMessageBox.Yes:
            self.sugerir_predimensionamiento(mostrar=False)
        else:
            self._predim_H = H

    # ---------- suelo de fundacion + relleno estructural ----------
    def _build_suelo(self) -> QWidget:
        grupo = QGroupBox("Suelo de fundación (EMS)")
        grid = QGridLayout(grupo)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        especificaciones = [
            ("phif", "φ_f: Ángulo de fricción interna del suelo de fundación (°)", 2, 0.5),
            ("cf", "c_f: Cohesión del suelo de fundación (t/m²)", 2, 0.1),
            ("gf", "γ_f: Peso unitario natural del suelo de fundación (t/m³)", 3, 0.01),
            ("gfsat", "γ_f,sat: Peso unitario saturado del suelo de fundación (t/m³)", 3, 0.01),
            ("qadm", "q_adm: Presión admisible del suelo de fundación (t/m²)", 2, 0.5),
            ("qR_EMS", "q_R EMS: Presión resistente del Estudio de Mecánica de Suelos (t/m²; solo referencia, valor fijo del modelo)", 2, 0.5),
        ]
        self._campos_grid(grid, especificaciones, negrita=True)
        # q_adm: el motor trabaja en t/m²,
        # pero los expedientes y el Excel de diseño la dan en kg/cm². Al lado
        # del campo se muestra la equivalencia en vivo (1 kg/cm² = 10 t/m²).
        s_q = self._spins["qadm"]
        idx_q = [e[0] for e in especificaciones].index("qadm")
        fila_q, col_q = divmod(idx_q, 2)
        grid.removeWidget(s_q)
        caja_q = QWidget()
        hq = QHBoxLayout(caja_q)
        hq.setContentsMargins(0, 0, 0, 0)
        hq.setSpacing(6)
        hq.addWidget(s_q, stretch=1)
        self.lbl_qadm_kgcm2 = QLabel()
        self.lbl_qadm_kgcm2.setStyleSheet(f"color: {UI_COLORS['accent_3']}; font-weight: bold;")
        hq.addWidget(self.lbl_qadm_kgcm2)
        grid.addWidget(caja_q, fila_q, col_q * 2 + 1)
        _tip_q = (
            "Presión admisible del suelo, en t/m² (unidad con la que trabaja el motor). "
            "Si su estudio de suelos la da en kg/cm², multiplique por 10: "
            "1 kg/cm² = 10 t/m². Ejemplo: 2.50 kg/cm² = 25.0 t/m²."
        )
        s_q.setToolTip(_tip_q)
        self.lbl_qadm_kgcm2.setToolTip(_tip_q)

        def _act_qadm(v=None):
            self.lbl_qadm_kgcm2.setText(f"= {s_q.value() / 10.0:.2f} kg/cm²")

        s_q.valueChanged.connect(_act_qadm)
        _act_qadm()
        # Punto 3: q_R EMS NO entra al calculo. El motor
        # calcula la capacidad portante con Vesic (AASHTO 10.6.3.1.2a, a
        # partir de phi_f, c_f y gamma_f,sat) y verifica Servicio I con
        # q_adm. Usar q_R EMS seria inventar un criterio que el motor no
        # tiene, asi que queda de SOLO LECTURA (se precarga con el valor del
        # caso cargado y se reporta en el PDF como referencia).
        # Auditoria normativa A7: tipo de suelo de fundacion
        h_ts = QHBoxLayout()
        lbl_ts = QLabel("Tipo de suelo de fundación (modelo geotécnico):")
        f_ts = lbl_ts.font(); f_ts.setBold(True); lbl_ts.setFont(f_ts)
        h_ts.addWidget(lbl_ts)
        self.combo_tipo_suelo = QComboBox()
        self.combo_tipo_suelo.addItem("c-φ en esfuerzos totales (c y φ del triaxial UU; AASHTO 10.6.3.1.2a)", "c-phi")
        self.combo_tipo_suelo.addItem("Cohesivo saturado, no drenado (φ = 0, c = Su; AASHTO 10.6.3.1.2a y 10.6.3.4)", "cohesivo")
        self.combo_tipo_suelo.addItem("Granular, drenado (sin cohesión; AASHTO 10.6.3.1.2a y 10.6.3.4)", "granular")
        self.combo_tipo_suelo.setToolTip(
            "c-φ en esfuerzos totales: capacidad portante con la fórmula general de AASHTO 10.6.3.1.2a-1 usando "
            "la c y el φ del triaxial UU, y deslizamiento V·tanφ + c·B'. Es el criterio del estudio de suelos del "
            "caso de ejemplo (su q_adm solo sale con c y φ) y el que corresponde a un suelo fino no saturado "
            "(un UU con φ ≠ 0 indica que no está saturado). Cohesivo no drenado (φ = 0): para arcillas saturadas; "
            "qn = Su·5.14·ic + q' y deslizamiento min(Su·B', 0.5·V) (10.6.3.1.2a y 10.6.3.4). En ejemplo queda "
            "como escenario extremo de sensibilidad. Granular: arenas y gravas, Vesic drenado con φ, sin cohesión."
        )
        h_ts.addWidget(self.combo_tipo_suelo, stretch=1)
        grid.addLayout(h_ts, (len(especificaciones) + 1) // 2, 0, 1, 4)
        s = self._spins["qR_EMS"]
        s.setReadOnly(True)
        s.setButtonSymbols(QDoubleSpinBox.NoButtons)
        s.setFocusPolicy(Qt.NoFocus)
        s.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        s.setToolTip(
            "Valor fijo del modelo: solo referencia, NO entra al cálculo. El motor calcula "
            "la capacidad portante con la fórmula de Vesic (AASHTO 10.6.3.1.2a) usando φ_f, "
            "c_f y γ_f,sat, y controla Servicio I con q_adm."
        )
        return grupo

    def _build_relleno_sismo(self) -> QWidget:
        grupo = QGroupBox("Relleno estructural, β/θ y sismicidad")
        v = QVBoxLayout(grupo)

        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        especificaciones = [
            ("gs", "γ_s: Peso unitario del material de relleno estructural (t/m³)", 3, 0.01),
            ("phi", "φ: Ángulo de fricción interna del material de relleno estructural (°)", 2, 0.5),
            ("delta", "δ: Ángulo de fricción entre el relleno y el muro del estribo (°)", 2, 0.5),
            ("beta", "β: Pendiente de la superficie del relleno sobre el talón, medida desde la horizontal (°)", 2, 0.5),
            ("theta", "θ: Inclinación del paramento posterior del estribo, medida desde la horizontal (°, 90° = vertical)", 2, 0.5),
            ("gc", "γ_c: Peso unitario del concreto armado (t/m³)", 2, 0.01),
            ("gw", "γ_w: Peso unitario del agua (t/m³)", 2, 0.01),
            ("PGA", "PGA: Aceleración máxima del terreno en roca (g, Manual de Puentes MTC 2018)", 3, 0.01),
            ("Fpga", "F_pga: Factor de amplificación por condición de sitio (AASHTO 3.10.3.2-1)", 3, 0.01),
            ("kh_fac", "kh_fac: Fracción del coeficiente sísmico horizontal máximo kh0 usada como kh de diseño (AASHTO 11.6.5.2.2)", 2, 0.05),
            ("fc", "f'c: Resistencia a la compresión del concreto (kg/cm²)", 1, 10.0),
            ("fy", "fy: Esfuerzo de fluencia del acero de refuerzo (kg/cm²)", 1, 100.0),
        ]
        self._campos_grid(grid, especificaciones, negrita=True)
        v.addLayout(grid)

        # Notas: los dos cuadros naranja
        # largos que iban aqui (sobre beta/theta ya editables, y sobre donde
        # se define la ubicacion/Zona E.030) se quitaron del flujo principal
        # -- la informacion sigue disponible como tooltip de los campos
        # concretos a los que corresponde, y completa en el menu Ayuda ->
        # "Paso 3: Diseño del estribo" (ver ui/ayuda.py).
        self._spins["beta"].setToolTip(
            "β: Pendiente del relleno sobre el talón, medida desde la "
            "horizontal (°). Editable (antes quedaba fijo "
            "en 0.0°, ver motor_estribo.cargas()). AASHTO 3.11.5.3/A11.3.1 "
            "exige β < φ para que la ecuación de Coulomb/Mononobe-Okabe sea "
            "válida (se advierte en validar_caso(), no se bloquea)."
        )
        self._spins["theta"].setToolTip(
            "θ: Inclinación del paramento posterior del estribo, medida "
            "desde la horizontal (°, 90° = vertical). Editable desde "
            "(antes quedaba fijo en 90.0°, ver "
            "motor_estribo.cargas())."
        )
        # Punto 3: f'c, fy y gamma_w ahora SI entran al
        # calculo (backend/orquestador.py los pasa al motor).
        self._spins["fc"].setToolTip(
            "Entra al diseño estructural (acero de pantalla, talón y punta; corte y "
            "fisuración), por lo tanto al costo. ejemplo: 210 kg/cm²."
        )
        self._spins["fy"].setToolTip(
            "Entra al diseño estructural (cantidad de acero), por lo tanto al costo. "
            "ejemplo: 4200 kg/cm² (grado 60)."
        )
        self._spins["gw"].setToolTip(
            "Entra al cálculo: subpresión, empuje del agua, peso sumergido del relleno y "
            "del suelo de fundación. Agua dulce: 1.00 t/m³."
        )
        for clave in ("PGA", "Fpga"):
            self._spins[clave].setToolTip(
                "Entrada MANUAL en este paso: la ubicación (Departamento → "
                "Provincia → Distrito) y la Zona E.030 de referencia se "
                "definen en el Paso 1 \"Proyecto\", pero esa Zona E.030 es "
                "SOLO REFERENCIA, no autocompleta este campo."
            )

        return grupo

    # ---------- cargas de superestructura ----------
    def _build_cargas(self) -> QWidget:
        grupo = QGroupBox("Cargas de la superestructura (insumo externo, NO se recalculan)")
        grupo.setToolTip(
            "PDC, PDW, PLL+IM y BR son datos EXTERNOS del analisis de la "
            "superestructura (Excel/SAP2000/etc. de SU propio proyecto); este "
            "software no los calcula ni los verifica. Se precargan con los "
            "valores ILUSTRATIVOS del caso de ejemplo "
            "solo para no partir de 0.000 en cada prueba; para un puente "
            "distinto, reemplacelos por las cargas de su propio estudio."
        )
        v = QVBoxLayout(grupo)

        # Nota: el cuadro naranja con
        # NOTA_CARGA_PEATONAL ya no se muestra siempre que se marca la
        # casilla -- se movio a tooltip (del checkbox y del campo PLL+IM,
        # abajo) y al menu Ayuda -> "Paso 3", sin perder el texto.
        self.chk_vereda = QCheckBox("¿El puente tiene vereda peatonal?")
        self.chk_vereda.setToolTip(NOTA_CARGA_PEATONAL)
        v.addWidget(self.chk_vereda)

        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        especificaciones = [
            # 4 decimales: el formulario conserva las cargas del caso de ejemplo sin redondear.
            ("PDC", "PDC: Carga muerta de la superestructura (componentes estructurales) (t/m)", 4, 0.1),
            ("PDW", "PDW: Carga muerta de la carpeta asfáltica y otras sobrecargas superpuestas (t/m)", 4, 0.1),
            ("PLL", "PLL+IM: Carga viva vehicular más impacto, incluye carga peatonal si aplica (t/m)", 4, 0.1),
            ("BR", "BR: Fuerza horizontal de frenado de los vehículos (t/m)", 4, 0.05),
            ("hBR", "h_BR: Altura de aplicación de la fuerza de frenado BR sobre la rasante (m)", 2, 0.1),
            # Auditoria B4: asiento minimo de la cajuela (AASHTO 4.7.4.4)
            ("L_puente", "L: Longitud del puente, para el asiento mínimo N de la cajuela (m; AASHTO 4.7.4.4; 0 = no verificar)", 2, 0.5),
            ("esviaje", "S: Esviaje del apoyo, para el asiento mínimo N (°)", 2, 0.5),
        ]
        self._campos_grid(grid, especificaciones)
        _nota_default_ejemplo = (
            " Valor precargado = el real del caso ejemplo; "
            "edítelo con el dato de SU propio estudio de cargas de la "
            "superestructura si no está diseñando el puente ejemplo."
        )
        self._spins["PDC"].setToolTip("PDC precargado con el valor ilustrativo de ejemplo (DC_TOTAL/2/L_EST)." + _nota_default_ejemplo)
        self._spins["PDW"].setToolTip("PDW precargado con el valor ilustrativo de ejemplo (DW_TOTAL/2/L_EST)." + _nota_default_ejemplo)
        self._spins["BR"].setToolTip("BR precargado con el valor ilustrativo de ejemplo (BR_TOTAL/L_EST)." + _nota_default_ejemplo)
        self._spins["PLL"].setToolTip(
            NOTA_CARGA_PEATONAL + " PLL+IM precargado con el valor ilustrativo de ejemplo "
            "(R_LL*M_PRES/L_EST." + _nota_default_ejemplo
        )
        v.addLayout(grid)
        return grupo

    # ---------- helper comun para grids de spinboxes ----------
    def _campos_grid(self, grid: QGridLayout, especificaciones: list, negrita: bool = False) -> None:
        for i, especificacion in enumerate(especificaciones):
            clave, etiqueta, decimales, paso = especificacion
            fila, col = divmod(i, 2)
            lbl = QLabel(etiqueta + ":")
            self._etiquetas[clave] = (lbl, etiqueta)
            # Correccion  (criterio de diseno, revision de capturas en
            # vivo): las etiquetas largas (p.ej. "f'c -- Resistencia a la
            # compresion del concreto (kg/cm^2):") forzaban cada columna del
            # grid a su ancho de UNA SOLA LINEA, lo que hacia que el
            # formulario completo fuera mas ancho que el QScrollArea que lo
            # contiene -- de ahi la barra de scroll horizontal "cortada" bajo
            # f'c/fy que el proyecto reporto como rota (en realidad SI respondia,
            # pero el contenido no cabia y la barra se veia con el estilo
            # nativo de Windows, sin tema oscuro -- ver tambien el bloque
            # QScrollBar:horizontal agregado en ui/styles.py). Con
            # setWordWrap(True) la etiqueta puede partirse en varias lineas y
            # el ancho minimo de la columna deja de forzar el desborde, por
            # lo que el scroll horizontal ya no es necesario.
            lbl.setWordWrap(True)
            if negrita:
                # criterio de diseno ( revision de capturas en vivo
                # del Paso 3): las etiquetas de "Geometria del cauce / cota /
                # semilla de referencia", "Suelo de fundacion (EMS)" y
                # "Relleno estructural, beta/theta y sismicidad" se leen mal
                # en texto normal -- "se pierden un poco" frente al resto de
                # la pantalla. Solo se agrega negrita (setFont, no
                # setStyleSheet) para no tocar el tamano ni el color ya
                # definidos por la hoja de estilos global. NO aplica a
                # "Caso de diseño" ni a "Cargas de la superestructura"
                # (llamadas con negrita=False, el valor por defecto).
                f = lbl.font()
                f.setBold(True)
                lbl.setFont(f)
            grid.addWidget(lbl, fila, col * 2)
            if clave == "cota_terreno":
                s = _spin(decimals=decimales, minimo=0.0, maximo=10000.0, paso=paso)
                s.setSpecialValueText("(usa z_front)")
                s.setValue(0.0)
            elif clave == "cota_agua_media":
                s = _spin(decimals=decimales, minimo=0.0, maximo=10000.0, paso=paso)
                s.setSpecialValueText("(usa el NAME)")
                s.setValue(0.0)
            elif clave == "L_puente":
                s = _spin(decimals=decimales, minimo=0.0, maximo=10000.0, paso=paso)
                s.setSpecialValueText("(no verificar N)")
                s.setValue(0.0)
            else:
                minimo, maximo = _limites_de(clave)
                s = _spin(decimals=decimales, minimo=minimo, maximo=maximo, paso=paso)
            self._spins[clave] = s
            grid.addWidget(s, fila, col * 2 + 1)

    # ---------- barra inferior: ejecutar ----------
    def _build_barra_ejecutar(self) -> QWidget:
        bar = QGroupBox()
        bar.setStyleSheet(f"QGroupBox {{ border: 2px solid {UI_COLORS['accent_1']}; margin-top: 2px; }}")
        h = QHBoxLayout(bar)
        self.lbl_advertencias = QLabel("Sin advertencias.")
        self.lbl_advertencias.setWordWrap(True)
        self.lbl_advertencias.setObjectName("advertencia")
        h.addWidget(self.lbl_advertencias, stretch=1)

        self.btn_ejecutar = QPushButton("Ejecutar optimización")
        self.btn_ejecutar.setObjectName("success")
        # El selector de ID "#success" (ui/styles.py) pesa mas que el
        # ":disabled" generico del QSS global, asi que un boton #success
        # deshabilitado se seguia viendo VERDE (parecia habilitado aunque no
        # lo estuviera). Se fuerza aqui el estilo ":disabled" a nivel de
        # widget (mayor prioridad que la hoja global) para que, cuando no se
        # ha elegido el estribo (ver _actualizar_boton_ejecutar), el boton
        # se vea claramente apagado/gris.
        self.btn_ejecutar.setStyleSheet(
            f"QPushButton:disabled {{ background-color: {UI_COLORS['bg_secondary']}; "
            f"color: #777777; border: 2px solid #333333; }}"
        )
        self.btn_ejecutar.clicked.connect(self._on_ejecutar)
        # Funcion complementaria: verificar el diseño escrito
        # en este formulario tal cual, sin optimizar.
        self.btn_verificar = QPushButton("Verificar este diseño (sin optimizar)")
        self.btn_verificar.setObjectName("info")
        self.btn_verificar.setToolTip(
            "Revisa el estribo tal como está escrito en este formulario (B, Lp, D, t_sup, t_inf, "
            "t1, t2, e1, e2, b_par, h_par, h_losa y, si los tiene, ciclópeo y dentellón) con el "
            "mismo motor de cálculo, y dice si CUMPLE o NO CUMPLE. No cambia ninguna dimensión."
        )
        self.btn_verificar.setStyleSheet(self.btn_ejecutar.styleSheet())
        self.btn_verificar.clicked.connect(self._on_verificar)
        v_ver = QVBoxLayout()
        v_ver.addWidget(self.btn_verificar)
        # "Verificar con ambas normas": resultado lado a lado.
        self.chk_ambas_normas = QCheckBox("Verificar con ambas normas (MTC 2018 y AASHTO 2020)")
        self.chk_ambas_normas.setToolTip(
            "Verifica el mismo diseño con el Manual de Puentes MTC 2018 y con AASHTO LRFD 2020 y muestra ambos "
            "resultados lado a lado.")
        v_ver.addWidget(self.chk_ambas_normas)
        h.addLayout(v_ver)
        # Población/manada e Iteraciones junto al botón:
        # valores recomendados precargados al elegir el algoritmo y su rango permitido.
        caja = QGroupBox("Parámetros del optimizador")
        g = QGridLayout(caja)
        g.addWidget(self.lbl_pop, 0, 0)
        g.addWidget(self.spin_pop, 0, 1)
        g.addWidget(self.lbl_iter, 1, 0)
        g.addWidget(self.spin_iter, 1, 1)
        lbl_rec = QLabel("Recomendado: GA 80 × 160, PSO 80 × 160, GWO 50 × 160")
        lbl_rec.setObjectName("advertencia")
        g.addWidget(lbl_rec, 2, 0, 1, 2)
        # Presets de velocidad
        g.addWidget(QLabel("Velocidad:"), 3, 0)
        self.combo_preset = QComboBox()
        self.combo_preset.addItem("Personalizada", None)
        for clave, (texto, _v) in PRESETS_VELOCIDAD.items():
            self.combo_preset.addItem(texto, clave)
        self.combo_preset.setCurrentIndex(self.combo_preset.findData("normal"))
        self.combo_preset.activated.connect(self._aplicar_preset)
        g.addWidget(self.combo_preset, 3, 1)
        lbl_lenta = QLabel("Si su computadora es lenta, use GWO 50 × 160 o pruebe primero con Rápida.")
        lbl_lenta.setWordWrap(True)
        lbl_lenta.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        g.addWidget(lbl_lenta, 4, 0, 1, 2)
        h.addWidget(caja)
        v_ej = QVBoxLayout()
        v_ej.addWidget(self.btn_ejecutar)
        # Tiempo estimado
        self.lbl_tiempo_est = QLabel("Tiempo estimado: midiendo…")
        self.lbl_tiempo_est.setWordWrap(True)
        self.lbl_tiempo_est.setMaximumWidth(260)
        self.lbl_tiempo_est.setToolTip(
            "Se mide una evaluación de prueba del motor en esta PC (con el criterio elegido) y se multiplica por "
            "población × iteraciones. Es una cota conservadora: el tiempo real suele ser menor, porque muchos "
            "diseños se descartan antes del cálculo de confiabilidad y el GA se detiene si deja de mejorar.")
        v_ej.addWidget(self.lbl_tiempo_est)
        h.addLayout(v_ej)
        self._medida = None
        self._medida_firma = None
        self._medidor = None
        self._timer_est = QTimer(self)
        self._timer_est.setSingleShot(True)
        self._timer_est.setInterval(600)
        self._timer_est.timeout.connect(self._medir_si_hace_falta)
        for w in (self.spin_pop, self.spin_iter):
            w.valueChanged.connect(self._actualizar_texto_estimado)
            w.valueChanged.connect(self._marcar_preset_personalizado)
        self.combo_algoritmo.currentIndexChanged.connect(self._actualizar_texto_estimado)
        self.combo_criterio.currentIndexChanged.connect(self._programar_estimacion)
        self.combo_norma.currentIndexChanged.connect(self._actualizar_texto_estimado)
        self._spins["H"].valueChanged.connect(self._programar_estimacion)
        return bar

    # ---------- presets de velocidad y tiempo estimado ----------
    def _aplicar_preset(self, *_a) -> None:
        clave = self.combo_preset.currentData()
        if not clave:
            return
        alg = self.combo_algoritmo.currentData() or "ga"
        pop, its = PRESETS_VELOCIDAD[clave][1][alg]
        self._fijando_preset = True
        self.spin_pop.setValue(pop)
        self.spin_iter.setValue(its)
        self._fijando_preset = False
        self._actualizar_texto_estimado()

    def _marcar_preset_personalizado(self, *_a) -> None:
        if getattr(self, "_fijando_preset", False) or not hasattr(self, "combo_preset"):
            return
        alg = self.combo_algoritmo.currentData() or "ga"
        actual = (self.spin_pop.value(), self.spin_iter.value())
        for i in range(self.combo_preset.count()):
            clave = self.combo_preset.itemData(i)
            if clave and PRESETS_VELOCIDAD[clave][1][alg] == actual:
                self.combo_preset.setCurrentIndex(i)
                return
        self.combo_preset.setCurrentIndex(0)

    def _firma_medida(self):
        return (self.combo_criterio.currentData(), round(self._spins["H"].value(), 2))

    def _programar_estimacion(self, *_a) -> None:
        if hasattr(self, "_timer_est"):
            self._timer_est.start()

    def _medir_si_hace_falta(self) -> None:
        if self._medidor is not None and self._medidor.isRunning():
            self._timer_est.start()
            return
        if self._medida is not None and self._medida_firma == (round(self._spins["H"].value(), 2),):
            self._actualizar_texto_estimado()
            return
        try:
            caso = self.construir_caso()
        except Exception:  # noqa: BLE001
            return
        if self._spins["H"].value() <= 0:
            self.lbl_tiempo_est.setText("Tiempo estimado: escriba H.")
            return
        self.lbl_tiempo_est.setText("Tiempo estimado: midiendo una evaluación de prueba…")
        self._medidor = _MedidorTiempo(caso, self)
        firma = (round(self._spins["H"].value(), 2),)
        self._medidor.listo.connect(lambda m, f=firma: self._on_medida(m, f))
        self._medidor.start()

    def _on_medida(self, medida, firma) -> None:
        if medida is None:
            self.lbl_tiempo_est.setText("Tiempo estimado: no disponible (hay una optimización en curso o faltan datos).")
            return
        self._medida, self._medida_firma = medida, firma
        self._actualizar_texto_estimado()

    def segundos_estimados(self, pop=None, its=None, n_algoritmos: int = 1) -> Optional[float]:
        if not self._medida:
            return None
        from core.estimacion_tiempo import estimar_segundos
        seg = estimar_segundos(self._medida, pop or self.spin_pop.value(), its or self.spin_iter.value(),
                               self.combo_criterio.currentData() or "confiabilidad", n_algoritmos)
        # con "Ambas" cada diseño se calcula dos veces (una por norma)
        return seg * 2.0 if (seg is not None and self.norma_ambas()) else seg

    def segundos_final_estimados(self) -> float:
        from core.estimacion_tiempo import MULT_BETA_FINAL
        return MULT_BETA_FINAL * self._medida["t_beta"] if self._medida else 0.0

    def _actualizar_texto_estimado(self, *_a) -> None:
        if not hasattr(self, "lbl_tiempo_est"):
            return
        seg = self.segundos_estimados()
        if seg is None:
            self._programar_estimacion()
            return
        from core.estimacion_tiempo import texto_duracion
        self.lbl_tiempo_est.setText(f"Tiempo estimado: ~{texto_duracion(seg)} en esta PC (como máximo; "
                                    "suele terminar antes)")

    def _on_verificar(self) -> None:
        if not self.combo_lado_estribo.currentData():
            QMessageBox.warning(
                self, "Falta elegir el estribo",
                "Elija \"Derecho\" o \"Izquierdo\" en \"Estribo que se está diseñando\" antes de verificar.",
            )
            return
        try:
            caso = self.construir_caso()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error en los datos", f"No se pudo construir el caso:\n{exc}")
            return
        error_bloqueante = caso_tiene_errores_bloqueantes(caso)
        if error_bloqueante:
            self.lbl_advertencias.setText("⚠ No se verificó: " + error_bloqueante)
            QMessageBox.warning(self, "Datos del caso inválidos", error_bloqueante)
            return
        avisos = validar_caso(caso)
        self.lbl_advertencias.setText("⚠ " + "  |  ".join(avisos) if avisos else "Sin advertencias.")
        self.solicitar_verificacion.emit(caso)

    # ---------- obligatoriedad de "Estribo que se está diseñando" ----------
    # criterio adoptado: el campo
    # ya NO es opcional. Mientras no se elija "Derecho" o "Izquierdo" el
    # boton "Ejecutar optimización" queda deshabilitado, con un mensaje
    # explicito en lbl_advertencias (evita que el usuario corra una
    # optimización sin que quede claro cuál estribo se está calculando).
    def _on_cambio_lado_estribo(self) -> None:
        self._lado_estribo = self.combo_lado_estribo.currentData()
        self._actualizar_boton_ejecutar()

    def _actualizar_boton_ejecutar(self) -> None:
        elegido = bool(self._lado_estribo)
        self.btn_ejecutar.setEnabled(elegido)
        if hasattr(self, "btn_verificar"):
            self.btn_verificar.setEnabled(elegido)
        if not elegido:
            self.btn_ejecutar.setToolTip(
                "Elija primero \"Derecho\" o \"Izquierdo\" en \"Estribo que se "
                "está diseñando\" (arriba) para poder ejecutar la optimización."
            )
            self.lbl_advertencias.setText(
                "⚠ Falta elegir qué estribo se está diseñando (Derecho / "
                "Izquierdo) antes de poder ejecutar la optimización."
            )
        else:
            self.btn_ejecutar.setToolTip("")
            # Correccion  (prueba de robustez): al elegir el lado
            # despues de un "Vaciar / por defecto", el aviso "Falta elegir..."
            # se quedaba visible aunque el boton ya estuviera habilitado.
            if self.lbl_advertencias.text().startswith("⚠ Falta elegir"):
                self.lbl_advertencias.setText("Sin advertencias.")

    # ---------- diagrama de geometria de referencia (punto 6) ----------
    def _conectar_diagrama_referencia(self) -> None:
        """Conecta valueChanged de cada spinbox de geometria (ver
        _CLAVES_DIAGRAMA) para que el diagrama de referencia se actualice
        EN VIVO mientras el usuario escribe, sin esperar a "Ejecutar
        optimización". Se llama una sola vez, al final de _init_ui()."""
        for clave in _CLAVES_DIAGRAMA:
            spin = self._spins.get(clave)
            if spin is not None:
                spin.valueChanged.connect(self._actualizar_diagrama_referencia)
        self._actualizar_diagrama_referencia()

    def _actualizar_diagrama_referencia(self) -> None:
        datos = self.datos_geometria_referencia()
        self.diagrama_referencia.actualizar(
            datos, titulo="Geometría de referencia (valores del formulario)",
        )
        self.geometria_referencia_cambiada.emit(datos)

    def datos_geometria_referencia(self) -> dict:
        """Snapshot actual de la geometria de referencia (mismas llaves que
        ui/diagrama_estribo.py::DiagramaEstribo), por si otra pantalla (p.ej.
        PantallaProyecto, Paso 1) necesita sincronizar su propio dibujo sin
        esperar a la señal `geometria_referencia_cambiada`."""
        return {clave: self._spins[clave].value() for clave in _CLAVES_DIAGRAMA if clave in self._spins}

    # ============================================================
    # Carga / lectura del caso
    # ============================================================
    # ---------- punto 5a: socavacion total = general + local ----------
    def _actualizar_scour_total(self, *_args) -> None:
        if "scour" not in self._spins:
            return
        total = self._spins["scour_general"].value() + self._spins["scour_local"].value()
        self._spins["scour"].setValue(round(total, 4))

    # ---------- punto 5k: modo alero / muro ----------
    _CLAVES_MURO = ("PDC", "PDW", "PLL", "BR", "bpar", "hpar", "e1", "e2", "t1", "t2", "hlosa")

    def _aplicar_estado_muro(self, es_muro: bool) -> None:
        for clave in self._CLAVES_MURO:
            if clave in self._spins:
                self._spins[clave].setEnabled(not es_muro)

    def _on_toggle_muro(self, marcado: bool) -> None:
        if not all(c in self._spins for c in self._CLAVES_MURO):
            return
        if marcado:
            self._valores_antes_muro = {c: self._spins[c].value() for c in self._CLAVES_MURO}
            for c in self._CLAVES_MURO:
                self._spins[c].setValue(0.0)
        else:
            previos = self._valores_antes_muro
            if not previos or not any(previos.values()):
                d = CasoDiseno().a_dict()   # valores de puente por defecto (ejemplo)
                previos = {c: d[c] for c in self._CLAVES_MURO}
            for c, v in previos.items():
                self._spins[c].setValue(float(v))
            self._valores_antes_muro = None
        self._aplicar_estado_muro(marcado)

    def cargar_caso_practico(self) -> None:
        """Caso práctico de ejemplo: ver
        core.caso.caso_practico_ejemplo()."""
        from core.caso import caso_practico_ejemplo
        self._cargar_caso(caso_practico_ejemplo(), desde_boton=True)
        self.aplicar_modo("disenar")
        self.combo_algoritmo.setCurrentIndex(self.combo_algoritmo.findData("ga"))
        self.combo_preset.setCurrentIndex(self.combo_preset.findData("normal"))
        self._aplicar_preset()
        self.sugerir_predimensionamiento(mostrar=False)
        self.lbl_advertencias.setText(
            "Caso práctico de ejemplo cargado (caso de ejemplo sintético, estribo derecho, H = 7.00 m). "
            "Presione \"Ejecutar optimización\" para obtener el diseño recomendado.")

    def establecer_nombre_proyecto(self, nombre: str) -> None:
        """Punto 5c: el nombre del Paso 1 se propaga a este campo."""
        if nombre.strip():
            self.txt_nombre.setText(nombre.strip())

    def _cargar_caso(self, caso: CasoDiseno, desde_boton: bool = False) -> None:
        local_predicha = self._socavacion_predicha
        self.txt_nombre.setText(caso.nombre)
        # El caso cargado manda: se fija la casilla SIN disparar el
        # guardado/puesta en 0 de _on_toggle_muro (los valores del caso ya
        # vienen en 0 si es muro).
        # Alcance: solo estribos en voladizo -> nunca muro.
        self.chk_es_muro.blockSignals(True)
        self.chk_es_muro.setChecked(False)
        self.chk_es_muro.blockSignals(False)
        self._valores_antes_muro = None
        if hasattr(self, "chk_ciclopeo"):
            self.chk_ciclopeo.setChecked(bool(getattr(caso, "permitir_ciclopeo", False)))
        for combo_n, attr, defecto in (("combo_criterio", "criterio", "confiabilidad"),
                                       ("combo_tipo_suelo", "tipo_suelo", "c-phi"),
                                       ("combo_socav_sismo", "socavacion_sismo", "mitad")):
            combo = getattr(self, combo_n, None)
            if combo is not None:
                i_c = combo.findData(getattr(caso, attr, defecto))
                combo.setCurrentIndex(i_c if i_c >= 0 else 0)
        d = caso.a_dict()
        for clave, spin in self._spins.items():
            if clave in ("cota_terreno", "cota_agua_media", "L_puente"):
                spin.setValue(d.get(clave) or 0.0)
                continue
            if clave == "scour":
                continue  # se calcula = general + local
            if clave in d and d[clave] is not None:
                spin.setValue(float(d[clave]))
        self._actualizar_scour_total()
        self._aplicar_estado_muro(False)
        if hasattr(self, "combo_criterio"):
            #  configuración de fábrica = cumplir LRFD de la norma; β se informa (casilla opcional)
            self.combo_criterio.setCurrentIndex(self.combo_criterio.findData("determinista"))
        if hasattr(self, "combo_norma"):
            #  la interfaz pone "Ambas" (MTC 2018 y AASHTO LRFD 2020) al crear o cargar un caso
            self.combo_norma.setCurrentIndex(self.combo_norma.findData("AMBAS"))
            i_s = self.combo_suelo_mtc.findData(getattr(caso, "suelo_mtc", None) or "arena")
            self.combo_suelo_mtc.setCurrentIndex(i_s if i_s >= 0 else self.combo_suelo_mtc.findData("arena"))
            self._on_cambio_norma()
        if hasattr(self, "chk_dentellon"):
            self.chk_dentellon.setChecked(bool(getattr(caso, "permitir_dentellon", True)))
            self.chk_encofrar_dent.setChecked(bool(getattr(caso, "encofrar_dentellon", False)))
            self.chk_ampliado.setChecked(True)          #  ampliado por defecto
        self._predim_usado = False
        if hasattr(self, "lbl_predim"):
            self.lbl_predim.setText("")
        self._programar_estimacion()
        # Costos unitarios: el widget ahora vive en el panel del Paso 4
        # (pantalla_optimizacion.py); se guarda el dict aqui y, si el panel
        # ya esta enlazado (conectar_panel_optimizacion()), se empuja de
        # inmediato para que "Cargar caso ejemplo" / "Vaciar" tambien
        # actualicen esos spinboxes aunque esten en otra pantalla.
        self._costos_actuales = dict(caso.costos_unitarios)
        if self._panel_optimizacion is not None:
            self._panel_optimizacion.cargar_costos(self._costos_actuales)

        # ---- "Estribo que se está diseñando": auto-seleccionado si el caso
        # ya trae un lado (p.ej. "Cargar caso ejemplo (DER/IZQ)"); si no
        # (caso nuevo/vaciado), vuelve al placeholder y OBLIGA a re-elegir ----
        self._lado_estribo = caso.lado_estribo
        self.combo_lado_estribo.blockSignals(True)
        idx = self.combo_lado_estribo.findData(caso.lado_estribo)
        self.combo_lado_estribo.setCurrentIndex(idx if idx >= 0 else 0)
        self.combo_lado_estribo.blockSignals(False)
        self._actualizar_boton_ejecutar()

        if not caso.lado_estribo:
            self.lbl_advertencias.setText(
                "⚠ Falta elegir qué estribo se está diseñando (Derecho / "
                "Izquierdo) antes de poder ejecutar la optimización."
            )
        else:
            self.lbl_advertencias.setText("Sin advertencias.")
        if hasattr(self, "lbl_origen_scour"):
            texto = (
                f"Socavación: general {caso.scour_general:.2f} m + local {caso.scour_local:.2f} m = "
                f"total {self._spins['scour'].value():.2f} m, del caso cargado \"{caso.nombre}\"."
            )
            # Punto 5a: no pisar EN SILENCIO la socavacion local predicha en
            # el Paso 2. Si habia una y el caso cargado trae otra, se avisa.
            if desde_boton and local_predicha is not None and abs(local_predicha - caso.scour_local) > 1e-9:
                texto += (
                    f" ⚠ Reemplazó la socavación local predicha en el Paso 2 ({local_predicha:.2f} m). "
                    "Para volver a usarla, escríbala en \"Socavación local\" o presione de nuevo "
                    "\"Predecir ds/h\" en el Paso 2."
                )
                QMessageBox.information(
                    self, "Socavación local reemplazada",
                    f"El caso cargado trae su propia socavación local ({caso.scour_local:.2f} m), "
                    f"que reemplaza a la predicha en el Paso 2 ({local_predicha:.2f} m).\n\n"
                    "Para volver a usar la predicha, escríbala en \"Socavación local\" o "
                    "presione de nuevo \"Predecir ds/h\" en el Paso 2.",
                )
                self._socavacion_predicha = None
                self._ds_h_predicho = None   #  ya no se reconvierte al cambiar el tirante
            self.lbl_origen_scour.setText(texto)

    # ------------------------------------------------------------------
    # INTEGRACION con la Pantalla 1 (prediccion ds/h, Modulo A)
    # ------------------------------------------------------------------
    def establecer_socavacion_predicha(self, valor_m: float, ds_h: float, texto_origen: str) -> None:
        """Puebla el campo `scour` (socavacion de diseno, en metros) con el
        valor predicho en la Pantalla 1, SIN bloquear el spinbox -- el
        usuario puede seguir editandolo a mano. Llamado por
        ui/main_window.py al recibir PantallaPrediccion.prediccion_lista()."""
        # Punto 5a: el Paso 2 predice la socavacion
        # LOCAL; va al campo "Socavación local" y la total se recalcula
        # (= general + local). Antes se escribia directo en la total.
        spin_local = self._spins.get("scour_local")
        if spin_local is None:
            return
        spin_local.setValue(float(valor_m))
        self._socavacion_predicha = float(valor_m)
        self._actualizar_scour_total()
        self.lbl_origen_scour.setText(
            f"Socavación local: {valor_m:.2f} m, {texto_origen}. Total de diseño = general "
            f"{self._spins['scour_general'].value():.2f} m + local {valor_m:.2f} m = "
            f"{self._spins['scour'].value():.2f} m. Editable a mano."
        )

    def establecer_socavacion_relativa(self, ds_h: float) -> None:
        """ recibe el ds/h ADOPTADO del Paso 2 (que ya no pide el
        tirante) y lo convierte a metros con el tirante de este paso. Llamado
        por ui/main_window.py al recibir PantallaPrediccion.prediccion_lista."""
        self._ds_h_predicho = max(float(ds_h), 0.0)
        self._convertir_socavacion_predicha()

    def tirante_socavacion(self) -> float:
        return float(self.spin_tirante_socav.value())

    def _convertir_socavacion_predicha(self) -> None:
        if self._ds_h_predicho is None:
            return
        from core_socavacion.dominio_validez import redondear_arriba
        try:
            from config_socavacion import RANGO_TIRANTE
        except ImportError:  # pragma: no cover
            RANGO_TIRANTE = dict(dataset_min=0.0, dataset_max=100.0)
        ds_h = self._ds_h_predicho
        h = self.tirante_socavacion()
        if h <= 0:
            self.lbl_origen_scour.setText(
                f"⚠ El Paso 2 predijo ds/h = {ds_h:.4f}, pero el \"Tirante de agua en el estribo h\" está en 0: "
                "ingréselo para convertir la socavación local a metros (o escriba la socavación local a mano).")
            self.socavacion_convertida.emit(ds_h, None, 0.0, "")
            return
        # Mismo criterio de siempre: hacia arriba al multiplo de 0.05 m
        # (core_socavacion/dominio_validez.redondear_arriba; nunca hacia abajo).
        ds_m = redondear_arriba(ds_h * h)
        avisos = ""
        if not (RANGO_TIRANTE["dataset_min"] <= h <= RANGO_TIRANTE["dataset_max"]):
            avisos = (f"⚠ Tirante h = {h:g} m fuera del rango de los expedientes de entrenamiento "
                      f"[{RANGO_TIRANTE['dataset_min']:g}, {RANGO_TIRANTE['dataset_max']:g}] m: ds = (ds/h)·h es una "
                      "extrapolación; contrástela con el método de cálculo del expediente.")
        self.establecer_socavacion_predicha(
            ds_m, ds_h, f"del Paso 2 (ds/h adoptado = {ds_h:.4f}) × tirante h = {h:.3f} m de este paso, "
                        "redondeado hacia arriba a 0.05 m")
        if avisos:
            self.lbl_origen_scour.setText(self.lbl_origen_scour.text() + " " + avisos)
        self.socavacion_convertida.emit(ds_h, ds_m, h, avisos)

    def _on_tirante_socav_cambiado(self, *_a) -> None:
        """Si la socavacion local sigue siendo la convertida del Paso 2 (no se
        escribio a mano ni la reemplazo un caso cargado), se recalcula."""
        if self._ds_h_predicho is None or self._socavacion_predicha is None:
            return
        actual = self._spins["scour_local"].value()
        if abs(actual - self._socavacion_predicha) > 1e-6:
            return   # editada a mano: no se pisa
        self._convertir_socavacion_predicha()

    def sincronizar_lado_desde_prediccion(self, lado: str) -> None:
        """Correccion  (prueba de robustez): el estribo elegido en
        el Paso 2 ("Estribo evaluado") no llegaba al Paso 3, asi que se podia
        predecir la socavacion del estribo IZQUIERDO y optimizar el DERECHO
        sin ningun aviso. Ahora: si el Paso 3 aun no tiene lado, se
        preselecciona el del Paso 2; si ya tiene OTRO lado, no se cambia
        (decision del usuario) pero se advierte la discrepancia."""
        if not lado:
            return
        actual = self.combo_lado_estribo.currentData()
        if not actual:
            idx = self.combo_lado_estribo.findData(lado)
            if idx >= 0:
                self.combo_lado_estribo.setCurrentIndex(idx)
        elif actual != lado:
            self.lbl_origen_scour.setText(
                self.lbl_origen_scour.text()
                + f" ⚠ Atención: la socavación se predijo para el estribo {lado} "
                f"(Paso 2), pero en este paso está elegido el estribo {actual}."
            )

    def construir_caso(self) -> CasoDiseno:
        """Lee todos los widgets y construye un CasoDiseno nuevo."""
        valores = {clave: spin.value() for clave, spin in self._spins.items()}
        cota_terreno = valores.pop("cota_terreno")
        if not valores.get("cota_agua_media"):
            valores["cota_agua_media"] = None
        if not valores.get("L_puente"):
            valores["L_puente"] = None
        # total = general + local (punto 5a), sin depender de que el spin
        # de solo lectura ya este actualizado
        valores["scour"] = round(valores["scour_general"] + valores["scour_local"], 6)
        # Costos unitarios: leidos del panel del Paso 4 si ya esta enlazado
        # (ver conectar_panel_optimizacion()); si por alguna razon todavia no
        # lo esta (no deberia pasar en main_window.py), se cae al ultimo
        # dict cargado como respaldo en vez de reventar.
        if self._panel_optimizacion is not None:
            costos = self._panel_optimizacion.costos_unitarios()
        else:
            costos = dict(self._costos_actuales)
        caso = CasoDiseno(
            nombre=self.txt_nombre.text().strip() or "Caso nuevo",
            es_muro=False,  # alcance: solo estribos en voladizo
            criterio=self.combo_criterio.currentData() or "confiabilidad",
            tipo_suelo=self.combo_tipo_suelo.currentData() or "c-phi",
            socavacion_sismo=self.combo_socav_sismo.currentData() or "mitad",
            permitir_ciclopeo=self.chk_ciclopeo.isChecked(),
            lado_estribo=self.combo_lado_estribo.currentData(),
            costos_unitarios=costos,
            cota_terreno=(cota_terreno if cota_terreno > 0 else None),
            **valores,
            **self._campos_norma(),
        )
        from core.envolvente_normas import marcar
        return marcar(caso, self.norma_ambas())

    # ---------- norma de diseño ----------
    def _on_cambio_norma(self, *_a) -> None:
        mtc = self.combo_norma.currentData() == "MTC2018"
        usa_mtc = mtc or self.combo_norma.currentData() == "AMBAS"
        self.lbl_suelo_mtc.setVisible(usa_mtc)
        self.combo_suelo_mtc.setVisible(usa_mtc)
        if hasattr(self, "chk_ambas_normas"):
            ambas = self.combo_norma.currentData() == "AMBAS"
            if ambas:
                self.chk_ambas_normas.setChecked(True)
            self.chk_ambas_normas.setEnabled(not ambas)
        spin = self._spins.get("kh_fac")
        if spin is not None:
            spin.setEnabled(not mtc)
            spin.setToolTip("MTC 2018: kh = 1.0·kh0 (Art. 2.8.1.1.14.4); este campo no se usa con esa norma."
                            if mtc else (spin.property("tip_base") or ""))

    def _campos_norma(self) -> dict:
        """Campos del caso que dependen de la norma y de las casillas del dentellón."""
        d = {}
        if hasattr(self, "combo_norma"):
            d["norma"] = self.combo_norma.currentData()
            if d["norma"] == "AMBAS":
                # el motor calcula con una norma a la vez: el caso viaja con MTC2018 (y su material de
                # apoyo) y la marca ambas_normas (core/envolvente_normas.py) que pone construir_caso()
                d["norma"] = "MTC2018"
            d["suelo_mtc"] = self.combo_suelo_mtc.currentData() if d["norma"] == "MTC2018" else None
        if hasattr(self, "chk_dentellon"):
            d["permitir_dentellon"] = self.chk_dentellon.isChecked()
            d["encofrar_dentellon"] = self.chk_encofrar_dent.isChecked()
            d["espacio_ampliado"] = self.chk_ampliado.isChecked()
        return d

    def algoritmo_seleccionado(self) -> str:
        return self.combo_algoritmo.currentData()

    def parametros_algoritmo(self) -> dict:
        # Ya no hay "(default)" ambiguo: el spinbox siempre tiene un numero
        # explicito (precargado con el valor de produccion, ver
        # _on_cambio_algoritmo) y su minimo es MIN_POBLACION/MIN_ITERACIONES,
        # asi que lo que el usuario ve es exactamente lo que se va a usar.
        return dict(
            pop=self.spin_pop.value(),
            iteraciones=self.spin_iter.value(),
        )

    # ============================================================
    def _on_ejecutar(self) -> None:
        if not self.combo_lado_estribo.currentData():
            # Defensa adicional: el boton ya deberia estar deshabilitado
            # (ver _actualizar_boton_ejecutar), pero se valida tambien aqui
            # por si se dispara _on_ejecutar programaticamente.
            QMessageBox.warning(
                self, "Falta elegir el estribo",
                "Elija \"Derecho\" o \"Izquierdo\" en \"Estribo que se está "
                "diseñando\" antes de ejecutar la optimización.",
            )
            return

        try:
            caso = self.construir_caso()
        except Exception as exc:
            QMessageBox.critical(self, "Error en los datos", f"No se pudo construir el caso:\n{exc}")
            return

        # Validacion BLOQUEANTE:
        # campos requeridos que romperian el motor de calculo (H, D, B, Lp,
        # tsup, tinf <= 0, o qadm <= 0) deben impedir la corrida ANTES de
        # disparar el QThread, con un mensaje claro -- antes de este fix,
        # caso_tiene_errores_bloqueantes() existia en core/validador.py pero
        # nunca se llamaba desde aqui, asi que p.ej. H=0 pasaba sin aviso y
        # el error aparecia recien adentro del motor congelado, en texto
        # tecnico, en la pestaña "Resultados" del Paso 4.
        error_bloqueante = caso_tiene_errores_bloqueantes(caso)
        if error_bloqueante:
            self.lbl_advertencias.setText("⚠ No se ejecutó: " + error_bloqueante)
            QMessageBox.warning(self, "Datos del caso inválidos", error_bloqueante)
            return

        avisos = validar_caso(caso)
        if avisos:
            self.lbl_advertencias.setText("⚠ " + "  |  ".join(avisos))
        else:
            self.lbl_advertencias.setText("Sin advertencias.")

        # Defensa adicional (el spinbox ya no deja bajar de MIN_POBLACION/
        # MIN_ITERACIONES, pero se valida tambien aqui por si
        # parametros_algoritmo() se llama programaticamente, p.ej. en
        # pruebas) -- bloquea ANTES de disparar el QThread de optimizacion,
        # con un mensaje claro en vez del "list index out of range" que veia
        # el proyecto.
        parametros = self.parametros_algoritmo()
        error_parametros = validar_parametros_optimizador(parametros["pop"], parametros["iteraciones"])
        if error_parametros:
            QMessageBox.warning(self, "Parámetros del algoritmo inválidos", error_parametros)
            return

        algoritmo = self.algoritmo_seleccionado()
        self.solicitar_optimizacion.emit(algoritmo, caso)

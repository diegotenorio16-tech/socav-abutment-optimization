# -*- coding: utf-8 -*-
"""
ui/pantalla_proyecto.py
Paso 1/4 de SOCAV-PERÚ: datos generales del proyecto / puente y ubicacion
(Departamento -> Provincia -> Distrito), usando core/zonificacion.py para
autocompletar la Zona E.030 / factor Z de referencia.

Creado en la reestructuracion de 4 pasos (criterio de diseno, 
inspirada en una barra lateral de pasos numerados). Este bloque de Departamento/Provincia/Distrito +
Zona E.030 SE MOVIO aqui desde ui/pantalla_entrada.py (donde vivia dentro
del grupo "Relleno estructural, beta/theta y sismicidad") porque
conceptualmente es el contexto del PROYECTO, no del calculo del estribo.
No se tocó la logica: son los mismos combos y el mismo
core/zonificacion.py, solo cambiaron de pantalla.

IMPORTANTE (sin cambios de comportamiento): la Zona E.030 mostrada aqui
sigue siendo SOLO REFERENCIA. El PGA / F_pga que realmente usa el calculo
sismico del estribo (Manual de Puentes MTC 2018) sigue siendo entrada
MANUAL del usuario en el Paso 3 "Diseño del estribo" -- este paso NO
autocompleta esos campos (ver core/zonificacion.py y
material no publicado para el
porque).
"""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QGridLayout, QGroupBox, QLabel, QLineEdit, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from core import zonificacion as zon
from ui.diagrama_socavacion import DiagramaSocavacion


class PantallaProyecto(QWidget):
    """Paso 1/4: nombre del proyecto/puente + ubicacion Departamento ->
    Provincia -> Distrito -> Zona E.030 (referencial)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._init_ui()

    # ============================================================
    def _init_ui(self) -> None:
        # Pantalla completa dentro de un QScrollArea (mismo patron que
        # ui/pantalla_entrada.py): asi el diagrama rio-estribo-socavacion
        # SIEMPRE tiene su alto minimo natural disponible, sin que la
        # ventana lo fuerce a comprimirse por debajo de ese minimo.
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        layout_externo.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)

        contenedor = QWidget()
        layout = QVBoxLayout(contenedor)
        layout.setAlignment(Qt.AlignTop)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(10)

        layout.addWidget(self._build_identificacion())
        layout.addWidget(self._build_ubicacion())
        # stretch=1 en el grupo del diagrama (antes 0, con un addStretch(1)
        # final que absorbia todo el espacio vertical sobrante como relleno
        # VACIO debajo del diagrama) -- correccion: "debajo del diagrama sigue
        # quedando espacio vertical vacio sin usar en el panel". Dentro del
        # QScrollArea, `setWidgetResizable(True)` estira `contenedor` al
        # alto del viewport cuando este es mayor que su sizeHint; con
        # stretch=0 ese alto extra se lo quedaba el addStretch(1) final en
        # vez de cederselo al grupo del diagrama. Quitar ese addStretch y
        # dar stretch=1 aqui hace que sea el propio grupo "Esquema rio —
        # estribo — socavacion" (y, dentro de el, el widget DiagramaSocavacion,
        # ya QSizePolicy.Expanding) el que ocupe esa porcion extra.
        layout.addWidget(self._build_diagrama(), stretch=1)

        scroll.setWidget(contenedor)
        layout_externo.addWidget(scroll)

    # ---------- esquema rio-estribo-socavacion (mismo widget del Paso 2,
    # criterio de diseno  "debe aparecer tambien en el Paso 1",
    # para que el usuario ya vea desde el inicio del flujo que proyecto es
    # -- rio, estribo y el fenomeno de socavacion que se va a modelar) ----
    def _build_diagrama(self) -> QWidget:
        grupo = QGroupBox("Esquema río · estribo · socavación")
        # Expanding en alto (antes Preferred) -- correccion 
        # para que este grupo aproveche el stretch=1 que ahora recibe en
        # `_init_ui` (ver comentario ahi) en vez de quedarse en su alto
        # natural (sizeHint) dentro del QScrollArea.
        grupo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        v = QVBoxLayout(grupo)
        v.setContentsMargins(10, 18, 10, 10)
        self.diagrama = DiagramaSocavacion()
        # NO reducir por debajo del minimo propio del widget (420, ver
        # ui/diagrama_socavacion.py): achicarlo lo dejaba apretado y, sin
        # QScrollArea en esta pantalla, podia comprimirse aun mas.
        v.addWidget(self.diagrama)
        return grupo

    def detener_animacion(self) -> None:
        """Detiene el QTimer de la animacion del agua de este diagrama al
        cerrar la ventana (mismo patron que PantallaPrediccion, Paso 2)."""
        if hasattr(self, "diagrama"):
            self.diagrama.detener_animacion()

    # ---------- identificacion general del proyecto ----------
    def _build_identificacion(self) -> QWidget:
        grupo = QGroupBox("Datos generales del proyecto")
        grupo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        grid = QGridLayout(grupo)
        grid.setContentsMargins(10, 18, 10, 10)
        grid.setColumnStretch(1, 1)

        grid.addWidget(QLabel("Nombre del proyecto / puente:"), 0, 0)
        self.txt_proyecto = QLineEdit()
        self.txt_proyecto.setPlaceholderText(
            "Ej. Puente de ejemplo"
        )
        self.txt_proyecto.setToolTip(
            "Nombre único del proyecto: al escribirlo aquí se copia al Paso 2 "
            "\"Socavación\" y al Paso 3 \"Diseño del estribo\" (allí se puede "
            "ajustar). Aparece en los resultados y en los reportes PDF."
        )
        grid.addWidget(self.txt_proyecto, 0, 1)
        return grupo

    # ---------- ubicacion / zonificacion E.030 (referencial, label
    # discreto sin estilo de aviso -- el detalle va en el tooltip, igual
    # que en las demas pantallas) ----------
    def _build_ubicacion(self) -> QWidget:
        grupo = QGroupBox("Ubicación (Departamento → Provincia → Distrito)")
        grupo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        v = QVBoxLayout(grupo)
        v.setContentsMargins(10, 18, 10, 10)

        zgrid = QGridLayout()
        zgrid.addWidget(QLabel("Departamento:"), 0, 0)
        self.combo_depto = QComboBox()
        self.combo_depto.addItem("(sin especificar)", "")
        try:
            for d in zon.listar_departamentos():
                self.combo_depto.addItem(d, d)
        except Exception:
            pass
        self.combo_depto.currentIndexChanged.connect(self._actualizar_provincias)
        zgrid.addWidget(self.combo_depto, 0, 1)

        zgrid.addWidget(QLabel("Provincia:"), 0, 2)
        self.combo_prov = QComboBox()
        self.combo_prov.addItem("(sin especificar)", "")
        self.combo_prov.currentIndexChanged.connect(self._actualizar_distritos)
        zgrid.addWidget(self.combo_prov, 0, 3)

        zgrid.addWidget(QLabel("Distrito:"), 0, 4)
        self.combo_dist = QComboBox()
        self.combo_dist.addItem("(sin especificar)", "")
        self.combo_dist.currentIndexChanged.connect(self._actualizar_zona_e030)
        zgrid.addWidget(self.combo_dist, 0, 5)
        v.addLayout(zgrid)

        self.lbl_zona_e030 = QLabel(
            "Zona E.030: (seleccione departamento/provincia/distrito)"
        )
        self.lbl_zona_e030.setWordWrap(True)
        self.lbl_zona_e030.setToolTip(
            "SOLO referencia; el PGA del Manual de Puentes MTC 2018 (campo "
            "en el Paso 3 \"Diseño del estribo\") sigue siendo entrada "
            "manual del usuario, no se autocompleta aquí. Ver menú Ayuda → "
            "\"Paso 1: Proyecto\" para más detalle."
        )
        v.addWidget(self.lbl_zona_e030)
        return grupo

    def _actualizar_provincias(self) -> None:
        self.combo_prov.blockSignals(True)
        self.combo_prov.clear()
        self.combo_prov.addItem("(sin especificar)", "")
        depto = self.combo_depto.currentData()
        if depto:
            try:
                for p in zon.listar_provincias(depto):
                    self.combo_prov.addItem(p, p)
            except Exception:
                pass
        self.combo_prov.blockSignals(False)
        self._actualizar_distritos()

    def _actualizar_distritos(self) -> None:
        self.combo_dist.blockSignals(True)
        self.combo_dist.clear()
        self.combo_dist.addItem("(sin especificar)", "")
        depto, prov = self.combo_depto.currentData(), self.combo_prov.currentData()
        if depto and prov:
            try:
                for di in zon.listar_distritos(depto, prov):
                    self.combo_dist.addItem(di, di)
            except Exception:
                pass
        self.combo_dist.blockSignals(False)
        self._actualizar_zona_e030()

    def _actualizar_zona_e030(self) -> None:
        depto, prov, dist = (self.combo_depto.currentData(), self.combo_prov.currentData(),
                              self.combo_dist.currentData())
        if not (depto and prov and dist):
            self.lbl_zona_e030.setText(
                "Zona E.030: (seleccione departamento/provincia/distrito)"
            )
            return
        try:
            r = zon.obtener_zona_e030(depto, prov, dist)
            self.lbl_zona_e030.setText("Zona E.030: " + r["mensaje"])
        except Exception as exc:
            self.lbl_zona_e030.setText(f"Zona E.030: error al consultar ({exc}).")

    # ============================================================
    def datos_proyecto(self) -> dict:
        """Dict simple con los datos de este paso, por si otra pantalla o
        un futuro reporte combinado los necesita (nombre del proyecto y la
        ubicación/zona seleccionadas). No se usa todavía para alimentar
        ningún cálculo -- es solo contexto/documentación del caso."""
        return dict(
            proyecto=self.txt_proyecto.text().strip(),
            departamento=self.combo_depto.currentData() or "",
            provincia=self.combo_prov.currentData() or "",
            distrito=self.combo_dist.currentData() or "",
            zona_e030_texto=self.lbl_zona_e030.text(),
        )

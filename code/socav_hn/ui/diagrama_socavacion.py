# -*- coding: utf-8 -*-
"""
Diagrama dinamico de seccion transversal: puente (tablero + estribo) + rio
(con agua animada) + hueco de socavacion. Dibujado con QPainter (sin
dependencias extra) para que se actualice cada vez que el usuario presiona
"Predecir ds/h", mostrando la profundidad de socavacion (ds) calculada de
forma proporcional al valor numerico del resultado.

criterio de diseno: "tendriamos que representar una imagen
de un puente, un rio y ver la socavacion" -- representacion GRAFICA
DINAMICA, no una imagen estatica decorativa. Mejorado tras revisar capturas reales: el acabado anterior era "muy
basico" (rectangulos planos) -- se agrego textura de ondas al agua,
degradado/sombra de volumen en el estribo, textura de grava en el lecho,
un tablero de puente con vigas esquematicas, y una animacion simple del
agua fluyendo (QTimer) para que el rio se vea "en movimiento".

Paleta: agua en azul, suelo/lecho en marron-gris, estribo en gris de
concreto, zona socavada en rojo/naranja de alerta -- consistente con
config.UI_COLORS.
"""
from __future__ import annotations

import math
import random
from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PyQt5.QtWidgets import QSizePolicy, QWidget

from config import UI_COLORS
from ui.diagrama_estribo import (
    ANCHO_MIN_PARAPETO_PX,
    COLOR_PARAPETO,
    COLOR_PARAPETO_BORDE,
    COLOR_PARAPETO_CLARO,
    COLOR_PARAPETO_OSCURO,
    DiagramaEstribo,
    path_parapeto_remate_redondeado,
)

# Colores propios del diagrama (no forman parte de la paleta general de la
# UI porque representan materiales fisicos -- agua, suelo, concreto -- no
# estados de interfaz).
COLOR_AGUA_1 = QColor("#AED6F1")
COLOR_AGUA_2 = QColor("#2E86C1")
COLOR_AGUA_PROFUNDA = QColor("#154360")
COLOR_LECHO = QColor("#8D6E63")      # marron (suelo / lecho del rio)
COLOR_LECHO_OSCURO = QColor("#6D4C41")
COLOR_GRAVA_CLARA = QColor(161, 136, 127, 150)
COLOR_GRAVA_OSCURA = QColor(78, 52, 46, 170)
COLOR_ESTRIBO_CLARO = QColor("#AEB6B9")
COLOR_ESTRIBO = QColor("#7F8C8D")    # gris concreto
COLOR_ESTRIBO_OSCURO = QColor("#566061")
COLOR_ESTRIBO_BORDE = QColor("#3C4446")
COLOR_SOMBRA = QColor(0, 0, 0, 90)
COLOR_SOCAVACION = QColor(UI_COLORS["danger"])      # rojo de alerta
COLOR_SOCAVACION_2 = QColor(UI_COLORS["warning"])   # naranja de alerta
COLOR_TEXTO = QColor(UI_COLORS["text_primary"])
COLOR_LINEA_AGUA = QColor(UI_COLORS["accent_1"])
# Barandas (pasamanos peatonales) del tablero -- criterio de diseno
#: "nos faltan las barandas".
# Color metalico claro, deliberadamente distinto del concreto de la losa
# (COLOR_ESTRIBO*) para que se lea como un elemento propio (baranda), no
# como parte del cuerpo de la losa.
COLOR_BARANDA = QColor("#ECF0F1")
COLOR_BARANDA_OSCURA = QColor("#95A5A6")


class DiagramaSocavacion(QWidget):
    """Esquema de seccion transversal rio + estribo + hueco de socavacion.

    `ds_h` es la socavacion relativa (adimensional, siempre disponible tras
    predecir). `ds_abs_m` y `h_m` son opcionales: si el usuario ingreso el
    tirante, se muestra la profundidad en metros; si no, se muestra la
    proporcion ds/h de forma esquematica, sin unidad absoluta.
    """

    # Valor de referencia para la escala visual: a este ds/h el hueco
    # ocupa ~85% de la profundidad maxima dibujable. Mas alla de eso la
    # curva se aplana (no crece sin limite) para que el dibujo nunca se
    # salga del lienzo, pero sigue siendo estrictamente creciente con ds/h.
    _DS_H_REFERENCIA = 2.0

    # Animacion del agua: avance de fase por tick y periodo del timer.
    _ANIM_INTERVALO_MS = 70
    _ANIM_PASO_FASE = 0.18

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # Alto minimo subido de 220 a 420, despues a 560, y ahora a 640
        # (correccion  en tres rondas, criterio de diseno: primero
        # "el diagrama se ve muy pequeno... que se vea bien tanto la
        # losa/tablero como los dos estribos con sus cotas"; despues, tras
        # revisar una captura real del Paso 1, "el esquema puede crecer un
        # poco mas... tenemos mucho espacio para poder aprovechar"; y de
        # nuevo en esta ronda, porque debajo del diagrama seguia quedando
        # espacio vertical vacio sin usar en el panel (ver tambien los
        # stretch factors ajustados en ui/pantalla_proyecto.py y
        # ui/pantalla_prediccion.py, que antes dejaban ese espacio como
        # relleno en vez de cederlo al diagrama).
        self.setMinimumHeight(640)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._ds_h: Optional[float] = None
        self._ds_abs_m: Optional[float] = None
        self._h_m: Optional[float] = None
        # Estribo evaluado ("Izquierdo"/"Derecho"/None), ver combo
        # "Estribo evaluado" del Paso 2 (ui/pantalla_prediccion.py) --
        # correccion  del proyecto: resaltar en el dibujo cual de los
        # dos estribos es el que se esta calculando.
        self._lado_estribo: Optional[str] = None

        # Textura de grava del lecho: puntos fijos (semilla propia, no se
        # regeneran en cada repintado para evitar parpadeo) relativos al
        # tamano del widget -- se recalculan solo cuando cambia el tamano.
        self._rng = random.Random(20261109)
        self._puntos_grava: list[tuple[float, float, float]] = []
        self._ultimo_size = (0, 0)

        # Animacion del agua fluyendo: QTimer con `self` como parent, para
        # que Qt lo destruya (y por tanto lo detenga) automaticamente al
        # destruirse este widget -- sin eso, un timer "huerfano" seguiria
        # corriendo en segundo plano. Ademas se expone `detener_animacion()`
        # para que la ventana principal lo pare explicitamente en su
        # closeEvent, por robustez adicional.
        self._fase_agua = 0.0
        self._timer_agua = QTimer(self)
        self._timer_agua.setInterval(self._ANIM_INTERVALO_MS)
        self._timer_agua.timeout.connect(self._tick_animacion)
        self._timer_agua.start()

    # ------------------------------------------------------------
    def _tick_animacion(self) -> None:
        self._fase_agua = (self._fase_agua + self._ANIM_PASO_FASE) % (2 * math.pi * 100)
        self.update()

    def detener_animacion(self) -> None:
        """Detiene limpiamente el QTimer de la animacion del agua. Llamar
        desde el closeEvent de la ventana principal para evitar que el
        timer siga corriendo en segundo plano."""
        if self._timer_agua.isActive():
            self._timer_agua.stop()

    # ------------------------------------------------------------
    def actualizar(self, ds_h: Optional[float], ds_abs_m: Optional[float],
                    h_m: Optional[float], lado_estribo: Optional[str] = None) -> None:
        """Actualiza el resultado representado y fuerza el repintado.

        `lado_estribo`: "Izquierdo" o "Derecho" (o None/"" si no se
        especifico en el combo del Paso 2) -- indica cual de los dos
        estribos dibujados es el evaluado, para resaltarlo."""
        self._ds_h = ds_h
        self._ds_abs_m = ds_abs_m
        self._h_m = h_m
        self._lado_estribo = lado_estribo or None
        self.update()

    def limpiar(self) -> None:
        self.actualizar(None, None, None, None)

    # ------------------------------------------------------------
    def _profundidad_normalizada(self) -> float:
        """Devuelve un factor en [0, 1] proporcional a ds/h, con
        aplanamiento suave (tanh) para valores grandes o negativos."""
        if self._ds_h is None:
            return 0.0
        ds_h = max(self._ds_h, 0.0)  # un ds/h negativo no tiene sentido fisico
        return math.tanh(ds_h / self._DS_H_REFERENCIA)

    # ------------------------------------------------------------
    def _asegurar_textura_grava(self, margen_x: float, lecho_y: float,
                                 fondo_canvas_y: float, w: float) -> None:
        """Genera (una sola vez por tamano) puntos de grava/sedimento
        esparcidos en la franja del lecho, para que se vea textura en vez
        de un relleno de color plano."""
        tam_actual = (int(w), int(fondo_canvas_y - lecho_y))
        if tam_actual == self._ultimo_size and self._puntos_grava:
            return
        self._ultimo_size = tam_actual
        self._rng.seed(20261109)  # determinista: misma textura siempre
        puntos = []
        n = max(40, int((w - 2 * margen_x) / 14))
        for _ in range(n):
            px = margen_x + self._rng.random() * max(1.0, (w - 2 * margen_x))
            py_frac = self._rng.random()  # 0 = justo bajo el lecho, 1 = fondo
            radio = 1.0 + self._rng.random() * 2.2
            puntos.append((px, py_frac, radio))
        self._puntos_grava = puntos

    # ------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 (nombre impuesto por Qt)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        w = self.width()
        h = self.height()
        margen_x = 36
        margen_top = 14
        margen_bottom = 14

        # ---- Geometria base ----
        nivel_agua_y = margen_top + 0.16 * (h - margen_top - margen_bottom)
        lecho_y = margen_top + 0.56 * (h - margen_top - margen_bottom)
        fondo_canvas_y = h - margen_bottom
        profundidad_max_pozo = (fondo_canvas_y - lecho_y) * 0.85

        # ---- Geometria del TABLERO del puente (losa): solo su GROSOR se
        # calcula aqui (escala con el alto disponible, igual que la zapata,
        # `espesor_zapata`); su posicion vertical (`y_tablero`) NO se fija
        # aqui -- correccion  (bug real reportado por el proyecto con
        # capturas reales: la losa aparecia flotando, desconectada de los
        # estribos, con todo el rio de por medio). La causa raiz era que
        # `y_tablero` se fijaba cerca del borde superior del lienzo de forma
        # INDEPENDIENTE de donde terminaba realmente la cabeza del estribo
        # (`escala_estribo` mas abajo quedaba acotada por el ANCHO de la
        # zapata, no por el alto disponible, asi que el estribo salia mucho
        # mas bajo que el espacio reservado para el). Ahora `y_tablero` se
        # calcula DESPUES de conocer la cabeza real del estribo (ver bloque
        # "Estribos del puente" mas abajo), asi la losa SIEMPRE queda
        # apoyada justo encima de ambos estribos, sin importar la escala
        # resultante.
        alto_tablero = max(28.0, (fondo_canvas_y - margen_top) * 0.06)

        # ---- Anclas horizontales de los DOS estribos (izquierdo y
        # derecho, uno en cada margen del cauce) -- requisito de
        # el proyecto: "un puente real tiene DOS estribos... no un
        # solo estribo aislado como esta ahora". `x_punta_izq`/`x_punta_der`
        # son el x=0 (punta, lado del cauce) de cada uno en la misma
        # convencion de motor_estribo.geometria(); el cauce (y el pozo de
        # socavacion) queda SIEMPRE entre ambas puntas.
        ancho_estribo = max(46.0, w * 0.095)
        x_punta_izq = w * 0.37
        x_punta_der = w * 0.63

        # Correccion 2: el pozo de socavacion se dibuja
        # junto al estribo REALMENTE EVALUADO (combo "Estribo evaluado" del
        # Paso 2, ver ui/pantalla_prediccion.py -> `self._lado_estribo`),
        # no en un lugar ambiguo. Sin seleccion (Paso 1, o combo en "sin
        # especificar") se asume "Derecho" por defecto, el mismo lado que
        # ya se dibujaba antes de este cambio.
        lado_pozo = self._lado_estribo if self._lado_estribo in ("Izquierdo", "Derecho") else "Derecho"
        resaltar_estribo = self._ds_h is not None and self._lado_estribo in ("Izquierdo", "Derecho")
        signo_pozo = 1.0 if lado_pozo == "Derecho" else -1.0
        x_punta_pozo = x_punta_der if lado_pozo == "Derecho" else x_punta_izq
        # Mas ancho que la zapata (ancho_estribo*1.55, ver bloque del
        # estribo mas abajo) para que la socavacion se vea asomando a los
        # lados de la cimentacion, no completamente tapada por ella.
        ancho_pozo = ancho_estribo * 2.2
        x_pozo_centro = x_punta_pozo + signo_pozo * ancho_estribo / 2.0

        # ---- Geometria FIJA de la zapata (cimentacion), calculada ANTES
        # del pozo de socavacion -- a proposito desacoplada de
        # `profundidad_pozo` (correccion  criterio de diseno:
        # "la socavacion no llega a la zapata"). Antes la zapata se
        # empujaba siempre MAS ABAJO que el fondo del pozo
        # (lecho_y + profundidad_pozo + margen), con lo que el bloque
        # opaco de la zapata, dibujado DESPUES del pozo, tapaba por
        # completo la cuna naranja en la zona donde se solapaban -- se
        # veia como si la socavacion se quedara corta justo antes de
        # tocar la cimentacion, cuando en realidad quedaba escondida
        # debajo. Ahora la zapata tiene una profundidad fija (tipica de
        # cimentacion superficial) y es el pozo el que se extiende, como
        # minimo, un poco MAS ABAJO que la base de la zapata (ver
        # `_holgura_toque` abajo) para que siempre se vea una franja
        # naranja asomando por debajo del bloque gris: la lectura visual
        # inequivoca de "la socavacion alcanza y socava la cimentacion".
        alto_dibujable = fondo_canvas_y - margen_top
        y_base_pantalla = lecho_y + 6
        espesor_zapata = max(30.0, alto_dibujable * 0.18)
        y_tope_zapata = y_base_pantalla - 4
        y_pie_zapata = y_tope_zapata + espesor_zapata

        # Correccion (criterio de diseno): el dibujo NO debe mostrar la socavacion llegando
        # a la zapata si el valor REAL de ds no lo justifica. Antes, justo
        # aqui, se forzaba el pozo a llegar siempre al menos 10 px mas abajo
        # que la base de la zapata ("para que se viera llegar"), SIN
        # IMPORTAR el ds real -- un ajuste cosmetico de una ronda anterior
        # que hacia que el aviso de "zapata expuesta" (mas abajo) se
        # disparara casi siempre, fuera o no cierto para el caso evaluado.
        # Ahora el tamano del pozo depende UNICAMENTE del valor real de
        # ds/h (via `_profundidad_normalizada()`, que ya aplica el
        # aplanamiento tanh para no salirse del lienzo con valores grandes);
        # si con un ds pequeno el pozo queda claramente por encima de la
        # base de la zapata, asi debe verse -- es lo correcto y honesto.
        factor = self._profundidad_normalizada()
        profundidad_pozo = profundidad_max_pozo * factor

        # ---- Fondo (lienzo) ----
        painter.fillRect(self.rect(), QBrush(QColor(UI_COLORS["bg_secondary"])))

        # ---- Agua (degradado base) ----
        grad_agua = QLinearGradient(0, nivel_agua_y, 0, lecho_y)
        grad_agua.setColorAt(0.0, COLOR_AGUA_1)
        grad_agua.setColorAt(0.55, COLOR_AGUA_2)
        grad_agua.setColorAt(1.0, COLOR_AGUA_PROFUNDA)
        painter.setBrush(QBrush(grad_agua))
        painter.setPen(Qt.NoPen)
        painter.drawRect(QRectF(margen_x, nivel_agua_y, w - 2 * margen_x, lecho_y - nivel_agua_y))

        # ---- Ondas del agua animadas: 3 lineas sinusoidales semi-
        # transparentes, desfasadas entre si y desplazandose hacia la
        # derecha con `self._fase_agua` (avanzado por el QTimer). Dan la
        # sensacion de un rio fluyendo sin necesitar imagenes externas.
        self._dibujar_ondas(painter, margen_x, w - margen_x, nivel_agua_y, lecho_y)

        # Linea de nivel de agua
        pen_agua = QPen(COLOR_LINEA_AGUA, 2, Qt.SolidLine)
        painter.setPen(pen_agua)
        painter.drawLine(int(margen_x), int(nivel_agua_y), int(w - margen_x), int(nivel_agua_y))
        painter.setFont(QFont("Arial", 8, QFont.Bold))
        # Color corregido  accent_2 (#1B3A6B,
        # azul marino) casi no se leia sobre el fondo azul oscuro del
        # lienzo; blanco (text_primary) da contraste alto. Misma posicion.
        painter.setPen(QColor(UI_COLORS["text_primary"]))
        painter.drawText(
            QRectF(margen_x, nivel_agua_y - 18, 200, 16), Qt.AlignLeft,
            "Nivel de agua",
        )

        # ---- Lecho original (linea punteada de referencia) ----
        pen_lecho_ref = QPen(COLOR_LECHO_OSCURO, 1.5, Qt.DashLine)
        painter.setPen(pen_lecho_ref)
        painter.drawLine(int(margen_x), int(lecho_y), int(w - margen_x), int(lecho_y))

        # ---- Bloque de lecho (suelo) bajo la linea de lecho, rodeando el pozo ----
        path_lecho = QPainterPath()
        path_lecho.moveTo(margen_x, lecho_y)
        path_lecho.lineTo(x_pozo_centro - ancho_pozo / 2.0, lecho_y)
        # borde izquierdo del pozo (curva hacia abajo)
        path_lecho.cubicTo(
            x_pozo_centro - ancho_pozo / 4.0, lecho_y + profundidad_pozo,
            x_pozo_centro - ancho_pozo / 4.0, lecho_y + profundidad_pozo,
            x_pozo_centro, lecho_y + profundidad_pozo,
        )
        # borde derecho del pozo (curva hacia arriba)
        path_lecho.cubicTo(
            x_pozo_centro + ancho_pozo / 4.0, lecho_y + profundidad_pozo,
            x_pozo_centro + ancho_pozo / 4.0, lecho_y + profundidad_pozo,
            x_pozo_centro + ancho_pozo / 2.0, lecho_y,
        )
        path_lecho.lineTo(w - margen_x, lecho_y)
        path_lecho.lineTo(w - margen_x, fondo_canvas_y)
        path_lecho.lineTo(margen_x, fondo_canvas_y)
        path_lecho.closeSubpath()

        grad_lecho = QLinearGradient(0, lecho_y, 0, fondo_canvas_y)
        grad_lecho.setColorAt(0.0, COLOR_LECHO)
        grad_lecho.setColorAt(1.0, COLOR_LECHO_OSCURO)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(grad_lecho))
        painter.drawPath(path_lecho)

        # ---- Textura de grava/sedimento sobre el lecho (recortada al
        # mismo path, para que no se "salga" del bloque de suelo) ----
        self._asegurar_textura_grava(margen_x, lecho_y, fondo_canvas_y, w)
        painter.save()
        painter.setClipPath(path_lecho)
        painter.setPen(Qt.NoPen)
        for px, py_frac, radio in self._puntos_grava:
            py = lecho_y + py_frac * (fondo_canvas_y - lecho_y)
            color = COLOR_GRAVA_CLARA if (py_frac + px) % 1.0 < 0.5 else COLOR_GRAVA_OSCURA
            painter.setBrush(QBrush(color))
            painter.drawEllipse(QRectF(px - radio, py - radio, radio * 2, radio * 2))
        painter.restore()

        # ---- Zona socavada (hueco), resaltada en rojo/naranja ----
        if profundidad_pozo > 1.0:
            path_pozo = QPainterPath()
            path_pozo.moveTo(x_pozo_centro - ancho_pozo / 2.0, lecho_y)
            path_pozo.cubicTo(
                x_pozo_centro - ancho_pozo / 4.0, lecho_y + profundidad_pozo,
                x_pozo_centro - ancho_pozo / 4.0, lecho_y + profundidad_pozo,
                x_pozo_centro, lecho_y + profundidad_pozo,
            )
            path_pozo.cubicTo(
                x_pozo_centro + ancho_pozo / 4.0, lecho_y + profundidad_pozo,
                x_pozo_centro + ancho_pozo / 4.0, lecho_y + profundidad_pozo,
                x_pozo_centro + ancho_pozo / 2.0, lecho_y,
            )
            path_pozo.closeSubpath()

            grad_pozo = QLinearGradient(0, lecho_y, 0, lecho_y + profundidad_pozo)
            grad_pozo.setColorAt(0.0, COLOR_SOCAVACION_2)
            grad_pozo.setColorAt(1.0, COLOR_SOCAVACION)
            painter.setBrush(QBrush(grad_pozo))
            pen_pozo = QPen(COLOR_SOCAVACION, 1.5, Qt.SolidLine)
            painter.setPen(pen_pozo)
            painter.drawPath(path_pozo)

            # Linea de cota (dibujo tecnico, con travesanos) marcando la
            # profundidad de socavacion -- al lado del pozo que da hacia el
            # cauce (fuera de la zapata del estribo evaluado, que ahora es
            # mas ancha hacia el talon y taparia esta cota si se dibujara
            # superpuesta a ella); el lado del cauce depende de si el
            # estribo evaluado es el izquierdo o el derecho.
            if signo_pozo > 0:
                x_cota = x_pozo_centro - ancho_pozo / 2.0 - 16
            else:
                x_cota = x_pozo_centro + ancho_pozo / 2.0 + 16
            etiqueta_ds = (
                f"ds = {self._ds_abs_m:.3f} m" if self._ds_abs_m is not None else "ds"
            )
            self._dibujar_cota_v(
                painter, lecho_y, lecho_y + profundidad_pozo, x_cota,
                etiqueta_ds, QColor(UI_COLORS["text_primary"]),
            )

        # ---- Estribos del puente (IZQUIERDO y DERECHO, uno a cada margen
        # del cauce, sosteniendo el tablero entre ambos): usan la MISMA
        # rutina de dibujo que ui/diagrama_estribo.py
        # (`DiagramaEstribo.dibujar_perfil`), en vez de una silueta propia
        # esquematica -- criterio de diseno ( revision de
        # capturas en vivo): primero, que el estribo reutilice el dibujo
        # real del Paso 3/4 (ya aplicado); despues, que se vean los DOS
        # estribos de un puente real, no uno aislado. En Paso 1/2 todavia
        # no hay un diseño optimizado, asi que ambos usan la geometria de
        # referencia/semilla (`DiagramaEstribo._DEFAULT`) -- la MISMA que
        # se ve en el Paso 3/4 antes de correr la optimizacion. El estribo
        # REALMENTE EVALUADO (`lado_pozo`, ver combo del Paso 2) se resalta
        # con un reborde de acento y la etiqueta "✓ Evaluado"; el otro se
        # atenua (opacidad reducida) una vez que hay una prediccion -- asi
        # queda claro cual de los dos es el que se esta calculando.
        p_estribo = DiagramaEstribo._DEFAULT
        H_e, B_e = p_estribo["H"], p_estribo["B"]
        # Grosor de las vigas esquematicas bajo la losa (mismo factor que el
        # dibujo mas abajo) -- se calcula aqui, UNA sola vez, porque tambien
        # se usa para reservar el espacio vertical del estribo.
        # Correccion  (el proyecto, comparando dos capturas reales:
        # "la losa esta muy arriba, conectada al estribo por un poste
        # centrado delgado; quiero la losa mas abajo, casi pegada al tope
        # del estribo, SIN ese poste central"): antes este colchon vertical
        # (`alto_viga`) era grande (0.6x el alto de la losa) porque ahi
        # vivian las "vigas" esquematicas que conectaban el tablero con la
        # cabeza del estribo -- ese conjunto de trazos, sobre todo el que se
        # forzaba justo sobre el centro del parapeto (ver bloque "Vigas"
        # mas abajo, ahora removido), era exactamente el poste centrado que
        # el proyecto queria eliminar. Ahora solo se reserva una juntura minima
        # (apoyo/neopreno) para que la losa no se superponga visualmente con
        # el estribo, pero practicamente pegada a el.
        alto_viga = max(2.0, alto_tablero * 0.06)
        # Espacio reservado arriba para losa + vigas + un pequeno colchon de
        # aire -- correccion  (bug real, ver comentario junto a
        # `alto_tablero` arriba): antes este colchon solo se usaba para
        # acotar `alto_disponible_px`, pero la escala del estribo quedaba
        # casi siempre limitada por el ANCHO de una zapata artificialmente
        # angosta (`ancho_estribo * 1.9`), nunca llegaba a usar todo este
        # alto reservado, y el estribo resultante quedaba mucho mas bajo que
        # el tablero -- de ahi el hueco de agua entre ambos. Ahora la escala
        # se calcula con el ANCHO HORIZONTAL REAL disponible hasta el margen
        # del lienzo (mucho mayor que antes, aprovechando el espacio que
        # pedia el proyecto) y la posicion de la losa se fija DESPUES, justo
        # encima de la cabeza real del estribo ya escalado -- la union
        # queda garantizada sin importar cual de los dos limites (alto o
        # ancho) termine mandando.
        margen_superior_estribo = margen_top + alto_tablero + alto_viga + 8
        alto_disponible_px = max(1.0, y_pie_zapata - margen_superior_estribo)
        colchon_horizontal = 10.0
        ancho_disp_izq = (x_punta_izq - margen_x) - colchon_horizontal
        ancho_disp_der = (w - margen_x - x_punta_der) - colchon_horizontal
        ancho_disponible_px = max(10.0, min(ancho_disp_izq, ancho_disp_der))
        escala_estribo = min(ancho_disponible_px / max(B_e, 0.1), alto_disponible_px / max(H_e, 0.1))
        y0_estribo_px = y_pie_zapata  # y=0 del estribo (base de la zapata), igual para ambos

        # ---- Geometria REAL de la cajuela/nicho (escalon e1 + parapeto),
        # recalculada aqui con las MISMAS formulas que
        # DiagramaEstribo.dibujar_perfil (no se reinventa nada, solo se
        # necesitan estos valores ANTES de dibujar la losa, para anidarla
        # dentro del nicho en vez de flotar encima del parapeto) --
        # correccion  (el proyecto, con plano tecnico real de
        # referencia): "la losa se encuentra DENTRO del parapeto, no
        # encima" -- el asiento real donde se apoya la losa/viga es el
        # escalon (ancho N, entre el borde del escalon y el parapeto), a la
        # altura H-hpar, NO el tope del parapeto (H) como se anclaba antes
        # (de ahi que la losa pareciera flotar sobre un pedestal en vez de
        # quedar embebida en la cajuela real).
        Lp_e, tinf_e, tsup_e = p_estribo["Lp"], p_estribo["tinf"], p_estribo["tsup"]
        t1_e, t2_e = p_estribo.get("t1", 0.0), p_estribo.get("t2", 0.0)
        bpar_e, hpar_e, e1_e, D_e = p_estribo["bpar"], p_estribo["hpar"], p_estribo["e1"], p_estribo["D"]
        N_e = max(t2_e + tsup_e + t1_e - bpar_e, 0.0)
        xs_e = Lp_e + tinf_e - tsup_e - t1_e
        x_escalon_izq_m = xs_e
        x_parapeto_izq_m = xs_e + N_e
        x_asiento_centro_m = xs_e + N_e / 2.0
        y_pant_top_m = max(H_e - hpar_e - e1_e, D_e)
        y_escalon_top_m = y_pant_top_m + e1_e  # altura real del asiento/cajuela
        y_parapeto_top_m = y_escalon_top_m + hpar_e

        y_asiento_px = y0_estribo_px - y_escalon_top_m * escala_estribo
        y_parapeto_base_px = y_asiento_px
        y_parapeto_top_px = y0_estribo_px - y_parapeto_top_m * escala_estribo

        # La losa se ancla contra el ASIENTO real de la cajuela
        # (`y_asiento_px`), no contra el tope del parapeto -- y se hunde
        # ligeramente (`_nicho_embebido_px`) por debajo de esa linea para
        # que se lea como "encajada dentro" del nicho, no apoyada encima.
        _nicho_embebido_px = alto_tablero * 0.30
        y_tablero = y_asiento_px - alto_tablero + _nicho_embebido_px

        def _dibujar_un_estribo(lado: str, x_punta_px: float):
            """Dibuja un estribo completo (izquierdo o derecho) con la
            geometria semilla; `signo` orienta la punta (lado del cauce)
            hacia el centro del rio: +1 para el derecho (punta a la
            izquierda de su zapata, talon hacia la derecha), -1 para el
            izquierdo (espejado: punta a la derecha de su zapata, talon
            hacia la izquierda) -- misma convencion de x que
            motor_estribo.geometria(), solo con el sentido de avance de x
            invertido para el lado izquierdo."""
            signo = 1.0 if lado == "Derecho" else -1.0

            def X_e(x_m: float) -> float:
                return x_punta_px + signo * x_m * escala_estribo

            def Y_e(y_m: float) -> float:
                return y0_estribo_px - y_m * escala_estribo

            x_punta_zapata = X_e(0.0)
            x_talon_zapata = X_e(B_e)
            x_izq_zapata = min(x_punta_zapata, x_talon_zapata)
            x_der_zapata = max(x_punta_zapata, x_talon_zapata)

            es_evaluado = resaltar_estribo and lado == lado_pozo
            opacidad = 1.0 if (not resaltar_estribo or es_evaluado) else 0.40

            painter.save()
            painter.setOpacity(opacidad)

            # --- Relleno / terraplen de aproximacion contra la espalda
            # (talon) de la pantalla -- es la pista visual clave que
            # distingue a un ESTRIBO (retiene tierra de la via de acceso)
            # de un simple pilar. Anclado contra la cara real de la
            # pantalla (Lp+tsup arriba, Lp+tinf en la base).
            #  la cara del relleno es VERTICAL en x = Lp + t_inf
            # (motor_estribo.geometria(), ver dibujar_perfil).
            x_espalda_arriba = X_e(p_estribo["Lp"] + p_estribo["tinf"])
            x_espalda_abajo = X_e(p_estribo["Lp"] + p_estribo["tinf"])
            y_nivel_via = Y_e(H_e - p_estribo["hpar"] - p_estribo["e1"])  # bajo la cajuela/parapeto
            x_relleno_tope = x_espalda_arriba + signo * ancho_estribo * 1.1
            x_relleno_tope = max(margen_x + 2, min(x_relleno_tope, w - margen_x - 2))
            if abs(x_relleno_tope - x_espalda_arriba) > 4:
                path_relleno = QPainterPath()
                path_relleno.moveTo(x_espalda_arriba, y_nivel_via)
                path_relleno.lineTo(x_relleno_tope, y_nivel_via)
                path_relleno.lineTo(x_talon_zapata, y_tope_zapata)
                path_relleno.lineTo(x_espalda_abajo, y_tope_zapata)
                path_relleno.closeSubpath()
                grad_relleno = QLinearGradient(0, y_nivel_via, 0, y_tope_zapata)
                grad_relleno.setColorAt(0.0, COLOR_LECHO)
                grad_relleno.setColorAt(1.0, COLOR_LECHO_OSCURO)
                painter.setPen(QPen(COLOR_LECHO_OSCURO, 1.3, Qt.SolidLine))
                painter.setBrush(QBrush(grad_relleno))
                painter.drawPath(path_relleno)
                # Linea de la superficie de rodadura del terraplen de acceso
                painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.5, Qt.SolidLine))
                painter.drawLine(QPointF(x_espalda_arriba, y_nivel_via),
                                  QPointF(x_relleno_tope, y_nivel_via))

            # --- Sombra proyectada (volumen) del estribo ---
            # Correccion 
            # esta sombra usaba el rectangulo ENVOLVENTE de todo el estribo
            # (ancho de zapata x altura total H_e), pero el perfil real
            # (`DiagramaEstribo.dibujar_perfil`) NO es un rectangulo relleno
            # de esas dimensiones -- la pantalla se angosta hacia arriba
            # (tsup < tinf) y la cajuela/parapeto son mucho mas angostos que
            # la zapata, asi que gran parte de ese rectangulo nunca queda
            # cubierta por el cuerpo dibujado encima. Eso dejaba un bloque
            # oscuro semitransparente visible PERMANENTEMENTE justo por
            # encima del nivel de agua, en la zona del cabezal/parapeto,
            # tapando el estribo incluso sin ninguna prediccion en curso.
            # Ahora la sombra se limita a la huella de la ZAPATA (D de
            # espesor), que si es un rectangulo relleno real en el dibujo,
            # asi el leve offset de la sombra nunca "sale" de una zona vacia.
            D_e = p_estribo["D"]
            rect_sombra = QRectF(x_izq_zapata + 4, Y_e(D_e) + 4,
                                  x_der_zapata - x_izq_zapata, y_pie_zapata - Y_e(D_e))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(COLOR_SOMBRA))
            painter.drawRect(rect_sombra)

            # --- Cuerpo del estribo (zapata + pantalla + cajuela +
            # parapeto): MISMA rutina de dibujo que ui/diagrama_estribo.py
            # (Paso 3/4/5), sin cotas/etiquetas de orientacion (este
            # diagrama ya tiene sus propias cotas de ds/h y h).
            geom_estribo = DiagramaEstribo.dibujar_perfil(
                painter, p_estribo, X_e, Y_e, con_cotas=False, con_etiquetas=False,
            )

            # Anidado REAL en la cajuela (correccion  el proyecto, con
            # plano tecnico de referencia): la losa ya NO se ancla contra el
            # centro del parapeto (eso la dejaba flotando ENCIMA del
            # parapeto, no DENTRO de el). Se ancla contra el ASIENTO real
            # del escalon (`x_asiento_centro_m`/`y_asiento_px`, calculados
            # arriba con las mismas formulas de
            # DiagramaEstribo.dibujar_perfil) y el extremo de la losa se
            # mete un poco DENTRO del ancho del parapeto (`x_par_min_px`/
            # `x_par_max_px`) para que, al redibujar el parapeto POR ENCIMA
            # de la losa (ver bloque "Parapeto por delante de la losa" mas
            # abajo), la pared del parapeto quede visualmente abrazando el
            # extremo de la losa -- el "nicho en U" del mockup del proyecto, no
            # un saliente suelto en el aire.
            x_asiento_px = X_e(x_asiento_centro_m)
            x_par_a_px = X_e(x_parapeto_izq_m)
            x_par_b_px = X_e(x_parapeto_izq_m + bpar_e)
            x_par_min_px, x_par_max_px = min(x_par_a_px, x_par_b_px), max(x_par_a_px, x_par_b_px)
            # Cara del parapeto mas cercana al centro del rio/al otro
            # estribo (la que debe "morder" el extremo de la losa).
            x_cara_interior_parapeto_px = x_par_max_px if lado == "Izquierdo" else x_par_min_px
            overlap_nicho_px = (x_par_max_px - x_par_min_px) * 0.45
            x_extremo_losa = x_cara_interior_parapeto_px + signo * overlap_nicho_px

            if es_evaluado:
                # Reborde de acento: marca visualmente cual de los dos
                # estribos es el que se esta evaluando.
                painter.setPen(QPen(QColor(UI_COLORS["accent_2"]), 3, Qt.SolidLine))
                painter.setBrush(Qt.NoBrush)
                painter.drawRect(QRectF(
                    x_izq_zapata - 3, Y_e(H_e) - 3,
                    x_der_zapata - x_izq_zapata + 6, y_pie_zapata - Y_e(H_e) + 6,
                ))
            painter.restore()

            # --- Etiqueta "Estribo Izquierdo/Derecho" (+ "✓ Evaluado"),
            # siempre a opacidad plena para que se lea con claridad aunque
            # el estribo este atenuado. ---
            painter.setFont(QFont("Arial", 8, QFont.Bold))
            painter.setPen(QColor(UI_COLORS["accent_2"]) if es_evaluado else QColor(UI_COLORS["text_secondary"]))
            etiqueta = f"Estribo {lado}" + ("  ✓ Evaluado" if es_evaluado else "")
            # Ancho minimo mayor cuando se agrega "✓ Evaluado" (texto mas
            # largo que "Estribo Izquierdo/Derecho" solo) -- sin esto, con
            # una zapata angosta el texto quedaba recortado por los bordes
            # del rectangulo (QPainter clippea drawText a su QRectF).
            ancho_etiqueta = max(x_der_zapata - x_izq_zapata, 170.0 if es_evaluado else 90.0)
            centro_zapata = (x_izq_zapata + x_der_zapata) / 2.0
            painter.drawText(
                QRectF(centro_zapata - ancho_etiqueta / 2.0, y_pie_zapata + 4, ancho_etiqueta, 14),
                Qt.AlignCenter, etiqueta,
            )
            return (x_izq_zapata, x_der_zapata, x_talon_zapata, x_extremo_losa,
                    x_par_min_px, x_par_max_px, opacidad)

        (x_izq_zapata_izq, x_der_zapata_izq, x_talon_izq, x_extremo_losa_izq,
         x_par_min_izq, x_par_max_izq, opacidad_izq) = _dibujar_un_estribo("Izquierdo", x_punta_izq)
        (x_izq_zapata_der, x_der_zapata_der, x_talon_der, x_extremo_losa_der,
         x_par_min_der, x_par_max_der, opacidad_der) = _dibujar_un_estribo("Derecho", x_punta_der)
        x_talon_evaluado = x_talon_izq if lado_pozo == "Izquierdo" else x_talon_der

        # ---- Aviso "zapata expuesta": verificacion REAL, en metros, no en
        # pixeles -- correccion  (criterio de diseno, confirmada
        # explicitamente: el diagrama NO debe mostrar algo como valido/
        # representativo si no lo es realmente). Antes esta condicion
        # comparaba `profundidad_max_pozo * factor` (pixeles de pantalla,
        # ya manipulados por el forzado cosmetico eliminado arriba) contra
        # `_profundidad_zapata` (otro valor en pixeles, sin relacion con
        # ninguna magnitud fisica real) -- por eso el aviso se disparaba
        # casi siempre, independientemente del caso real.
        #
        # El criterio real, equivalente al que ya usa el motor de diseño
        # (ver backend/motor/datos_ejemplo.py: `hf_eff = max(hf - s, 0)`,
        # con hf = z_front - z_base = profundidad de desplante medida desde
        # el lecho/terreno al pie, y s = socavacion): la zapata queda
        # expuesta cuando la socavacion predicha ds (en metros) alcanza o
        # supera esa misma profundidad de desplante D. Aqui se usa el D de
        # la geometria de referencia dibujada (`p_estribo["D"]`, la unica
        # disponible en Paso 1/2, antes de correr el diseño/optimizacion
        # del Paso 3/4 sobre el caso real).
        #
        # Solo se evalua si se conoce ds en METROS (`ds_abs_m`, que
        # requiere que el usuario haya ingresado el tirante h): con solo
        # ds/h (adimensional) no hay forma honesta de compararlo contra una
        # profundidad en metros, asi que sin h no se muestra ningun aviso
        # (mejor no decir nada que inventar una conclusion).
        #
        # MARGEN DE SEGURIDAD: se deja en 0.0 a proposito. No se encontro,
        # ni en este codigo, ni en la tesis, ni en
        # los documentos internos del proyecto, un margen adicional de empotramiento bajo la
        # socavacion citado de alguna norma (AASHTO LRFD, Manual de Puentes
        # MTC o HEC-18) para este caso especifico -- por eso no se fabrica
        # una cifra. Si el proyecto quiere agregar un margen adicional, debe
        # confirmar el valor y la norma que lo respalda; mientras tanto se
        # deja como parametro explicito en 0.0 para que sea facil de ajustar
        # despues sin tocar el resto de la logica.
        D_real_m = p_estribo["D"]
        MARGEN_SEGURIDAD_EMPOTRAMIENTO_M = 0.0  # TODO el proyecto: confirmar si se quiere un margen adicional (y la norma que lo respalda) -- ver comentario arriba.
        zapata_expuesta = (
            self._ds_abs_m is not None
            and self._ds_abs_m >= (D_real_m - MARGEN_SEGURIDAD_EMPOTRAMIENTO_M)
        )
        if zapata_expuesta:
            painter.setFont(QFont("Arial", 8, QFont.Bold))
            painter.setPen(QColor(UI_COLORS["danger"]))
            # Debajo de la etiqueta "Estribo Izquierdo/Derecho" (no a la
            # altura de "Lecho original", que esta casi en la misma linea y
            # se solapaba con este aviso cuando el evaluado era el
            # izquierdo, cerca del margen izquierdo del lienzo).
            rect_aviso = QRectF(x_talon_evaluado - 150, y_pie_zapata + 18, 300, 16)
            painter.drawText(
                rect_aviso, Qt.AlignCenter,
                f"⚠ desplante D = {D_real_m:.2f} m, ds = {self._ds_abs_m:.3f} m: zapata expuesta",
            )

        # ---- Cota del tirante de agua h (dibujo tecnico acotado; deja visualmente claro
        # que h es la columna de agua, NO una variable del modelo) ----
        if self._h_m is not None and self._h_m > 0:
            x_cota_h = margen_x + 14
            # Punto 5m: la etiqueta azul (accent_1) sobre
            # el agua azul casi no se leia. Se mantiene la linea de cota en
            # azul, pero el texto va en blanco sobre un recuadro oscuro
            # semiopaco (alto contraste en cualquier fondo).
            self._dibujar_cota_v(
                painter, nivel_agua_y, lecho_y, x_cota_h,
                "", QColor(UI_COLORS["accent_1"]),
            )
            texto_h = f"Tirante h = {self._h_m:.2f} m"
            painter.save()
            painter.setFont(QFont("Arial", 8, QFont.Bold))
            ancho_txt = painter.fontMetrics().horizontalAdvance(texto_h) + 10
            painter.translate(x_cota_h - 8, (nivel_agua_y + lecho_y) / 2)
            painter.rotate(-90)
            caja = QRectF(-ancho_txt / 2, -15, ancho_txt, 15)
            painter.setPen(QPen(QColor(UI_COLORS["accent_3"]), 1.0))
            painter.setBrush(QBrush(QColor(13, 27, 42, 225)))
            painter.drawRoundedRect(caja, 3, 3)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(caja, Qt.AlignCenter, texto_h)
            painter.restore()

        # ---- Tablero del puente (losa) + vigas esquematicas: apoyado
        # sobre AMBOS estribos (izquierdo y derecho) -- requisito de
        # el proyecto: "el tablero/viga losa apoyado sobre ambos, no
        # un solo estribo aislado". `y_tablero` se calculo en el bloque
        # "Estribos del puente" de arriba, ANCLADO contra la cabeza real de
        # los estribos ya escalados (no contra un offset fijo del borde
        # superior), para que nunca quede flotando con un hueco de agua
        # entre la losa y los estribos.
        #
        # Reescrito  (criterio de diseno, tras ver dos capturas
        # reales): quiere el ACABADO de perspectiva/volumen de una version
        # anterior (degradado metalico + rayado diagonal tipo nervaduras),
        # pero CONSERVANDO lo bueno de la version actual (sin fondo blanco
        # propio ni descuelgues). En esa misma ronda la losa aun cruzaba de
        # margen a margen del lienzo; en una ronda posterior (ver
        # "Correccion 1" justo abajo) el ancho se acoto a la posicion real
        # de los estribos. Se logra sin agregar ningun elemento ajeno al
        # mismo `rect_tablero` ya acotado abajo (mismos limites y de
        # siempre, para no tocar el presupuesto vertical reservado para el
        # estribo): se divide en una franja superior (trapecio inclinado
        # hacia adentro en ambos extremos, simulando la cara SUPERIOR de la
        # losa vista en perspectiva) y una franja inferior (la cara
        # FRONTAL, con degradado diagonal + rayado de nervaduras). Ningun
        # circulo ni callout -- solo geometria con una funcion tecnica
        # clara (cara superior / cara frontal / nervaduras).
        # Correccion 1:
        # antes la losa cruzaba TODO el ancho del canvas (margen_x a
        # w-margen_x), sobresaliendo bastante mas alla de ambos estribos.
        # Un tablero de puente real se apoya ENTRE sus dos estribos, con
        # poco vuelo en voladizo a los lados -- asi que ahora el ancho de
        # la losa se referencia a la posicion REAL de los estribos.
        #
        # OJO: la referencia NO puede ser el borde externo de la ZAPATA
        # (`x_izq_zapata_izq`/`x_der_zapata_der`, el talon que se entierra
        # en el terraplen de aproximacion) -- esa zapata se escala para
        # aprovechar casi todo el ancho horizontal disponible hasta el
        # margen del lienzo (ver `ancho_disponible_px` en el bloque
        # "Estribos del puente" de arriba), asi que usar su borde externo
        # seguia dando una losa de margen a margen, igual que antes. Usar
        # la PUNTA (`x_punta_izq`/`x_punta_der`, el borde de la zapata que
        # da hacia el cauce) tampoco sirve: queda del lado del cauce del
        # cabezal/pantalla real (el cuerpo vertical que sostiene el
        # tablero), asi que el tablero quedaba sin tocar siquiera el
        # cabezal dibujado.
        #
        # Correccion  (el proyecto, con plano tecnico real de
        # referencia, 529.png/530.png): la referencia ya NO es el centro del
        # parapeto -- eso dejaba la losa apoyada ENCIMA del parapeto, no
        # DENTRO de la cajuela real. Ahora cada extremo de la losa es
        # `x_extremo_losa_izq`/`x_extremo_losa_der` (calculados dentro de
        # `_dibujar_un_estribo`): el asiento real del escalon, mordiendo un
        # poco el ancho del parapeto, para que el parapeto (redibujado por
        # encima de la losa mas abajo) la abrace por el costado como un
        # nicho real, en vez de flotar con un saliente suelto.
        x_izq = max(margen_x, min(x_extremo_losa_izq, x_extremo_losa_der))
        x_der = min(w - margen_x, max(x_extremo_losa_izq, x_extremo_losa_der))

        rect_tablero = QRectF(x_izq, y_tablero, x_der - x_izq, alto_tablero)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(COLOR_SOMBRA))
        painter.drawRect(rect_tablero.translated(3, 3))

        # Franja superior: cara vista en perspectiva (trapecio inclinado
        # hacia adentro en ambos extremos). El inset NUNCA saca la figura
        # de los limites [x_izq, x_der] ya establecidos (ahora acotados a
        # la posicion de los estribos, ver arriba), asi la losa sigue
        # cruzando todo su ancho visible, de estribo a estribo.
        alto_cara_sup = alto_tablero * 0.32
        inset_persp = min(alto_cara_sup * 0.9, (x_der - x_izq) * 0.05)
        path_cara_sup = QPainterPath()
        path_cara_sup.moveTo(x_izq + inset_persp, y_tablero)
        path_cara_sup.lineTo(x_der - inset_persp, y_tablero)
        path_cara_sup.lineTo(x_der, y_tablero + alto_cara_sup)
        path_cara_sup.lineTo(x_izq, y_tablero + alto_cara_sup)
        path_cara_sup.closeSubpath()
        grad_cara_sup = QLinearGradient(x_izq, y_tablero, x_der, y_tablero + alto_cara_sup)
        grad_cara_sup.setColorAt(0.0, COLOR_ESTRIBO_CLARO.lighter(112))
        grad_cara_sup.setColorAt(0.5, COLOR_ESTRIBO_CLARO)
        grad_cara_sup.setColorAt(1.0, COLOR_ESTRIBO)
        painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.3))
        painter.setBrush(QBrush(grad_cara_sup))
        painter.drawPath(path_cara_sup)

        # Franja inferior: cara frontal, degradado metalico diagonal
        # (claro arriba-izquierda a oscuro abajo-derecha, sensacion de
        # volumen) + rayado diagonal sugiriendo nervaduras/vigas internas.
        y_cara_fte = y_tablero + alto_cara_sup
        rect_cara_fte = QRectF(x_izq, y_cara_fte, x_der - x_izq, alto_tablero - alto_cara_sup)
        grad_cara_fte = QLinearGradient(rect_cara_fte.topLeft(), rect_cara_fte.bottomRight())
        grad_cara_fte.setColorAt(0.0, COLOR_ESTRIBO)
        grad_cara_fte.setColorAt(0.5, COLOR_ESTRIBO_OSCURO)
        grad_cara_fte.setColorAt(1.0, COLOR_ESTRIBO_BORDE)
        painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.3))
        painter.setBrush(QBrush(grad_cara_fte))
        painter.drawRect(rect_cara_fte)

        painter.save()
        painter.setClipRect(rect_cara_fte)
        paso_nervadura = max(16.0, alto_tablero * 0.55)
        alto_fte = rect_cara_fte.height()
        pen_clara = QPen(QColor(255, 255, 255, 55), 1.4, Qt.SolidLine)
        pen_oscura = QPen(QColor(0, 0, 0, 90), 1.4, Qt.SolidLine)
        x_cursor = x_izq - alto_fte
        i = 0
        while x_cursor <= x_der + alto_fte:
            painter.setPen(pen_clara if i % 2 == 0 else pen_oscura)
            painter.drawLine(
                QPointF(x_cursor, y_cara_fte + alto_fte),
                QPointF(x_cursor + alto_fte, y_cara_fte),
            )
            x_cursor += paso_nervadura
            i += 1
        painter.restore()

        # Borde general de todo el tablero (une visualmente ambas caras
        # en una sola pieza).
        painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.6))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(rect_tablero)

        # Linea de "carpeta asfaltica" (rodadura) en el borde superior de
        # la losa -- un trazo oscuro delgado que marca visualmente la
        # superficie de rodadura, distinguiendola del cuerpo de concreto de
        # la losa debajo (antes la losa completa era una sola barra sin
        # ningun detalle interno que ayudara a leerla como "losa").
        painter.setPen(QPen(COLOR_ESTRIBO_OSCURO, 2.5))
        painter.drawLine(
            int(x_izq + 2), int(y_tablero + 3),
            int(x_der - 2), int(y_tablero + 3),
        )

        # ---- Barandas (pasamanos peatonales): punto 2 criterio de diseno
        # -- una fila de postes
        # verticales cortos y delgados, espaciados regularmente a lo largo
        # del borde superior/trasero de la losa en perspectiva (la arista
        # a y=y_tablero del trapecio `path_cara_sup` dibujado arriba), mas
        # un pasamanos horizontal delgado conectandolos por encima. Color
        # metalico claro (`COLOR_BARANDA*`), deliberadamente distinto del
        # concreto de la losa para que se note como elemento independiente.
        x_baranda_izq = x_izq + inset_persp
        x_baranda_der = x_der - inset_persp
        if x_baranda_der > x_baranda_izq:
            alto_poste = alto_tablero * 0.55
            y_poste_base = y_tablero
            y_poste_tope = y_tablero - alto_poste
            paso_poste = max(14.0, alto_tablero * 0.5)
            n_postes = max(2, int(round((x_baranda_der - x_baranda_izq) / paso_poste)))
            painter.setPen(QPen(COLOR_BARANDA_OSCURA, 1.6))
            for i in range(n_postes + 1):
                xp = x_baranda_izq + (x_baranda_der - x_baranda_izq) * i / n_postes
                painter.drawLine(QPointF(xp, y_poste_base), QPointF(xp, y_poste_tope))
            painter.setPen(QPen(COLOR_BARANDA, 2.2))
            painter.drawLine(QPointF(x_baranda_izq, y_poste_tope), QPointF(x_baranda_der, y_poste_tope))

        # ---- Parapeto por delante de la losa (correccion 
        # el proyecto, con plano tecnico real 529.png + mockup 530.png de
        # referencia): antes aqui vivian dos salientes de pretil INVENTADOS,
        # sueltos en el aire en los extremos de la losa, sin relacion con la
        # cajuela real del estribo (`DiagramaEstribo.dibujar_perfil` ya
        # dibuja el parapeto real bpar x hpar, pero quedaba TAPADO por la
        # losa, dibujada encima en el z-order). Ahora, en su lugar, se
        # REDIBUJA el mismo parapeto real (misma geometria de
        # `x_par_min_px`/`x_par_max_px`/`y_parapeto_top_px`/
        # `y_parapeto_base_px`, calculados en `_dibujar_un_estribo` con las
        # formulas de `dibujar_perfil`) POR ENCIMA de la losa ya dibujada,
        # para que la pared del parapeto quede visualmente al FRENTE del
        # extremo de la losa, abrazandolo por el costado -- el nicho en "U"
        # del mockup, no un saliente suelto.
        # CAUSA REAL diagnosticada  (4to intento, confirmada con
        # render offscreen real antes de tocar nada -- ver zoom guardado
        # durante el diagnostico): este rectangulo se redibujaba con el
        # MISMO degradado de grises (COLOR_ESTRIBO_CLARO -> COLOR_ESTRIBO_
        # OSCURO) que usan el fuste del estribo justo debajo Y la cara
        # superior de la losa justo encima (`grad_cara_sup`, mas arriba en
        # este mismo archivo, usa exactamente esos mismos tonos). A simple
        # vista, sin ningun quiebre de color, el ojo lee fuste+parapeto+losa
        # como una sola masa gris continua -- NUNCA como una pared delgada
        # que sobresale formando un nicho en "U". Ademas, a la escala tipica
        # de este diagrama bpar (0.20-0.30 m reales) cae en apenas ~13 px de
        # ancho, mas delgado que el propio borde de los demas elementos, y
        # este diagrama (a diferencia de ui/diagrama_estribo.py, Paso 3/4/5)
        # NUNCA tuvo ninguna etiqueta de texto identificando el parapeto
        # (con_etiquetas=False en la llamada a dibujar_perfil mas arriba) --
        # asi que tampoco habia ningun "Parapeto" escrito que ayudara a
        # ubicarlo. Esta es exactamente la vista que el proyecto revisaba cuando
        # dijo "dibújame bien el parapeto, que no puedo representarlo
        # correctamente" (Paso 1, ver 541.png).
        #
        # Correccion: color teal propio (COLOR_PARAPETO*, definido en
        # ui/diagrama_estribo.py para que Paso 1/2/3/4/5 se vean
        # consistentes), ensanche visual minimo esquematico
        # (ANCHO_MIN_PARAPETO_PX, misma constante que usa dibujar_perfil) y
        # una etiqueta corta "Parapeto" junto a la pared.
        for x_par_min, x_par_max, opacidad_lado, lado_nombre in (
            (x_par_min_izq, x_par_max_izq, opacidad_izq, "Izquierdo"),
            (x_par_min_der, x_par_max_der, opacidad_der, "Derecho"),
        ):
            if x_par_max <= x_par_min:
                continue
            ancho_real_px = x_par_max - x_par_min
            ancho_dibujo_px = max(ancho_real_px, ANCHO_MIN_PARAPETO_PX)
            centro_par_px = (x_par_min + x_par_max) / 2.0
            x_par_min_dibujo = centro_par_px - ancho_dibujo_px / 2.0
            rect_parapeto = QRectF(x_par_min_dibujo, y_parapeto_top_px, ancho_dibujo_px,
                                    y_parapeto_base_px - y_parapeto_top_px)
            grad_parapeto = QLinearGradient(rect_parapeto.topLeft(), rect_parapeto.topRight())
            grad_parapeto.setColorAt(0.0, COLOR_PARAPETO_CLARO)
            grad_parapeto.setColorAt(0.55, COLOR_PARAPETO)
            grad_parapeto.setColorAt(1.0, COLOR_PARAPETO_OSCURO)
            painter.save()
            painter.setOpacity(opacidad_lado)
            painter.setPen(QPen(COLOR_PARAPETO_BORDE, 1.8))
            painter.setBrush(QBrush(grad_parapeto))
            # Remate superior en cabezal tipo placa (union con la losa, ver
            # 552.png de referencia): poste angosto que sube desde el
            # estribo y, justo debajo de la losa, un cabezal/placa horizontal
            # mas ANCHO que el poste, de bordes RECTOS (sin redondear) --
            # ajuste criterio de diseno  (reemplaza el remate
            # redondeado de la ronda anterior). Ya NO se dibuja la etiqueta
            # de texto "Parapeto": el proyecto confirmo explicitamente que no la
            # quiere (este diagrama es solo esquematico, los valores reales
            # bpar/hpar se acotan aparte en ui/diagrama_estribo.py, Paso
            # 3/4/5).
            # Cajuela: va ABAJO, a la
            # altura del asiento de la losa, delante del extremo del tablero
            # y extendida hacia el cauce (ancho real N); el parapeto es solo
            # el poste recto que sube desde ahi.
            n_px = N_e * escala_estribo
            alto_cajuela_px = max(e1_e * escala_estribo, 8.0)
            if lado_nombre == "Izquierdo":
                x_caj_a, x_caj_b = rect_parapeto.left(), rect_parapeto.right() + n_px
            else:
                x_caj_a, x_caj_b = rect_parapeto.left() - n_px, rect_parapeto.right()
            rect_cajuela = QRectF(x_caj_a, y_parapeto_base_px, x_caj_b - x_caj_a, alto_cajuela_px)
            grad_cajuela = QLinearGradient(rect_cajuela.topLeft(), rect_cajuela.bottomLeft())
            grad_cajuela.setColorAt(0.0, COLOR_PARAPETO_CLARO)
            grad_cajuela.setColorAt(1.0, COLOR_PARAPETO_OSCURO)
            painter.setBrush(QBrush(grad_cajuela))
            painter.drawRect(rect_cajuela)
            painter.setBrush(QBrush(grad_parapeto))
            painter.drawRect(rect_parapeto)
            painter.restore()

        # ---- Losa de transicion (elemento secundario, plano 529.png:
        # "0.30" cerca de la rasante, claramente DISTINTO de la losa
        # principal del tablero) -- una laja delgada apoyada sobre el
        # terraplen de aproximacion, a nivel de la rasante (tope del
        # parapeto = tope de la via), justo detras del parapeto de cada
        # estribo (lado del relleno, NO del cauce). Deliberadamente mas
        # delgada que la losa principal y en una posicion distinta (sobre
        # el relleno, no sobre el asiento/cajuela) para que no se confunda
        # con el tablero del puente.
        grosor_losa_transicion = max(3.0, alto_tablero * 0.22)
        largo_losa_transicion = ancho_estribo * 0.85
        centro_canvas_x = w / 2.0
        for x_par_min, x_par_max, opacidad_lado in (
            (x_par_min_izq, x_par_max_izq, opacidad_izq),
            (x_par_min_der, x_par_max_der, opacidad_der),
        ):
            if x_par_max <= x_par_min:
                continue
            # Cara del parapeto mas lejana al centro del rio = lado del
            # relleno/rasante, donde debe apoyarse la losa de transicion.
            dist_min = abs(x_par_min - centro_canvas_x)
            dist_max = abs(x_par_max - centro_canvas_x)
            if dist_min > dist_max:
                x_cara_relleno, direccion = x_par_min, -1.0
            else:
                x_cara_relleno, direccion = x_par_max, 1.0
            x_a = x_cara_relleno
            x_b = x_cara_relleno + direccion * largo_losa_transicion
            x_izq_lt, x_der_lt = min(x_a, x_b), max(x_a, x_b)
            rect_losa_transicion = QRectF(
                x_izq_lt, y_parapeto_top_px - grosor_losa_transicion,
                x_der_lt - x_izq_lt, grosor_losa_transicion,
            )
            painter.save()
            painter.setOpacity(opacidad_lado * 0.9)
            painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.1))
            painter.setBrush(QBrush(COLOR_ESTRIBO_CLARO.lighter(108)))
            painter.drawRect(rect_losa_transicion)
            painter.restore()

        # ---- Etiqueta "Lecho original" ----
        painter.setFont(QFont("Arial", 8, QFont.Bold))
        # Color corregido  marron oscuro
        # (#6D4C41) sobre el lecho marron (#8D6E63) casi no se leia; blanco
        # da contraste ~4.6:1 sobre ese marron. Misma posicion.
        painter.setPen(QColor(UI_COLORS["text_primary"]))
        painter.drawText(
            QRectF(margen_x, lecho_y + 4, 200, 16), Qt.AlignLeft, "Lecho original",
        )

        # ---- Texto con el valor numerico de la socavacion ----
        painter.setFont(QFont("Arial", 9, QFont.Bold))
        painter.setPen(QColor(UI_COLORS["danger"]))
        if self._ds_h is None:
            texto = "Presiona \"Predecir ds/h\" para dibujar la socavación"
            painter.setPen(QColor(UI_COLORS["text_secondary"]))
        elif self._ds_abs_m is not None:
            texto = f"ds ≈ {self._ds_abs_m:.3f} m  (ds/h = {self._ds_h:.4f}, h = {self._h_m:.3f} m)"
        else:
            texto = f"ds/h ≈ {self._ds_h:.4f}  (esquemático: ds en metros con el tirante h del Paso 3)"
        painter.drawText(
            QRectF(margen_x, fondo_canvas_y - 2, w - 2 * margen_x, 20),
            Qt.AlignLeft, texto,
        )

        painter.end()

    # ------------------------------------------------------------
    # Lineas de cota (dibujo tecnico acotado), mismo estilo/helper que
    # ui/diagrama_estribo.py ( criterio de diseno: "el diagrama
    # de socavacion no se ve con calidad profesional, mejoralo al nivel del
    # diagrama del estribo del Paso 4") -- travesanos perpendiculares en
    # vez de flechas abiertas, fuente Consolas 8 (int, no float: un tamano
    # de fuente float causo un crash nativo intermitente en diagrama_estribo.py,
    # ver material no publicado seccion 9.6).
    @staticmethod
    def _dibujar_cota_v(painter: QPainter, ya: float, yb: float, x: float,
                         texto: str, color: QColor) -> None:
        if yb < ya:
            ya, yb = yb, ya
        painter.setPen(QPen(color, 1.1, Qt.SolidLine))
        painter.drawLine(QPointF(x, ya), QPointF(x, yb))
        for y in (ya, yb):
            painter.drawLine(QPointF(x - 4, y), QPointF(x + 4, y))
        if texto:
            painter.setFont(QFont("Consolas", 8, QFont.Bold))
            painter.save()
            painter.translate(x - 6, (ya + yb) / 2)
            painter.rotate(-90)
            painter.drawText(QRectF(-60, -10, 120, 14), Qt.AlignCenter, texto)
            painter.restore()

    @staticmethod
    def _dibujar_cota_h(painter: QPainter, xa: float, xb: float, y: float,
                         texto: str, color: QColor) -> None:
        if xb <= xa:
            xa, xb = xb, xa
        painter.setPen(QPen(color, 1.1, Qt.SolidLine))
        painter.drawLine(QPointF(xa, y), QPointF(xb, y))
        for x in (xa, xb):
            painter.drawLine(QPointF(x, y - 4), QPointF(x, y + 4))
        if texto:
            painter.setFont(QFont("Consolas", 8, QFont.Bold))
            painter.drawText(QRectF(xa, y - 15, xb - xa, 14), Qt.AlignCenter, texto)

    # ------------------------------------------------------------
    def _dibujar_ondas(self, painter: QPainter, x0: float, x1: float,
                        y_top: float, y_bottom: float) -> None:
        """Dibuja 3 lineas onduladas (sinusoides) semi-transparentes sobre
        el agua, desplazadas horizontalmente segun `self._fase_agua`. Es la
        animacion de "rio en movimiento" criterio de diseno: simple (no usa
        shaders ni sprites), pero perceptible porque el QTimer la redibuja
        cada ~70 ms."""
        franja = y_bottom - y_top
        if franja <= 4:
            return
        configs = (
            # (fraccion_y, amplitud, longitud_onda, velocidad, color, grosor)
            (0.28, 3.2, 70.0, 1.0, QColor(255, 255, 255, 90), 1.6),
            (0.55, 4.0, 95.0, -0.7, QColor(174, 214, 241, 110), 1.8),
            (0.80, 2.6, 60.0, 1.3, QColor(21, 67, 96, 130), 1.4),
        )
        paso = 6.0
        for frac_y, amplitud, longitud, velocidad, color, grosor in configs:
            y_base = y_top + franja * frac_y
            path = QPainterPath()
            x = x0
            primero = True
            while x <= x1:
                y = y_base + amplitud * math.sin(
                    (x / longitud) * 2 * math.pi + self._fase_agua * velocidad
                )
                if primero:
                    path.moveTo(x, y)
                    primero = False
                else:
                    path.lineTo(x, y)
                x += paso
            painter.setPen(QPen(color, grosor, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPath(path)

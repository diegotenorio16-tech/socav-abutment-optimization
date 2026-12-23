# -*- coding: utf-8 -*-
"""
ui/diagrama_estribo.py
Diagrama tecnico ACOTADO del estribo optimo (seccion transversal), con el
mismo nivel de detalle que el dibujo del Excel real de ejemplo ("DISEÑO DE
ESTRIBO DERECHO E IZQUIERDO"): parapeto, cajuela (escalon e1), pantalla con
grosor variable (t_sup arriba / t_inf abajo), zapata con talon y punta
(L_talon / L_punta / D / B), altura total H -- todo acotado con lineas de
cota (flechas + valor numerico), usando QPainter (sin dependencias extra).

criterio de diseno ( punto 6 de la revision de capturas
reales): "Dibujar el estribo con el mismo nivel de detalle que el Excel
real" -- este widget reemplaza el placeholder de la pestaña "Diagrama del
estribo" del Paso 4 "Optimización".

Geometria: se reutiliza EXACTAMENTE la misma convencion de coordenadas que
backend/motor/motor_estribo.py::geometria() (x=0 en la punta del sistema de
cimentacion, y=0 en la base de la zapata, creciendo hacia arriba) para que
las proporciones sean fieles al motor congelado -- no se reinventa ninguna
formula, solo se trasladan esas mismas magnitudes a pixeles.

Simplificacion documentada (ver material no publicado seccion
"punto 6"): el escalon fino t1/t2 del tope sismico (cajuela) dentro de e2 NO
se dibuja por separado -- se dibuja el escalon principal e1 (ancho N+bpar) y
el parapeto (bpar x hpar) encima, que son los elementos que dominan
visualmente el dibujo del Excel; e2/t1/t2 son el detalle MAS fino del tope
sismico y quedan documentados como pendiente de un dibujo aun mas detallado.
"""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget

from config import UI_COLORS

COLOR_ESTRIBO_CLARO = QColor("#AEB6B9")
COLOR_ESTRIBO = QColor("#7F8C8D")
COLOR_ESTRIBO_OSCURO = QColor("#566061")
COLOR_ESTRIBO_BORDE = QColor("#3C4446")
COLOR_SUELO = QColor("#8D6E63")
COLOR_SUELO_BORDE = QColor("#6D4C41")
# Concreto ciclopeo (falsa zapata): color propio, deliberadamente AZULADO
# (no marron) para que no se confunda con el suelo/relleno (COLOR_SUELO) ni
# con el concreto gris-verdoso de la zapata/pantalla (COLOR_ESTRIBO*) --
# corrige confusion real del proyecto  al ver el Paso 5.
COLOR_CICLOPEO = QColor("#78909C")
COLOR_CICLOPEO_BORDE = QColor("#45575F")
COLOR_CICLOPEO_PIEDRA = QColor("#53707B")
# Parapeto: MISMO color de concreto que el resto del estribo (COLOR_ESTRIBO*)
# -- revertido  (6to intento) a criterio de diseno,
# quien tras ver el render real (teal/verde, 5to intento) indico que NO
# queria un color distintivo: "no es necesario que me marques de color verde
# ese contenido, simplemente realiza el parapeto". Lo que de verdad hacia
# ilegible al parapeto no era compartir tono de gris con el fuste, sino que
# la losa del tablero se dibujaba ENCIMA y lo tapaba en la union -- eso se
# corrige con orden de dibujo (ver bloque "Parapeto por delante de la losa"
# en ui/diagrama_socavacion.py), no con color. Se mantienen alias apuntando
# a los mismos QColor de COLOR_ESTRIBO* para no tocar las demas referencias.
COLOR_PARAPETO_CLARO = COLOR_ESTRIBO_CLARO
COLOR_PARAPETO = COLOR_ESTRIBO
COLOR_PARAPETO_OSCURO = COLOR_ESTRIBO_OSCURO
COLOR_PARAPETO_BORDE = COLOR_ESTRIBO_BORDE
# Ancho MINIMO del parapeto en pixeles, al margen de cuanto de delgado sea
# bpar en metros (tipicamente 0.20-0.30 m, que a escala real del dibujo cae
# en ~12-14 px -- mas delgado que el propio trazo de borde de los demas
# elementos). Es una EXAGERACION ESQUEMATICA deliberada, igual criterio que
# ya se aplica a la losa/vigas del tablero (que tampoco estan 100% a escala
# real): el dibujo prioriza que el parapeto se LEA como una pared, no que
# sea geometricamente exacto al milimetro. El valor acotado (bpar real) se
# seguye mostrando en la cota de texto, solo el RECTANGULO dibujado se
# ensancha.
ANCHO_MIN_PARAPETO_PX = 24.0
COLOR_COTA = QColor(UI_COLORS["text_primary"])
COLOR_COTA_SEC = QColor(UI_COLORS["accent_3"])
COLOR_TEXTO_VACIO = QColor(UI_COLORS["text_secondary"])

# Proporcion del CABEZAL (placa de apoyo) respecto del poste del parapeto --
# ajuste visual criterio de diseno  (ver 552.png de referencia): en
# vez de un remate redondeado tipo pastilla, el poste angosto sube y justo
# debajo de la losa se ensancha en una placa horizontal de bordes RECTOS
# (sin redondear), mas ancha que el poste a ambos lados, como el cabezal de
# apoyo de un puente real. FRAC_ANCHO_CABEZAL_PARAPETO es cuanto mas ancha
# es esa placa que el poste (p.ej. 2.2 = el cabezal mide 2.2x el ancho del
# poste, sobresaliendo igual a cada lado). FRAC_ALTO_CABEZAL_PARAPETO es la
# altura de la placa como fraccion del alto TOTAL del parapeto (una placa
# delgada, no un bloque grande).
FRAC_ANCHO_CABEZAL_PARAPETO = 2.2
FRAC_ALTO_CABEZAL_PARAPETO = 0.16


def path_parapeto_remate_redondeado(rect: QRectF,
                                     frac_ancho_cabezal: float = FRAC_ANCHO_CABEZAL_PARAPETO,
                                     frac_alto_cabezal: float = FRAC_ALTO_CABEZAL_PARAPETO) -> QPainterPath:
    """QPainterPath del parapeto como poste angosto + cabezal (placa de
    apoyo) ANCHO y de bordes RECTOS justo debajo de la losa (ver 552.png de
    referencia). `rect` es el rectangulo angosto del poste (ancho real de
    bpar, alto total del parapeto). El nombre de la funcion se conserva
    (no se renombra) para no tocar los demas puntos de llamada/import."""
    # el proyecto: el parapeto es un poste RECTO, sin
    # placa arriba; el bloque ancho va abajo, en la cajuela (ver
    # diagrama_socavacion.py). Los parametros frac_* quedan sin uso.
    path = QPainterPath()
    path.addRect(rect)
    return path


class DiagramaEstribo(QWidget):
    """Seccion transversal acotada del estribo (punta a la izquierda, talon
    a la derecha -- el lado del cauce siempre a la izquierda, igual
    convencion que motor_estribo.geometria()).

    `actualizar(parametros)` recibe un dict con, como minimo, las llaves:
    H, D, B, Lp, tinf, tsup, bpar, hpar, e1, e2, t1, t2 (las mismas de
    core.caso.CasoDiseno / backend/motor/motor_estribo.py); valores
    ausentes se asumen 0. `limpiar()` vuelve al estado vacio (geometria de
    referencia por defecto, igual criterio que ui/diagrama_socavacion.py:
    SIEMPRE se ve un estribo reconocible, incluso sin una optimizacion
    corrida todavia)."""

    # Geometria de referencia (semilla por defecto de CasoDiseno) para que
    # el estado vacio tambien se vea como un estribo real, no un placeholder.
    _DEFAULT = dict(
        H=8.00, D=0.90, B=5.35, Lp=2.00, tinf=1.00, tsup=0.40,
        bpar=0.25, hpar=1.106, e1=0.40, e2=0.60, t1=0.30, t2=0.30,
        hlosa=0.20, hc=0.0, ov=0.0,
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(360)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._p: dict = dict(self._DEFAULT)
        self._con_datos = False
        self._titulo = "Geometría de referencia (semilla), aún sin optimizar"
        # Extension (ancho, alto en m) con la que se calcula la escala; None =
        # la del propio estribo. El Paso 5 fija la MISMA extension en sus dos
        # dibujos (optimo y real) para que queden a la misma escala (punto
        # 5h, cierre ). No cambia el dibujo del estribo en si.
        self._extension: Optional[tuple] = None

    def fijar_extension(self, ancho_m: Optional[float], alto_m: Optional[float]) -> None:
        self._extension = (ancho_m, alto_m) if ancho_m and alto_m else None
        self.update()

    def extension_propia(self) -> tuple:
        """(ancho, alto) en m del estribo actual (Bt = B + 2 ov, Ht = H + hc)."""
        p = self._p
        hc = p.get("hc", 0.0) or 0.0
        ov = p.get("ov", 0.0) if hc > 0 else 0.0
        return (p["B"] + 2 * ov, p["H"] + hc + (p.get("hdent", 0.0) or 0.0))

    # ------------------------------------------------------------
    def actualizar(self, parametros: dict, titulo: Optional[str] = None) -> None:
        """`parametros`: dict con las llaves de geometria (ver docstring).
        Tipicamente `dict(caso.a_dict(), **resultado['mejor_diseno'])` --
        las dimensiones OPTIMAS (B, Lp, D, tinf, tsup, hc, ov, hdent, bdent)
        pisan la semilla del caso; bpar/hpar/e1/e2/t1/t2/hlosa/H quedan del
        caso porque el motor no las rediseña (ver core/caso.py)."""
        p = dict(self._DEFAULT)
        p.update({k: v for k, v in parametros.items() if v is not None})
        self._p = p
        self._con_datos = True
        self._titulo = titulo or "Diseño óptimo encontrado"
        self.update()

    def limpiar(self) -> None:
        self._p = dict(self._DEFAULT)
        self._con_datos = False
        self._titulo = "Geometría de referencia (semilla), aún sin optimizar"
        self.update()

    # ------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QBrush(QColor(UI_COLORS["bg_secondary"])))

        p = self._p
        H = p["H"]
        hc = p.get("hc", 0.0) or 0.0
        ov = p.get("ov", 0.0) if hc > 0 else 0.0
        Ht = H + hc
        Bt = p["B"] + 2 * ov

        w, h = self.width(), self.height()
        hdent = p.get("hdent", 0.0) or 0.0
        # Margenes amplios para las cadenas de cotas:
        # izquierda D/hc y H, derecha D|h_pant|e2|e1|h_par, arriba t1|t_sup|t2
        # y b_par, abajo Lp|t_inf|L talon, B y (si hay ciclopeo) ov.
        margen_izq, margen_der = 150.0, 120.0
        margen_top = 92.0
        margen_bottom = 52.0 + (20.0 if (hc > 0 and ov > 0) else 0.0)
        area_w = max(1.0, w - margen_izq - margen_der)
        area_h = max(1.0, h - margen_top - margen_bottom)
        ext_B, ext_H = self._extension if self._extension else (Bt, Ht + hdent)
        ext_B, ext_H = max(ext_B, Bt, 0.1), max(ext_H, Ht + hdent, 0.1)
        escala = min(area_w / ext_B, area_h / ext_H)

        # Centrado del dibujo dentro del area util (cierre  punto
        # 5h): con la escala comun del Paso 5 el dibujo quedaba pegado abajo
        # a la izquierda con mucho espacio vacio. Se centra con la extension
        # (comun), asi los dos dibujos del Paso 5 quedan con la misma base y
        # la misma punta, comparables. La forma del estribo no cambia.
        x0 = margen_izq + max(0.0, (area_w - ext_B * escala) / 2.0)  # x=0 (punta del sistema)
        y_base = (h - margen_bottom - hdent * escala
                  - max(0.0, (area_h - ext_H * escala) / 2.0))  # y=0 (base)

        def X(x_m: float) -> float:
            return x0 + x_m * escala

        def Y(y_m: float) -> float:
            return y_base - y_m * escala

        # ---- Titulo ----
        painter.setFont(QFont("Arial", 9, QFont.Bold))
        painter.setPen(QColor(UI_COLORS["accent_3"]) if self._con_datos else COLOR_TEXTO_VACIO)
        painter.drawText(QRectF(margen_izq, 6, w - margen_izq - 10, 20), Qt.AlignLeft, self._titulo)

        # ---- Terreno / linea de referencia (y=0, base del sistema) ----
        pen_terreno = QPen(COLOR_SUELO_BORDE, 1.3, Qt.DashLine)
        painter.setPen(pen_terreno)
        painter.drawLine(QPointF(X(-0.4), Y(0)), QPointF(X(Bt + 0.4), Y(0)))

        # ---- Cuerpo del estribo (zapata + pantalla + cajuela + parapeto),
        # mas cotas y etiquetas de orientacion -- logica compartida con
        # ui/diagrama_socavacion.py (ver `dibujar_perfil`) para que el
        # estribo se vea EXACTAMENTE igual en toda la app (Paso 1/2/3/4/5).
        self.dibujar_perfil(painter, p, X, Y, con_cotas=True, con_etiquetas=True)

        painter.end()

    # ------------------------------------------------------------
    @staticmethod
    def dibujar_perfil(painter: QPainter, p: dict, X, Y, *,
                        con_cotas: bool = True, con_etiquetas: bool = True,
                        con_relleno: Optional[bool] = None) -> dict:
        """Dibuja el estribo como UN SOLO perfil continuo (zapata + pantalla
        + cartelas + cajuela + parapeto), con la MISMA geometria de
        backend/motor/motor_estribo.py::geometria() (elementos 1-7, 13, 14 y
        15), para que el dibujo sea fiel al calculo:

        - x = 0 en la punta del sistema de cimentacion (lado del cauce), y = 0
          en la base del sistema (zapata, o concreto ciclopeo si hc > 0).
        - Pantalla: cara del RELLENO vertical en x = Lp + t_inf; cara del
          CAUCE inclinada, de x = Lp (abajo, ancho t_inf) a x = Lp + t_inf -
          t_sup (arriba, ancho t_sup), en la altura h_pant = H - D - h_par -
          e1 - e2 (elementos 4 y 6 del motor).
        - Cartelas (alto e2): ensanchan la seccion t1 hacia el cauce y t2
          hacia el relleno (elementos 5 y 3).
        - Cajuela / asiento de la viga (alto e1): ancho t1 + t_sup + t2
          (elemento 2).
        - Parapeto (b_par x h_par): sobre la cajuela, al ras de su cara del
          relleno, hasta la rasante (elemento 1).
        - Losa de transicion (h_losa): del lado del relleno, a nivel de
          rasante, desde la cara del parapeto hasta el final del talon
          (elemento 13).
        - Dentellon (h_dent x b_dent): bajo la base, centrado bajo la
          pantalla (elemento 14). Ciclopeo (hc, vuelo ov): elemento 15.
        La suma de alturas cierra en H: D + h_pant + e2 + e1 + h_par = H.

        Correccion  antes la pantalla se
        dibujaba con la cara del cauce vertical y sin cartelas, asi que la
        cajuela quedaba como una placa suelta a la derecha y el parapeto
        parecia flotar. Es la MISMA rutina para el Paso 1/2 (sin cotas), la
        vista previa del Paso 3, el Paso 4, el Paso 5 y el PNG del PDF.
        """
        H, D, B = p["H"], p["D"], p["B"]
        Lp, tinf, tsup = p["Lp"], p["tinf"], p["tsup"]
        bpar, hpar = p.get("bpar", 0.0) or 0.0, p.get("hpar", 0.0) or 0.0
        e1, e2 = p.get("e1", 0.0) or 0.0, p.get("e2", 0.0) or 0.0
        t1, t2 = p.get("t1", 0.0) or 0.0, p.get("t2", 0.0) or 0.0
        hlosa = p.get("hlosa", 0.0) or 0.0
        hc = p.get("hc", 0.0) or 0.0
        ov = (p.get("ov", 0.0) or 0.0) if hc > 0 else 0.0
        hdent = p.get("hdent", 0.0) or 0.0
        bdent = (p.get("bdent", 0.0) or 0.0) if hdent > 0 else 0.0
        if hdent > 0 and bdent <= 0:
            bdent = 0.60   # mismo valor que diseno_estribo.decodificar()
        if con_relleno is None:
            con_relleno = con_cotas

        Hs = H - D
        Ltal = max(B - Lp - tinf, 0.0)
        hinc = max(Hs - hpar - e1 - e2, 0.0)
        X0, Y0 = ov, hc
        xf = X0 + Lp                 # pie de la pantalla, lado cauce
        xb = xf + tinf               # cara del relleno (vertical)
        xs1 = xb - tsup              # cara del cauce arriba (ancho t_sup)
        xs = xs1 - t1                # borde de la cajuela, lado cauce
        xr = xb + t2                 # borde de la cajuela/parapeto, lado relleno
        xpl = xr - bpar              # cara del parapeto, lado cauce
        xB = X0 + B                  # final del talon
        yb, yD = Y0, Y0 + D
        yi = yD + hinc               # arranque de las cartelas
        ycaj = Y0 + H - hpar - e1    # base de la cajuela (= yi + e2)
        ypar = Y0 + H - hpar         # asiento de la viga / base del parapeto
        yH = Y0 + H                  # rasante

        def P(x, y):
            return QPointF(X(x), Y(y))

        # 0) Relleno detras de la pantalla (solo referencia visual)
        if con_relleno and xB > xb:
            path_rel = QPainterPath()
            path_rel.moveTo(P(xb, yD))
            path_rel.lineTo(P(xB, yD))
            path_rel.lineTo(P(xB, yH - hlosa))
            path_rel.lineTo(P(min(xr, xB), yH - hlosa))
            path_rel.lineTo(P(min(xr, xB), ycaj))
            path_rel.lineTo(P(xb, yi))
            path_rel.closeSubpath()
            c_rel = QColor(COLOR_SUELO)
            c_rel.setAlpha(70)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(c_rel, Qt.SolidPattern))
            painter.drawPath(path_rel)
            c_hatch = QColor(COLOR_SUELO)
            c_hatch.setAlpha(110)
            painter.setBrush(QBrush(c_hatch, Qt.BDiagPattern))
            painter.drawPath(path_rel)

        # 1) Concreto ciclopeo (falsa zapata), si hc > 0
        if hc > 0:
            Bt = B + 2 * ov
            rect_cc = QRectF(P(0, hc), P(Bt, 0)).normalized()
            painter.setPen(QPen(COLOR_CICLOPEO_BORDE, 1.5))
            painter.setBrush(QBrush(COLOR_CICLOPEO))
            painter.drawRect(rect_cc)
            painter.setPen(QPen(COLOR_CICLOPEO_BORDE, 1.0))
            painter.setBrush(QBrush(COLOR_CICLOPEO_PIEDRA))
            piedra_w = rect_cc.width() / 5.0
            piedra_h = rect_cc.height()
            painter.save()
            painter.setClipRect(rect_cc.adjusted(1, 1, -1, -1))
            if piedra_w > 3 and piedra_h > 3:
                for fila in range(2):
                    desfase = (piedra_w / 2.0) if fila % 2 else 0.0
                    cy = rect_cc.top() + rect_cc.height() * (0.3 if fila == 0 else 0.7)
                    for col in range(6):
                        cx = rect_cc.left() + desfase + col * piedra_w
                        if cx < rect_cc.left() - piedra_w * 0.3 or cx > rect_cc.right() + piedra_w * 0.3:
                            continue
                        rw = piedra_w * 0.72
                        rh = min(piedra_h * 0.48, rw * 0.75)
                        painter.drawEllipse(QPointF(cx, cy), rw / 2.0, rh / 2.0)
            painter.restore()

        # 2) Dentellon (elemento 14 del motor: centrado en x = X + Lp + t_inf/2,
        #    de y = -h_dent a y = 0)
        xd_c = X0 + Lp + tinf / 2.0
        if hdent > 0:
            rect_d = QRectF(P(xd_c - bdent / 2, 0), P(xd_c + bdent / 2, -hdent)).normalized()
            painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.6))
            painter.setBrush(QBrush(COLOR_ESTRIBO_OSCURO))
            painter.drawRect(rect_d)

        # 3) Zapata (B x D)
        rect_zapata = QRectF(P(X0, yD), P(xB, yb)).normalized()
        grad_zap = QLinearGradient(0, rect_zapata.top(), 0, rect_zapata.bottom())
        grad_zap.setColorAt(0.0, COLOR_ESTRIBO)
        grad_zap.setColorAt(1.0, COLOR_ESTRIBO_OSCURO)
        painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.8))
        painter.setBrush(QBrush(grad_zap))
        painter.drawRect(rect_zapata)

        # 4) Cuerpo continuo: pantalla + cartelas + cajuela + parapeto
        pts = [
            (xf, yD), (xb, yD), (xb, yi), (xr, ycaj), (xr, yH), (xpl, yH),
            (xpl, ypar), (xs, ypar), (xs, ycaj), (xs1, yi),
        ]
        path_c = QPainterPath()
        path_c.moveTo(P(*pts[0]))
        for x_, y_ in pts[1:]:
            path_c.lineTo(P(x_, y_))
        path_c.closeSubpath()
        grad_c = QLinearGradient(X(xf), 0, X(xr), 0)
        grad_c.setColorAt(0.0, COLOR_ESTRIBO_OSCURO)
        grad_c.setColorAt(0.5, COLOR_ESTRIBO_CLARO)
        grad_c.setColorAt(1.0, COLOR_ESTRIBO)
        painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.8))
        painter.setBrush(QBrush(grad_c))
        painter.drawPath(path_c)
        # Juntas de referencia (punteadas): cartelas / cajuela
        painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1, Qt.DotLine))
        if e2 > 0:
            painter.drawLine(P(xs1, yi), P(xb, yi))
        if e1 > 0:
            painter.drawLine(P(xs, ycaj), P(xr, ycaj))
        if hpar > 0:
            painter.drawLine(P(xpl, ypar), P(xr, ypar))

        # 5) Losa de transicion (lado relleno, a nivel de rasante)
        # (no se dibuja en el esquema rio-puente del Paso 1/2, que tiene su
        # propio tablero y relleno: alli quedaba como una placa suelta)
        if hlosa > 0 and xB > xr and con_relleno:
            rect_l = QRectF(P(xr, yH), P(xB, yH - hlosa)).normalized()
            painter.setPen(QPen(COLOR_ESTRIBO_BORDE, 1.4))
            painter.setBrush(QBrush(COLOR_ESTRIBO_CLARO))
            painter.drawRect(rect_l)

        geom = dict(
            X0=X0, B=B, Lp=Lp, Ltal=Ltal, y_zapata_base=yb,
            y_pant_base=yD, y_pant_top=ycaj,
            x_escalon_izq=xs, ancho_escalon=xr - xs,
            y_escalon_top=ypar, x_parapeto_izq=xpl,
            y_parapeto_base=ypar, y_parapeto_top=yH,
            x_parapeto_izq_dibujo=xpl, bpar_dibujo=bpar,
            H=H, hinc=hinc,
        )

        if not con_cotas:
            return geom

        # ======================================================
        # Cotas: lineas de cota con flechas, lineas de extension y textos
        # separados para que no se encimen (como la hoja guia del Excel).
        # ======================================================
        painter.setFont(QFont("Consolas", 8, QFont.Bold))
        fm = QFontMetrics(painter.font())
        C1, C2 = COLOR_COTA, COLOR_COTA_SEC
        y_min_m = -hdent if hdent > 0 else 0.0
        y_inf_px = Y(min(y_min_m, 0.0))

        # --- abajo: Lp | t_inf | L talon ; B ; ov | ov ---
        DiagramaEstribo._cadena_h(
            painter, fm, [X(X0), X(xf), X(xb), X(xB)], y_inf_px + 16,
            [f"Lp={Lp:.2f}", f"t_inf={tinf:.2f}", f"L talón={Ltal:.2f}"], C2,
            y_ext=Y(yb), arriba=False)
        DiagramaEstribo._cadena_h(
            painter, fm, [X(X0), X(xB)], y_inf_px + 36, [f"B = {B:.2f} m"], C1,
            y_ext=Y(yb), arriba=False)
        if hc > 0 and ov > 0:
            Bt = B + 2 * ov
            DiagramaEstribo._cadena_h(
                painter, fm, [X(0), X(X0), X(xB), X(Bt)], y_inf_px + 56,
                [f"ov={ov:.2f}", f"ciclópeo {Bt:.2f}", f"ov={ov:.2f}"], C2,
                y_ext=Y(0), arriba=False)

        # --- izquierda: hc | D (cadena) y H total ---
        x_izq = X(0)
        bordes_izq = ([0.0] if hc > 0 else []) + [yb, yD]
        textos_izq = ([f"hc={hc:.2f}"] if hc > 0 else []) + [f"D={D:.2f}"]
        DiagramaEstribo._cadena_v(
            painter, fm, [Y(v) for v in bordes_izq], x_izq - 14, textos_izq, C2,
            x_ext=X(X0) if hc == 0 else X(0), lado="izq")
        DiagramaEstribo._cadena_v(
            painter, fm, [Y(yb), Y(yH)], x_izq - 74, [f"H = {H:.2f} m"], C1,
            x_ext=X(xs), lado="rotado")

        # --- derecha: D | h_pant | e2 | e1 | h_par (cierra en H) ---
        bordes_d = [yb, yD, yi, ycaj, ypar, yH]
        textos_d = [f"D={D:.2f}", f"h_pant={hinc:.2f}", f"e2={e2:.2f}", f"e1={e1:.2f}", f"h_par={hpar:.2f}"]
        x_der_estr = X(max(xB, B + 2 * ov)) if hc > 0 else X(xB)
        DiagramaEstribo._cadena_v(
            painter, fm, [Y(v) for v in bordes_d], x_der_estr + 16, textos_d, C2,
            x_ext=x_der_estr + 2, lado="der")

        # --- arriba: t1 | t_sup | t2 ; b_par ; losa de transicion ---
        y_top_px = Y(yH)
        extra = []
        if hlosa > 0 and xB > xr:
            extra.append(((X(xr) + X(xB)) / 2.0, f"h_losa={hlosa:.2f} (losa)",
                          QPointF((X(xr) + X(xB)) / 2.0, Y(yH))))
        DiagramaEstribo._cadena_h(
            painter, fm, [X(xs), X(xs1), X(xb), X(xr)], y_top_px - 16,
            [f"t1={t1:.2f}", f"t_sup={tsup:.2f}", f"t2={t2:.2f}"], C2,
            y_ext=Y(ypar), arriba=True, extra=extra)
        DiagramaEstribo._cadena_h(
            painter, fm, [X(xpl), X(xr)], y_top_px - 40, [f"b_par={bpar:.2f}"], C2,
            y_ext=y_top_px, arriba=True)

        # --- dentellon: h_dent / b_dent junto al diente ---
        if hdent > 0:
            DiagramaEstribo._cadena_v(
                painter, fm, [Y(0), Y(-hdent)], X(xd_c + bdent / 2) + 8,
                [f"dentellón h_dent={hdent:.2f}, b_dent={bdent:.2f}"], C2,
                x_ext=X(xd_c + bdent / 2), lado="der")

        if con_etiquetas:
            painter.setFont(QFont("Arial", 9, QFont.Bold))
            painter.setPen(COLOR_TEXTO_VACIO)
            yc = (Y(yD) + Y(ycaj)) / 2.0
            painter.drawText(QRectF(X(X0), yc - 10, max(X(xf) - X(X0) - 6, 70), 20),
                              Qt.AlignLeft | Qt.AlignVCenter, "← Cauce")
            if xB > xb:
                painter.drawText(QRectF(X(xb) + 6, yc - 10, max(X(xB) - X(xb) - 10, 70), 20),
                                  Qt.AlignRight | Qt.AlignVCenter, "Relleno →")

        return geom

    # ------------------------------------------------------------
    # Utilidades de cotas
    # ------------------------------------------------------------
    @staticmethod
    def _flecha(painter: QPainter, punta: QPointF, dx: float, dy: float, tam: float = 5.0) -> None:
        """Punta de flecha rellena en `punta`, apuntando en la direccion (dx, dy)."""
        import math
        n = math.hypot(dx, dy) or 1.0
        ux, uy = dx / n, dy / n
        bx, by = punta.x() - ux * tam, punta.y() - uy * tam
        px, py = -uy * tam * 0.45, ux * tam * 0.45
        path = QPainterPath()
        path.moveTo(punta)
        path.lineTo(QPointF(bx + px, by + py))
        path.lineTo(QPointF(bx - px, by - py))
        path.closeSubpath()
        painter.drawPath(path)

    @staticmethod
    def _separar(centros: list, anchos: list, gap: float = 6.0) -> list:
        """Reparte etiquetas en una fila para que no se encimen, moviendolas lo
        menos posible (pasada hacia adelante + corrimiento uniforme)."""
        if not centros:
            return []
        orden = sorted(range(len(centros)), key=lambda i: centros[i])
        pos = [0.0] * len(centros)
        prev = None
        for i in orden:
            c = centros[i]
            if prev is not None:
                c = max(c, pos[prev] + (anchos[prev] + anchos[i]) / 2.0 + gap)
            pos[i] = c
            prev = i
        corr = sum(pos[i] - centros[i] for i in orden) / len(orden)
        return [pos[i] - corr for i in range(len(pos))]

    @staticmethod
    def _cadena_h(painter: QPainter, fm, xs_px: list, y: float, textos: list, color: QColor, *,
                  y_ext: Optional[float] = None, arriba: bool = True, extra: Optional[list] = None) -> None:
        """Cadena de cotas horizontales: `xs_px` son los bordes (n+1) y
        `textos` los n valores. Lineas de extension desde y_ext."""
        segs = [(xs_px[i], xs_px[i + 1], textos[i]) for i in range(len(textos))
                if abs(xs_px[i + 1] - xs_px[i]) > 0.5]
        if not segs and not extra:
            return
        pen = QPen(color, 1.0)
        pen_ext = QPen(color, 0.8, Qt.DashLine)
        if segs:
            bordes = sorted({round(v, 2) for s in segs for v in s[:2]})
            if y_ext is not None:
                painter.setPen(pen_ext)
                for xv in bordes:
                    painter.drawLine(QPointF(xv, y_ext), QPointF(xv, y + (4 if y > y_ext else -4)))
            painter.setPen(pen)
            painter.drawLine(QPointF(bordes[0], y), QPointF(bordes[-1], y))
            painter.setBrush(QBrush(color))
            for xa, xb_, _t in segs:
                xa, xb_ = min(xa, xb_), max(xa, xb_)
                if xb_ - xa > 12:
                    DiagramaEstribo._flecha(painter, QPointF(xa, y), -1, 0)
                    DiagramaEstribo._flecha(painter, QPointF(xb_, y), 1, 0)
                else:
                    for xv in (xa, xb_):
                        painter.drawLine(QPointF(xv - 3, y + 3), QPointF(xv + 3, y - 3))
        # textos
        items = [((min(a, b) + max(a, b)) / 2.0, t, None) for a, b, t in segs if t]
        items += list(extra or [])
        if not items:
            return
        anchos = [fm.horizontalAdvance(t) + 2 for _, t, _ in items]
        pos = DiagramaEstribo._separar([c for c, _, _ in items], anchos)
        alto = fm.height()
        y_txt = y - alto - 2 if arriba else y + 2
        for (c, t, ancla), xc, w in zip(items, pos, anchos):
            painter.setPen(QPen(color, 0.8))
            if ancla is not None:
                painter.drawLine(ancla, QPointF(xc, y_txt + (alto if arriba else 0)))
            elif abs(xc - c) > 2:
                painter.drawLine(QPointF(c, y), QPointF(xc, y_txt + (alto if arriba else 0)))
            painter.setPen(color)
            painter.drawText(QRectF(xc - w / 2.0, y_txt, w, alto), Qt.AlignCenter, t)

    @staticmethod
    def _cadena_v(painter: QPainter, fm, ys_px: list, x: float, textos: list, color: QColor, *,
                  x_ext: Optional[float] = None, lado: str = "der") -> None:
        """Cadena de cotas verticales (bordes `ys_px`, n+1). lado: 'der' o
        'izq' (texto horizontal a ese lado, separado para no encimarse) o
        'rotado' (texto girado sobre la linea, para cotas largas como H)."""
        segs = [(ys_px[i], ys_px[i + 1], textos[i]) for i in range(len(textos))
                if abs(ys_px[i + 1] - ys_px[i]) > 0.5]
        if not segs:
            return
        bordes = sorted({round(v, 2) for s in segs for v in s[:2]})
        if x_ext is not None:
            painter.setPen(QPen(color, 0.8, Qt.DashLine))
            for yv in bordes:
                painter.drawLine(QPointF(x_ext, yv), QPointF(x + (4 if x > x_ext else -4), yv))
        painter.setPen(QPen(color, 1.0))
        painter.drawLine(QPointF(x, bordes[0]), QPointF(x, bordes[-1]))
        painter.setBrush(QBrush(color))
        for ya, yb_, _t in segs:
            ya, yb_ = min(ya, yb_), max(ya, yb_)
            if yb_ - ya > 12:
                DiagramaEstribo._flecha(painter, QPointF(x, ya), 0, -1)
                DiagramaEstribo._flecha(painter, QPointF(x, yb_), 0, 1)
            else:
                for yv in (ya, yb_):
                    painter.drawLine(QPointF(x - 3, yv + 3), QPointF(x + 3, yv - 3))
        alto = fm.height()
        if lado == "rotado":
            painter.setPen(color)
            for ya, yb_, t in segs:
                painter.save()
                painter.translate(x - 4, (ya + yb_) / 2.0)
                painter.rotate(-90)
                w = fm.horizontalAdvance(t) + 4
                painter.drawText(QRectF(-w / 2.0, -alto, w, alto), Qt.AlignCenter, t)
                painter.restore()
            return
        centros = [(ya + yb_) / 2.0 for ya, yb_, t in segs]
        pos = DiagramaEstribo._separar(centros, [alto] * len(segs), gap=1.0)
        for (ya, yb_, t), c, yc in zip(segs, centros, pos):
            w = fm.horizontalAdvance(t) + 4
            if lado == "der":
                x_txt, rect = x + 10, QRectF(x + 10, yc - alto / 2.0, w, alto)
                al = Qt.AlignLeft | Qt.AlignVCenter
            else:
                x_txt, rect = x - 10, QRectF(x - 10 - w, yc - alto / 2.0, w, alto)
                al = Qt.AlignRight | Qt.AlignVCenter
            painter.setPen(QPen(color, 0.8))
            painter.drawLine(QPointF(x, c), QPointF(x_txt, yc))
            painter.setPen(color)
            painter.drawText(rect, al, t)

    # ------------------------------------------------------------
    @staticmethod
    def _dibujar_cota_h(painter: QPainter, xa: float, xb: float, y: float,
                         texto: str, color: QColor) -> None:
        if xb <= xa:
            xa, xb = xb, xa
        pen = QPen(color, 1.1, Qt.SolidLine)
        painter.setPen(pen)
        painter.drawLine(QPointF(xa, y), QPointF(xb, y))
        for x in (xa, xb):
            painter.drawLine(QPointF(x, y - 4), QPointF(x, y + 4))
        if texto:
            painter.setFont(QFont("Consolas", 8, QFont.Bold))
            painter.drawText(QRectF(xa, y - 15, xb - xa, 14), Qt.AlignCenter, texto)

    @staticmethod
    def _dibujar_cota_v(painter: QPainter, ya: float, yb: float, x: float,
                         texto: str, color: QColor) -> None:
        if yb < ya:
            ya, yb = yb, ya
        pen = QPen(color, 1.1, Qt.SolidLine)
        painter.setPen(pen)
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

# -*- coding: utf-8 -*-
"""
core_socavacion/dominio_validez.py
Regla de "dominio de validez" de la socavacion local (Paso 2), .

1. Ademas del modelo (XGBoost+PSO) se calcula como REFERENCIA la ecuacion de
   Froehlich del Manual de Hidrologia, Hidraulica y Drenaje MTC 2011
   (b.3.2.4, p. 148, Ec. 92; Tabla 27 y Ec. 93, p. 149):
       ys/he = 2.27 * Kf * Ktheta * (L/he)^0.43 * Fre^0.61 + 1
   Kf (K1)    : forma del estribo, Tabla 27 (HEC-18 1993): 1.00 pared vertical,
                0.82 pared vertical con aletas, 0.55 talud inclinado hacia el cauce.
   Ktheta (K2): (theta/90)^0.13, theta = angulo del estribo con el flujo (Ec. 93).
   Se usan los mismos Fr, L/h y h que ingresa el usuario para el modelo.
   Misma formula usada en el entrenamiento del modelo.

2. Dominio de validez = rango (min, max) de Fr, L/h y d50/h en los
   estribos de entrenamiento + tope ds/h (maximo del conjunto de entrenamiento). Los numeros se leen de
   modelo_socavacion/dominio_validez.json (generado por
   modelo_socavacion/entrenar_modelo_ejemplo.py para el ejemplo sintetico).
   - Dentro: valor adoptado = modelo; Froehlich solo como referencia.
   - Fuera : valor adoptado = max(modelo, Froehlich), con aviso.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Optional

from config_socavacion import PROJECT_ROOT

RUTA_DOMINIO = PROJECT_ROOT / "modelo_socavacion" / "dominio_validez.json"

# Tabla 27 del HHD 2011 (p. 149, fuente HEC-18 1993): coeficiente Kf (K1)
FORMAS_ESTRIBO = [
    ("Pared vertical", 1.00),
    ("Pared vertical con aletas", 0.82),
    ("Talud inclinado hacia el cauce (terraplén)", 0.55),
]

#  la ventana del Paso 2 pide SOLO las 5
# variables del modelo. K1 y theta de la referencia de Froehlich pasan a ser
# VALORES FIJOS del software (ya eran los valores por defecto conservadores
# acordados el ): K1 = 1.00, pared vertical, el mayor de la Tabla 27
# (da la referencia de Froehlich mas alta); theta = 90 grados, estribo
# perpendicular a la corriente, K2 = (90/90)^0.13 = 1.00.
K1_FIJO = 1.00
THETA_FIJO = 90.0
FORMA_FIJA = "Pared vertical"

ETIQUETAS = {"Fr": "Número de Froude Fr", "L_h": "L/h", "d50_h": "d50/h"}
DECIMALES = {"Fr": 4, "L_h": 3, "d50_h": 6}

MENSAJE_FUERA = ("Los datos están fuera del rango con que se validó el modelo; "
                 "se adopta el valor más desfavorable.")
POR_QUE_FROEHLICH = ("Froehlich suele dar más porque es una ecuación de laboratorio, "
                     "pensada para quedar del lado de la seguridad (conservadora).")
CITA_HHD = ("Manual de Hidrología, Hidráulica y Drenaje, MTC 2011, b.3.2.4 Método de Froehlich, "
            "p. 148, Ec. 92; Tabla 27 y Ec. 93, p. 149")


def _cargar() -> dict:
    try:
        return json.loads(RUTA_DOMINIO.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001  -- respaldo generico si no existe dominio_validez.json
        return dict(rangos=dict(Fr=dict(min=0.0, max=3.0),
                                L_h=dict(min=0.0, max=80.0),
                                d50_h=dict(min=0.0, max=0.40)),
                    ds_h_max=6.0, n_estribos=0)


DOMINIO = _cargar()
RANGOS = DOMINIO["rangos"]
DS_H_MAX = float(DOMINIO["ds_h_max"])
N_ESTRIBOS = int(DOMINIO.get("n_estribos", 59))


def k_theta(theta_grados: float) -> float:
    """Ec. 93 del HHD 2011: Ktheta = (theta/90)^0.13."""
    return (float(theta_grados) / 90.0) ** 0.13


def froehlich_ds_h(fr: float, l_h: float, k1: float = 1.0, theta_grados: float = 90.0) -> float:
    """Ec. 92 del HHD 2011 (Froehlich): ys/he = 2.27 K1 K2 (L/he)^0.43 Fr^0.61 + 1."""
    return 2.27 * float(k1) * k_theta(theta_grados) * max(float(l_h), 0.0) ** 0.43 \
        * max(float(fr), 0.0) ** 0.61 + 1.0


def redondear_arriba(ds_m: float) -> float:
    """Mismo criterio del Paso 2: hacia arriba al múltiplo de 0.05 m."""
    return math.ceil(round(ds_m / 0.05, 9)) * 0.05


@dataclass
class EstadoVariable:
    clave: str
    etiqueta: str
    valor: float
    minimo: float
    maximo: float
    dentro: bool

    def rango_txt(self) -> str:
        d = DECIMALES.get(self.clave, 4)
        return f"{self.minimo:.{d}f} a {self.maximo:.{d}f}"

    def valor_txt(self) -> str:
        return f"{self.valor:.{DECIMALES.get(self.clave, 4)}f}"


@dataclass
class EvaluacionDominio:
    ds_h_modelo: float
    ds_h_froehlich: float
    k1: float
    forma: str
    theta: float
    variables: list = field(default_factory=list)
    ds_h_dentro: bool = True
    h: Optional[float] = None
    puente: str = ""
    estribo: str = ""

    @property
    def dentro(self) -> bool:
        return self.ds_h_dentro and all(v.dentro for v in self.variables)

    @property
    def adopta_froehlich(self) -> bool:
        return (not self.dentro) and self.ds_h_froehlich > self.ds_h_modelo

    @property
    def ds_h_adoptado(self) -> float:
        return self.ds_h_modelo if self.dentro else max(self.ds_h_modelo, self.ds_h_froehlich)

    def _abs(self, dsh: float) -> Optional[float]:
        return redondear_arriba(dsh * self.h) if self.h else None

    @property
    def ds_modelo_m(self): return self._abs(self.ds_h_modelo)

    @property
    def ds_froehlich_m(self): return self._abs(self.ds_h_froehlich)

    @property
    def ds_adoptado_m(self): return self._abs(self.ds_h_adoptado)

    @property
    def origen_adoptado(self) -> str:
        return "Froehlich (HHD 2011)" if self.adopta_froehlich else "modelo XGBoost + PSO"

    def motivos_fuera(self) -> list[str]:
        """Frases sencillas: qué variable está fuera y cuál es su rango."""
        m = []
        for v in self.variables:
            if not v.dentro:
                lado = "menor" if v.valor < v.minimo else "mayor"
                m.append(f"{v.etiqueta} = {v.valor_txt()} es {lado} que el rango validado "
                         f"({v.rango_txt()}).")
        if not self.ds_h_dentro:
            m.append(f"El modelo da ds/h = {self.ds_h_modelo:.2f}, mayor que el máximo validado "
                     f"({DS_H_MAX:.2f}).")
        return m

    def criterio(self) -> str:
        if self.dentro:
            return ("Datos dentro del rango validado: se adopta el valor del modelo; "
                    "Froehlich se muestra solo como referencia.")
        return MENSAJE_FUERA + (" Gobierna Froehlich." if self.adopta_froehlich
                                else " Gobierna el modelo (da más que Froehlich).")


def evaluar(fr: float, l_h: float, d50_h: float, ds_h_modelo: float, k1: float = 1.0,
            theta: float = 90.0, h: Optional[float] = None, forma: str = "",
            puente: str = "", estribo: str = "") -> EvaluacionDominio:
    variables = []
    for clave, val in (("Fr", fr), ("L_h", l_h), ("d50_h", d50_h)):
        r = RANGOS[clave]
        variables.append(EstadoVariable(clave, ETIQUETAS[clave], float(val), float(r["min"]),
                                        float(r["max"]),
                                        float(r["min"]) - 1e-12 <= float(val) <= float(r["max"]) + 1e-12))
    if not forma:
        forma = next((n for n, k in FORMAS_ESTRIBO if abs(k - k1) < 1e-9), f"K1 = {k1:.2f}")
    ev = EvaluacionDominio(
        ds_h_modelo=float(ds_h_modelo), ds_h_froehlich=froehlich_ds_h(fr, l_h, k1, theta),
        k1=float(k1), forma=forma, theta=float(theta), variables=variables,
        ds_h_dentro=float(ds_h_modelo) <= DS_H_MAX + 1e-9, h=(float(h) if h else None),
        puente=puente, estribo=estribo,
    )
    return ev


# ---------------------------------------------------------------------------
# Ultima evaluacion del Paso 2 (la lee la memoria de calculo del Paso 4)
# ---------------------------------------------------------------------------
_ULTIMA: Optional[EvaluacionDominio] = None


def registrar(ev: Optional[EvaluacionDominio]) -> None:
    global _ULTIMA
    _ULTIMA = ev


def fijar_tirante(h: Optional[float]) -> None:
    """ el tirante h ya no se ingresa en el Paso 2; llega desde el
    Paso 3 (campo "Tirante de agua en el estribo"). Se guarda en la ultima
    evaluacion para que el reporte del Paso 2 y la memoria de calculo
    (seccion 7.1) muestren tambien los valores en metros."""
    if _ULTIMA is not None:
        _ULTIMA.h = float(h) if h and h > 0 else None


def ultima() -> Optional[EvaluacionDominio]:
    return _ULTIMA


def texto_rango_validez() -> str:
    r = RANGOS
    return (f"Fr de {r['Fr']['min']:.3f} a {r['Fr']['max']:.3f}; L/h de {r['L_h']['min']:.2f} a "
            f"{r['L_h']['max']:.2f}; d50/h de {r['d50_h']['min']:.6f} a {r['d50_h']['max']:.4f}; "
            f"ds/h predicho hasta {DS_H_MAX:.2f}")


def filas_tabla(ev: EvaluacionDominio, escape=lambda s: s) -> dict:
    """Filas reutilizables por el reporte del Paso 2 y la memoria de cálculo."""
    def m(x):
        return f"{x:.2f} m" if x is not None else "(falta h del Paso 3)"
    k2 = k_theta(ev.theta)
    valores = [["Valor", "ds/h", "ds"],
               ["Modelo XGBoost + PSO", f"{ev.ds_h_modelo:.4f}", m(ev.ds_modelo_m)],
               [escape(f"Froehlich, HHD 2011 (K1 = {ev.k1:.2f}, K2 = {k2:.3f})"),
                f"{ev.ds_h_froehlich:.4f}", m(ev.ds_froehlich_m)],
               [escape(f"ADOPTADO ({ev.origen_adoptado})"), f"{ev.ds_h_adoptado:.4f}", m(ev.ds_adoptado_m)]]
    dominio = [["Variable", "Valor", "Rango validado (conjunto de entrenamiento)", "Estado"]]
    for v in ev.variables:
        dominio.append([escape(v.etiqueta), v.valor_txt(), v.rango_txt(),
                        "dentro" if v.dentro else "FUERA"])
    dominio.append(["ds/h del modelo", f"{ev.ds_h_modelo:.4f}", f"hasta {DS_H_MAX:.2f}",
                    "dentro" if ev.ds_h_dentro else "FUERA"])
    return dict(valores=valores, dominio=dominio)


def bloque_memoria(est, tabla_fn, escape, scour_local_m: Optional[float]) -> list:
    """Flowables (reportlab) para la memoria de cálculo: modelo, Froehlich,
    dominio y valor adoptado. Lista vacía si no hubo predicción en el Paso 2."""
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph

    ev = ultima()
    if ev is None:
        return [Paragraph("Socavación local: se ingresó directamente en el Paso 3 (no se usó la "
                          "predicción del Paso 2 en esta sesión).", est["aviso"])]
    P = lambda t, s="normal": Paragraph(t, est[s])  # noqa: E731
    E = [P("7.1 Socavación local: modelo, Froehlich y valor adoptado", "h3")]
    ident = " · ".join(x for x in (ev.puente, f"Estribo {ev.estribo}" if ev.estribo else "") if x)
    if ident:
        E.append(P(escape(f"Predicción del Paso 2 para: {ident}.")))
    f = filas_tabla(ev, escape)
    fondo = colors.HexColor("#FFF3CD") if not ev.dentro else colors.HexColor("#D6EAF8")
    E.append(tabla_fn(f["valores"], est, anchos=[8.5 * cm, 4 * cm, 4.5 * cm], resaltar={3: fondo}))
    E.append(P("Froehlich: ds/h = 2.27·K1·K2·(L/h)<super>0.43</super>·Fr<super>0.61</super> + 1, con "
               f"K1 = {ev.k1:.2f} ({escape(ev.forma)}) y K2 = (θ/90)<super>0.13</super> = {k_theta(ev.theta):.3f} "
               f"(θ = {ev.theta:.0f}°), valores fijos del programa. " + escape(POR_QUE_FROEHLICH), "aviso"))
    if ev.h:
        E.append(P(escape(f"Conversión a metros: ds = (ds/h) × h con el tirante h = {ev.h:.3f} m del Paso 3, "
                          "redondeado hacia arriba al múltiplo de 0.05 m."), "aviso"))
    resaltar = {i + 1: colors.HexColor("#F8D7DA") for i, fila in enumerate(f["dominio"][1:]) if fila[-1] == "FUERA"}
    E.append(tabla_fn(f["dominio"], est, anchos=[4 * cm, 3 * cm, 6.5 * cm, 3.5 * cm], resaltar=resaltar))
    E.append(P(escape("Criterio: " + ev.criterio()), "aviso"))
    for t in ev.motivos_fuera():
        E.append(P(escape("• " + t), "aviso"))
    if scour_local_m is not None and ev.ds_adoptado_m is not None and abs(scour_local_m - ev.ds_adoptado_m) > 0.005:
        E.append(P(escape(f"El valor adoptado en el Paso 2 fue {ev.ds_adoptado_m:.2f} m; en el Paso 3 se usó "
                          f"{scour_local_m:.2f} m (editado a mano por el usuario)."), "aviso"))
    E.append(P(escape(f"Rango de validez del modelo (conjunto de entrenamiento): {texto_rango_validez()}. "
                      f"Referencia: {CITA_HHD}."), "ref"))
    return E

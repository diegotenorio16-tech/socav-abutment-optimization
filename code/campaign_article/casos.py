# -*- coding: utf-8 -*-
"""
casos.py - Registro de casos de la campaña.

Por omisión hay DOS CASOS SINTÉTICOS (EJ_DER y EJ_IZQ, de backend/motor/datos_ejemplo.py), con precios ILUSTRATIVOS.
No son ningún estribo del artículo y con ellos no se reproduce ninguna cifra.

Para usar datos propios, defina la variable de entorno SOCAV_CASOS con la ruta de un archivo .py que declare:
    ESTRIBOS            lista de nombres de caso
    ESTRIBOS_AJUSTE     casos del reajuste de hiperparámetros
    PRECIOS_REFERENCIA  dict de precios unitarios comunes usados al optimizar
    caso_base(nombre)   devuelve un core.caso.CasoDiseno (con sus propios costos_unitarios)
"""
import os
import sys
import importlib.util

_SOCAV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "socav_hn")
if _SOCAV not in sys.path:
    sys.path.insert(0, _SOCAV)

ARCHIVO = os.environ.get("SOCAV_CASOS") or os.path.abspath(__file__)

if os.environ.get("SOCAV_CASOS"):
    _spec = importlib.util.spec_from_file_location("socav_casos_propios", ARCHIVO)
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    ESTRIBOS, ESTRIBOS_AJUSTE = list(_mod.ESTRIBOS), list(_mod.ESTRIBOS_AJUSTE)
    PRECIOS_REFERENCIA = dict(_mod.PRECIOS_REFERENCIA)
    _caso_base = _mod.caso_base
else:
    from backend import orquestador as _orq

    ESTRIBOS, ESTRIBOS_AJUSTE = ["EJ_DER", "EJ_IZQ"], ["EJ_DER", "EJ_IZQ"]
    PRECIOS_REFERENCIA = dict(_orq.COSTOS_EJEMPLO)

    def _caso_base(nombre):
        from core.caso import CasoDiseno
        if nombre not in ESTRIBOS:
            raise ValueError(nombre)
        return CasoDiseno.desde_ejemplo(nombre.split("_")[1]).copiar(costos_unitarios=dict(_orq.COSTOS_EJEMPLO))


def variantes(escenario):
    """Variantes de datos para la sensibilidad (solo «SX»)."""
    if escenario != "SX":
        raise ValueError(escenario)
    return [
        ("phi_relleno-2", lambda c: c.copiar(phi=c.phi - 2)), ("phi_relleno+2", lambda c: c.copiar(phi=c.phi + 2)),
        ("phif_x0.9", lambda c: c.copiar(phif=c.phif * 0.9)), ("phif_x1.1", lambda c: c.copiar(phif=c.phif * 1.1)),
        ("qadm_x0.8", lambda c: c.copiar(qadm=c.qadm * 0.8)), ("qadm_x1.2", lambda c: c.copiar(qadm=c.qadm * 1.2)),
        ("PGA_x0.8", lambda c: c.copiar(PGA=c.PGA * 0.8)), ("PGA_x1.2", lambda c: c.copiar(PGA=c.PGA * 1.2)),
    ]

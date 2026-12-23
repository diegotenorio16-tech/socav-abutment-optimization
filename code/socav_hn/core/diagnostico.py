# -*- coding: utf-8 -*-
"""
core/diagnostico.py
Diagnóstico del modo VERIFICAR: además de decir
si un estribo existente cumple, decir si está SOBREDIMENSIONADO frente al
diseño óptimo que también cumple todo, o si está MAL DISEÑADO y hacia dónde
corregir.

No modifica el motor: usa el resultado de backend.orquestador.verificar_diseno()
y, para la comparación de costo, un resultado de ejecutar_optimizacion() con
los MISMOS datos del sitio (el último del Paso 4 o una optimización rápida).

Criterio (documentado en el manual y en la memoria de cálculo):
  - NO cumple                               -> "mal diseñado" (qué falla y cómo corregir)
  - cumple y el óptimo cuesta >= 10 % menos -> "sobredimensionado" (o "poco
    económico" si su D/C máximo ya es alto, >= 0.90: el problema son las
    proporciones, no la holgura)
  - cumple y el óptimo cuesta 3 a 10 % menos -> "cumple, razonablemente ajustado"
  - cumple y el óptimo cuesta < 3 % menos   -> "cumple y es prácticamente óptimo"
  - cumple sin óptimo calculado             -> indicador por holgura (D/C máx) y
    sugerencia de presionar el botón de comparación.
"""
from __future__ import annotations

import copy
import json

UMBRAL_SOBREDIM = 10.0      # % de ahorro del óptimo a partir del cual se dice "sobredimensionado"
UMBRAL_AJUSTADO = 3.0       # % por debajo del cual el diseño es prácticamente óptimo
DC_HOLGURA = 0.75           # D/C máximo por debajo del cual se avisa holgura amplia (sin óptimo)
DC_ALTO = 0.90
# Optimización rápida para el diagnóstico: PSO 30 × 40 (unos 20-25 s en CPU).
# Es un diseño factible, así que su costo es una cota SUPERIOR del óptimo: el
# ahorro calculado con él es "al menos X %".
OPT_RAPIDA = dict(algoritmo="pso", pop=30, iteraciones=40, n_mc_beta=200_000)

_GEOM = ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")


def firma_datos_sitio(caso) -> str:
    """Firma de los datos del caso SIN la geometría del estribo ni el nombre:
    dos casos con la misma firma son el mismo sitio con los mismos precios."""
    d = dict(caso.a_dict()) if hasattr(caso, "a_dict") else dict(caso)
    for k in _GEOM + ("nombre",):
        d.pop(k, None)
    return json.dumps(d, sort_keys=True, default=str)


def _grupos_falla(r: dict) -> list:
    """Agrupa los motivos de no cumplimiento en categorías legibles."""
    if r.get("por_norma"):     #  ambas normas, se dice en cuál falla
        from core.envolvente_normas import NOMBRE_CORTO, ORDEN
        out = []
        for n in ORDEN:
            rn = r["por_norma"].get(n) or {}
            if not rn.get("cumple"):
                out += [f"{NOMBRE_CORTO[n]}: {x}" for x in _grupos_falla(rn)]
        return out
    det = r.get("dc_detalle") or {}
    tipos = {"DC_e": "excentricidad", "DC_desl": "deslizamiento", "DC_q": "capacidad portante / presión",
             "DC_interfaz": "corte en la interfaz zapata-ciclópeo"}
    fallan = []
    for t, nom in tipos.items():
        peor = max((v for k, v in det.items() if k.endswith(t)), default=0.0)
        if peor > 1.0:
            fallan.append(f"D/C de {nom} = {peor:.2f}")
    bmin = r.get("beta_min")
    if bmin is not None and r.get("criterio", "confiabilidad") == "confiabilidad" and bmin < r.get("beta_objetivo", 3.0):
        fallan.append(f"β mínimo = {bmin:.2f} < {r.get('beta_objetivo', 3.0):.1f}")
    dsp = r.get("desplante") or {}
    if dsp and not dsp.get("cumple", True):
        fallan.append(f"desplante bajo la socavación = {dsp.get('margen', 0):.2f} m < {dsp.get('minimo', 1.0):.2f} m")
    for m in r.get("motivos") or []:
        if not m.startswith(("D/C", "β", "desplante")):
            fallan.append(m)
    return fallan


def diagnostico_verificacion(r_verif: dict, r_opt: dict | None = None, opt_rapida: bool = False) -> dict:
    """Devuelve dict(estado, titulo, texto, ahorro_pct, costo_opt, costo_ver, color).
    estado: 'mal_disenado' | 'sobredimensionado' | 'poco_economico' | 'ajustado' |
            'optimo' | 'holgado_sin_optimo' | 'cumple_sin_optimo'."""
    costo_v = r_verif.get("costo")
    dcmax = float(r_verif.get("dc_max") or 0.0)
    out = dict(costo_ver=costo_v, costo_opt=None, ahorro_pct=None, dc_max=dcmax, opt_rapida=opt_rapida)
    if not r_verif.get("cumple"):
        fallas = _grupos_falla(r_verif)
        out.update(estado="mal_disenado", color="danger",
                   titulo="Mal diseñado: falla en " + "; ".join(fallas[:4]) if fallas else "Mal diseñado",
                   texto="El estribo no cumple. Hacia dónde corregir: "
                         + " ".join(r_verif.get("consejos") or ["revise la tabla D/C."]),
                   fallas=fallas)
        return out
    if r_opt and r_opt.get("cumple") and r_opt.get("costo") and costo_v:
        c_o = float(r_opt["costo"])
        ahorro = (float(costo_v) - c_o) / float(costo_v) * 100.0
        out.update(costo_opt=c_o, ahorro_pct=ahorro)
        al_menos = "al menos " if opt_rapida else ""
        base = (f"Costo directo del diseño verificado: S/ {costo_v:,.2f} por m; diseño óptimo que cumple todo: "
                f"S/ {c_o:,.2f} por m ({r_opt.get('algoritmo', '')}"
                + (", optimización rápida" if opt_rapida else "") + f"). D/C máximo del diseño verificado = {dcmax:.3f}.")
        if ahorro >= UMBRAL_SOBREDIM:
            if dcmax >= DC_ALTO:
                out.update(estado="poco_economico", color="warning",
                           titulo=f"Cumple, pero no es económico: el diseño óptimo que cumple todo cuesta "
                                  f"{al_menos}{ahorro:.1f} % menos",
                           texto=base + " Su D/C máximo ya es alto, así que el exceso de costo no viene de la "
                                        "holgura sino de las proporciones (reparto entre punta, talón, pantalla y "
                                        "cimentación). Compare sus medidas con las del óptimo.")
            else:
                out.update(estado="sobredimensionado", color="warning",
                           titulo=f"Cumple pero está sobredimensionado: el diseño óptimo que cumple todo cuesta "
                                  f"{al_menos}{ahorro:.1f} % menos",
                           texto=base + f" Criterio: se considera sobredimensionado cuando el óptimo cuesta "
                                        f"{UMBRAL_SOBREDIM:.0f} % o más menos que el diseño verificado.")
        elif ahorro >= UMBRAL_AJUSTADO:
            out.update(estado="ajustado", color="success",
                       titulo=f"Cumple y está razonablemente ajustado: el óptimo cuesta solo {ahorro:.1f} % menos",
                       texto=base)
        else:
            out.update(estado="optimo", color="success",
                       titulo="Cumple y es prácticamente óptimo"
                              + (f" (el óptimo calculado cuesta {abs(ahorro):.1f} % más)" if ahorro < 0
                                 else f" (diferencia {ahorro:.1f} %)"),
                       texto=base)
        return out
    if dcmax < DC_HOLGURA:
        out.update(estado="holgado_sin_optimo", color="warning",
                   titulo=f"Cumple con holgura amplia (D/C máximo = {dcmax:.2f}): probablemente sobredimensionado",
                   texto="Para cuantificarlo, presione \"Comparar con el diseño óptimo\": el programa busca el "
                         "diseño de menor costo que cumple todo con los mismos datos y le dice cuánto menos cuesta.")
    else:
        out.update(estado="cumple_sin_optimo", color="success",
                   titulo=f"Cumple (D/C máximo = {dcmax:.2f})",
                   texto="Para saber si está sobredimensionado, presione \"Comparar con el diseño óptimo\".")
    return out


def optimizacion_rapida(caso, callback=None) -> dict:
    """Optimización rápida (PSO 30 × 40) con los mismos datos del caso, para
    el diagnóstico de sobredimensionado. Usa el mismo orquestador."""
    from backend import orquestador as o
    from core import envolvente_normas as en
    p = dict(OPT_RAPIDA)
    if en.es_ambas(caso):      #  con "Ambas normas" el óptimo también debe cumplir las dos
        return en.ejecutar_optimizacion(p.pop("algoritmo"), copy.deepcopy(caso), pop=p["pop"],
                                        iteraciones=p["iteraciones"], n_mc_beta=p["n_mc_beta"],
                                        calcular_beta_estatico=False, callback_progreso=callback)
    return o.ejecutar_optimizacion(p.pop("algoritmo"), copy.deepcopy(caso), pop=p["pop"],
                                   iteraciones=p["iteraciones"], n_mc_beta=p["n_mc_beta"],
                                   calcular_beta_estatico=False, callback_progreso=callback)

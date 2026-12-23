# -*- coding: utf-8 -*-
"""
core/estimacion_tiempo.py

Tiempo estimado de una optimización EN ESTA PC, antes de ejecutarla.

Se mide UNA evaluación de prueba del motor (las mismas funciones que llama
backend/motor/diseno_estribo.evaluar_diseno para un diseño que llega al final
de la evaluación: dc_ratios + estructural y, con el criterio de confiabilidad,
el Monte Carlo de 50 000 muestras de confiabilidad.betas) sobre el
predimensionamiento clásico del caso, y se multiplica por población ×
iteraciones con un factor conservador. No modifica el motor.

El tiempo real suele ser MENOR: muchas evaluaciones se descartan antes del
Monte Carlo (geometría imposible o D/C > 1) y el GA se detiene antes si deja
de mejorar. Por eso la interfaz dice "~X min (como máximo)".
"""
from __future__ import annotations

import time

# Factor conservador sobre pop × iteraciones × t(evaluación completa). Calibrado
# el  con ejemplo DER: la
# fracción de evaluaciones que llega al Monte Carlo fue menor que 1, así que
# medida: GA 80 x 160 con beta, CPU cargada, real 506 s frente a 1320 s con
# factor 1.0 (fracción efectiva 0.38). En la matriz de verificación del caso
# práctico (39 corridas, ejemplos_memoria/caso_practico) la razón real/estimado
# con una sola medida varió entre 0.2 y 2.5 porque la PC estaba muy cargada
# (campaña de 6 procesos + entrenamiento GPU); por eso se usa la mediana de 3
# medidas y un factor 0.75.
FACTOR_CONSERVADOR = 0.75
# Monte Carlo final del mejor diseño: 2 corridas de 1 000 000 de muestras
# (con y sin sismo) frente a las 50 000 de cada evaluación = 2 × 20 veces.
MULT_BETA_FINAL = 40.0

_CLAVES_META = ("es_muro", "criterio", "beta_objetivo", "permitir_ciclopeo", "costos_unitarios",
                "cota_terreno", "lado_estribo")


def preparar_para_medir(caso) -> dict:
    """Mismo preprocesamiento que backend.orquestador.ejecutar_optimizacion
    (sin parches de precios, que no cambian el tiempo)."""
    from backend import orquestador as o
    from backend.motor import datos_ejemplo as dp
    cd = o._resolver_caso_dict(caso)
    for k in _CLAVES_META:
        cd.pop(k, None)
    scour_general = cd.pop("scour_general", None)
    cd.pop("scour_local", None)
    cota_name = cd.pop("cota_name", None)
    cota_name = float(dp.NAME if cota_name is None else cota_name)
    meta = {k: cd.pop(k, None) for k in ("cota_agua_media", "socavacion_sismo", "tipo_suelo", "L_puente", "esviaje")}
    P = dp.preparar(cd)
    P["hw"] = max(cota_name - P["z_base"], 0.0)
    o._datos_auditoria(P, dict(meta, scour_general=scour_general), cota_name)
    return P


def medir_evaluacion(caso) -> dict | None:
    """Mide (en segundos) una evaluación determinista y una con β sobre el
    predimensionamiento del caso. Devuelve None si hay una optimización en
    curso (no se interfiere con ella) o si el caso no se puede evaluar."""
    from backend import orquestador as o
    de = o.de
    cf = o.cf
    if not o._CANDADO.acquire(blocking=False):
        return None
    try:
        P = preparar_para_medir(caso)
        q = de.predimensionar(P)
        cf.betas(q, n=2000, seed=7, lote=2000)          # calentamiento (torch, memoria)
        dets, bets = [], []
        for _ in range(3):        # mediana de 3: una sola medida varía mucho si la PC está ocupada
            t0 = time.perf_counter()
            de.dc_ratios(q)
            try:
                de.estructural(q)
            except Exception:  # noqa: BLE001 - solo se mide el tiempo
                pass
            o.margen_desplante(q)
            dets.append(time.perf_counter() - t0)
            t0 = time.perf_counter()
            cf.betas(q, n=de.N_MC_GA, seed=7, lote=de.N_MC_GA)
            bets.append(time.perf_counter() - t0)
        return dict(t_det=sorted(dets)[1], t_beta=sorted(bets)[1])
    except Exception:  # noqa: BLE001
        return None
    finally:
        o._CANDADO.release()


def estimar_segundos(medida: dict, pop: int, iteraciones: int, criterio: str, n_algoritmos: int = 1) -> float:
    """Tiempo estimado (s) de una corrida (o de n_algoritmos corridas con el
    mismo pop × iteraciones)."""
    t_eval = medida["t_det"] + (medida["t_beta"] if criterio == "confiabilidad" else 0.0)
    evals = (pop * (iteraciones + 1)) * FACTOR_CONSERVADOR
    return n_algoritmos * (evals * t_eval + MULT_BETA_FINAL * medida["t_beta"])


def texto_duracion(seg: float) -> str:
    seg = max(0.0, float(seg))
    if seg < 60:
        return f"{seg:.0f} s"
    m, s = divmod(int(round(seg)), 60)
    if m < 60:
        return f"{m} min {s:02d} s" if m < 10 else f"{m} min"
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} min"

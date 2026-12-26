# -*- coding: utf-8 -*-
"""
busqueda_aleatoria.py - Línea base de búsqueda aleatoria (RS): casos x E2/E3 x 10 semillas, 10 000 evaluaciones.
Cada evaluación toma cada variable como un índice entero uniforme e independiente, con el flujo de operadores
SeedSequence(semilla).spawn(2)[1]. Usa el mismo evaluador y las mismas cotas que GA/PSO/GWO. Sin --ejecutar solo cuenta.
"""
import argparse
import numpy as np
import comun_campana as cc
import ejecutor as ej

PRESUPUESTO = 10_000
SEMILLAS = 10
_TRABAJO_ORIGINAL = ej.trabajo


def rs(ev, ub, X0, rng, pop=40):
    n = ub.astype(np.int64) + 1
    while True:
        ev(rng.integers(0, n))          # el Evaluador lanza Presupuesto al agotarse


def parchar():
    """Registra 'RS' en corredor_campana._algoritmo sin tocar el archivo."""
    import corredor_campana as c
    if not getattr(c, "_rs_parchado", False):
        orig = c._algoritmo
        c._algoritmo = lambda alg, cfg_nombre: (rs, {"pop": 40}) if alg == "RS" else orig(alg, cfg_nombre)
        c._rs_parchado = True
    return c


def trabajo_rs(t, salida):
    parchar()
    return _TRABAJO_ORIGINAL(t, salida)


def construir(pop):
    ts = []
    for caso in cc.ESTRIBOS:
        for esc in cc.ESCENARIOS:
            for sem in cc.tabla_semillas(SEMILLAS):
                ts.append(ej.tarea(f"rs_pop{pop}", caso, esc, "RS", sem, PRESUPUESTO, {"pop": int(pop)}, ampliado=True, cfg_nombre="RS"))
    return ts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ejecutar", action="store_true")
    ap.add_argument("--procesos", type=int, default=1)
    ap.add_argument("--poblacion", type=int, default=40, help="solo se anota; RS no usa población")
    ap.add_argument("--salida", default="salidas_rs")
    a = ap.parse_args()
    ts = construir(a.poblacion)
    print(f"corridas: {len(ts)}; evaluaciones: {sum(t['presupuesto'] for t in ts) / 1e6:.2f} M; casos {len(cc.ESTRIBOS)}")
    if a.ejecutar:
        ej.trabajo = trabajo_rs             # ej.ejecutar lo busca en el módulo al enviar cada tarea
        ej.ejecutar(ts, a.salida, procesos=a.procesos, extra=dict(tipo="rs", algoritmos="RS"))


if __name__ == "__main__":
    main()

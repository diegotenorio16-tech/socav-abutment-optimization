# -*- coding: utf-8 -*-
"""
resultados_estadisticos/corridas_estadisticas.py
Corridas INDEPENDIENTES de GA, PSO y GWO para el caso ejemplo (DER e IZQ),
con semillas distintas y registradas, usando el mismo orquestador que el
boton "Ejecutar optimizacion" (backend.orquestador.ejecutar_optimizacion,
que incluye la restriccion de desplante >= 1.00 m bajo la socavacion).

Uso (desde cualquier carpeta; se recomienda forzar CPU para no usar la GPU):
    set CUDA_VISIBLE_DEVICES=
    py -3.11 corridas_estadisticas.py <lado DER|IZQ> <alg ga|pso|gwo> <semilla_ini> <n> <salida.csv>

Cada fila del CSV: lado, algoritmo, semilla, pop, iteraciones, costo,
cumple, violacion, tiempo_s, iter_convergencia (primera iteracion en que el
mejor costo llega a su valor final), y la geometria (B, Lp, D, tinf, tsup,
hc, ov, hdent, bdent). La confiabilidad final del orquestador se calcula
con 100 000 muestras (no 1e6) para ahorrar tiempo: no afecta al costo ni a
la geometria (el filtro beta del optimizador sigue usando 50 000, igual que
la app).
"""
import csv
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.caso import CasoDiseno  # noqa: E402
from backend import orquestador as o  # noqa: E402

# Valores de produccion (los mismos que precarga el Paso 3)
PARAMS = {"ga": (80, 160), "pso": (50, 160), "gwo": (50, 160)}
CAMPOS = ["lado", "algoritmo", "semilla", "pop", "iteraciones", "costo", "cumple", "violacion",
          "tiempo_s", "iter_convergencia", "B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent"]


def iter_convergencia(hist):
    vals = [h.get("mejor_costo") for h in hist]
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not vals:
        return None
    final = vals[-1]
    for i, h in enumerate(hist):
        v = h.get("mejor_costo")
        if v is not None and not (isinstance(v, float) and math.isnan(v)) and abs(v - final) < 1e-6:
            return i + 1
    return len(hist)


def main():
    lado, alg, s0, n, salida = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    pop, its = PARAMS[alg]
    caso = CasoDiseno.desde_ejemplo(lado)
    nuevo = not os.path.exists(salida)
    hechas = set()
    if not nuevo:
        with open(salida, encoding="utf-8") as f:
            hechas = {int(r["semilla"]) for r in csv.DictReader(f)}
    with open(salida, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        if nuevo:
            w.writeheader()
        for semilla in range(s0, s0 + n):
            if semilla in hechas:
                continue
            t0 = time.time()
            r = o.ejecutar_optimizacion(alg, caso, pop=pop, iteraciones=its, seed=semilla,
                                        n_mc_beta=100_000, calcular_beta_estatico=False)
            fila = dict(lado=lado, algoritmo=alg.upper(), semilla=semilla, pop=pop, iteraciones=its,
                        costo=r["costo_sin_filtrar"], cumple=r["cumple"], violacion=r["violacion"],
                        tiempo_s=round(time.time() - t0, 2), iter_convergencia=iter_convergencia(r["historial"]))
            fila.update({k: r["mejor_diseno"].get(k) for k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")})
            w.writerow(fila)
            f.flush()
            print(fila, flush=True)


if __name__ == "__main__":
    main()

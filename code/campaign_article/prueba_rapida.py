# -*- coding: utf-8 -*-
"""
prueba_rapida.py - Comprueba en menos de un par de minutos que el motor y los scripts corren, SIN optimizar.
  1. Evalúa el estribo de partida de cada caso (verificaciones deterministas y beta con 20 000 muestras).
  2. Cuenta las tareas de la campaña, de la búsqueda aleatoria y del reajuste (no las ejecuta).
  3. Corre la comparación estadística sobre corridas INVENTADAS (solo prueba el programa; sus números no significan nada).
Las cifras que imprime son del caso sintético: no son resultados del artículo.
"""
import os
import sys
import tempfile
import subprocess

import comun_campana as cc          # fuerza CPU antes de importar torch
import numpy as np
import pandas as pd
import evaluar_disenos as ev
import casos

AQUI = os.path.dirname(os.path.abspath(__file__))


def main():
    for nombre in casos.ESTRIBOS:
        geom = ev.geom_expediente(casos._caso_base(nombre))
        for norma in ("AASHTO2020", "MTC2018"):
            r = ev.evaluar(nombre, geom, norma=norma, n=20_000)
            print(f"{nombre} {norma}: D/C max {r['dc_max']:.3f} ({r['gobierna']}), beta min {r['beta_min']:.2f}, "
                  f"cumple {r['cumple_con_beta']}, costo ilustrativo {r['costo_ref']:.0f}")
    for script in ("lanzador.py", "busqueda_aleatoria.py", "reajuste.py"):
        subprocess.run([sys.executable, os.path.join(AQUI, script)], check=True)
    rng = np.random.default_rng(1)
    filas = [dict(estribo=f"X{i}", escenario=e, algoritmo=a, poblacion=p, semilla=s, factible_final=1, costo_relativo=1 + 0.02 * rng.random())
             for i in range(6) for e in ("E2", "E3") for a in cc.ALGORITMOS for p in (40, 90) for s in range(1000, 1005)]
    with tempfile.TemporaryDirectory() as tmp:
        f = os.path.join(tmp, "corridas_inventadas.csv")
        pd.DataFrame(filas).to_csv(f, index=False)
        subprocess.run([sys.executable, os.path.join(AQUI, "comparacion_estadistica.py"), "--corridas", f, "--salida", tmp],
                       check=True, stdout=subprocess.DEVNULL)
    print("PRUEBA RAPIDA OK")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""Ejemplo minimo (sin interfaz): verifica el estribo del CASO DE EJEMPLO SINTETICO con el motor.

Los datos son ilustrativos (backend/motor/datos_ejemplo.py) y no corresponden a ningun expediente.
Uso (desde esta carpeta):  python ejemplo_verificar.py [--optimizar]
"""
import os
import sys

if hasattr(sys.stdout, "reconfigure"):      # consolas Windows cp1252: evita UnicodeEncodeError (p. ej. con "β")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "backend", "motor"))

from backend import orquestador as o   # noqa: E402
from core.caso import CasoDiseno       # noqa: E402


def main():
    caso = CasoDiseno.desde_ejemplo("DER")
    print("Caso:", caso.nombre)
    r = o.verificar_diseno(caso, n_mc_beta=50_000, calcular_beta_estatico=False)
    print("Diseno de referencia:", r["mejor_diseno"])
    print("Cumple:", r["cumple"], "| D/C maximo:", round(r["dc_max"], 3), "|", r["dc_max_etiqueta"])
    print("Motivos:", r["motivos"])
    if "--optimizar" in sys.argv:
        r2 = o.ejecutar_optimizacion("ga", caso, pop=60, iteraciones=80, seed=1, n_mc_beta=100_000,
                                     calcular_beta_estatico=False)
        print("Optimizacion GA (pop 60, 80 iteraciones):", "cumple" if r2.get("cumple") else "sin diseno factible")
        print("Mejor diseno:", r2.get("mejor_diseno"), "| costo (S/, ilustrativo):", r2.get("costo"))


if __name__ == "__main__":
    main()

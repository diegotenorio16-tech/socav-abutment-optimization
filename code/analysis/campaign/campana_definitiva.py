# -*- coding: utf-8 -*-
"""
resultados_estadisticos/campana_definitiva.py
Lanza la campaña estadística DEFINITIVA en CPU (sin GPU), en orden de prioridad,
reanudable (cada corrida se guarda al terminar en definitivo/corridas.csv):

  1) E2 (determinista, sin beta) y E3 (beta >= 3.0): 30 corridas por algoritmo y caso
  2) CB: curva costo vs beta (2.0, 2.5, 3.0, 3.5), 10 corridas por punto y algoritmo
  3) SP y SX: sensibilidad (precios ±10/±20 %, phi, q_adm, PGA, socavación y caso
     no drenado), 5 corridas por variante con GWO
  4) Análisis (tablas, pruebas, figuras, entorno.txt, RESUMEN.md)

Casos: ejemplo DER y ejemplo IZQ. Con --nuevos se agregan los
puentes nuevos que existan como backend/motor/datos_<puente>.py y pasen la
validación (relanzar cuando estén listos: lo ya corrido no se repite).

Uso:  py -3.11 campana_definitiva.py [--jobs 15] [--norma MTC2018 --salida <carpeta>]
Monitoreo: ver <salida>/campana.log y contar filas de <salida>/corridas.csv.

 --norma (MTC2018 | AASHTO2020) y --salida (carpeta de resultados; por defecto
definitivo/, como antes). La campaña MTC 2018 corre con --norma MTC2018 --salida
definitivo_MTC2018 (lanzar_campana_mtc.ps1). Etapa nueva SD (después de E2/E3): E2 y E3
sin dentellón, --n-sd corridas por algoritmo (10), para la tabla "cuándo conviene el dentellón".
Etapa EA (expediente ajustado, determinista y con beta) y --precios referencia (defecto: un solo juego
de precios para todos los diseños; el resultado principal son las cantidades por metro).
"""
import argparse
import glob
import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(AQUI)
LOG = os.path.join(AQUI, "definitivo", "campana.log")


def _valido(n, lado):
    """El modulo nuevo entra solo si carga, no tiene datos faltantes y pasa las
    validaciones bloqueantes del programa."""
    try:
        sys.path.insert(0, ROOT)
        from core.caso import desde_modulo_datos
        from core.validador import caso_tiene_errores_bloqueantes
        c = desde_modulo_datos(n, lado)
        return caso_tiene_errores_bloqueantes(c) is None
    except Exception:  # noqa: BLE001
        return False


# Puentes con los dos estribos distintos (se corren por estribo); en el resto,
# un solo lado.
# Puentes con dos estribos distintos: lista externa (no publicada), variable SOCAV_DATOS_EXTERNOS,
# archivo modulos_dos_lados.json; sin ella se corre un solo lado (DER).
try:
    sys.path.insert(0, os.path.dirname(AQUI))
    from datos_externos import externo as _externo
    DOS_LADOS = set(_externo("modulos_dos_lados"))
except SystemExit:
    DOS_LADOS = set()


def casos(nuevos=False):
    base = ["EJ_DER", "EJ_IZQ"]
    if nuevos:
        sys.path.insert(0, ROOT)
        from core.caso import modulo_fuera_de_alcance
        for f in sorted(glob.glob(os.path.join(ROOT, "backend", "motor", "datos_*.py"))):
            n = os.path.splitext(os.path.basename(f))[0]
            if n == "datos_ejemplo" or modulo_fuera_de_alcance(n):
                continue
            lados = ("DER", "IZQ") if n in DOS_LADOS else ("DER",)
            base += [f"{n}_{lado}" for lado in lados if _valido(n, lado)]
    return base


EXTRA = []        # --norma / --salida, se agregan a cada subcomando de estudio_estadistico.py


def correr(args, log):
    cmd = [sys.executable, os.path.join(AQUI, "estudio_estadistico.py")] + args + EXTRA
    log.write(f"\n### {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(args)}\n")
    log.flush()
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", SOCAV_DEVICE="cpu", PYTHONIOENCODING="utf-8", PYTHONWARNINGS="ignore")
    return subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() - 2) // 2))
    ap.add_argument("--solo", choices=["E", "CB", "S", "A"], default=None)
    ap.add_argument("--nuevos", action="store_true", help="agrega los datos_<puente>.py nuevos que pasen la validación")
    ap.add_argument("--norma", default=None, choices=["MTC2018", "AASHTO2020"])
    ap.add_argument("--salida", default=None, help="carpeta de resultados (por defecto definitivo/)")
    ap.add_argument("--n-sd", type=int, default=10, help="corridas por algoritmo en SD (sin dentellón)")
    ap.add_argument("--sin-sd", action="store_true", help="no correr la etapa SD")
    #  cantidades como resultado principal y un solo juego de precios de referencia
    ap.add_argument("--precios", default="referencia", choices=["referencia", "expediente"])
    ap.add_argument("--sin-ea", action="store_true", help="no correr el expediente ajustado (EA)")
    ap.add_argument("--espacio-ampliado", action="store_true",
                    help="rango ampliado (B <= 2.0H, h_dent <= mín(0.4H, 4 m), b_dent 0.60-1.50 m)")
    a = ap.parse_args()
    global LOG
    if a.salida:
        sal = a.salida if os.path.isabs(a.salida) else os.path.join(AQUI, a.salida)
        LOG = os.path.join(sal, "campana.log")
        EXTRA.extend(["--salida", sal])
    if a.norma:
        EXTRA.extend(["--norma", a.norma])
    EXTRA.extend(["--precios", a.precios])
    if a.espacio_ampliado:
        os.environ["SOCAV_ESPACIO_AMPLIADO"] = "1"        # lo heredan estudio_estadistico y sus procesos
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    cs = casos(a.nuevos)
    with open(LOG, "a", encoding="utf-8") as log:
        log.write(f"\n===== campaña {time.strftime('%Y-%m-%d %H:%M:%S')} casos={cs} jobs={a.jobs} "
                  f"norma={a.norma or 'AASHTO2020 (defecto)'} salida={os.path.dirname(LOG)}\n")
        if a.solo in (None, "E"):
            correr(["corridas", "--casos", *cs, "--escenarios", "E2", "E3", "--n", "30", "--jobs", str(a.jobs)], log)
            if not a.sin_sd:
                correr(["corridas", "--casos", *cs, "--escenarios", "SD", "--n-sd", str(a.n_sd), "--jobs", str(a.jobs)], log)
            if not a.sin_ea:
                correr(["ajustado", "--casos", *cs, "--jobs", str(a.jobs)], log)
        correr(["beta1e6", "--jobs", str(a.jobs)], log)
        correr(["analizar"], log)          # resumen parcial con E1, E2 y E3
        if a.solo in (None, "CB"):
            correr(["corridas", "--casos", *cs, "--escenarios", "CB", "--n-sens", "10", "--jobs", str(a.jobs)], log)
        if a.solo in (None, "S"):
            correr(["corridas", "--casos", *cs, "--escenarios", "SP", "SX", "--algoritmos", "gwo",
                    "--n-sens", "5", "--jobs", str(a.jobs)], log)
        correr(["beta1e6", "--jobs", str(a.jobs)], log)
        correr(["analizar"], log)
        log.write(f"===== fin {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


if __name__ == "__main__":
    main()

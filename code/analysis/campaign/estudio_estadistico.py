# -*- coding: utf-8 -*-
"""
resultados_estadisticos/estudio_estadistico.py
Estudio estadístico DEFINITIVO de los optimizadores (GA, PSO, GWO) de SOCAV HN,
listo para correr con el motor final.
Sigue las pruebas usadas en la literatura revisada
(revision de metodos de optimizacion de estribos y muros, material no publicado).

Usa el MISMO orquestador que el botón "Ejecutar optimización"
(backend.orquestador.ejecutar_optimizacion / verificar_diseno): mismas
restricciones (AASHTO LRFD, beta, desplante >= 1.00 m bajo la socavación).

ESCENARIOS (todos con los precios del expediente de cada caso):
  E1  diseño real del expediente, recosteado y verificado (sin optimizar)
  E2  óptimo con criterio determinista AASHTO LRFD, sin restricción de beta
      (ahorro por optimización, comparable con la literatura)
  E3  óptimo con beta >= 3.0 (E3 - E2 = costo de la confiabilidad)
  CB  curva costo vs beta objetivo (beta = 2.0, 2.5, 3.0, 3.5)
  SP  sensibilidad a precios: acero y concreto ±10 % y ±20 % (por separado)
  SX  sensibilidad a datos: φ del relleno ±2°, φ_f ±10 %, q_adm ±20 %,
      PGA ±20 %, socavación ±20 %
  EA "expediente ajustado": la geometría del consultor agrandada lo mínimo hasta
      cumplir (búsqueda voraz determinista; comando "ajustado", ver expediente_ajustado())
  SD E2 y E3 SIN dentellón (h_dent = 0 fijo), para comparar con E2/E3
      (que lo permiten): tabla "cuándo conviene el dentellón" en dentellon_comparacion.csv

RESULTADO PRINCIPAL: las CANTIDADES por metro de estribo (concreto de zapata,
pantalla y dentellón, ciclópeo, acero, excavación = eliminación, encofrado, relleno). El costo es
secundario y se calcula con UN SOLO juego de precios de referencia para todos los casos y diseños
(--precios referencia o SOCAV_PRECIOS=referencia: PRECIOS_REFERENCIA, mediana por partida de los
precios de los 8 expedientes, tabla4_precios_unitarios). Sin la opción, los precios de cada expediente
(como antes).

NORMA: --norma MTC2018 | AASHTO2020 (o la variable de entorno SOCAV_NORMA,
que heredan los procesos de trabajo). Sin ella, el caso queda con su norma por defecto
(AASHTO2020), exactamente como antes. La campaña MTC usa --norma MTC2018 y
--salida definitivo_MTC2018 (lanzar_campana_mtc.ps1).

USO
  1) Corridas (reanudables; cada fila se guarda al terminar):
     py -3.11 estudio_estadistico.py corridas --casos EJ_DER EJ_IZQ --escenarios E2 E3
         --algoritmos ga pso gwo --n 30 --jobs 6 [--gpu]
     (por defecto en CPU: CUDA_VISIBLE_DEVICES vacío, para no tocar la GPU)
  2) Análisis (tablas, pruebas, figuras):
     py -3.11 estudio_estadistico.py analizar
Salidas en resultados_estadisticos/definitivo/: corridas.csv (una fila por
corrida, con semilla, evaluaciones, tiempo, iteración de convergencia,
geometría, cantidades e historial de convergencia en JSON), resumen.csv,
pruebas.csv, figuras PNG, entorno.txt (versiones) y RESUMEN.md.

Semillas: 1000 + i (i = 0..n-1), las MISMAS para los tres algoritmos, así las
pruebas pareadas (Friedman, Wilcoxon) comparan corridas con la misma semilla.
"""
from __future__ import annotations

import argparse
import os as _os
if "--gpu" not in __import__("sys").argv:          # CPU por defecto, antes de cualquier import de torch
    _os.environ["CUDA_VISIBLE_DEVICES"] = ""
    _os.environ["SOCAV_DEVICE"] = "cpu"
import csv
import json
import math
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

AQUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(AQUI)
SAL = os.path.join(AQUI, "definitivo")
CSV = os.path.join(SAL, "corridas.csv")
PARAMS = {"ga": (80, 160), "pso": (80, 160), "gwo": (50, 160)}   # uso normal (valores del programa)
SEMILLA0 = 1000
CANT = ["concreto_zapata_m3", "concreto_pantalla_m3", "ciclopeo_m3", "acero_kg",
        "encofrado_pantalla_m2", "encofrado_zapata_m2", "excavacion_m3", "relleno_m3",
        "concreto_dentellon_m3", "dentellon_acero_kg"]   # el zapata_m3 incluye el diente

CAMPOS = ["caso", "escenario", "variante", "algoritmo", "semilla", "pop", "iteraciones", "criterio",
          "beta_objetivo", "costo", "cumple", "violacion", "dc_max", "dc_max_etiqueta", "dc_q_no_aplica_max",
          "beta_min", "evaluaciones", "tiempo_s",
          "iter_convergencia", "B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent",
          "concreto_zapata_m3", "concreto_pantalla_m3", "ciclopeo_m3", "acero_kg",
          "encofrado_pantalla_m2", "encofrado_zapata_m2", "excavacion_m3", "relleno_m3",
          "concreto_dentellon_m3", "dentellon_acero_kg", "historial"]

# Precios de referencia (S/ por unidad, costo directo): mediana por partida de los expedientes de la campana.
# Los precios unitarios de los expedientes NO se publican: se leen de precios_expedientes.json en la carpeta
# SOCAV_DATOS_EXTERNOS (requiere los precios de los expedientes, que no se publican; ver
# README.md, apartado de datos). Sin esa carpeta se usan los precios ilustrativos del caso de ejemplo sintetico
# (los mismos de core.caso.CasoDiseno), con un aviso, y los resultados NO reproducen los del articulo.
# Se aplica IGUAL a todos los casos y disenos cuando SOCAV_PRECIOS=referencia.
sys.path.insert(0, os.path.dirname(AQUI))
from datos_externos import precios_expedientes  # noqa: E402

PU_ILUSTRATIVOS = {"ejemplo": dict(conc_zap=480.0, conc_pant=500.0, ciclopeo=400.0, acero=8.0, enc_pant=65.0,
                                   enc_zap=60.0, excav=12.0, elimin=58.0, relleno=155.0)}


def _cargar_pu():
    try:
        return precios_expedientes()
    except SystemExit as e:
        print("AVISO: " + str(e) + "\n       Se usan los precios ilustrativos del caso de ejemplo.", file=sys.stderr)
        return dict(PU_ILUSTRATIVOS)


PU_EXPEDIENTES = _cargar_pu()


def _mediana(xs):
    xs = sorted(x for x in xs if x > 0)
    n = len(xs)
    return (xs[n // 2] if n % 2 else 0.5 * (xs[n // 2 - 1] + xs[n // 2])) if n else 0.0


PRECIOS_REFERENCIA = {k: round(_mediana([pu[k] for pu in PU_EXPEDIENTES.values()]), 3)
                      for k in next(iter(PU_EXPEDIENTES.values()))}


# ------------------------------------------------------------- casos/variantes
def caso_base(nombre):
    c = _caso_base(nombre)
    norma = os.environ.get("SOCAV_NORMA", "").strip()
    if norma:
        c = c.copiar(norma=norma)                    # sin SOCAV_NORMA: igual que antes
    if os.environ.get("SOCAV_PRECIOS", "").strip().lower() == "referencia":
        c = c.copiar(costos_unitarios=dict(PRECIOS_REFERENCIA))
    if os.environ.get("SOCAV_ESPACIO_AMPLIADO", "").strip() == "1":   # B <= 2H, h_dent <= mín(0.4H, 4 m), b_dent variable
        c = c.copiar(espacio_ampliado=True)
    return c


def _caso_base(nombre):
    sys.path.insert(0, ROOT)
    from core.caso import CasoDiseno
    if nombre == "EJ_DER":
        return CasoDiseno.desde_ejemplo("DER")
    if nombre == "EJ_IZQ":
        return CasoDiseno.desde_ejemplo("IZQ")
    if nombre.startswith("datos_"):        # puentes nuevos: datos_<puente>_DER / _IZQ
        from core.caso import desde_modulo_datos
        modulo, lado = nombre.rsplit("_", 1)
        return desde_modulo_datos(modulo, lado)
    raise ValueError(nombre)


def variantes(escenario):
    """(etiqueta, función que modifica el caso) por escenario."""
    def precios(f_acero=1.0, f_conc=1.0, f_exc=1.0):
        def g(c):
            cu = dict(c.costos_unitarios)
            cu["acero"] *= f_acero
            for k in ("conc_zap", "conc_pant", "ciclopeo"):
                cu[k] *= f_conc
            for k in ("excav", "elimin"):              #  excavación y su eliminación
                cu[k] *= f_exc
            return c.copiar(costos_unitarios=cu)
        return g

    if escenario == "E2":
        return [("determinista", lambda c: c.copiar(criterio="determinista"))]
    if escenario == "E3":
        return [("beta3.0", lambda c: c.copiar(criterio="confiabilidad", beta_objetivo=3.0))]
    if escenario == "SD":
        return [("determinista_sin_dentellon", lambda c: c.copiar(criterio="determinista", permitir_dentellon=False)),
                ("beta3.0_sin_dentellon",
                 lambda c: c.copiar(criterio="confiabilidad", beta_objetivo=3.0, permitir_dentellon=False))]
    if escenario == "CB":
        return [(f"beta{b:.1f}", (lambda b: lambda c: c.copiar(criterio="confiabilidad", beta_objetivo=b))(b))
                for b in (2.0, 2.5, 3.0, 3.5)]
    if escenario == "SP":
        out = []
        #  ±20 % en concreto, acero y excavación, uno a la vez y combinados
        for f in (0.8, 1.2):
            out.append((f"acero_x{f:.1f}", precios(f_acero=f)))
            out.append((f"concreto_x{f:.1f}", precios(f_conc=f)))
            out.append((f"excavacion_x{f:.1f}", precios(f_exc=f)))
            out.append((f"todos_x{f:.1f}", precios(f_acero=f, f_conc=f, f_exc=f)))
        out.append(("concreto_x1.2_acero_x0.8", precios(f_acero=0.8, f_conc=1.2)))
        out.append(("concreto_x0.8_acero_x1.2", precios(f_acero=1.2, f_conc=0.8)))
        return out
    if escenario == "SX":
        return [
            ("phi_relleno-2", lambda c: c.copiar(phi=c.phi - 2)), ("phi_relleno+2", lambda c: c.copiar(phi=c.phi + 2)),
            ("phif_x0.9", lambda c: c.copiar(phif=c.phif * 0.9)), ("phif_x1.1", lambda c: c.copiar(phif=c.phif * 1.1)),
            ("qadm_x0.8", lambda c: c.copiar(qadm=c.qadm * 0.8)), ("qadm_x1.2", lambda c: c.copiar(qadm=c.qadm * 1.2)),
            ("PGA_x0.8", lambda c: c.copiar(PGA=c.PGA * 0.8)), ("PGA_x1.2", lambda c: c.copiar(PGA=c.PGA * 1.2)),
            ("socav_x0.8", lambda c: c.copiar(scour_local=c.scour_local * 0.8, scour=c.scour_general + c.scour_local * 0.8)),
            ("socav_x1.2", lambda c: c.copiar(scour_local=c.scour_local * 1.2, scour=c.scour_general + c.scour_local * 1.2)),
            # escenario extremo: arcilla saturada no drenada (phi = 0, c = Su)
            ("no_drenado_phi0", lambda c: c.copiar(tipo_suelo="cohesivo")),
        ]
    raise ValueError(escenario)


# ------------------------------------------------------------- una corrida
def _iter_conv(hist):
    vals = [h.get("mejor_costo") for h in hist]
    ok = [v for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not ok:
        return None
    for i, v in enumerate(vals):
        if v is not None and not (isinstance(v, float) and math.isnan(v)) and abs(v - ok[-1]) < 1e-6:
            return i + 1
    return len(vals)


def una_corrida(tarea):
    caso_n, esc, var, alg, semilla, pop, its, gpu = tarea
    if not gpu:
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
        os.environ["SOCAV_DEVICE"] = "cpu"
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("MKL_NUM_THREADS", "2")
    sys.path.insert(0, ROOT)
    from backend import orquestador as o
    caso = dict(variantes(esc))[var](caso_base(caso_n))
    evals = {"n": 0}

    def cb(it, tot, info):
        evals["n"] = info.get("evaluaciones", evals["n"])

    t0 = time.time()
    r = o.ejecutar_optimizacion(alg, caso, pop=pop, iteraciones=its, seed=semilla, n_mc_beta=200_000,
                                calcular_beta_estatico=False, callback_progreso=cb)
    bs = r.get("betas_sismo") or {}
    q = r.get("cantidades") or {}
    fila = dict(caso=caso_n, escenario=esc, variante=var, algoritmo=alg.upper(), semilla=semilla, pop=pop,
                iteraciones=its, criterio=r.get("criterio"), beta_objetivo=r.get("beta_objetivo"),
                costo=r["costo_sin_filtrar"], cumple=r["cumple"], violacion=r["violacion"], dc_max=r["dc_max"],
                dc_max_etiqueta=r.get("dc_max_etiqueta"),
                #  portante que "no aplica" (gobierna deslizamiento/excentricidad), trazabilidad
                dc_q_no_aplica_max=max((v["valor"] for v in (r.get("dc_no_aplica") or {}).values()), default=None),
                beta_min=min((bs[k] for k in ("sli", "ecc", "bea") if k in bs), default=None),
                evaluaciones=evals["n"], tiempo_s=round(time.time() - t0, 2),
                iter_convergencia=_iter_conv(r["historial"]),
                historial=json.dumps([h.get("mejor_costo") for h in r["historial"]]))
    fila.update({k: r["mejor_diseno"].get(k) for k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")})
    fila.update({k: q.get(k) for k in CANT})
    return fila


def cmd_corridas(a):
    os.makedirs(SAL, exist_ok=True)
    hechas = set()
    if os.path.exists(CSV):
        with open(CSV, encoding="utf-8") as f:
            hechas = {(r["caso"], r["escenario"], r["variante"], r["algoritmo"], int(r["semilla"])) for r in csv.DictReader(f)}
    tareas = []
    for caso_n in a.casos:
        for esc in a.escenarios:
            n = a.n if esc in ("E2", "E3") else (a.n_sd if esc == "SD" else a.n_sens)
            for var, _ in variantes(esc):
                for alg in a.algoritmos:
                    pop, its = PARAMS[alg]
                    pop, its = a.pop or pop, a.it or its
                    for i in range(n):
                        s = SEMILLA0 + i
                        if (caso_n, esc, var, alg.upper(), s) not in hechas:
                            tareas.append((caso_n, esc, var, alg, s, pop, its, a.gpu))
    print(f"{len(tareas)} corridas pendientes", flush=True)
    nuevo = not os.path.exists(CSV)
    with open(CSV, "a", newline="", encoding="utf-8") as f, ProcessPoolExecutor(max_workers=a.jobs) as ex:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        if nuevo:
            w.writeheader()
        futs = {ex.submit(una_corrida, t): t for t in tareas}
        for fut in as_completed(futs):
            try:
                fila = fut.result()
            except ValueError as err:
                #  variante físicamente inválida para ese caso (p. ej. no_drenado_phi0 en suelo granular
                # sin Su). Se omite y se registra; antes una sola excepción tiraba abajo toda la etapa y se perdían horas.
                t = futs[fut]
                with open(os.path.join(SAL, "corridas_omitidas.csv"), "a", encoding="utf-8") as om:
                    om.write(f'{t[0]},{t[1]},{t[2]},{t[3]},{t[4]},"{str(err)[:120]}"' + chr(10))
                print("OMITIDA", t[0], t[1], t[2], t[4], flush=True)
                continue
            w.writerow(fila)
            f.flush()
            print(fila["caso"], fila["escenario"], fila["variante"], fila["algoritmo"], fila["semilla"],
                  round(fila["costo"], 2), fila["cumple"], fila["tiempo_s"], flush=True)
    # E1: diseño del expediente recosteado (una sola evaluación, sin azar)
    filas_e1 = []
    sys.path.insert(0, ROOT)
    if not a.gpu:
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
        os.environ["SOCAV_DEVICE"] = "cpu"
    from backend import orquestador as o
    for caso_n in a.casos:
        v = o.verificar_diseno(caso_base(caso_n), n_mc_beta=1_000_000, calcular_beta_estatico=False)
        na = v.get("dc_no_aplica") or {}
        fila = dict(caso=caso_n, costo=v["costo"], cumple=v["cumple"], dc_max=v["dc_max"],
                    dc_max_etiqueta=v.get("dc_max_etiqueta"),
                    dc_q_no_aplica_max=max((x["valor"] for x in na.values()), default=None),
                    dc_q_no_aplica_filas="; ".join(f"{k}={x['valor']:.2f} ({x['motivo']})" for k, x in sorted(na.items())),
                    beta_min=v["beta_min"],
                    desplante_m=v["desplante"]["margen"], motivos="; ".join(v["motivos"]))
        fila.update(v["mejor_diseno"])
        fila.update(v.get("cantidades") or {})
        fila["eliminacion_m3"] = fila.get("excavacion_m3")
        filas_e1.append(fila)
    import pandas as pd
    pd.DataFrame(filas_e1).to_csv(os.path.join(SAL, "E1_expediente.csv"), index=False, encoding="utf-8-sig")


# ------------------------------------------------------------- análisis
def a12(x, y):
    """Vargha-Delaney A12: probabilidad de que una corrida de x sea MAYOR que
    una de y (para costos, A12 < 0.5 = x suele dar costos menores)."""
    m, n = len(x), len(y)
    gt = sum(1 for xi in x for yj in y if xi > yj)
    eq = sum(1 for xi in x for yj in y if xi == yj)
    return (gt + 0.5 * eq) / (m * n) if m and n else float("nan")


def holm(pvals):
    orden = sorted(range(len(pvals)), key=lambda i: pvals[i])
    adj = [0.0] * len(pvals)
    acum = 0.0
    for k, i in enumerate(orden):
        acum = max(acum, min(1.0, (len(pvals) - k) * pvals[i]))
        adj[i] = acum
    return adj


def cmd_analizar(a):
    import itertools
    import numpy as np
    import pandas as pd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import scipy
    from scipy import stats

    df = pd.read_csv(CSV)
    df["cumple"] = df["cumple"].astype(str).str.lower().eq("true")
    fb = os.path.join(SAL, "beta_1e6.csv")
    if os.path.exists(fb):
        df = df.merge(pd.read_csv(fb), on=["caso", "escenario", "variante", "algoritmo", "semilla"], how="left")
    else:
        df["beta_min_1e6"] = np.nan
    filas, pruebas = [], []
    for (caso, esc, var, alg), g in df.groupby(["caso", "escenario", "variante", "algoritmo"]):
        c = g[g.cumple].costo
        filas.append(dict(caso=caso, escenario=esc, variante=var, algoritmo=alg, n=len(g), factibles=len(c),
                          pct_factibles=100 * len(c) / len(g), mejor=c.min(), peor=c.max(), media=c.mean(),
                          mediana=c.median(), desv_est=c.std(ddof=1), cv_pct=100 * c.std(ddof=1) / c.mean() if len(c) > 1 else np.nan,
                          evaluaciones_media=g.evaluaciones.mean(), tiempo_medio_s=g.tiempo_s.mean(),
                          iter_conv_media=g[g.cumple].iter_convergencia.mean(),
                          beta_min_1e6_media=g[g.cumple].beta_min_1e6.mean(),
                          beta_min_1e6_min=g[g.cumple].beta_min_1e6.min()))
    res = pd.DataFrame(filas)
    e1 = pd.read_csv(os.path.join(SAL, "E1_expediente.csv")) if os.path.exists(os.path.join(SAL, "E1_expediente.csv")) else None
    if e1 is not None:
        ref = dict(zip(e1.caso, e1.costo))
        res["dif_media_vs_expediente_pct"] = [(m - ref.get(c, np.nan)) / ref.get(c, np.nan) * 100 for c, m in zip(res.caso, res.media)]

    for (caso, esc, var), g in df.groupby(["caso", "escenario", "variante"]):
        algs = sorted(g.algoritmo.unique())
        if len(algs) < 2:
            continue
        # pareado por semilla, solo semillas donde todos son factibles
        piv = g[g.cumple].pivot_table(index="semilla", columns="algoritmo", values="costo").dropna()
        if len(piv) >= 5 and len(algs) >= 3:
            st, p = stats.friedmanchisquare(*[piv[a_].values for a_ in algs])
            pruebas.append(dict(caso=caso, escenario=esc, variante=var, prueba="Friedman (pareada por semilla)",
                                par="todos", n=len(piv), estadistico=st, p=p, p_holm=None, efecto=None))
        grupos = {a_: g[(g.algoritmo == a_) & g.cumple].costo.values for a_ in algs}
        if all(len(v) >= 3 for v in grupos.values()):
            st, p = stats.kruskal(*grupos.values())
            pruebas.append(dict(caso=caso, escenario=esc, variante=var, prueba="Kruskal-Wallis", par="todos",
                                n=sum(len(v) for v in grupos.values()), estadistico=st, p=p, p_holm=None, efecto=None))
        pares = list(itertools.combinations(algs, 2))
        wil, mw, fis = [], [], []
        for x, y in pares:
            if len(piv) >= 5:
                d = piv[x] - piv[y]
                if (d != 0).any():
                    w = stats.wilcoxon(piv[x], piv[y], zero_method="wilcox")
                    z = stats.norm.isf(w.pvalue / 2)
                    wil.append((x, y, w.statistic, w.pvalue, z / math.sqrt(len(piv)), len(piv)))
                else:
                    wil.append((x, y, 0.0, 1.0, 0.0, len(piv)))
            if len(grupos[x]) >= 3 and len(grupos[y]) >= 3:
                u = stats.mannwhitneyu(grupos[x], grupos[y], alternative="two-sided")
                mw.append((x, y, u.statistic, u.pvalue, a12(grupos[x], grupos[y]), len(grupos[x]) + len(grupos[y])))
            gx, gy = g[g.algoritmo == x], g[g.algoritmo == y]
            tabla = [[int(gx.cumple.sum()), int((~gx.cumple).sum())], [int(gy.cumple.sum()), int((~gy.cumple).sum())]]
            odds, p_f = stats.fisher_exact(tabla)
            fis.append((x, y, odds, p_f, odds, len(gx) + len(gy)))
        for nombre, lista, efecto in (("Wilcoxon signed-rank (pareada), corrección de Holm", wil, "r"),
                                      ("Mann-Whitney U, corrección de Holm", mw, "A12"),
                                      ("Fisher exacto (tasa de factibilidad), corrección de Holm", fis, "odds ratio")):
            if not lista:
                continue
            adj = holm([t[3] for t in lista])
            for t, pa in zip(lista, adj):
                pruebas.append(dict(caso=caso, escenario=esc, variante=var, prueba=nombre, par=f"{t[0]} vs {t[1]}",
                                    n=t[5], estadistico=t[2], p=t[3], p_holm=pa, efecto=f"{efecto} = {t[4]:.3f}",
                                    significativo_alfa_0_05=bool(pa < 0.05)))
        # figuras: convergencia (mediana + IQR) y cajas con puntos
        fig, ax = plt.subplots(figsize=(6.4, 4))
        for a_ in algs:
            H = [json.loads(h) for h in g[g.algoritmo == a_].historial]
            L = max(len(h) for h in H)
            M = np.array([[(v if v is not None else np.nan) for v in h] + [np.nan] * (L - len(h)) for h in H], float)
            med, q1, q3 = np.nanmedian(M, 0), np.nanpercentile(M, 25, 0), np.nanpercentile(M, 75, 0)
            x = np.arange(1, L + 1)
            ax.plot(x, med, label=a_)
            ax.fill_between(x, q1, q3, alpha=0.25)
        ax.set_xlabel("iteración / generación"); ax.set_ylabel("mejor costo factible (S/ por m)")
        ax.set_title(f"{caso} · {esc} {var}: mediana y rango intercuartílico"); ax.grid(alpha=.3); ax.legend()
        fig.tight_layout(); fig.savefig(os.path.join(SAL, f"convergencia_{caso}_{esc}_{var}.png"), dpi=160); plt.close(fig)
        fig, ax = plt.subplots(figsize=(5.2, 4))
        datos = [grupos[a_] for a_ in algs]
        ax.boxplot(datos, labels=algs, showmeans=True)
        rng = np.random.default_rng(0)
        for i, v in enumerate(datos, 1):
            ax.plot(i + rng.uniform(-0.12, 0.12, len(v)), v, "o", ms=3, alpha=.6)
        ax.set_ylabel("costo directo factible (S/ por m)"); ax.set_title(f"{caso} · {esc} {var}"); ax.grid(alpha=.3)
        fig.tight_layout(); fig.savefig(os.path.join(SAL, f"cajas_{caso}_{esc}_{var}.png"), dpi=160); plt.close(fig)

    # curva costo vs beta
    cb = res[res.escenario == "CB"]
    if len(cb):
        fig, ax = plt.subplots(figsize=(5.6, 4))
        for (caso, alg), g in cb.groupby(["caso", "algoritmo"]):
            b = g.variante.str.replace("beta", "").astype(float)
            ax.plot(b, g.mediana, "o-", label=f"{caso} {alg}")
        ax.set_xlabel("β objetivo"); ax.set_ylabel("mediana del costo óptimo (S/ por m)"); ax.grid(alpha=.3); ax.legend(fontsize=7)
        fig.tight_layout(); fig.savefig(os.path.join(SAL, "curva_costo_vs_beta.png"), dpi=160); plt.close(fig)

    #  cantidades por metro (resultado principal), geometría vs precios y expediente ajustado
    cant = tabla_cantidades(df, e1)
    if len(cant):
        cant.to_csv(os.path.join(SAL, "cantidades_por_metro.csv"), index=False, encoding="utf-8-sig")
    geo_p = comparar_precios_geometria(df)
    if len(geo_p):
        geo_p.to_csv(os.path.join(SAL, "precios_vs_geometria.csv"), index=False, encoding="utf-8-sig")
    #  con y sin dentellón (E2 vs SD determinista_sin_dentellon; E3 vs SD beta3.0_sin_dentellon)
    dent = comparar_dentellon(df)
    if len(dent):
        dent.to_csv(os.path.join(SAL, "dentellon_comparacion.csv"), index=False, encoding="utf-8-sig")
    pr = pd.DataFrame(pruebas)
    res.to_csv(os.path.join(SAL, "resumen.csv"), index=False, encoding="utf-8-sig")
    pr.to_csv(os.path.join(SAL, "pruebas.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(SAL, "entorno.txt"), "w", encoding="utf-8") as f:
        import torch
        f.write(f"python {platform.python_version()}\nnumpy {np.__version__}\npandas {pd.__version__}\n"
                f"scipy {scipy.__version__}\nmatplotlib {matplotlib.__version__}\ntorch {torch.__version__}\n"
                f"plataforma {platform.platform()}\nprocesador {platform.processor()}\n")
    with open(os.path.join(SAL, "RESUMEN.md"), "w", encoding="utf-8") as f:
        f.write("# Estudio estadístico GA / PSO / GWO\n\nGenerado por `estudio_estadistico.py analizar`.\n\n")
        f.write("## Resumen por caso, escenario y algoritmo (estadísticas de costo sobre corridas factibles)\n\n")
        f.write(res.to_markdown(index=False, floatfmt=".2f"))
        f.write("\n\n## Pruebas de hipótesis\n\n")
        f.write(pr.to_markdown(index=False, floatfmt=".4g") if len(pr) else "(sin datos suficientes)")
        if e1 is not None:
            f.write("\n\n## E1: diseño del expediente recosteado\n\n" + e1.to_markdown(index=False, floatfmt=".2f"))
        if len(cant):
            f.write("\n\n## Cantidades por metro de estribo (resultado principal)\n\n"
                    "Expediente (E1), expediente ajustado (EA) y óptimo (mejor corrida factible de cada algoritmo "
                    "en E2 y E3). Concreto de zapata sin el dentellón; eliminación = excavación. El costo usa un "
                    "solo juego de precios para todos los diseños.\n\n" + cant.to_markdown(index=False, floatfmt=".2f"))
        if len(geo_p):
            f.write("\n\n## Sensibilidad a precios: ¿cambia la geometría óptima o solo el monto?\n\n"
                    "GWO, mismas semillas que E3 (beta >= 3.0). 'misma_geometria' = fracción de semillas cuya "
                    "geometría óptima es idéntica a la de E3 con los precios base.\n\n"
                    + geo_p.to_markdown(index=False, floatfmt=".3f"))
        if len(dent):
            f.write("\n\n## Cuándo conviene el dentellón (con dentellón = E2/E3; sin = SD, h_dent = 0)\n\n"
                    "Mediana del costo factible por caso, criterio y algoritmo; 'conviene' = el óptimo con dentellón "
                    "es más barato (mediana) que sin él. Si sin dentellón no hay corridas factibles, el dentellón es "
                    "necesario.\n\n" + dent.to_markdown(index=False, floatfmt=".2f"))
    print(res.to_string())


GEO = ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")
QCOLS = ("concreto_zapata_sin_dent_m3", "concreto_pantalla_m3", "concreto_dentellon_m3", "ciclopeo_m3",
         "acero_kg", "dentellon_acero_kg", "excavacion_m3", "eliminacion_m3", "encofrado_m2", "relleno_m3")


def _cantidades(r):
    g = lambda k: float(r.get(k, 0.0) or 0.0)  # noqa: E731
    dz = g("concreto_dentellon_m3") or g("bdent") * g("hdent")
    return dict(concreto_zapata_sin_dent_m3=g("concreto_zapata_m3") - dz, concreto_pantalla_m3=g("concreto_pantalla_m3"),
                concreto_dentellon_m3=dz, ciclopeo_m3=g("ciclopeo_m3"), acero_kg=g("acero_kg"),
                dentellon_acero_kg=g("dentellon_acero_kg"), excavacion_m3=g("excavacion_m3"),
                eliminacion_m3=g("excavacion_m3"), encofrado_m2=g("encofrado_pantalla_m2") + g("encofrado_zapata_m2"),
                relleno_m3=g("relleno_m3"))


def tabla_cantidades(df, e1):
    """Cantidades por metro: expediente (E1), expediente ajustado (EA, ajustado.csv) y la mejor corrida
    factible de cada algoritmo en E2 y E3."""
    import pandas as pd
    filas = []
    if e1 is not None:
        for _, r in e1.iterrows():
            filas.append(dict(caso=r.caso, diseno="expediente (E1)", algoritmo="", cumple=r.get("cumple"),
                              costo=r.get("costo"), **{k: r.get(k) for k in GEO}, **_cantidades(r)))
    fa = os.path.join(SAL, "ajustado.csv")
    if os.path.exists(fa):
        for _, r in pd.read_csv(fa).iterrows():
            filas.append(dict(caso=r.caso, diseno=f"expediente ajustado ({r.criterio})", algoritmo="", cumple=r.cumple,
                              costo=r.costo, **{k: r.get(k) for k in GEO}, **_cantidades(r)))
    for (caso, esc, var, alg), g in df[df.escenario.isin(["E2", "E3"])].groupby(["caso", "escenario", "variante", "algoritmo"]):
        f = g[g.cumple]
        if not len(f):
            continue
        b = f.loc[f.costo.idxmin()]
        filas.append(dict(caso=caso, diseno=f"óptimo {esc} ({var}), mejor corrida", algoritmo=alg, cumple=True,
                          costo=b.costo, **{k: b.get(k) for k in GEO}, **_cantidades(b)))
    return pd.DataFrame(filas).sort_values(["caso", "diseno", "algoritmo"]) if filas else pd.DataFrame()


def comparar_precios_geometria(df):
    """SP frente a E3 base (GWO, misma semilla): fracción de semillas con la misma geometría óptima y
    variación mediana del costo y de cada cantidad."""
    import numpy as np
    import pandas as pd
    base = df[(df.escenario == "E3") & (df.variante == "beta3.0") & df.cumple]
    sp = df[(df.escenario == "SP") & df.cumple]
    filas = []
    for (caso, var, alg), g in sp.groupby(["caso", "variante", "algoritmo"]):
        m = g.merge(base[base.caso == caso], on=["caso", "algoritmo", "semilla"], suffixes=("", "_base"))
        if not len(m):
            continue
        igual = np.all([np.isclose(m[k].astype(float), m[k + "_base"].astype(float)) for k in GEO], axis=0)
        fila = dict(caso=caso, variante=var, algoritmo=alg, n_pares=len(m), misma_geometria=float(igual.mean()),
                    dif_costo_mediana_pct=float(((m.costo - m.costo_base) / m.costo_base * 100).median()))
        for k in ("B", "D", "tinf", "hdent", "concreto_pantalla_m3", "concreto_zapata_m3", "acero_kg", "excavacion_m3"):
            fila[f"dif_{k}_mediana"] = float((m[k].astype(float) - m[k + "_base"].astype(float)).median())
        filas.append(fila)
    return pd.DataFrame(filas)


def comparar_dentellon(df):
    """Tabla con / sin dentellón por caso, criterio y algoritmo (solo corridas factibles)."""
    import numpy as np
    import pandas as pd
    pares = (("E2", "determinista", "determinista_sin_dentellon", "determinista (E2)"),
             ("E3", "beta3.0", "beta3.0_sin_dentellon", "beta >= 3.0 (E3)"))
    filas = []
    for esc, v_con, v_sin, nom in pares:
        for (caso, alg), g in df[df.escenario.isin([esc, "SD"])].groupby(["caso", "algoritmo"]):
            gc = g[(g.escenario == esc) & (g.variante == v_con)]
            gs = g[(g.escenario == "SD") & (g.variante == v_sin)]
            if not len(gs):
                continue
            fc, fs = gc[gc.cumple], gs[gs.cumple]

            def med(x, k):
                return float(x[k].median()) if len(x) else np.nan
            mc, ms = med(fc, "costo"), med(fs, "costo")
            if len(fs) == 0 and len(fc):
                veredicto = "necesario (sin dentellón no hay diseño factible)"
            elif len(fc) == 0:
                veredicto = "sin datos factibles con dentellón"
            else:
                veredicto = "conviene" if mc < ms - 1e-6 else "no conviene (sin dentellón es igual o más barato)"
            filas.append(dict(caso=caso, criterio=nom, algoritmo=alg,
                              n_con=len(gc), factibles_con=len(fc), n_sin=len(gs), factibles_sin=len(fs),
                              costo_mediana_con=mc, costo_mediana_sin=ms,
                              costo_min_con=float(fc.costo.min()) if len(fc) else np.nan,
                              costo_min_sin=float(fs.costo.min()) if len(fs) else np.nan,
                              ahorro_dentellon_pct=(ms - mc) / ms * 100 if (ms == ms and mc == mc and ms) else np.nan,
                              hdent_mediana_con=med(fc, "hdent"),
                              B_mediana_con=med(fc, "B"), B_mediana_sin=med(fs, "B"),
                              D_mediana_con=med(fc, "D"), D_mediana_sin=med(fs, "D"),
                              tinf_mediana_con=med(fc, "tinf"), tinf_mediana_sin=med(fs, "tinf"),
                              hc_mediana_con=med(fc, "hc"), hc_mediana_sin=med(fs, "hc"),
                              dc_max_mediana_con=med(fc, "dc_max"), dc_max_mediana_sin=med(fs, "dc_max"),
                              gobierna_con=(fc.dc_max_etiqueta.mode().iat[0] if len(fc) else ""),
                              gobierna_sin=(fs.dc_max_etiqueta.mode().iat[0] if len(fs) else ""),
                              conviene=veredicto))
    return pd.DataFrame(filas)



# ------------------------------------------------------------- expediente ajustado (EA)
#  misma geometría del consultor, agrandada lo mínimo hasta cumplir la norma.
# Búsqueda voraz determinista: en cada paso se prueban los agrandamientos de un paso de grilla
# (B +0.05 alargando el talón; B y punta +0.05; D +0.05; t_inf +0.05; h_dent +0.25 solo si el
# expediente tiene dentellón) y se elige el que más reduce la violación por m³ de concreto agregado.
# Nunca se achica nada. Se para cuando la verificación completa (verificar_diseno) cumple.
PASOS_EA = (("B", (("B", 0.05),)), ("punta", (("B", 0.05), ("Lp", 0.05))), ("D", (("D", 0.05),)),
            ("tinf", (("tinf", 0.05),)), ("hdent", (("hdent", 0.25),)), ("bdent", (("bdent", 0.15),)))


def _violacion_verif(v, criterio, beta_obj=3.0):
    viol = max(float(v["dc_max"]) - 1.0, 0.0)
    for e in (v.get("estructural") or {}).values():
        try:
            pv = float(e.get("phiVc", 0) or 0)
            viol += max(float(e["Vu"]) / pv - 1.0, 0.0) if pv > 0 else 1.0
            if float(e.get("s", 1)) < 0.10:
                viol += 0.5
        except Exception:  # noqa: BLE001
            viol += 1.0
    d = v.get("desplante") or {}
    if d and not d.get("cumple", True):
        viol += float(d["minimo"]) - float(d["margen"])
    if criterio == "confiabilidad":
        viol += 0.5 * max(beta_obj - float(v["beta_min"]), 0.0)
    import re
    for m_ in (v.get("motivos") or []):              # corte del dentellón (diseno_estribo.dentellon_detalle)
        mm = re.search(r"dentell[oó]n \(Vu/.Vc = ([0-9.]+)\)", m_)
        if mm:
            viol += max(float(mm.group(1)) - 1.0, 0.0)
    if not v["cumple"] and viol <= 0:
        viol = 0.05 * len(v.get("motivos") or [1])    # p. ej. corte del dentellón, asiento N
    return viol


def limites_superiores(c):
    """Tope de cada variable en el espacio AMPLIADO del caso (diseno_estribo.espacio con
    espacio_ampliado=True y el ciclópeo del orquestador): el expediente ajustado no crece más allá."""
    sys.path.insert(0, ROOT)
    from backend import orquestador as o
    cd = c.copiar(espacio_ampliado=True).a_dict()
    meta = {k: cd.pop(k, None) for k in ("cota_agua_media", "socavacion_sismo", "tipo_suelo", "L_puente", "esviaje")}
    for k in ("es_muro", "criterio", "beta_objetivo", "permitir_ciclopeo", "costos_unitarios", "cota_terreno",
              "lado_estribo", "scour_general", "scour_local", "cota_name"):
        cd.pop(k, None)
    P = o.dp.preparar(cd)
    o._datos_auditoria(P, dict(meta, scour_general=c.scour_general), c.cota_name)
    sp = o.espacio_ciclopeo(o.de.espacio(P), bool(c.permitir_ciclopeo), P)
    return {k: float(v[-1]) for k, v in sp.items()}


def expediente_ajustado(caso, criterio, n_mc=20_000, n_mc_final=200_000, max_pasos=600):
    sys.path.insert(0, ROOT)
    from backend import orquestador as o
    c0 = caso.copiar(criterio=criterio, beta_objetivo=3.0)
    geo0 = {k: float(getattr(c0, k)) for k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")}
    # topes: los del espacio ampliado (B <= 2.0·H, h_dent <= mín(0.4·H, 4 m), t_inf, D...), o el valor del
    # expediente si ya era mayor; el ajuste nunca crece más allá
    tope = limites_superiores(c0)
    tope = {k: max(tope.get(k, x), x) for k, x in geo0.items()}

    def ver(geo, n):
        return o.verificar_diseno(c0.copiar(**geo), n_mc_beta=(n if criterio == "confiabilidad" else 2_000),
                                  calcular_beta_estatico=False)

    def vol(v):
        q = v.get("cantidades") or {}
        return float(q.get("concreto_zapata_m3", 0)) + float(q.get("concreto_pantalla_m3", 0)) + float(q.get("ciclopeo_m3", 0))
    geo = dict(geo0)
    v = ver(geo, n_mc)
    viol, pasos, hist = _violacion_verif(v, criterio), 0, []
    while pasos < max_pasos:
        if v["cumple"]:
            vf = ver(geo, n_mc_final)                    # confirmación con más muestras
            if vf["cumple"]:
                v = vf
                break
            v = vf
            viol = max(_violacion_verif(vf, criterio), 0.01)
        mejor = None
        for nom, cambios in PASOS_EA:
            if nom in ("hdent", "bdent") and geo0["hdent"] <= 0:
                continue                                # solo si el expediente tiene dentellón
            g2 = dict(geo)
            for k, d in cambios:
                g2[k] = round(g2[k] + d, 2)
            if any(g2[k] > tope[k] + 1e-9 for k, _ in cambios):
                continue                                # fuera del rango: no se prueba
            v2 = ver(g2, n_mc)
            vi2 = _violacion_verif(v2, criterio)
            dv = max(vol(v2) - vol(v), 1e-3)
            score = (viol - vi2) / dv
            if v2["cumple"] and vi2 <= 0:
                score += 1e6 / dv                       # un paso que ya cumple: el de menor volumen
            if mejor is None or score > mejor[0]:
                mejor = (score, nom, g2, v2, vi2)
        if mejor is None:                               # todas las variables en su tope
            break
        _, nom, geo, v, viol = mejor
        pasos += 1
        hist.append(nom)
    topes = [k for k in geo if geo[k] >= tope[k] - 1e-9 and geo[k] > geo0[k] + 1e-9]
    return dict(geo0=geo0, geo=geo, v=v, pasos=pasos, historial=" ".join(hist), topes=topes)


def _tarea_ajustado(t):
    caso_n, criterio = t
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["SOCAV_DEVICE"] = "cpu"
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    t0 = time.time()
    r = expediente_ajustado(caso_base(caso_n), criterio)
    v = r["v"]
    fila = dict(caso=caso_n, criterio=criterio, norma=os.environ.get("SOCAV_NORMA", "AASHTO2020") or "AASHTO2020",
                cumple=v["cumple"], pasos=r["pasos"], movimientos=r["historial"], costo=v["costo"],
                dc_max=v["dc_max"], dc_max_etiqueta=v.get("dc_max_etiqueta"), beta_min=v["beta_min"],
                motivos="; ".join(v["motivos"]), tiempo_s=round(time.time() - t0, 1))
    fila.update(r["geo"])
    fila.update({f"{k}_expediente": x for k, x in r["geo0"].items()})
    fila.update(v.get("cantidades") or {})
    return fila


def cmd_ajustado(a):
    import pandas as pd
    os.makedirs(SAL, exist_ok=True)
    out = os.path.join(SAL, "ajustado.csv")
    hechas = set()
    if os.path.exists(out):
        h = pd.read_csv(out)
        hechas = set(zip(h.caso, h.criterio))
    ts = [(c, k) for c in a.casos for k in ("determinista", "confiabilidad") if (c, k) not in hechas]
    print(f"{len(ts)} expedientes por ajustar", flush=True)
    filas = []
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for fut in as_completed([ex.submit(_tarea_ajustado, t) for t in ts]):
            fila = fut.result()
            print(fila["caso"], fila["criterio"], fila["cumple"], fila["pasos"], round(fila["costo"], 1), flush=True)
            filas.append(fila)
            prev = pd.read_csv(out) if os.path.exists(out) else pd.DataFrame()
            pd.concat([prev, pd.DataFrame([fila])], ignore_index=True).to_csv(out, index=False, encoding="utf-8-sig")


# ------------------------------------------------------------- beta final con 10^6 muestras
BETA_CSV = None


def _beta_1e6(t):
    caso_n, esc, var, alg, semilla, geom = t
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["SOCAV_DEVICE"] = "cpu"
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    sys.path.insert(0, ROOT)
    from backend import orquestador as o
    caso = dict(variantes(esc))[var](caso_base(caso_n)).copiar(**geom)
    v = o.verificar_diseno(caso, n_mc_beta=1_000_000, calcular_beta_estatico=False)
    b = v["betas_sismo"]
    return dict(caso=caso_n, escenario=esc, variante=var, algoritmo=alg, semilla=semilla,
                beta_min_1e6=v["beta_min"], beta_sys_1e6=b.get("sys"), beta_sli_1e6=b.get("sli"),
                beta_ecc_1e6=b.get("ecc"), beta_bea_1e6=b.get("bea"))


def cmd_beta1e6(a):
    """Recalcula el beta FINAL de cada óptimo con 1 000 000 de muestras (igual que
    la herramienta y la verificación). En la búsqueda se usan 5·10^4 y al cierre
    de cada corrida 2·10^5; se guardan ambos y se reporta el de 10^6."""
    import pandas as pd
    df = pd.read_csv(CSV)
    out = os.path.join(SAL, "beta_1e6.csv")
    hechas = set()
    if os.path.exists(out):
        h = pd.read_csv(out)
        hechas = set(zip(h.caso, h.escenario, h.variante, h.algoritmo, h.semilla))
    tareas = []
    for _, r in df.iterrows():
        k = (r.caso, r.escenario, r.variante, r.algoritmo, int(r.semilla))
        if k in hechas:
            continue
        geom = {g: float(r[g]) for g in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")}
        tareas.append((*k, geom))
    print(f"{len(tareas)} betas por recalcular", flush=True)
    nuevo = not os.path.exists(out)
    campos = ["caso", "escenario", "variante", "algoritmo", "semilla", "beta_min_1e6", "beta_sys_1e6",
              "beta_sli_1e6", "beta_ecc_1e6", "beta_bea_1e6"]
    with open(out, "a", newline="", encoding="utf-8") as f, ProcessPoolExecutor(max_workers=a.jobs) as ex:
        w = csv.DictWriter(f, fieldnames=campos)
        if nuevo:
            w.writeheader()
        for fut in as_completed([ex.submit(_beta_1e6, t) for t in tareas]):
            w.writerow(fut.result())
            f.flush()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("corridas")
    c.add_argument("--casos", nargs="+", default=["EJ_DER", "EJ_IZQ"])
    c.add_argument("--escenarios", nargs="+", default=["E2", "E3"])
    c.add_argument("--algoritmos", nargs="+", default=["ga", "pso", "gwo"])
    c.add_argument("--n", type=int, default=30, help="corridas por algoritmo en E2 y E3")
    c.add_argument("--n-sens", type=int, default=5, help="corridas por variante en CB, SP y SX")
    c.add_argument("--n-sd", type=int, default=10, help="corridas por algoritmo en SD (sin dentellón)")
    c.add_argument("--jobs", type=int, default=6)
    c.add_argument("--pop", type=int, default=None, help="solo para pruebas rápidas")
    c.add_argument("--it", type=int, default=None, help="solo para pruebas rápidas")
    c.add_argument("--gpu", action="store_true")
    c.add_argument("--salida", default=None)
    sub.add_parser("analizar").add_argument("--salida", default=None)
    aj = sub.add_parser("ajustado")
    aj.add_argument("--casos", nargs="+", default=["EJ_DER", "EJ_IZQ"])
    aj.add_argument("--jobs", type=int, default=4)
    aj.add_argument("--salida", default=None)
    b1 = sub.add_parser("beta1e6")
    b1.add_argument("--jobs", type=int, default=6)
    b1.add_argument("--salida", default=None)
    for sp_ in (c, sub.choices["analizar"], b1, aj):
        sp_.add_argument("--norma", default=None, choices=["MTC2018", "AASHTO2020"])
        sp_.add_argument("--precios", default=None, choices=["referencia", "expediente"])
    a = ap.parse_args()
    if a.norma:                          # los procesos de trabajo la heredan por el entorno
        os.environ["SOCAV_NORMA"] = a.norma
    if a.precios:
        os.environ["SOCAV_PRECIOS"] = a.precios
    global SAL, CSV
    if a.salida:
        SAL = a.salida
        CSV = os.path.join(SAL, "corridas.csv")
    {"corridas": cmd_corridas, "analizar": cmd_analizar, "beta1e6": cmd_beta1e6, "ajustado": cmd_ajustado}[a.cmd](a)


if __name__ == "__main__":
    main()

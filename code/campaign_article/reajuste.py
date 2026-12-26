# -*- coding: utf-8 -*-
"""
reajuste.py - Reajuste de hiperparámetros de GA, PSO y GWO: 12 configuraciones por algoritmo (la de control y 11 por hipercubo
latino), 3 casos de ajuste, 5 semillas, escenario E3, 10 000 evaluaciones. El criterio de elección se fija antes de correr.
Sin --ejecutar solo cuenta. Los casos de ajuste salen de casos.ESTRIBOS_AJUSTE.
"""
import os, json, argparse
import numpy as np
import comun_campana as cc
import ejecutor as ej
import casos

CONTROL_JSON = os.path.join(cc.CAMP, "hiperparametros", "control.json")
BLOQUE = "reajuste"
K = 12
SEMILLA_LHS = 20261223
SEMILLAS = [9001, 9002, 9003, 9004, 9005]
ESCENARIO = "E3"
RANGOS = dict(GA=dict(pc=(0.6, 1.0), pm_gen=(0.01, 0.20)), PSO=dict(w_max=(0.7, 0.9), w_min=(0.4, 0.5), c=(1.5, 2.0)),
              GWO=dict(q=(0.5, 2.0)))


def criterio_texto(pop):
    return (
        f"Por algoritmo, entre sus 12 configuraciones (poblacion {pop}): "
        "(1) mayor tasa de factibilidad final = corridas con factible_final = 1 (R1-R11 y beta_min a 1e6 muestras >= 3,0) / 15 corridas (3 estribos x 5 semillas); "
        "(2) a igualdad exacta de tasa, menor costo mediano relativo: por estribo, mediana de las 5 semillas del costo (corrida infactible = infinito); "
        "se divide entre la menor de esas medianas entre las 12 configuraciones del mismo algoritmo y estribo (si ninguna es finita, relativo = infinito); "
        "el costo mediano relativo de la configuracion es la mediana de los 3 estribos (ningun estribo domina); "
        "(3) empate en (1) y (2) (comparacion con redondeo a 9 decimales): menor numero de configuracion (0 = la del control).")


def _lhs_unit(n, dd, rng):
    X = np.empty((n, dd))
    for j in range(dd):
        X[:, j] = (rng.permutation(n) + rng.random(n)) / n
    return X


def generar_configuraciones(pop):
    ctl = json.load(open(CONTROL_JSON, encoding="utf-8"))["algoritmos"]
    out = {}
    for ia, alg in enumerate(cc.ALGORITMOS):
        rng = np.random.default_rng(SEMILLA_LHS + ia)
        p0 = dict(ctl[alg]); p0["pop"] = int(pop)               # única diferencia con la config del control: la población
        lst = [dict(config_id=0, origen=f"control (hiperparametros/control.json, pop {pop})", params=p0)]
        r = RANGOS[alg]
        if alg == "GA":
            U = _lhs_unit(K - 1, 2, rng)
            for i, u in enumerate(U, start=1):
                lst.append(dict(config_id=i, origen="LHS", params=dict(pop=pop, pc=round(r["pc"][0] + (r["pc"][1] - r["pc"][0]) * u[0], 4), b=0.35,
                                                                         pm_extra=0.05, elite=2, pm_gen=round(r["pm_gen"][0] + (r["pm_gen"][1] - r["pm_gen"][0]) * u[1], 4))))
        elif alg == "PSO":
            U = _lhs_unit(K - 1, 3, rng)
            for i, u in enumerate(U, start=1):
                c = round(r["c"][0] + (r["c"][1] - r["c"][0]) * u[0], 4)
                lst.append(dict(config_id=i, origen="LHS", params=dict(pop=pop, w_max=round(r["w_max"][0] + (r["w_max"][1] - r["w_max"][0]) * u[1], 4),
                                                                         w_min=round(r["w_min"][0] + (r["w_min"][1] - r["w_min"][0]) * u[2], 4), c1=c, c2=c,
                                                                         vmax_frac=p0.get("vmax_frac", 0.5))))
        else:
            U = _lhs_unit(K - 1, 1, rng)
            for i, u in enumerate(U, start=1):
                lst.append(dict(config_id=i, origen="LHS", params=dict(pop=pop, q=round(float(r["q"][0] * (r["q"][1] / r["q"][0]) ** u[0]), 4))))   # log-uniforme
        out[alg] = lst
    return out


def construir_tareas(configs, presupuesto, estribos, semillas=None):
    ts = []
    for caso in estribos:
        for alg, lst in configs.items():
            for c in lst:
                for sem in (semillas or SEMILLAS):
                    ts.append(ej.tarea(BLOQUE, caso, ESCENARIO, alg, sem, presupuesto, c["params"], ampliado=True, sin_dentellon=False,
                                       cfg_nombre=("PSO_B" if alg == "PSO" else alg), config_id=c["config_id"], config_origen=c["origen"]))
    return ts


def elegir(df):
    """df: una fila por corrida (caso, algoritmo, config_id, semilla, factible_final, costo). Devuelve (tabla, elegidas, med)."""
    d = df.copy()
    d["costo_ef"] = np.where((d["factible_final"] == 1) & d["costo"].notna(), d["costo"], np.inf)
    med = d.groupby(["algoritmo", "caso", "config_id"])["costo_ef"].median().rename("med_estribo").reset_index()
    ref = med.groupby(["algoritmo", "caso"])["med_estribo"].transform("min")
    with np.errstate(invalid="ignore", divide="ignore"):
        rel = np.where(np.isfinite(med["med_estribo"]) & np.isfinite(ref), med["med_estribo"] / ref, np.inf)
    med["rel"] = rel
    rel_cfg = med.groupby(["algoritmo", "config_id"])["rel"].median().rename("costo_mediano_relativo").reset_index()
    tasa = d.groupby(["algoritmo", "config_id"]).agg(n=("semilla", "size"), tasa_factible_final=("factible_final", "mean")).reset_index()
    t = tasa.merge(rel_cfg, on=["algoritmo", "config_id"])
    t["rel_r"] = t["costo_mediano_relativo"].map(lambda v: round(v, 9) if np.isfinite(v) else np.inf)
    t["tasa_r"] = t["tasa_factible_final"].round(9)
    t = t.sort_values(["algoritmo", "tasa_r", "rel_r", "config_id"], ascending=[True, False, True, True]).reset_index(drop=True)
    t["rango_en_algoritmo"] = t.groupby("algoritmo").cumcount() + 1
    el = {}
    for alg, sub in t.groupby("algoritmo"):
        top = sub.iloc[0]
        emp = int(((sub.tasa_r == top.tasa_r) & (sub.rel_r == top.rel_r)).sum())
        el[alg] = dict(config_id=int(top.config_id), tasa_factible_final=float(top.tasa_factible_final),
                       costo_mediano_relativo=(None if not np.isfinite(top.costo_mediano_relativo) else float(top.costo_mediano_relativo)),
                       n_configuraciones_empatadas_en_el_criterio=emp)
    return t.drop(columns=["rel_r", "tasa_r"]), el, med


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ejecutar", action="store_true")
    ap.add_argument("--poblacion", type=int, default=40, help="40 o 90")
    ap.add_argument("--procesos", type=int, default=1)
    ap.add_argument("--salida", default=None)
    a = ap.parse_args()
    salida = a.salida or f"salidas_reajuste_pop{a.poblacion}"
    configs = generar_configuraciones(a.poblacion)
    ts = construir_tareas(configs, cc.PRESUPUESTO, casos.ESTRIBOS_AJUSTE)
    print(f"tareas: {len(ts)}; {len(ts) * cc.PRESUPUESTO / 1e6:.2f} M evaluaciones; casos de ajuste {casos.ESTRIBOS_AJUSTE}")
    if not a.ejecutar:
        return
    os.makedirs(salida, exist_ok=True)
    cc.escribir_json_atomico(os.path.join(salida, "CRITERIO_REAJUSTE.json"),
                             dict(criterio=criterio_texto(a.poblacion), configuraciones=configs, casos=list(casos.ESTRIBOS_AJUSTE)))
    df = ej.ejecutar(ts, salida, procesos=a.procesos, extra=dict(tipo="reajuste", poblacion=a.poblacion))
    t, el, med = elegir(df)
    t.to_csv(os.path.join(salida, "reajuste_tabla_12_configuraciones.csv"), index=False, encoding="utf-8-sig")
    elegidas = {alg: next(c["params"] for c in configs[alg] if c["config_id"] == e["config_id"]) for alg, e in el.items()}
    cc.escribir_json_atomico(os.path.join(salida, "elegidos.json"), dict(poblacion=a.poblacion, algoritmos=elegidas, eleccion=el))


if __name__ == "__main__":
    main()

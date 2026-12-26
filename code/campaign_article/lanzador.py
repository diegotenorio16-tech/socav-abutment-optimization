# -*- coding: utf-8 -*-
"""
lanzador.py - Campaña del artículo: casos x {E2, E3} x {GA, PSO, GWO} x 10 semillas x población {40, 90}, 10 000 evaluaciones,
espacio ampliado. Reanudable. Sin --ejecutar solo cuenta las corridas (no optimiza).

  python lanzador.py                                  (cuenta)
  python lanzador.py --ejecutar --poblacion pop40 --procesos 4 --salida CARPETA
"""
import os, json, argparse
import comun_campana as cc
import ejecutor as ej

SEMILLAS = 10
HIPER = {pk: os.path.join(cc.CAMP, "hiperparametros", f"elegidos_{pk}.json") for pk in cc.POBLACIONES}


def hiperparametros():
    """Hiperparámetros elegidos por el reajuste, uno por población."""
    return {pk: json.load(open(r, encoding="utf-8"))["algoritmos"] for pk, r in HIPER.items()}


def construir(hp, presupuesto=None, poblaciones=("pop40", "pop90"), estribos=None, escenarios=None, semillas=None, algoritmos=None):
    import corredor_campana as c   # import tardío: carga el motor
    presupuesto = presupuesto or cc.PRESUPUESTO
    ts = []
    for pk in poblaciones:
        pop = cc.POBLACIONES[pk]
        for caso in (estribos or cc.ESTRIBOS):
            for esc in (escenarios or cc.ESCENARIOS):
                for alg in (algoritmos or cc.ALGORITMOS):
                    for sem in (semillas or cc.tabla_semillas(SEMILLAS)):
                        cfg = c.config_poblacion(hp[pk][alg], pop)
                        ts.append(ej.tarea(f"campana_{pk}", caso, esc, alg, sem, presupuesto, cfg, ampliado=True, sin_dentellon=False,
                                           cfg_nombre=("PSO_B" if alg == "PSO" else alg)))
    return ts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ejecutar", action="store_true")
    ap.add_argument("--forzar", action="store_true")
    ap.add_argument("--poblacion", default="ambas", choices=["ambas", "pop40", "pop90"])
    ap.add_argument("--procesos", type=int, default=1)
    ap.add_argument("--salida", default="salidas_campana")
    a = ap.parse_args()
    pops = ("pop40", "pop90") if a.poblacion == "ambas" else (a.poblacion,)
    ts = construir(hiperparametros(), poblaciones=pops)
    print(f"corridas: {len(ts)}; evaluaciones: {sum(t['presupuesto'] for t in ts) / 1e6:.2f} M; casos {len(cc.ESTRIBOS)}; poblaciones {pops}")
    if not a.ejecutar:
        return
    import corredor_campana as c
    extra = dict(tipo="campana", poblaciones={k: cc.POBLACIONES[k] for k in pops}, espacio="ampliado", semillas=SEMILLAS,
                 dent_cfg=c.m.DENT, deb_unico=c.DEB_UNICO, gwo_elitista=c.GWO_ELITISTA,
                 beta_final=dict(n=cc.N_MC_FINAL, semilla=cc.SEMILLA_BETA_FINAL))
    ej.ejecutar(ts, a.salida, procesos=a.procesos, forzar=a.forzar, extra=extra)


if __name__ == "__main__":
    main()

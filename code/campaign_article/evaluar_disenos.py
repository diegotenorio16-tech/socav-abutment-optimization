# -*- coding: utf-8 -*-
"""
evaluar_disenos.py - SOLO evalúa diseños fijos con el motor (ningún optimizador).
  (a) geometría de partida de cada caso, AASHTO LRFD 9.ª ed. y Manual de Puentes (lectura estricta y favorable), k_h = k_h0;
  (b) con --corridas CSV (salida de lanzador.py): los óptimos hallados, con las dos normas, y la sensibilidad de los E3.

  python evaluar_disenos.py --salida CARPETA [--corridas salidas_campana/corridas.csv] [--procesos 4]
"""
import os, json, contextlib, argparse
import comun_campana as comun                    # fuerza CPU antes de importar torch
import warnings; warnings.filterwarnings("ignore")
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
import corredor_campana as cc
import casos as ee

o, de, m, cf = cc.orq, cc.de, cc.m, cc.cf
SEED = cc.SEMILLA_BETA_FINAL
N_FIN, N_SENS = 1_000_000, 50_000
GEOM = ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")


def codigo(c):
    return c


# ------------------------------------------------------------ parches en memoria (variantes)
@contextlib.contextmanager
def parche(phiep=None, mov=None, mtc_fav=False):
    d0 = dict(m.DENT); ee0, kh0, phi0 = m.p_evento_extremo, m.KH_FAC_MTC, dict(m.PHI_MTC_EXT)
    try:
        if phiep is not None: m.DENT["phi_ep_ext"] = phiep
        if mov is not None: m.DENT["mc_mov_pasivo"] = mov
        if mtc_fav:       # lecturas mas favorables : devuelve reduccion de socavacion/agua en sismo, kh = 0,5 kh0, phi_b EE = 1,0
            def pee(p, _f=ee0):
                r = _f(dict(p, norma="AASHTO2020")); r["norma"] = p.get("norma"); return r
            m.p_evento_extremo = pee; m.KH_FAC_MTC = 0.5; m.PHI_MTC_EXT["phi_b"] = 1.0
        yield
    finally:
        m.DENT.clear(); m.DENT.update(d0); m.p_evento_extremo, m.KH_FAC_MTC = ee0, kh0
        m.PHI_MTC_EXT.clear(); m.PHI_MTC_EXT.update(phi0)


def geom_expediente(c):
    g = {k: float(getattr(c, k, 0.0) or 0.0) for k in GEOM}
    if g["hc"] <= 0: g["ov"] = 0.0
    if g["hdent"] <= 0: g["bdent"] = 0.0
    elif g["bdent"] <= 0: g["bdent"] = 0.60
    return g


def evaluar(nombre, geom, norma="AASHTO2020", cambios=None, n=N_FIN, motivos=True, cov=None, con_beta=True, ruta_par=None):
    """Evalua UN diseno fijo. cambios = funcion que modifica el CasoDiseno."""
    caso = ee._caso_base(nombre).copiar(norma=norma)
    if cambios: caso = cambios(caso)
    r = dict(caso=nombre, codigo=codigo(nombre), norma=norma)
    r.update(geom)
    pb = cc.Problema(nombre, "E3", ampliado=True, caso=caso)
    try:
        q = dict(pb.P); q.update(geom)
        cr, viol, _ = pb.ev_cadena(q, beta=False)          # la misma cadena de la campana, sin beta
        r["viol_det"] = float(viol); r["cumple_det"] = bool(viol == 0)
        w, lab, det, na = de.dc_ratios_completo(q)
        r["dc_max"], r["gobierna"] = float(w), lab
        for t, nom in (("DC_e", "exc"), ("DC_desl", "desl"), ("DC_q", "port"), ("DC_interfaz", "interfaz")):
            vals = [x for k, x in det.items() if k.endswith(t)]
            r[f"dc_{nom}"] = float(max(vals)) if vals else float("nan")
        r["dc_max_sin_comb_sin_tablero"] = float(max(x for k, x in det.items() if k.startswith("CON_")))
        est = de.estructural(q)
        for sec in ("pantalla", "talon", "punta"):
            e = est[sec]
            r[f"corte_{sec}_dc"] = float(e["Vu"] / e["phiVc"]) if e["phiVc"] > 0 else 99.0
            r[f"corte_{sec}_falla"] = bool(not e["ok_corte"])
            r[f"s_{sec}"] = float(e["s"]); r[f"fis_{sec}_falla"] = bool("ok_fis" in e and not e["ok_fis"])
        dd = de.dentellon_detalle(q) if geom["hdent"] > 0 else None
        r["dent_corte_dc"] = float(dd["dc_corte"]) if dd else 0.0
        r["dent_junta_dc"] = float(dd["dc_junta"]) if dd else 0.0
        des = o.margen_desplante(q)
        r["desplante_margen"], r["desplante_cumple"] = float(des["margen"]), bool(des["cumple"])
        d_ref = de.costo(q, est)                           # precios de referencia activos (Problema)
        pu = dict(de.PU)
        try:
            de.PU.update(pb.precios_exp); d_exp = de.costo(q, est)
        finally:
            de.PU.clear(); de.PU.update(pu)
        r["costo_ref"], r["costo_exp"] = float(d_ref["total"]), float(d_exp["total"])
        for k in ("concreto_zapata", "concreto_pantalla", "ciclopeo", "acero", "encofrado", "excavacion", "relleno"):
            r["exp_" + k] = float(d_exp[k])
        r["vol_concreto"], r["vol_ciclopeo"], r["acero_kg"] = float(d_ref["vol_concreto"]), float(d_ref["vol_ciclopeo"]), float(d_ref["acero_kg"])
        cant = o.cantidades_obra(q, de.Z_TERRENO, {k: float(v) for k, v in d_ref.items()})
        r["excavacion_m3"] = float(cant["excavacion_m3"])
        r["pu_ciclopeo_exp"] = float(pb.precios_exp.get("ciclopeo", 0.0))
        if con_beta:
            b = cf.betas(q, n=n, seed=SEED, cov_override=cov)
            for k in ("sli", "ecc", "bea", "ot", "sys"):
                r[f"beta_{k}"] = float(b[k]["beta"])
            r["beta_min"] = min(r["beta_sli"], r["beta_ecc"], r["beta_bea"])
            r["cumple_con_beta"] = bool(r["cumple_det"] and r["beta_min"] >= 3.0)
    finally:
        pb.cerrar()
    if motivos:          # segundo camino independiente: verificar_diseno (beta con 2 000 muestras, descartado)
        v = o.verificar_diseno(caso.copiar(**geom), n_mc_beta=2_000, calcular_beta_estatico=False)
        mot = [x for x in v["motivos"] if not x.startswith("β")]
        r["motivos_det"] = "; ".join(mot); r["cumple_det_verificar"] = not mot
        assert abs(v["dc_max"] - r["dc_max"]) < 1e-9, (nombre, norma, v["dc_max"], r["dc_max"])
    return r


def variantes_datos():
    SX = dict(ee.variantes("SX"))
    def socav(f):
        def g(c):
            a, l = float(c.scour_general), float(c.scour_local)
            return c.copiar(scour_general=a * f, scour_local=l * f, scour=(a + l) * f)
        return g
    V = {"base": {}, "smenos": dict(cambios=socav(0.8)), "smas": dict(cambios=socav(1.2)),
         "pga": dict(cambios=SX["PGA_x1.2"]), "pga_menos": dict(cambios=SX["PGA_x0.8"]),
         "fi_r": dict(cambios=SX["phi_relleno-2"]), "fi_r_mas": dict(cambios=SX["phi_relleno+2"]),
         "fi_f": dict(cambios=SX["phif_x0.9"]), "fi_f_mas": dict(cambios=SX["phif_x1.1"]),
         "qadm_menos": dict(cambios=SX["qadm_x0.8"]), "qadm_mas": dict(cambios=SX["qadm_x1.2"]),
         "phiep": dict(par=dict(phiep=0.50)), "mov": dict(par=dict(mov=0.50))}
    return V


def cov_factor(f):
    return {k: cov * f for k, (_, cov, _) in cf.VARIABLES.items()}


def _sens(arg):
    nombre, geom = arg
    import torch; torch.set_num_threads(1)
    filas = []
    for var, spec in variantes_datos().items():
        with parche(**spec.get("par", {})):
            for n in (N_SENS, N_FIN):
                r = evaluar(nombre, geom, cambios=spec.get("cambios"), n=n, motivos=(n == N_SENS))
                r.update(variante=var, n_mc=n); filas.append(r)
    for f in (1.10, 1.25, 2.0):
        r = evaluar(nombre, geom, cov=cov_factor(f), motivos=False)
        r.update(variante=f"cov{int(round(f * 100))}", n_mc=N_FIN); filas.append(r)
    # factor de COV en que beta_min cruza 3,0 (biseccion sobre el factor, geometria fija)
    lo, hi = 1.0, 2.0
    base = evaluar(nombre, geom, motivos=False)["beta_min"]
    umbral = float("nan")
    if base >= 3.0:
        for _ in range(9):
            mid = 0.5 * (lo + hi)
            if evaluar(nombre, geom, cov=cov_factor(mid), motivos=False)["beta_min"] >= 3.0: lo = mid
            else: hi = mid
        umbral = hi
    for r in filas:
        r["cov_umbral"] = umbral
    return filas


def _e1(nombre):
    import torch; torch.set_num_threads(1)
    g = geom_expediente(ee._caso_base(nombre))
    out = []
    for variante, norma, fav, camb in (("base", "AASHTO2020", False, None), ("base", "MTC2018", False, None),
                                       ("lecturas_fav", "MTC2018", True, None),
                                       ("kh10", "AASHTO2020", False, lambda c: c.copiar(kh_fac=1.0))):
        with parche(mtc_fav=fav):
            r = evaluar(nombre, g, norma=norma, cambios=camb)
        r["variante"] = variante; out.append(r)
    return out


def _opt(t):
    nombre, geom, meta, fav = t
    import torch; torch.set_num_threads(1)
    out = []
    for variante, norma, f in [("base", "AASHTO2020", False), ("base", "MTC2018", False)] + ([("lecturas_fav", "MTC2018", True)] if fav else []):
        with parche(mtc_fav=f):
            r = evaluar(nombre, geom, norma=norma, motivos=fav)
        r.update(meta); r["variante"] = variante; out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", required=True)
    ap.add_argument("--corridas")
    ap.add_argument("--procesos", type=int, default=1)
    a = ap.parse_args()
    sal = Path(a.salida); sal.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=a.procesos) as ex:
        E1 = pd.DataFrame([x for L in ex.map(_e1, ee.ESTRIBOS) for x in L])
        E1.to_csv(sal / "disenos_de_partida.csv", index=False, encoding="utf-8-sig")
        if a.corridas:
            C = pd.read_csv(a.corridas, encoding="utf-8-sig")
            C = C[(C.sin_dentellon == 0) & (C.factible_final == 1)].sort_values(["costo", "algoritmo", "semilla"])
            C["poblacion"] = C.cfg_json.map(lambda s: int(json.loads(s)["pop"]))
            best = C.groupby(["poblacion", "caso", "escenario"]).head(1)
            geo = lambda r: {k: float(json.loads(r.geom).get(k, 0.0)) for k in GEOM}
            tb = [(r.caso, geo(r), dict(escenario=r.escenario, poblacion=int(r.poblacion), algoritmo=r.algoritmo, semilla=int(r.semilla)), True)
                  for r in best.itertuples()]
            pd.DataFrame([x for L in ex.map(_opt, tb) for x in L]).to_csv(sal / "optimos.csv", index=False, encoding="utf-8-sig")
            top = best[(best.escenario == "E3") & (best.poblacion == best.poblacion.max())]
            ts = [(r.caso, geo(r)) for r in top.itertuples()]
            pd.DataFrame([x for L in ex.map(_sens, ts) for x in L]).to_csv(sal / "sensibilidad_E3.csv", index=False, encoding="utf-8-sig")
    print(E1[["caso", "norma", "variante", "dc_max", "gobierna", "beta_min", "cumple_con_beta"]].to_string(index=False))


if __name__ == "__main__":
    main()

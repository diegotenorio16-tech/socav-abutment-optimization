# -*- coding: utf-8 -*-
"""
resultados_estadisticos/verificacion_expedientes_8_puentes.py
Verifica la geometría REAL de cada estribo de los 8 puentes (14 estribos, escenario E1)
con las DOS normas que compara el programa:
  - AASHTO2020: AASHTO LRFD 9.ª ed. (2020), el motor tal como estaba (bit a bit).
  - MTC2018:    Manual de Puentes MTC 2018: phi de la Tabla 2.8.1.1.12.6-1 según el
                material de apoyo (core.caso.SUELO_MTC_EXPEDIENTES), phi_b = 0.80 en Evento
                Extremo, kh = 1.0·kh0 (Art. 2.8.1.1.14.4) y e <= B/3.
Mismo orquestador que el botón "Verificar diseño" (backend.orquestador.verificar_diseno),
solo CPU. Además, sensibilidades deterministas de MTC2018 (sin Monte Carlo):
  sens_phib_ee_1.0: phi_b = 1.0 en Evento Extremo (texto propio del Art. 2.8.0.4.3.3)
  sens_e_literal:   "tercio central" literal en sismo (Art. 2.8.1.1.14.1)
  sens_kh_0.5:      kh = 0.5·kh0 (Art. 2.8.1.1.14.2.2, si la Entidad acepta el desplazamiento)

Uso (desde la raíz de trabajo):  py -3.11 verificacion_expedientes_8_puentes.py [--n-mc 1000000]
Salida: VERIFICACION_EXPEDIENTES_8_PUENTES.csv (una fila por estribo, columnas AASHTO_* y MTC_*)
        y la documentacion del proyecto (tabla comparativa generada).
"""
import argparse
import importlib
import os
import sys

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["SOCAV_DEVICE"] = "cpu"
AQUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(AQUI)
sys.path.insert(0, ROOT)

import pandas as pd  # noqa: E402

from backend import orquestador as o  # noqa: E402
from core.caso import CasoDiseno, desde_modulo_datos  # noqa: E402

M = o.de.m   # motor_estribo (el mismo objeto-módulo que usa el orquestador)

sys.path.insert(0, os.path.dirname(AQUI))
from datos_externos import estribos_campana  # noqa: E402  (tabla externa no publicada: SOCAV_DATOS_EXTERNOS)

# [(clave de puente, lado, modulo de datos o None)]; "ejemplo" usa el caso sintetico.
CASOS = [("ejemplo", "DER", None), ("ejemplo", "IZQ", None)] + [tuple(x) for x in estribos_campana()]
NORMAS = (("AASHTO", "AASHTO2020"), ("MTC", "MTC2018"))
MODOS = {"DC_e": "excentricidad", "DC_desl": "deslizamiento", "DC_q": "portante", "DC_interfaz": "interfaz"}


def caso_de(puente, lado, mod):
    if puente == "ejemplo":
        return CasoDiseno.desde_ejemplo(lado), "28/08/2024"
    m = importlib.import_module(f"backend.motor.{mod}")
    return desde_modulo_datos(mod, lado), getattr(m, "FECHA_PRECIOS", "")


def _fb(d):
    if not d:
        return None, ""
    return float(d["beta"]), ("cota inferior" if d.get("cota_inferior") else
                              ("cota superior (pf=1)" if d.get("cota_superior") else ""))


def bloque(v, pre):
    """Columnas de una verificación (una norma) con prefijo pre_."""
    det, na = v["dc_detalle"], v.get("dc_no_aplica") or {}
    f = {f"{pre}_cumple": v["cumple"],
         # sin beta: solo criterios deterministas (D/C, estructura, desplante, N) = escenario E2
         f"{pre}_cumple_sin_beta": not [m_ for m_ in v["motivos"] if not m_.startswith("β")],
         f"{pre}_dc_max": round(v["dc_max"], 3), f"{pre}_gobierna": v["dc_max_etiqueta"],
         f"{pre}_motivos": "; ".join(v["motivos"])}
    for t, nom in MODOS.items():
        vals = {k: x for k, x in det.items() if k.endswith("_" + t) and "SERV_I" not in k}
        if vals:
            k = max(vals, key=vals.get)
            f[f"{pre}_dc_{nom}"], f[f"{pre}_dc_{nom}_combo"] = round(vals[k], 3), k
        else:
            f[f"{pre}_dc_{nom}"], f[f"{pre}_dc_{nom}_combo"] = None, ""
    f[f"{pre}_dc_presion_servicio"] = round(max((x for k, x in det.items() if k.endswith("SERV_I_DC_q")),
                                                default=float("nan")), 3)
    na_q = {k: x for k, x in na.items() if k.endswith("_DC_q")}
    na_d = {k: x for k, x in na.items() if k.endswith("_DC_desl")}   # 
    f[f"{pre}_portante_no_aplica_filas"] = "; ".join(f"{k} ({x['motivo']})" for k, x in sorted(na_q.items()))
    f[f"{pre}_portante_no_aplica_valor_max"] = round(max((x["valor"] for x in na_q.values()), default=float("nan")), 3)
    f[f"{pre}_desl_no_representativo_filas"] = "; ".join(sorted(na_d))
    f[f"{pre}_desl_no_representativo_valor_max"] = round(max((x["valor"] for x in na_d.values()), default=float("nan")), 3)
    for sec in ("pantalla", "talon", "punta"):
        e = (v.get("estructural") or {}).get(sec) or {}
        pv = float(e.get("phiVc", 0) or 0)
        f[f"{pre}_corte_{sec}"] = round(float(e["Vu"]) / pv, 3) if pv > 0 else None
        f[f"{pre}_acero_{sec}"] = f"{e.get('barra', '')}\"@{float(e.get('s', 0)) * 100:.0f}" if e else ""
    bd = v.get("betas_sismo_detalle") or {}
    for k, nom in (("sli", "desl"), ("ecc", "exc"), ("bea", "port"), ("ot", "volteo"), ("sys", "sistema")):
        b, nota = _fb(bd.get(k))
        f[f"{pre}_beta_{nom}"] = round(b, 3) if b is not None else None
        f[f"{pre}_beta_{nom}_nota"] = nota
    f[f"{pre}_beta_min"] = round(v["beta_min"], 3)
    f[f"{pre}_acero_kg"] = round(float((v.get("cantidades") or {}).get("acero_kg", float("nan"))), 1)
    f[f"{pre}_costo_directo_S_m"] = round(v["costo"], 2) if v.get("costo") is not None else None
    return f


def dc_det(caso):
    """D/C máxima determinista (sin Monte Carlo útil: 2 000 muestras, se descarta β)."""
    v = o.verificar_diseno(caso, n_mc_beta=2_000, calcular_beta_estatico=False)
    return round(v["dc_max"], 3), v["dc_max_etiqueta"]


def fila(puente, lado, mod, n_mc, sens=True):
    caso, fecha = caso_de(puente, lado, mod)
    cd = caso.a_dict()
    f = dict(puente=puente, estribo=lado, suelo_mtc=M.suelo_mtc(cd))
    vs = {}
    for pre, nrm in NORMAS:
        vs[pre] = o.verificar_diseno(caso.copiar(norma=nrm), n_mc_beta=n_mc, calcular_beta_estatico=False)
        f.update(bloque(vs[pre], pre))
    phis = {pre: (M.factores_resistencia(dict(cd, norma=n), False), M.factores_resistencia(dict(cd, norma=n), True))
            for pre, n in NORMAS}
    for pre, (r_, e_) in phis.items():
        f[f"{pre}_phi_tau_res"], f[f"{pre}_phi_b_res"] = r_["phi_tau"], r_["phi_b"]
        f[f"{pre}_phi_b_ee"] = e_["phi_b"]
    f["AASHTO_kh_kh0"] = cd["kh_fac"]
    f["MTC_kh_kh0"] = M.kh_fac_norma(dict(cd, norma="MTC2018"))
    if sens:
        mtc = caso.copiar(norma="MTC2018")
        orig = dict(M.PHI_MTC_EXT)
        try:
            M.PHI_MTC_EXT.update(phi_b=1.0)                     # Art. 2.8.0.4.3.3 literal
            f["MTC_sens_phib_ee_1.0_dc_max"], f["MTC_sens_phib_ee_1.0_gobierna"] = dc_det(mtc)
        finally:
            M.PHI_MTC_EXT.clear(); M.PHI_MTC_EXT.update(orig)
        # e literal en sismo y kh = 0.5 kh0: llaves del dict p que el motor lee (no son campos
        # del CasoDiseno), se pasan con el dict del caso
        f["MTC_sens_e_literal_dc_max"], f["MTC_sens_e_literal_gobierna"] = dc_det(dict(mtc.a_dict(), mtc_e_sismo="literal"))
        f["MTC_sens_kh_0.5_dc_max"], f["MTC_sens_kh_0.5_gobierna"] = dc_det(dict(mtc.a_dict(), kh_fac_mtc=0.5))
    d = vs["AASHTO"]["desplante"]
    f["desplante_margen_m"], f["desplante_cumple"] = round(d["margen"], 2), d["cumple"]
    g = vs["AASHTO"]["mejor_diseno"]
    f.update({k: g[k] for k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")})
    f["fecha_precios"] = fecha
    f.update(PDC=cd.get("PDC"), PDW=cd.get("PDW"), PLL=cd.get("PLL"), BR=cd.get("BR"),
             tipo_suelo=cd.get("tipo_suelo"), phif=cd.get("phif"), cf=cd.get("cf"), qadm=cd.get("qadm"),
             PGA=cd.get("PGA"), Fpga=cd.get("Fpga"))
    f["n_mc"] = n_mc
    return f


ETQ = {"RES_Ia": "Res Ia", "RES_Ib": "Res Ib", "EV_I_LL0": "EV I sin LL", "EV_I": "EV I", "SERV_I": "Serv I"}


def _gob(lab):
    """'con puente RES_Ia DC_desl' -> 'desl. Res Ia'; 'sin puente ...' -> '..., sin tablero'."""
    if not isinstance(lab, str) or not lab:
        return ""
    t = lab.replace("con puente ", "").replace("sin puente ", "")
    k, _, modo = t.rpartition(" ")
    nom = {"DC_desl": "deslizamiento", "DC_e": "excentricidad", "DC_q": "portante", "DC_interfaz": "interfaz"}.get(modo, modo)
    return f"{nom} {ETQ.get(k, k)}" + (", sin tablero" if lab.startswith("sin puente") else "")


def _x(v, nd=2):
    return "–" if v is None or (isinstance(v, float) and v != v) else f"{v:.{nd}f}".replace("-", "−")


def tabla_md(df):
    L = ["| Estribo | Suelo (MTC) | AASHTO 2020: cumple LRFD / con β | D/C máx (gobierna) | Desl. / Exc. / Port. | β desl. / exc. / port. "
         "| MTC 2018: cumple LRFD / con β | D/C máx (gobierna) | Desl. / Exc. / Port. | β desl. / exc. / port. | Corte máx AASHTO → MTC |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        def c(pre):
            return f"{'Sí' if r[f'{pre}_cumple_sin_beta'] else 'No'} / {'Sí' if r[f'{pre}_cumple'] else 'No'}"

        def dcs(pre):
            pt = r[f'{pre}_dc_portante']
            pt = "n/a" if (pt is None or pt != pt or pt == 0) else _x(pt)   # 0 = todas las filas "no aplica"
            return f"{_x(r[f'{pre}_dc_deslizamiento'])} / {_x(r[f'{pre}_dc_excentricidad'])} / {pt}"

        def bs(pre):
            return f"{_x(r[f'{pre}_beta_desl'])} / {_x(r[f'{pre}_beta_exc'])} / {_x(r[f'{pre}_beta_port'])}"

        def corte(pre):
            return max((r[f"{pre}_corte_{s}"] or 0) for s in ("pantalla", "talon", "punta"))
        L.append(f"| {r.puente} {r.estribo} | {r.suelo_mtc} | {c('AASHTO')} | {_x(r.AASHTO_dc_max)} ({_gob(r.AASHTO_gobierna)}) | "
                 f"{dcs('AASHTO')} | {bs('AASHTO')} | {c('MTC')} | **{_x(r.MTC_dc_max)}** ({_gob(r.MTC_gobierna)}) | "
                 f"{dcs('MTC')} | {bs('MTC')} | {_x(corte('AASHTO'))} → {_x(corte('MTC'))} |")
    return "\n".join(L)


def tabla_sens_md(df):
    L = ["| Estribo | MTC 2018 adoptado | φb = 1.0 en EE (Art. 2.8.0.4.3.3) | e sismo literal (\"tercio central\") | kh = 0.5·kh0 | AASHTO 2020 |",
         "|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        L.append(f"| {r.puente} {r.estribo} | {_x(r.MTC_dc_max)} | {_x(r['MTC_sens_phib_ee_1.0_dc_max'])} | "
                 f"{_x(r.MTC_sens_e_literal_dc_max)} | {_x(r['MTC_sens_kh_0.5_dc_max'])} | {_x(r.AASHTO_dc_max)} |")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-mc", type=int, default=1_000_000)
    ap.add_argument("--sin-sens", action="store_true")
    ap.add_argument("--salida", default=os.path.join(AQUI, "VERIFICACION_EXPEDIENTES_8_PUENTES.csv"))
    a = ap.parse_args()
    filas = []
    for p, l, mod in CASOS:
        r = fila(p, l, mod, a.n_mc, sens=not a.sin_sens)
        print(f"{p:11s} {l}  AASHTO: DCmax={r['AASHTO_dc_max']:.3f} [{r['AASHTO_gobierna']}] beta={r['AASHTO_beta_min']}  |  "
              f"MTC: DCmax={r['MTC_dc_max']:.3f} [{r['MTC_gobierna']}] beta={r['MTC_beta_min']}", flush=True)
        filas.append(r)
    df = pd.DataFrame(filas)
    df.to_csv(a.salida, index=False, encoding="utf-8-sig")
    md = os.path.splitext(a.salida)[0] + "_tabla_normas.md"
    with open(md, "w", encoding="utf-8") as f:
        f.write("## Tabla comparativa por norma (generada por verificacion_expedientes_8_puentes.py)\n\n")
        f.write(tabla_md(df) + "\n\n## Sensibilidad MTC 2018 (D/C máx determinista)\n\n" + tabla_sens_md(df) + "\n")
    print("escrito", a.salida, "y", md)


if __name__ == "__main__":
    main()

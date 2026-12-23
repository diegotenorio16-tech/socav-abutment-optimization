# -*- coding: utf-8 -*-
"""
resultados_estadisticos/costos_por_expediente.py

criterio adoptado: la GEOMETRÍA se queda como salió de la campaña (optimizada con el juego
único de precios de referencia, mediana por partida de los 8 expedientes), pero el COSTO de cada estribo se
reporta con los precios unitarios de SU PROPIO expediente. Las cantidades por metro siguen siendo el
resultado principal.

Este script NO vuelve a optimizar nada: toma las cantidades por metro que el motor guardó en cada corrida
(corridas.csv), en E1 (E1_expediente.csv) y en el expediente ajustado (ajustado.csv) y las valora con la
MISMA fórmula de backend/motor/diseno_estribo.costo():

  costo [S/ por m] = V_zap·PU_conc_zap + V_pant·PU_conc_pant + V_cicl·PU_ciclopeo + kg_acero·PU_acero
                     + A_enc_pant·PU_enc_pant + A_enc_zap·PU_enc_zap + V_exc·(PU_excav + PU_elimin)
                     + V_rel·PU_relleno
  (V_zap incluye el dentellón; kg_acero incluye el acero del dentellón; V_exc incluye su zanja;
   eliminación = volumen excavado)

Control: con PRECIOS_REFERENCIA la fórmula reproduce la columna `costo` de corridas.csv, E1 y ajustado.csv
(error relativo máximo ~1e-15; se verifica y se aborta si pasa de 1e-9).

Uso:  py -3.11 costos_por_expediente.py [carpeta]      (por defecto definitivo)
Salida: <carpeta>/tablas/costos_por_expediente/*.csv, *.tex y cifras_expediente.json
"""
import itertools
import json
import os
import sys

import numpy as np
import pandas as pd
import scipy.stats as st

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.argv, _args = sys.argv[:1], sys.argv[1:]
sys.path.insert(0, AQUI)
import estudio_estadistico as ee  # noqa: E402  (PU_EXPEDIENTES y PRECIOS_REFERENCIA, una sola fuente)

B = os.path.join(AQUI, _args[0] if _args else "definitivo")
O = os.path.join(B, "tablas_tesis", "costos_por_expediente")
os.makedirs(O, exist_ok=True)

sys.path.insert(0, os.path.dirname(AQUI))
from datos_externos import mapa_caso_puente  # noqa: E402  (tabla externa no publicada: SOCAV_DATOS_EXTERNOS)

MAPA_PUENTE = mapa_caso_puente()      # {caso: clave de puente}, en el orden de la campana
ORDEN = list(MAPA_PUENTE)
REF = ee.PRECIOS_REFERENCIA
E2V, E3V = "determinista", "beta3.0"
ALGS = ("GA", "GWO", "PSO")
GEO = ["B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent"]


def puente(c):
    return MAPA_PUENTE.get(c)


def lab(c):
    return f"{puente(c)}, {'der.' if c.endswith('DER') else 'izq.'}"


def fm(x, dec=0):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "--"
    return f"{x:,.{dec}f}".replace(",", "\\,")


def pct(x, dec=1):
    if x is None or not np.isfinite(x):
        return "--"
    return f"{'+' if x >= 0 else '$-$'}{abs(x):.{dec}f}\\,\\%"


def pv(p):
    if p is None or not np.isfinite(p):
        return "--"
    return "$<0.001$" if p < 0.001 else f"{p:.3f}"


def lineas(L):
    return "\n".join("\t\t\t" + x for x in L)


# ----------------------------------------------------------------- fórmula de costo (= diseno_estribo.costo)
def costo(df, P):
    g = lambda k: df[k].astype(float).fillna(0.0)  # noqa: E731
    return (g("concreto_zapata_m3") * P["conc_zap"] + g("concreto_pantalla_m3") * P["conc_pant"]
            + g("ciclopeo_m3") * P["ciclopeo"] + g("acero_kg") * P["acero"]
            + g("encofrado_pantalla_m2") * P["enc_pant"] + g("encofrado_zapata_m2") * P["enc_zap"]
            + g("excavacion_m3") * (P["excav"] + P["elimin"]) + g("relleno_m3") * P["relleno"])


def factores_sp(var):
    """Factores de la variante SP (los mismos de estudio_estadistico.variantes('SP'))."""
    import re
    fa = fc = fe = 1.0
    for nom, f in re.findall(r"(acero|concreto|excavacion|todos)_x([0-9.]+)", var):
        f = float(f)
        if nom in ("acero", "todos"):
            fa = f
        if nom in ("concreto", "todos"):
            fc = f
        if nom in ("excavacion", "todos"):
            fe = f
    return fa, fc, fe


def precios(c, esc="", var=""):
    """Precios del expediente del caso c (y, en SP, con el mismo factor que se aplicó a la referencia)."""
    P = dict(ee.PU_EXPEDIENTES[puente(c)])
    if esc == "SP":
        fa, fc, fe = factores_sp(var)
        P["acero"] *= fa
        for k in ("conc_zap", "conc_pant", "ciclopeo"):
            P[k] *= fc
        for k in ("excav", "elimin"):
            P[k] *= fe
    return P


def precios_ref(esc="", var=""):
    P = dict(REF)
    if esc == "SP":
        fa, fc, fe = factores_sp(var)
        P["acero"] *= fa
        for k in ("conc_zap", "conc_pant", "ciclopeo"):
            P[k] *= fc
        for k in ("excav", "elimin"):
            P[k] *= fe
    return P


def valorar(df, ref=False):
    out = pd.Series(np.nan, index=df.index)
    for (c, esc, var), g in df.groupby(["caso", "escenario", "variante"]):
        out.loc[g.index] = costo(g, precios_ref(esc, var) if ref else precios(c, esc, var))
    return out


# ----------------------------------------------------------------- datos
d = pd.read_csv(os.path.join(B, "corridas.csv"), usecols=lambda c: c != "historial")
d["cumple"] = d["cumple"].astype(str).str.lower().eq("true")
e1 = pd.read_csv(os.path.join(B, "E1_expediente.csv"))
ea = pd.read_csv(os.path.join(B, "ajustado.csv"))
e1["escenario"] = "E1"; e1["variante"] = ""
ea["escenario"] = "EA"; ea["variante"] = ea["criterio"]

# control de la fórmula: con precios de referencia debe dar la columna costo
ctrl = {}
for nom, t in (("corridas", d), ("E1", e1), ("ajustado", ea)):
    r = valorar(t, ref=True)
    err = float(((r - t.costo) / t.costo).abs().max())
    ctrl[nom] = dict(n=int(len(t)), error_relativo_max=err)
    if err > 1e-9:
        raise SystemExit(f"La fórmula NO reproduce el costo de {nom}: error relativo {err:.3e}")
d["costo_ref"] = d["costo"]
d["costo_exp"] = valorar(d)
e1["costo_ref"], e1["costo_exp"] = e1["costo"], valorar(e1)
ea["costo_ref"], ea["costo_exp"] = ea["costo"], valorar(ea)
pd.DataFrame([dict(tabla=k, **v) for k, v in ctrl.items()]).to_csv(os.path.join(O, "control_formula_costo.csv"), index=False)

f = d[d.cumple]
E1 = e1.set_index("caso")
A = ea.set_index(["caso", "criterio"])
cif = dict(control_formula=ctrl, precios_referencia=REF, precios_expediente=ee.PU_EXPEDIENTES)


def mejor(caso, esc, var, col="costo_ref"):
    g = f[(f.caso == caso) & (f.escenario == esc) & (f.variante == var)]
    return g.loc[g[col].idxmin()] if len(g) else None


# ----------------------------------------------------------------- comparativo por caso (referencia vs expediente)
rows = []
for c in ORDEN:
    r2, r3 = mejor(c, "E2", E2V), mejor(c, "E3", E3V)            # el MISMO diseño de las tablas principales
    r2x, r3x = mejor(c, "E2", E2V, "costo_exp"), mejor(c, "E3", E3V, "costo_exp")
    ad, ac = A.loc[(c, "determinista")], A.loc[(c, "confiabilidad")]
    fila = dict(caso=c, puente=puente(c), estribo=("derecho" if c.endswith("DER") else "izquierdo"),
                E1_ref=E1.loc[c, "costo_ref"], E1_exp=E1.loc[c, "costo_exp"], E1_cumple=bool(E1.loc[c, "cumple"]),
                EA_det_ref=ad.costo_ref, EA_det_exp=ad.costo_exp, EA_det_cumple=bool(ad.cumple),
                EA_conf_ref=ac.costo_ref, EA_conf_exp=ac.costo_exp, EA_conf_cumple=bool(ac.cumple),
                E2_ref=(r2.costo_ref if r2 is not None else np.nan), E2_exp=(r2.costo_exp if r2 is not None else np.nan), E2_alg=(r2.algoritmo if r2 is not None else ""), E2_semilla=(int(r2.semilla) if r2 is not None else np.nan),
                E3_ref=(r3.costo_ref if r3 is not None else np.nan), E3_exp=(r3.costo_exp if r3 is not None else np.nan),
                E3_alg=(r3.algoritmo if r3 is not None else ""), E3_semilla=(int(r3.semilla) if r3 is not None else np.nan),
                # control: ¿la corrida más barata con precios del expediente es otra?
                E2_exp_min_otra_corrida=(r2x.costo_exp if r2x is not None else np.nan),
                E2_misma_corrida=(bool(r2x.algoritmo == r2.algoritmo and r2x.semilla == r2.semilla) if r2 is not None else np.nan),
                E3_exp_min_otra_corrida=(r3x.costo_exp if r3x is not None else np.nan),
                E3_misma_corrida=(bool(r3x.algoritmo == r3.algoritmo and r3x.semilla == r3.semilla) if r3 is not None else np.nan))
    for k in ("E1", "EA_det", "EA_conf", "E2", "E3"):
        fila[f"{k}_exp_vs_ref_pct"] = (fila[f"{k}_exp"] / fila[f"{k}_ref"] - 1) * 100
    rows.append(fila)
C = pd.DataFrame(rows)
C.to_csv(os.path.join(O, "comparativo_referencia_vs_expediente.csv"), index=False, encoding="utf-8-sig")
cif["exp_vs_ref_pct"] = {k: dict(mediana=float(C[f"{k}_exp_vs_ref_pct"].median()), min=float(C[f"{k}_exp_vs_ref_pct"].min()),
                                 max=float(C[f"{k}_exp_vs_ref_pct"].max()))
                         for k in ("E1", "E2", "E3")}
cif["exp_vs_ref_por_puente_E1"] = {p: float(g.E1_exp_vs_ref_pct.mean()) for p, g in C.groupby("puente")}
cif["E2_corrida_distinta_con_precios_expediente"] = [c for c, m in zip(C.caso, C.E2_misma_corrida) if not m]
cif["E3_corrida_distinta_con_precios_expediente"] = [c for c, m in zip(C.caso, C.E3_misma_corrida) if m is False]
cif["max_ahorro_extra_si_se_reeligiera_corrida_pct"] = dict(
    E2=float(((C.E2_exp_min_otra_corrida / C.E2_exp - 1) * 100).min()),
    E3=float(((C.E3_exp_min_otra_corrida / C.E3_exp - 1) * 100).min()))

# ----------------------------------------------------------------- tablas comparativas .tex
L = []
for _, r in C.iterrows():
    e3r = fm(r.E3_ref) if np.isfinite(r.E3_ref) else "sin solución"
    e3x = fm(r.E3_exp) if np.isfinite(r.E3_exp) else "sin solución"
    L.append(f"{lab(r.caso)} & {fm(r.E1_ref)} & {fm(r.E1_exp)} & {fm(r.E2_ref)} & {fm(r.E2_exp)} & {e3r} & {e3x} & "
             f"{pct(r.E2_exp_vs_ref_pct)} \\\\")
tex_comp = lineas(L)

# ----------------------------------------------------------------- escenarios E1, E2, E3 con precios del expediente
T = pd.DataFrame(dict(caso=C.caso, E1=C.E1_exp, E2=C.E2_exp, E3=C.E3_exp, E2_alg=C.E2_alg, E3_alg=C.E3_alg,
                      E1_ref=C.E1_ref, E2_ref=C.E2_ref, E3_ref=C.E3_ref))
T["E2_E1_pct"] = (T.E2 / T.E1 - 1) * 100
T["E3_E2_pct"] = (T.E3 / T.E2 - 1) * 100
T["E3_E1_pct"] = (T.E3 / T.E1 - 1) * 100
T["E2_E1_pct_ref"] = (T.E2_ref / T.E1_ref - 1) * 100
T["E3_E2_pct_ref"] = (T.E3_ref / T.E2_ref - 1) * 100
T["E3_E1_pct_ref"] = (T.E3_ref / T.E1_ref - 1) * 100
T.to_csv(os.path.join(O, "escenarios_E1_E2_E3.csv"), index=False, encoding="utf-8-sig")
L = []
for _, r in T.iterrows():
    L.append(f"{lab(r.caso)} & {fm(r.E1)} & {fm(r.E2)} & {fm(r.E3) if np.isfinite(r.E3) else 'sin solución factible'} & "
             f"{pct(r.E2_E1_pct)} & {pct(r.E3_E2_pct) if np.isfinite(r.E3) else '--'} \\\\")
tex_esc = lineas(L)


def resumen_esc(T, suf=""):
    return dict(n_E3_factibles=int(T["E3" + suf].notna().sum()),
                E2_E1_mediana=float(T["E2_E1_pct" + suf].median()), E2_E1_min=float(T["E2_E1_pct" + suf].min()),
                E2_E1_max=float(T["E2_E1_pct" + suf].max()),
                E2_menor_que_E1=[c for c, a, b in zip(T.caso, T["E2" + suf], T["E1" + suf]) if a < b],
                E3_E2_mediana=float(T["E3_E2_pct" + suf].median()), E3_E2_min=float(T["E3_E2_pct" + suf].min()),
                E3_E2_max=float(T["E3_E2_pct" + suf].max()), E3_E1_mediana=float(T["E3_E1_pct" + suf].median()),
                E3_menor_que_E1=[c for c, a, b in zip(T.caso, T["E3" + suf], T["E1" + suf]) if a < b])


cif["escenarios_expediente"] = resumen_esc(T)
cif["escenarios_referencia"] = resumen_esc(T, "_ref")

# ----------------------------------------------------------------- expediente ajustado vs óptimo
L, rows_ea = [], []
for _, r in C.iterrows():
    rows_ea.append(dict(caso=r.caso, EA_det=r.EA_det_exp, EA_det_cumple=r.EA_det_cumple, EA_conf=r.EA_conf_exp,
                        EA_conf_cumple=r.EA_conf_cumple, E2=r.E2_exp, E3=r.E3_exp,
                        E2_vs_EAdet_pct=(r.E2_exp / r.EA_det_exp - 1) * 100 if r.EA_det_cumple else np.nan,
                        E3_vs_EAconf_pct=(r.E3_exp / r.EA_conf_exp - 1) * 100 if (r.EA_conf_cumple and np.isfinite(r.E3_exp)) else np.nan,
                        E2_vs_EAdet_pct_ref=(r.E2_ref / r.EA_det_ref - 1) * 100 if r.EA_det_cumple else np.nan,
                        E3_vs_EAconf_pct_ref=(r.E3_ref / r.EA_conf_ref - 1) * 100 if (r.EA_conf_cumple and np.isfinite(r.E3_ref)) else np.nan))
    s_d = fm(r.EA_det_exp) if r.EA_det_cumple else f"{fm(r.EA_det_exp)}$^{{\\ast}}$"
    s_c = fm(r.EA_conf_exp) if r.EA_conf_cumple else f"{fm(r.EA_conf_exp)}$^{{\\ast}}$"
    p2 = pct(rows_ea[-1]["E2_vs_EAdet_pct"]) if r.EA_det_cumple else "--"
    p3 = pct(rows_ea[-1]["E3_vs_EAconf_pct"]) if np.isfinite(rows_ea[-1]["E3_vs_EAconf_pct"]) else "--"
    L.append(f"{lab(r.caso)} & {s_d} & {fm(r.E2_exp)} & {p2} & {s_c} & "
             f"{fm(r.E3_exp) if np.isfinite(r.E3_exp) else 'sin solución'} & {p3} \\\\")
EAx = pd.DataFrame(rows_ea)
EAx.to_csv(os.path.join(O, "expediente_ajustado_vs_optimo.csv"), index=False, encoding="utf-8-sig")
tex_ea = lineas(L)
for suf, nom in (("", "ajustado_expediente"), ("_ref", "ajustado_referencia")):
    cif[nom] = dict(E2_vs_EAdet_mediana=float(EAx["E2_vs_EAdet_pct" + suf].median()),
                    E2_vs_EAdet_min=float(EAx["E2_vs_EAdet_pct" + suf].min()),
                    E2_vs_EAdet_max=float(EAx["E2_vs_EAdet_pct" + suf].max()),
                    E3_vs_EAconf_mediana=float(EAx["E3_vs_EAconf_pct" + suf].median()),
                    n_det=int(EAx["E2_vs_EAdet_pct" + suf].notna().sum()), n_conf=int(EAx["E3_vs_EAconf_pct" + suf].notna().sum()))

# ----------------------------------------------------------------- resumen por algoritmo (30 corridas)
rows = []
for (c, esc, var, alg), g in d[d.escenario.isin(["E2", "E3"])].groupby(["caso", "escenario", "variante", "algoritmo"]):
    x = g[g.cumple].costo_exp
    rows.append(dict(caso=c, escenario=esc, variante=var, algoritmo=alg, n=len(g), factibles=len(x),
                     pct_factibles=100 * len(x) / len(g), mejor=x.min(), peor=x.max(), media=x.mean(), mediana=x.median(),
                     desv_est=x.std(ddof=1), cv_pct=(100 * x.std(ddof=1) / x.mean() if len(x) > 1 else np.nan)))
RES = pd.DataFrame(rows)
RES.to_csv(os.path.join(O, "resumen_por_algoritmo.csv"), index=False, encoding="utf-8-sig")


def tabla30(esc, var, casos):
    L = []
    for c in casos:
        for alg in ALGS:
            r = RES[(RES.caso == c) & (RES.escenario == esc) & (RES.variante == var) & (RES.algoritmo == alg)].iloc[0]
            if r.factibles == 0:
                L.append(f"{lab(c)} & {alg} & -- & -- & -- & -- & -- & 0 \\\\")
            else:
                L.append(f"{lab(c)} & {alg} & {fm(r.mejor)} & {fm(r.media)} & {fm(r.mediana)} & {fm(r.peor)} & "
                         f"{fm(r.desv_est)} & {r.pct_factibles:.0f} \\\\")
    return lineas(L)


tex_e3a, tex_e3b = tabla30("E3", E3V, ORDEN[:7]), tabla30("E3", E3V, ORDEN[7:])
tex_e2a, tex_e2b = tabla30("E2", E2V, ORDEN[:7]), tabla30("E2", E2V, ORDEN[7:])


# ----------------------------------------------------------------- pruebas por estribo (misma lógica que estudio_estadistico)
def holm(ps):
    ps = np.asarray(ps, float)
    o = np.argsort(ps)
    m = len(ps)
    adj = np.empty(m)
    run = 0.0
    for i, j in enumerate(o):
        run = max(run, (m - i) * ps[j])
        adj[j] = min(run, 1.0)
    return adj


def pruebas_estribo(col):
    out = []
    for (c, esc, var), g in d[d.escenario.isin(["E2", "E3"])].groupby(["caso", "escenario", "variante"]):
        piv = g[g.cumple].pivot_table(index="semilla", columns="algoritmo", values=col).dropna()
        algs = sorted(g.algoritmo.unique())
        rec = dict(caso=c, escenario=esc, n_pareadas=len(piv))
        rec["friedman_p"] = float(st.friedmanchisquare(*[piv[a].values for a in algs]).pvalue) if len(piv) >= 5 else np.nan
        grupos = {a: g[(g.algoritmo == a) & g.cumple][col].values for a in algs}
        rec["kw_p"] = float(st.kruskal(*grupos.values()).pvalue) if all(len(v) >= 3 for v in grupos.values()) else np.nan
        wil, mw = [], []
        for x, y in itertools.combinations(algs, 2):
            if len(piv) >= 5:
                dd = piv[x] - piv[y]
                p = float(st.wilcoxon(piv[x], piv[y], zero_method="wilcox").pvalue) if (dd != 0).any() else 1.0
                wil.append((f"{x}-{y}", p, float(np.median(piv[x] - piv[y]))))
            if len(grupos[x]) >= 3 and len(grupos[y]) >= 3:
                p = float(st.mannwhitneyu(grupos[x], grupos[y], alternative="two-sided").pvalue)
                mw.append((f"{x}-{y}", p, ee.a12(grupos[x], grupos[y])))
        for nom, lst in (("wilcoxon", wil), ("mw", mw)):
            adj = holm([t[1] for t in lst]) if lst else []
            for t, pa in zip(lst, adj):
                rec[f"{nom}_{t[0]}_p_holm"] = float(pa)
                rec[f"{nom}_{t[0]}_{'dif_mediana' if nom == 'wilcoxon' else 'A12'}"] = t[2]
            rec[f"{nom}_sig"] = "; ".join(f"{t[0]} ({t[2]:.3f})" if nom == "mw" else t[0]
                                          for t, pa in zip(lst, adj) if pa < 0.05) or "ninguno"
        # Fisher: tasa de factibilidad, no depende de los precios
        fis = []
        for x, y in itertools.combinations(algs, 2):
            gx, gy = g[g.algoritmo == x], g[g.algoritmo == y]
            tab = [[int(gx.cumple.sum()), int((~gx.cumple).sum())], [int(gy.cumple.sum()), int((~gy.cumple).sum())]]
            fis.append((f"{x}-{y}", float(st.fisher_exact(tab)[1])))
        adj = holm([t[1] for t in fis])
        rec["fisher_sig"] = "; ".join(t[0] for t, pa in zip(fis, adj) if pa < 0.05) or "ninguno"
        med = g[g.cumple].groupby("algoritmo")[col].median()
        rec["menor_mediana"] = med.idxmin() if len(med) else ""
        out.append(rec)
    return pd.DataFrame(out)


PEx, PEr = pruebas_estribo("costo_exp"), pruebas_estribo("costo_ref")
cmp = PEr.merge(PEx, on=["caso", "escenario"], suffixes=("_ref", "_exp"))
cmp.to_csv(os.path.join(O, "pruebas_por_estribo_ref_vs_expediente.csv"), index=False, encoding="utf-8-sig")
cambios = []
for _, r in cmp.iterrows():
    for k in ("friedman_p", "kw_p"):
        a_, b_ = r[f"{k}_ref"], r[f"{k}_exp"]
        if np.isfinite(a_) and np.isfinite(b_) and ((a_ < 0.05) != (b_ < 0.05)):
            cambios.append(dict(caso=r.caso, escenario=r.escenario, prueba=k, p_ref=a_, p_exp=b_))
    for k in ("wilcoxon_sig", "mw_sig", "menor_mediana"):
        if str(r[f"{k}_ref"]).split(" (")[0] != str(r[f"{k}_exp"]).split(" (")[0] and k != "mw_sig":
            cambios.append(dict(caso=r.caso, escenario=r.escenario, prueba=k, p_ref=r[f"{k}_ref"], p_exp=r[f"{k}_exp"]))
    a_ = {s.split(" (")[0] for s in str(r["mw_sig_ref"]).split("; ")}
    b_ = {s.split(" (")[0] for s in str(r["mw_sig_exp"]).split("; ")}
    if a_ != b_:
        cambios.append(dict(caso=r.caso, escenario=r.escenario, prueba="mw_sig", p_ref=r["mw_sig_ref"], p_exp=r["mw_sig_exp"]))
CAM = pd.DataFrame(cambios)
CAM.to_csv(os.path.join(O, "cambios_de_conclusion_por_estribo.csv"), index=False, encoding="utf-8-sig")
cif["cambios_por_estribo"] = CAM.to_dict("records")


def tex_pruebas(esc):
    L = []
    g = PEx[PEx.escenario == esc].set_index("caso")
    for c in ORDEN:
        if c not in g.index or not np.isfinite(g.loc[c, "kw_p"]):
            L.append(f"{lab(c)} & -- & -- & sin corridas factibles & -- \\\\")
            continue
        r = g.loc[c]
        mw = r.mw_sig if r.mw_sig == "ninguno" else "; ".join(s.replace("-", "-") for s in r.mw_sig.split("; "))
        L.append(f"{lab(c)} & {pv(r.kw_p)} & {pv(r.friedman_p)} & {mw} & {r.fisher_sig} \\\\")
    g.reset_index().to_csv(os.path.join(O, f"pruebas_por_estribo_{esc}.csv"), index=False, encoding="utf-8-sig")
    return lineas(L)


tex_pe2, tex_pe3 = tex_pruebas("E2"), tex_pruebas("E3")


# ----------------------------------------------------------------- Friedman y Wilcoxon-Holm ENTRE estribos (bloque = estribo)
def entre_estribos(esc, var, col):
    M = pd.DataFrame({a: f[(f.escenario == esc) & (f.variante == var) & (f.algoritmo == a)].groupby("caso")[col].median()
                      for a in ALGS}).dropna()
    chi, p = st.friedmanchisquare(M.GA, M.GWO, M.PSO)
    out = dict(esc=esc, n_bloques=int(len(M)), chi2=float(chi), p=float(p), rango_medio=M.rank(axis=1).mean().to_dict(),
               excluidos=[c for c in ORDEN if c not in M.index])
    pares = []
    for x, y in itertools.combinations(ALGS, 2):
        w = st.wilcoxon(M[x], M[y])
        pares.append(dict(par=f"{x} vs {y}", W=float(w.statistic), p=float(w.pvalue),
                          r=float(1 - 4 * w.statistic / (len(M) * (len(M) + 1))),
                          dif_mediana_pct=float(((M[x] / M[y] - 1) * 100).median())))
    for q, ad in zip(pares, holm([q["p"] for q in pares])):
        q["p_holm"], q["significativo"] = float(ad), bool(ad < 0.05)
    out["pares"] = pares
    return out


EEx = {esc: entre_estribos(esc, var, "costo_exp") for esc, var in (("E2", E2V), ("E3", E3V))}
EEr = {esc: entre_estribos(esc, var, "costo_ref") for esc, var in (("E2", E2V), ("E3", E3V))}
cif["entre_estribos_expediente"], cif["entre_estribos_referencia"] = EEx, EEr
rows = []
for nom, EE_ in (("expediente", EEx), ("referencia", EEr)):
    for esc, o in EE_.items():
        for q in o["pares"]:
            rows.append(dict(precios=nom, escenario=esc, n_estribos=o["n_bloques"], friedman_chi2=o["chi2"], friedman_p=o["p"],
                             rango_medio=json.dumps({k: round(v, 3) for k, v in o["rango_medio"].items()}), **q))
pd.DataFrame(rows).to_csv(os.path.join(O, "friedman_wilcoxon_holm_entre_estribos.csv"), index=False, encoding="utf-8-sig")
L = []
for esc, o in EEx.items():
    for i, q in enumerate(o["pares"]):
        L.append(f"{esc if i == 0 else ''} & {o['n_bloques'] if i == 0 else ''} & "
                 f"{(fm(o['chi2'], 2) + ' (' + pv(o['p']) + ')') if i == 0 else ''} & {q['par']} & {fm(q['W'], 0)} & "
                 f"{pv(q['p'])} & {pv(q['p_holm'])} & {q['r']:.2f} & {pct(q['dif_mediana_pct'])} \\\\")
tex_ee = lineas(L)

# ganadores por mediana y por mejor corrida
for nom, col in (("expediente", "costo_exp"), ("referencia", "costo_ref")):
    gan, cnt, bm = {}, {}, {}
    for esc, var in (("E2", E2V), ("E3", E3V)):
        gm = f[(f.escenario == esc) & (f.variante == var)].groupby(["caso", "algoritmo"])[col].median().unstack()
        gan[esc] = {c: (gm.loc[c].idxmin() if c in gm.index and gm.loc[c].notna().any() else None) for c in ORDEN}
        cnt[esc] = pd.Series([v for v in gan[esc].values() if v]).value_counts().to_dict()
        gb = f[(f.escenario == esc) & (f.variante == var)].groupby(["caso", "algoritmo"])[col].min().unstack().dropna(how="all")
        bm[esc] = {a: int((gb.idxmin(axis=1) == a).sum()) for a in ALGS}
    cif[f"ganador_mediana_{nom}"], cif[f"ganador_conteo_{nom}"], cif[f"ganador_mejor_corrida_{nom}"] = gan, cnt, bm

# ----------------------------------------------------------------- "ocho" (E3/E1 con precios del expediente)
gan3 = cif["ganador_mediana_expediente"]["E3"]
L = []
for _, r in T.iterrows():
    e = E1.loc[r.caso]
    L.append(f"{puente(r.caso)} & {'Derecho' if r.caso.endswith('DER') else 'Izquierdo'} & {fm(e.dc_max, 2)} & "
             f"{fm(e.beta_min, 2)} & {pct(r.E3_E1_pct) if np.isfinite(r.E3) else '--'} & {gan3[r.caso] or '--'} \\\\")
tex_ocho = lineas(L)

# ----------------------------------------------------------------- curva costo-beta (CB)
cb = f[f.escenario == "CB"].copy()
cb["beta"] = cb.variante.str.replace("beta", "").astype(float)
curva = cb.groupby(["caso", "beta"]).agg(mediana_exp=("costo_exp", "median"), mediana_ref=("costo_ref", "median"),
                                         n=("costo_exp", "count")).reset_index()
curva.to_csv(os.path.join(O, "curva_costo_beta_mediana.csv"), index=False, encoding="utf-8-sig")
CB = curva.pivot(index="caso", columns="beta", values="mediana_exp").reindex(ORDEN)
CBr = curva.pivot(index="caso", columns="beta", values="mediana_ref").reindex(ORDEN)
L = []
for c in ORDEN:
    cells = [fm(CB.loc[c, b]) if (b in CB.columns and c in CB.index and np.isfinite(CB.loc[c, b])) else "sin factible" for b in (2.0, 2.5, 3.0, 3.5)]
    _b2 = CB.loc[c, 2.0] if 2.0 in CB.columns else np.nan
    _b3 = CB.loc[c, 3.0] if 3.0 in CB.columns else np.nan
    inc = pct((_b3 / _b2 - 1) * 100) if np.isfinite(_b2) and np.isfinite(_b3) else "--"
    L.append(f"{lab(c)} & " + " & ".join(cells) + f" & {inc} \\\\")
tex_cb = lineas(L)
for nom, X in (("expediente", CB), ("referencia", CBr)):
    ok = X.reindex(columns=[2.0, 3.0]).dropna()
    v = (ok[3.0] / ok[2.0] - 1) * 100
    cif[f"curva_beta_{nom}"] = dict(inc_2_a_3_mediana=float(v.median()) if len(v) else None,
                                    inc_2_a_3_min=float(v.min()) if len(v) else None,
                                    inc_2_a_3_max=float(v.max()) if len(v) else None, n=int(len(ok)))

# ----------------------------------------------------------------- sensibilidad (SP con precios del expediente × factor; SX)
base = f[(f.escenario == "E3") & (f.variante == E3V) & (f.algoritmo == "GWO")]


def sens(esc, col):
    out = []
    for (c, v), g in f[(f.escenario == esc) & (f.algoritmo == "GWO")].groupby(["caso", "variante"]):
        m = g.merge(base[base.caso == c], on=["caso", "algoritmo", "semilla"], suffixes=("", "_b"))
        if not len(m):
            continue
        igual = np.all([np.isclose(m[k].astype(float), m[k + "_b"].astype(float)) for k in GEO], axis=0)
        tot_ = d[(d.escenario == esc) & (d.caso == c) & (d.variante == v)]
        out.append(dict(caso=c, variante=v, n_pares=len(m), dif_costo_pct=float(((m[col] - m[col + "_b"]) / m[col + "_b"] * 100).median()),
                        misma_geometria=float(igual.mean()), factibles_pct=float(tot_.cumple.mean() * 100), n_corridas=len(tot_)))
    return pd.DataFrame(out, columns=["caso", "variante", "n_pares", "dif_costo_pct", "misma_geometria", "factibles_pct",
                                      "n_corridas"])


NOMVAR = {"concreto_x0.8": "Concreto $-20$\\,\\%", "concreto_x1.2": "Concreto $+20$\\,\\%", "acero_x0.8": "Acero $-20$\\,\\%",
          "acero_x1.2": "Acero $+20$\\,\\%", "excavacion_x0.8": "Excavación y eliminación $-20$\\,\\%",
          "excavacion_x1.2": "Excavación y eliminación $+20$\\,\\%", "todos_x0.8": "Todos los precios $-20$\\,\\%",
          "todos_x1.2": "Todos los precios $+20$\\,\\%", "concreto_x0.8_acero_x1.2": "Concreto $-20$\\,\\% y acero $+20$\\,\\%",
          "concreto_x1.2_acero_x0.8": "Concreto $+20$\\,\\% y acero $-20$\\,\\%",
          "phi_relleno+2": "$\\phi$ del relleno $+2^\\circ$", "phi_relleno-2": "$\\phi$ del relleno $-2^\\circ$",
          "phif_x0.9": "$\\phi$ de la fundación $-10$\\,\\%", "phif_x1.1": "$\\phi$ de la fundación $+10$\\,\\%",
          "qadm_x0.8": "$q_{\\text{adm}}$ $-20$\\,\\%", "qadm_x1.2": "$q_{\\text{adm}}$ $+20$\\,\\%", "PGA_x0.8": "PGA $-20$\\,\\%",
          "PGA_x1.2": "PGA $+20$\\,\\%", "socav_x0.8": "Socavación $-20$\\,\\%", "socav_x1.2": "Socavación $+20$\\,\\%",
          "no_drenado_phi0": "Suelo no drenado ($\\phi = 0$)"}
ORD_SP = ["concreto_x0.8", "concreto_x1.2", "acero_x0.8", "acero_x1.2", "excavacion_x0.8", "excavacion_x1.2", "todos_x0.8",
          "todos_x1.2", "concreto_x0.8_acero_x1.2", "concreto_x1.2_acero_x0.8"]
ORD_SX = ["phi_relleno-2", "phi_relleno+2", "phif_x0.9", "phif_x1.1", "qadm_x0.8", "qadm_x1.2", "PGA_x0.8", "PGA_x1.2",
          "socav_x0.8", "socav_x1.2", "no_drenado_phi0"]
fp = d[d.escenario == "SP"].groupby("variante").cumple.mean() * 100
fx = d[d.escenario == "SX"].groupby("variante").cumple.mean() * 100


def tabla_sens(df, orden, fac):
    L, rec = [], []
    for v in orden:
        g = df[df.variante == v]
        if not len(g):
            L.append(f"{NOMVAR[v]} & -- & -- & -- & {fac.get(v, np.nan):.0f} \\\\")
            continue
        L.append(f"{NOMVAR[v]} & {pct(g.dif_costo_pct.median())} & {pct(g.dif_costo_pct.min())} a {pct(g.dif_costo_pct.max())} & "
                 f"{g.misma_geometria.mean() * 100:.0f} & {fac.get(v, np.nan):.0f} \\\\")
        rec.append(dict(variante=v, n_estribos=int(len(g)), mediana=float(g.dif_costo_pct.median()), min=float(g.dif_costo_pct.min()),
                        max=float(g.dif_costo_pct.max()), misma_geom=float(g.misma_geometria.mean() * 100), fact=float(fac.get(v, np.nan))))
    return lineas(L), pd.DataFrame(rec)


spx, sxx = sens("SP", "costo_exp"), sens("SX", "costo_exp")
spr, sxr = sens("SP", "costo_ref"), sens("SX", "costo_ref")
spx.merge(spr[["caso", "variante", "dif_costo_pct"]], on=["caso", "variante"], suffixes=("_exp", "_ref")).to_csv(
    os.path.join(O, "sensibilidad_precios_por_caso.csv"), index=False, encoding="utf-8-sig")
sxx.merge(sxr[["caso", "variante", "dif_costo_pct"]], on=["caso", "variante"], suffixes=("_exp", "_ref")).to_csv(
    os.path.join(O, "sensibilidad_datos_por_caso.csv"), index=False, encoding="utf-8-sig")
tex_sp, rsp = tabla_sens(spx, ORD_SP, fp)
tex_sx, rsx = tabla_sens(sxx, ORD_SX, fx)
_, rspr = tabla_sens(spr, ORD_SP, fp)
_, rsxr = tabla_sens(sxr, ORD_SX, fx)
cif["sens_precios_expediente"], cif["sens_precios_referencia"] = rsp.round(2).to_dict("records"), rspr.round(2).to_dict("records")
cif["sens_datos_expediente"], cif["sens_datos_referencia"] = rsx.round(2).to_dict("records"), rsxr.round(2).to_dict("records")

# ----------------------------------------------------------------- escribir
TEX = dict(comparativo=tex_comp, escenarios=tex_esc, ajustado=tex_ea, e3a=tex_e3a, e3b=tex_e3b, e2a=tex_e2a, e2b=tex_e2b,
           pruebas_e3=tex_pe3, pruebas_e2=tex_pe2, entre_estribos=tex_ee, ocho=tex_ocho, curva_beta=tex_cb,
           sens_precios=tex_sp, sens_datos=tex_sx)
for nom, tx in TEX.items():
    with open(os.path.join(O, f"{nom}.tex"), "w", encoding="utf-8") as fh:
        fh.write(tx.replace("--", "n.\\,a.") + "\n")        # el articulo no usa "--"
with open(os.path.join(O, "cifras_expediente.json"), "w", encoding="utf-8") as fh:
    json.dump(cif, fh, ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: cif[k] for k in ("control_formula", "exp_vs_ref_pct", "escenarios_expediente", "escenarios_referencia",
                                      "ajustado_expediente", "ajustado_referencia", "ganador_conteo_expediente",
                                      "ganador_conteo_referencia", "ganador_mejor_corrida_expediente",
                                      "ganador_mejor_corrida_referencia", "curva_beta_expediente", "curva_beta_referencia",
                                      "E2_corrida_distinta_con_precios_expediente", "E3_corrida_distinta_con_precios_expediente",
                                      "max_ahorro_extra_si_se_reeligiera_corrida_pct", "cambios_por_estribo")},
                 ensure_ascii=False, indent=1, default=str))
for nom, EE_ in (("EXPEDIENTE", EEx), ("REFERENCIA", EEr)):
    for esc, o in EE_.items():
        print(nom, esc, "Friedman", round(o["chi2"], 3), f"p={o['p']:.4g}", o["rango_medio"],
              [(q["par"], round(q["p_holm"], 4), q["significativo"], round(q["dif_mediana_pct"], 2)) for q in o["pares"]])

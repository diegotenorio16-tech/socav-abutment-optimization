# -*- coding: utf-8 -*-
"""Tarea adicional 1. Variante con dentellon (E2/E3, 90 corridas por estribo) frente a sin dentellon (SD, 30 corridas).
Se recalcula con (a) las mismas semillas 1000-1009 por algoritmo (30 corridas) y (b) 2000 remuestreos de 30 de las 90.
Entrada: corridas.csv (solo lectura). Costos a precios de referencia, mejor corrida factible por estribo, como el articulo (L1483-1495). Sin correr nada nuevo."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
d = pd.read_csv(CAMP / "corridas.csv", usecols=lambda c: c != "historial")
pares = {"determinista": (("E2", "determinista"), ("SD", "determinista_sin_dentellon")),
         "beta>=3,0": (("E3", "beta3.0"), ("SD", "beta3.0_sin_dentellon"))}
casos = sorted(d.caso.unique())
rng = np.random.default_rng(SEED)

def resumen(con, sin):
    """con, sin: dataframes de corridas. Devuelve tasa fact., n estribos con >=1 factible, incremento mediano SD vs con."""
    out = {}
    out["tasa_fact_con"] = con.cumple.mean() * 100; out["tasa_fact_sin"] = sin.cumple.mean() * 100
    bc = con[con.cumple].groupby("caso").costo.min(); bs = sin[sin.cumple].groupby("caso").costo.min()
    out["estribos_fact_con"] = len(bc); out["estribos_fact_sin"] = len(bs)
    both = bc.index.intersection(bs.index)
    inc = (bs[both] / bc[both] - 1) * 100
    out["n_comparables"] = len(both); out["incremento_mediano_pct"] = inc.median() if len(inc) else np.nan
    out["incremento_min"] = inc.min() if len(inc) else np.nan; out["incremento_max"] = inc.max() if len(inc) else np.nan
    out["costo_mediano_mejor_con"] = bc[both].median() if len(both) else np.nan
    return out

filas = []; remu = []
for nom, ((e, v), (e2, v2)) in pares.items():
    con = d[(d.escenario == e) & (d.variante == v)]; sin = d[(d.escenario == e2) & (d.variante == v2)]
    # (0) cifras actuales del articulo: 90 vs 30
    r = resumen(con, sin); r.update(criterio=nom, version="Articulo: 90 corridas con dentellon vs 30 sin"); filas.append(r)
    # (a) mismas semillas 1000-1009 por algoritmo
    sem = sorted(sin.semilla.unique()); con_a = con[con.semilla.isin(sem)]
    assert con_a.groupby(["caso", "algoritmo"]).size().unique().tolist() == [10]
    r = resumen(con_a, sin); r.update(criterio=nom, version="Mismas semillas 1000-1009 (30 corridas con dentellon)"); filas.append(r)
    # (b) 2000 remuestreos de 30 de 90 por estribo
    idx = {c: con[con.caso == c].index.values for c in casos}
    acc = []
    for _ in range(2000):
        sel = np.concatenate([rng.choice(ix, 30, replace=False) for ix in idx.values()])
        acc.append(resumen(con.loc[sel], sin))
    A = pd.DataFrame(acc)
    for k in ["tasa_fact_con", "estribos_fact_con", "n_comparables", "incremento_mediano_pct", "costo_mediano_mejor_con"]:
        remu.append(dict(criterio=nom, medida=k, media=A[k].mean(), mediana=A[k].median(), p2_5=A[k].quantile(.025), p97_5=A[k].quantile(.975)))
    r = {k: A[k].median() for k in A.columns}; r.update(criterio=nom, version="Mediana de 2000 remuestreos de 30 de las 90"); filas.append(r)
T = pd.DataFrame(filas)[["criterio", "version", "tasa_fact_con", "tasa_fact_sin", "estribos_fact_con", "estribos_fact_sin", "n_comparables",
                          "incremento_mediano_pct", "incremento_min", "incremento_max", "costo_mediano_mejor_con"]]
guardar(T, "X1_dentellon_con_vs_sin.csv"); guardar(pd.DataFrame(remu), "X1_dentellon_remuestreo_30de90.csv")
print(T.round(2).to_string()); print(pd.DataFrame(remu).round(2).to_string())

# tasa de factibilidad por estribo y algoritmo (con 30 vs sin), para ver donde cambia
fe = []
for nom, ((e, v), (e2, v2)) in pares.items():
    con = d[(d.escenario == e) & (d.variante == v) & d.semilla.isin(range(1000, 1010))]; sin = d[(d.escenario == e2) & (d.variante == v2)]
    a = con.groupby("caso").cumple.mean() * 100; b = sin.groupby("caso").cumple.mean() * 100
    fe.append(pd.DataFrame({"criterio": nom, "pct_fact_con_mismas_semillas": a, "pct_fact_sin": b}).reset_index())
guardar(pd.concat(fe), "X1_factibilidad_por_estribo.csv")

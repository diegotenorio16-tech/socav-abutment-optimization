# -*- coding: utf-8 -*-
"""
comparacion_estadistica.py - Comparación de GA, PSO y GWO del artículo. SOLO LEE archivos de corridas; no usa el motor.

  * Wilcoxon de rangos con signo pareado (unidad = estribo; mediana de las semillas) y Holm con una familia de 6
    (3 pares x 2 escenarios). Vargha-Delaney orientada a costo: P(A cuesta menos que B) + 0,5 P(empate).
  * Poblaciones 40 y 90 por separado y después entre sí. Búsqueda aleatoria frente al mejor metaheurístico.
  * Acepta la salida de lanzador.py (columnas caso, costo, cfg_json) o los CSV anonimizados del material suplementario
    (columnas estribo, costo_relativo, poblacion). Con costos relativos las diferencias de mediana se conservan; los
    valores p de Wilcoxon NO, porque dependen de la escala de cada estribo.
  * Conjuntos de estribos por código (P1-der ... P8-izq): con otros nombres de caso todos los conjuntos coinciden.

  python comparacion_estadistica.py --corridas POB40.csv POB90.csv [--aleatoria RS.csv] --salida CARPETA
"""
import os, json, argparse, itertools
import numpy as np
import pandas as pd
from scipy import stats

ALG = ["GA", "PSO", "GWO"]
PARES = list(itertools.combinations(ALG, 2))
FAMILIA_HOLM = 6
GEMELOS = ["P7-der", "P2-izq"]                       # fuera del conjunto principal (estribos gemelos de otro)
AJUSTE = ["P2-izq", "P8-der"]                        # casos del reajuste que están entre los 14
PARES_DE_AJUSTE = ["P7-der", "P2-der", "P8-izq"]     # comparten altura y suelo, o altura, con un caso de ajuste
CONJUNTOS = {"principal12": GEMELOS, "todos14": [], "principal_sin_ajuste11": GEMELOS + ["P8-der"],
             "todos_sin_ajuste12": AJUSTE, "sin_ajuste_ni_pares9": sorted(set(AJUSTE + PARES_DE_AJUSTE))}


def cargar(rutas):
    """Une los CSV de corridas y los lleva a las columnas caso, escenario, algoritmo, semilla, pop, c, factible_final."""
    T = []
    for r in rutas:
        D = pd.read_csv(r, encoding="utf-8-sig")
        if "sin_dentellon" in D.columns:
            D = D[D.sin_dentellon == 0].copy()
        if "estribo" in D.columns:
            D = D.rename(columns={"estribo": "caso"})
        D["c"] = D["costo_relativo" if "costo_relativo" in D.columns else "costo"].where(D["factible_final"] == 1)
        D["pop"] = D["poblacion"] if "poblacion" in D.columns else D["cfg_json"].map(lambda s: int(json.loads(s)["pop"]))
        T.append(D)
    return pd.concat(T, ignore_index=True)


def holm(p, m=FAMILIA_HOLM):
    """Holm-Bonferroni con familia de m comparaciones (por omisión 6). Si hay menos p-valores que m, el factor sigue siendo (m - rango)."""
    p = np.asarray(p, float)
    o = np.argsort(p)
    r = np.empty(len(p))    # longitud = n de p-valores recibidos, no m
    prev = 0.0
    for k, i in enumerate(o):
        prev = max(prev, min(1.0, (m - k) * p[i]))
        r[i] = prev
    return r


def wilcoxon_p(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if np.all(x - y == 0):
        return 1.0
    return float(stats.wilcoxon(x, y, method="auto").pvalue)


def a_barato(x, y):
    """Vargha-Delaney orientado a costo: P(X < Y) + 0,5 P(X = Y) con todas las parejas (x_i, y_j)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    x, y = x[~np.isnan(x)], y[~np.isnan(y)]
    if len(x) == 0 or len(y) == 0:
        return float("nan")
    return float(((x[:, None] < y[None, :]).sum() + 0.5 * (x[:, None] == y[None, :]).sum()) / (len(x) * len(y)))


def medianas(D, esc, excluir):
    """Tabla estribo x algoritmo con la mediana de las semillas factibles; estribos con algún dato ausente se descartan."""
    d = D[(D.escenario == esc) & (~D.caso.isin(excluir))]
    m = d.groupby(["caso", "algoritmo"]).c.median().unstack()
    return m[[a for a in ALG if a in m.columns]].dropna()


def normalizados(D, esc, excluir):
    """Costo por corrida dividido por la mediana (de todas las corridas factibles de los tres algoritmos) de su estribo-escenario."""
    d = D[(D.escenario == esc) & (~D.caso.isin(excluir))].copy()
    med = d.groupby("caso").c.median().rename("med")
    d = d.join(med, on="caso")
    d["cn"] = d.c / d.med
    return d


def fuera_del_par(D, esc, excluir, conservados):
    """Estribos presentes en los datos del escenario que NO entran en la comparación, con el motivo."""
    todos = sorted(D[D.escenario == esc].caso.unique())
    por_conjunto = [c for c in todos if c in set(excluir)]
    sin_dato = [c for c in todos if c not in set(excluir) and c not in set(conservados)]
    return por_conjunto, sin_dato


def comparar_algoritmos(D, pop, nombre_conjunto, excluir):
    filas = []
    for esc in ("E2", "E3"):
        m = medianas(D, esc, excluir)
        _pc, _sd = fuera_del_par(D, esc, excluir, m.index)
        N = normalizados(D, esc, excluir)
        for x, y in PARES:
            if x not in m.columns or y not in m.columns or len(m) < 5:
                continue
            casos = m.index
            print(f"[fuera del par] pop={pop} {nombre_conjunto} {esc} {x}-{y}: n={len(m)}; "
                  f"excluidos por el conjunto: {_pc or 'ninguno'}; sin mediana factible en algún algoritmo: {_sd or 'ninguno'}")
            Nx = N[(N.algoritmo == x) & N.caso.isin(casos)].cn.values
            Ny = N[(N.algoritmo == y) & N.caso.isin(casos)].cn.values
            por_est = []
            for cs in casos:
                ax = N[(N.algoritmo == x) & (N.caso == cs)].cn.values
                ay = N[(N.algoritmo == y) & (N.caso == cs)].cn.values
                por_est.append(a_barato(ax, ay))
            agrup = a_barato(Nx, Ny)
            filas.append(dict(
                poblacion=pop, conjunto=nombre_conjunto, escenario=esc, A=x, B=y, n_estribos=len(m),
                dif_mediana_cocientes_pct=100 * float((m[x] / m[y] - 1).median()),
                estribos_donde_A_mas_barato=int((m[x] < m[y]).sum()), estribos_empate=int((m[x] == m[y]).sum()),
                p_wilcoxon=wilcoxon_p(m[x], m[y]),
                VD_A_barato_agrupado=agrup,
                VD_por_estribo_mediana=float(np.nanmedian(por_est)), VD_por_estribo_min=float(np.nanmin(por_est)),
                VD_por_estribo_max=float(np.nanmax(por_est)), n_corridas_A=int(len(Nx[~np.isnan(Nx)])), n_corridas_B=int(len(Ny[~np.isnan(Ny)]))))
    T = pd.DataFrame(filas)
    if len(T):
        T["p_holm6"] = holm(T.p_wilcoxon.values)
        T["significativo_0.05_holm6"] = T.p_holm6 < 0.05
    return T


def comparar_poblaciones(D, nombre_conjunto, excluir):
    pops = sorted(D["pop"].unique())
    if len(pops) < 2:
        return pd.DataFrame()
    p0, p1 = pops[0], pops[1]
    filas = []
    for esc in ("E2", "E3"):
        a, b = D[D["pop"] == p0], D[D["pop"] == p1]
        ma, mb = medianas(a, esc, excluir), medianas(b, esc, excluir)
        Na, Nb = normalizados(D, esc, excluir), None
        for alg in ALG:
            comunes = ma.index.intersection(mb.index)
            if len(comunes) < 5:
                continue
            _pc = [c for c in sorted(D.caso.unique()) if c in set(excluir)]
            _sd = [c for c in sorted(D[D.escenario == esc].caso.unique()) if c not in set(excluir) and c not in set(comunes)]
            print(f"[fuera del par] {nombre_conjunto} {esc} {alg} pop{p0}-pop{p1}: n={len(comunes)}; "
                  f"excluidos por el conjunto: {_pc or 'ninguno'}; sin dato en alguna población: {_sd or 'ninguno'}")
            xa, xb = ma.loc[comunes, alg], mb.loc[comunes, alg]
            ca = Na[(Na["pop"] == p0) & (Na.algoritmo == alg) & Na.caso.isin(comunes)].cn.values
            cb = Na[(Na["pop"] == p1) & (Na.algoritmo == alg) & Na.caso.isin(comunes)].cn.values
            vd = a_barato(ca, cb)
            filas.append(dict(conjunto=nombre_conjunto, escenario=esc, algoritmo=alg, pop_A=p0, pop_B=p1, n_estribos=len(comunes),
                              dif_mediana_cocientes_pct_B_vs_A=100 * float((xb / xa - 1).median()), p_wilcoxon=wilcoxon_p(xa, xb),
                              VD_pop_A_mas_barato=vd))
    T = pd.DataFrame(filas)
    if len(T):
        T["p_holm6"] = holm(T.p_wilcoxon.values)
    return T


def aleatoria_frente_a_mejor(D, RS, excluir):
    """Costo mediano de la búsqueda aleatoria entre el menor costo mediano de los tres algoritmos, por estribo y escenario."""
    filas = []
    for pop in sorted(D["pop"].unique()):
        d, r = D[(D["pop"] == pop) & ~D.caso.isin(excluir)], RS[~RS.caso.isin(excluir)]
        med = d.groupby(["caso", "escenario", "algoritmo"]).c.median().groupby(["caso", "escenario"]).min()
        q = (r.groupby(["caso", "escenario"]).c.median() / med).dropna()
        filas.append(dict(poblacion=pop, celdas=len(q), exceso_mediano_pct=100 * (q.median() - 1),
                          exceso_min_pct=100 * (q.min() - 1), exceso_max_pct=100 * (q.max() - 1), celdas_donde_gana=int((q < 1).sum())))
    return pd.DataFrame(filas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corridas", nargs="+", required=True)
    ap.add_argument("--aleatoria")
    ap.add_argument("--salida", required=True)
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    D = cargar(a.corridas)
    A = [comparar_algoritmos(D[D["pop"] == p], p, n, e) for n, e in CONJUNTOS.items() for p in sorted(D["pop"].unique())]
    P = [comparar_poblaciones(D, n, CONJUNTOS[n]) for n in ("principal12", "todos14")]
    tablas = {"algoritmos_wilcoxon_holm_VD": A, "poblacion_40_vs_90": P}
    if a.aleatoria:
        tablas["aleatoria_frente_a_mejor"] = [aleatoria_frente_a_mejor(D, cargar([a.aleatoria]), GEMELOS)]
    for nombre, lst in tablas.items():
        lst = [t for t in lst if len(t)]
        if not lst:
            print(nombre + ": sin datos suficientes (se piden al menos 5 estribos por comparación)")
            continue
        T = pd.concat(lst)
        T.to_csv(os.path.join(a.salida, nombre + ".csv"), index=False, encoding="utf-8-sig")
        print("\n" + nombre + ":\n" + T.round(4).to_string(index=False))


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""Tarea adicional 2. Familias de pruebas, correccion Holm / Benjamini-Hochberg donde falta, potencia y efecto minimo detectable.
Entradas: pruebas.csv (corridas ya guardadas) y diferencias por bloque de J/I (CSV de salidas). Simulacion de Wilcoxon exacto: sin entrenar ni optimizar."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
plt = estilo()
pr = pd.read_csv(CAMP / "pruebas.csv")
pr["tipo"] = pr.prueba.str.split(",").str[0].str.replace(r"\s*\(.*\)", "", regex=True)
print(pr.tipo.value_counts().to_dict())

def bh(p):
    p = np.asarray(p, float); n = len(p); o = np.argsort(p); r = np.empty(n); prev = 1
    for k, i in zip(range(n, 0, -1), o[::-1]):
        prev = min(prev, p[i] * n / k); r[i] = prev
    return r

filas = []
# Familias omnibus sin correccion: Friedman por semilla y Kruskal-Wallis, una prueba por (caso, escenario, variante)
for tipo in ["Friedman", "Kruskal-Wallis"]:
    s = pr[pr.tipo == tipo].copy(); m = len(s)
    s["holm_global"] = holm(s.p.values); s["bh"] = bh(s.p.values)
    filas.append(dict(familia=f"{tipo}: una prueba omnibus por caso x escenario x variante", pruebas=m, sig_p_cruda=int((s.p < .05).sum()),
                      sig_Holm_global=int((s.holm_global < .05).sum()), sig_BH_q005=int((s.bh < .05).sum()),
                      correccion_en_el_archivo="ninguna", correccion_aplicada_aqui="Holm y BH sobre toda la familia"))
    guardar(s[["caso", "escenario", "variante", "prueba", "p", "holm_global", "bh"]], f"X2_{tipo}_corregidas.csv")
# Pruebas por pares: Holm ya aplicado dentro de cada (caso, escenario, variante); se agrega BH global sobre p crudos
for tipo in ["Wilcoxon signed-rank", "Mann-Whitney U", "Fisher exacto"]:
    s = pr[pr.prueba.str.startswith(tipo)].copy(); m = len(s)
    s["holm_global"] = holm(s.p.values); s["bh_global"] = bh(s.p.values)
    filas.append(dict(familia=f"{tipo}: 3 pares por caso x escenario x variante", pruebas=m, sig_p_cruda=int((s.p < .05).sum()),
                      sig_Holm_dentro_de_cada_caso=int((s.p_holm < .05).sum()), sig_Holm_global=int((s.holm_global < .05).sum()), sig_BH_q005=int((s.bh_global < .05).sum()),
                      correccion_en_el_archivo="Holm dentro de cada caso (3 pares)", correccion_aplicada_aqui="Holm y BH sobre toda la familia (sensibilidad)"))
F = pd.DataFrame(filas); guardar(F, "X2_familias_y_correcciones.csv"); print(F.to_string())

# ---------------- potencia por simulacion (Wilcoxon exacto; diferencias normales con DE=1; efecto d = media/DE)
rng = np.random.default_rng(SEED)
def potencia(n, d, alpha, nsim=4000):
    c = 0
    for _ in range(nsim):
        x = rng.normal(d, 1, n)
        try:
            c += stats.wilcoxon(x, method="exact").pvalue < alpha
        except Exception:
            pass
    return c / nsim
ds = np.round(np.arange(0.2, 3.01, 0.2), 2); filas = []
for n in [8, 11, 13, 14]:
    for dd in ds:
        filas.append(dict(n=n, d=dd, alfa=0.05, potencia=potencia(n, dd, 0.05), nota="bilateral, sin correccion"))
        filas.append(dict(n=n, d=dd, alfa=0.05 / 3, potencia=potencia(n, dd, 0.05 / 3), nota="primer paso de Holm con 3 pares"))
Pw = pd.DataFrame(filas); guardar(Pw, "X2_potencia_wilcoxon.csv")
mde = []
for n in [8, 11, 13, 14]:
    for a in [0.05, 0.05 / 3]:
        z = Pw[(Pw.n == n) & (np.isclose(Pw.alfa, a))].sort_values("d")
        ok = z[z.potencia >= 0.8]
        # interpolacion lineal del d con 80 % de potencia
        d80 = np.nan
        if len(ok):
            j = ok.index[0]; pos = z.index.get_loc(j)
            if pos == 0: d80 = z.d.iloc[0]
            else:
                a0, b0 = z.iloc[pos - 1], z.iloc[pos]; d80 = a0.d + (0.8 - a0.potencia) * (b0.d - a0.d) / (b0.potencia - a0.potencia)
        pmin = 2 * 0.5 ** n
        mde.append(dict(n=n, alfa=round(a, 4), p_minimo_alcanzable_bilateral=pmin, alcanzable=bool(pmin < a), d_minimo_80_potencia=d80))
M = pd.DataFrame(mde); print(M.round(4).to_string())
# efecto minimo en unidades de costo (% ) con la DE observada de las diferencias por bloque
J = pd.read_csv(SAL / "J_descomposicion_por_escenario_por_estribo.csv")
exp = pd.read_csv(CEXP / "escenarios_E1_E2_E3.csv")
PUENTE = mapa_caso_puente()   # tabla externa no publicada (SOCAV_DATOS_EXTERNOS)
exp["puente"] = exp.caso.map(PUENTE)
u = []
sd_e = exp.E2_E1_pct.std(ddof=1); sd_p = exp.groupby("puente").E2_E1_pct.median().std(ddof=1)
sd32 = exp.E3_E2_pct.dropna().std(ddof=1); sd32p = exp.dropna(subset=["E3_E2_pct"]).groupby("puente").E3_E2_pct.median().std(ddof=1)
for nom, n, sd in [("E2 vs E1, 14 estribos (precios exp.)", 14, sd_e), ("E2 vs E1, 8 puentes (mediana por puente)", 8, sd_p),
                   ("E3 vs E2, 13 estribos", 13, sd32), ("E3 vs E2, 8 puentes", 8, sd32p)]:
    for a in [0.05, 0.05 / 3]:
        d80 = M[(M.n == n) & np.isclose(M.alfa, round(a, 4), atol=1e-4)].d_minimo_80_potencia.values[0]
        u.append(dict(comparacion=nom, n=n, alfa=round(a, 4), DE_de_las_diferencias_pct=sd, d_80=d80, efecto_minimo_detectable_pct_puntos=d80 * sd if d80 == d80 else np.nan))
# optimizadores: diferencia relativa de medianas por estribo entre algoritmos (de I)
c = pd.read_csv(CAMP / "corridas.csv", usecols=lambda x: x != "historial")
for e, v, nom in [("E2", "determinista", "E2"), ("E3", "beta3.0", "E3")]:
    med = c[(c.escenario == e) & (c.variante == v) & c.cumple].groupby(["caso", "algoritmo"]).costo.median().unstack().dropna()
    rel = (med.GWO / med.PSO - 1) * 100; relp = rel.groupby(rel.index.map(PUENTE)).median()
    for lab, x, n in [("estribos", rel, len(rel)), ("puentes", relp, len(relp))]:
        for a in [0.05, 0.05 / 3]:
            d80 = M[(M.n == n) & np.isclose(M.alfa, round(a, 4), atol=1e-4)].d_minimo_80_potencia.values
            d80 = d80[0] if len(d80) else np.nan
            u.append(dict(comparacion=f"GWO vs PSO {nom}, {n} {lab}", n=n, alfa=round(a, 4), DE_de_las_diferencias_pct=x.std(ddof=1), d_80=d80,
                          efecto_minimo_detectable_pct_puntos=d80 * x.std(ddof=1) if d80 == d80 else np.nan, diferencia_observada_mediana_pct=x.median()))
U = pd.DataFrame(u); guardar(U, "X2_efecto_minimo_detectable.csv"); guardar(M, "X2_d_minimo_80_potencia.csv"); print(U.round(3).to_string())
fig, ax = plt.subplots(figsize=(6.5, 4.2))
for n in [8, 13, 14]:
    z = Pw[(Pw.n == n) & np.isclose(Pw.alfa, 0.05)]; ax.plot(z.d, z.potencia, marker="o", ms=3, label=f"n = {n}")
ax.axhline(.8, color="k", ls="--", lw=.8); ax.set_xlabel("efecto estandarizado d (media / DE de las diferencias)"); ax.set_ylabel("potencia"); ax.set_title("Wilcoxon pareado exacto, α = 0,05 bilateral"); ax.legend()
fig.tight_layout(); fig.savefig(FIG / "X2_potencia_wilcoxon.png", dpi=200)

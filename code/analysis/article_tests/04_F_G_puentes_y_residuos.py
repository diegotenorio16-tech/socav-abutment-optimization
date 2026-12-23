# -*- coding: utf-8 -*-
"""Items F y G. Error por puente, region, metodo; subconjuntos; residuos (vs predicho, Q-Q, heterocedasticidad, ICC por puente).
Entradas: predicciones LOBO guardadas (s3), resultados_metodo_unico.csv. Sin entrenar."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
plt = estilo()
d = cargar_pred(); y, p, g = d.y_real.values, d.pred.values, d.Puente.values
d["res"] = p - y; d["abserr"] = np.abs(d.res)

# ---------------- F1 por puente
pp = d.groupby("Puente").agg(n=("res", "size"), region=("region", "first"), MAE=("abserr", "mean"), sesgo=("res", "mean"),
                              y_med=("y_real", "mean")).sort_values("MAE", ascending=False)
guardar(pp.reset_index(), "F_error_por_puente.csv")
print(pp.round(3).to_string()); print("n por puente:", pp.n.value_counts().to_dict())
# varianza entre puentes del error absoluto y del residuo: ICC1 (ANOVA a una via), permutacion
def icc1(x, grp):
    df = pd.DataFrame({"x": x, "g": grp}); k = df.g.nunique(); N = len(df)
    ni = df.groupby("g").size(); gm = df.x.mean()
    ssb = (ni * (df.groupby("g").x.mean() - gm) ** 2).sum(); ssw = ((df.x - df.groupby("g").x.transform("mean")) ** 2).sum()
    msb, msw = ssb / (k - 1), ssw / (N - k); n0 = (N - (ni ** 2).sum() / N) / (k - 1)
    return (msb - msw) / (msb + (n0 - 1) * msw)

rng = np.random.default_rng(SEED)
def icc_perm(x, grp, nperm=5000):
    obs = icc1(x, grp); c = 0
    for _ in range(nperm):
        c += icc1(rng.permutation(x), grp) >= obs
    return obs, (c + 1) / (nperm + 1)

filas = []
for nom, mask in [("59", np.ones(59, bool)), ("57 sin puente atipico", ~d.SL.values)]:
    for var in ["res", "abserr"]:
        x = d[var].values[mask]; gg = g[mask]
        o, pv = icc_perm(x, gg)
        # IC bootstrap de puentes del ICC
        lo, hi, _ = boot_puentes(lambda a, b: icc1(a, b) if False else icc1(a, b), gg, 1000, SEED, x, gg)
        m_ = 59 if nom == "59" else 57; k = len(np.unique(gg)); mbar = m_ / k
        filas.append(dict(conjunto=nom, variable=var, ICC1=o, p_permutacion=pv, IC_boot_inf=lo, IC_boot_sup=hi,
                          puentes=k, estribos_por_puente_medio=mbar, n_efectivo=m_ / (1 + (mbar - 1) * max(o, 0))))
t = pd.DataFrame(filas); guardar(t, "G_ICC_residuos_por_puente.csv"); print(t.round(4).to_string())

# gemelos Izq-Der
w = d[d.Puente.map(d.Puente.value_counts()) == 2].pivot_table(index="Puente", columns="Estribo", values="res")
w = w.dropna()
r, pr = stats.pearsonr(w.Izq, w.Der); rs, ps = stats.spearmanr(w.Izq, w.Der)
w2 = w.drop(index=ATIPICO, errors="ignore"); r2_, p2_ = stats.pearsonr(w2.Izq, w2.Der); rs2, ps2 = stats.spearmanr(w2.Izq, w2.Der)
gem = pd.DataFrame([dict(conjunto="27 puentes con 2 estribos", n=len(w), pearson=r, p=pr, spearman=rs, p_s=ps),
                    dict(conjunto="sin puente atipico", n=len(w2), pearson=r2_, p=p2_, spearman=rs2, p_s=ps2)])
guardar(gem, "G_correlacion_residuos_gemelos.csv"); print(gem.round(4).to_string())

# ---------------- G heterocedasticidad y normalidad
def bp(res, x):
    """Breusch-Pagan (Koenker): LM = n R2 de regresar res^2 en x."""
    z = res ** 2; X = np.column_stack([np.ones_like(x), x])
    b = np.linalg.lstsq(X, z, rcond=None)[0]; r2 = 1 - np.sum((z - X @ b) ** 2) / np.sum((z - z.mean()) ** 2)
    lm = len(z) * r2; return lm, stats.chi2.sf(lm, 1)

het = []
for nom, mask in [("59", np.ones(59, bool)), ("57 sin puente atipico", ~d.SL.values)]:
    res = d.res.values[mask]; pr_ = p[mask]
    lm, pbp = bp(res, pr_); sh = stats.shapiro(res); rho, prho = stats.spearmanr(pr_, np.abs(res))
    lres = np.log(p[mask]) - np.log(y[mask]); sh2 = stats.shapiro(lres); lm2, pbp2 = bp(lres, np.log(pr_))
    rho2, prho2 = stats.spearmanr(pr_, np.abs(lres))
    het.append(dict(conjunto=nom, escala="residuo en ds/h", BP_LM=lm, BP_p=pbp, spearman_abs_res_vs_pred=rho, spearman_p=prho,
                    shapiro_W=sh.statistic, shapiro_p=sh.pvalue, asimetria=stats.skew(res), curtosis_exceso=stats.kurtosis(res)))
    het.append(dict(conjunto=nom, escala="residuo logaritmico ln(pred/obs)", BP_LM=lm2, BP_p=pbp2, spearman_abs_res_vs_pred=rho2,
                    spearman_p=prho2, shapiro_W=sh2.statistic, shapiro_p=sh2.pvalue, asimetria=stats.skew(lres), curtosis_exceso=stats.kurtosis(lres)))
h = pd.DataFrame(het); guardar(h, "G_heterocedasticidad_normalidad.csv"); print(h.round(4).to_string())

# figuras
fig, ax = plt.subplots(1, 3, figsize=(14, 4.2))
c = np.where(d.SL, "#d03b3b", "#3987e5")
ax[0].scatter(p, d.res, c=c, s=26, edgecolor="white", lw=.5); ax[0].axhline(0, color="k", lw=.8)
ax[0].set_xlabel("ds/h predicho (LOBO, semilla 3)"); ax[0].set_ylabel("residuo = predicho - expediente"); ax[0].set_title("Residuo vs predicho (rojo: puente atípico)")
q = stats.probplot(d.res, dist="norm"); ax[1].scatter(q[0][0], q[0][1], s=22, c="#3987e5")
ax[1].plot(q[0][0], q[1][1] + q[1][0] * q[0][0], "k-", lw=.8); ax[1].set_title("Q-Q de residuos (ds/h)"); ax[1].set_xlabel("cuantil normal"); ax[1].set_ylabel("residuo")
lr = np.log(p) - np.log(y); q2 = stats.probplot(lr, dist="norm"); ax[2].scatter(q2[0][0], q2[0][1], s=22, c="#3987e5")
ax[2].plot(q2[0][0], q2[1][1] + q2[1][0] * q2[0][0], "k-", lw=.8); ax[2].set_title("Q-Q del residuo logarítmico"); ax[2].set_xlabel("cuantil normal")
fig.tight_layout(); fig.savefig(FIG / "G_residuos_qq.png", dpi=200); plt.close(fig)
fig, ax = plt.subplots(figsize=(6.5, 7.5)); pp2 = pp.sort_values("MAE")
ax.barh(range(len(pp2)), pp2.MAE, color=["#d03b3b" if ATIPICO and ATIPICO in i else "#86b6ef" for i in pp2.index]); ax.set_yticks(range(len(pp2)))
ax.set_yticklabels([f"{i} (n={n})" for i, n in zip(pp2.index, pp2.n)], fontsize=7); ax.set_xlabel("MAE por puente (ds/h)")
fig.tight_layout(); fig.savefig(FIG / "F_error_por_puente_n.png", dpi=200); plt.close(fig)

# ---------------- F2 por region
R2f = lambda yy, pp_: 1 - np.sum((pp_ - yy) ** 2) / np.sum((yy - yy.mean()) ** 2)
reg = d.copy(); reg["grupo_reg"] = reg.region.where(reg.region.isin(reg.region.value_counts().index[:3]), "Otras regiones")
f = []
for k, s in reg.groupby("grupo_reg"):
    f.append(dict(region=k, puentes=s.Puente.nunique(), estribos=len(s), MAE=s.abserr.mean(), sesgo=s.res.mean(),
                  mediana_err_abs=s.abserr.median(), pct_dentro_50=100 * np.mean(s.abserr / s.y_real <= .5), R2=R2f(s.y_real.values, s.pred.values) if len(s) > 3 else np.nan))
f = pd.DataFrame(f); guardar(f, "F_error_por_region.csv"); print(f.round(3).to_string())
kw = stats.kruskal(*[s.abserr.values for _, s in d.groupby("region")]); print("Kruskal region (estribos)", kw)
bm = d.groupby("Puente").agg(m=("abserr", "mean"), r=("region", "first")); kw2 = stats.kruskal(*[s.m.values for _, s in bm.groupby("r")]); print("Kruskal region (puentes)", kw2)

# ---------------- F3 subconjuntos por metodo con el modelo final (sin reentrenar)
f = []
for k, s in d.groupby("metodo"):
    row = dict(subconjunto=k, n=len(s), puentes=s.Puente.nunique(), MAE=s.abserr.mean(), sesgo=s.res.mean(), mediana_err_abs=s.abserr.median(), pct_dentro_50=100 * np.mean(s.abserr / s.y_real <= .5))
    if len(s) >= 15:
        row["R2_con_predicciones_del_modelo_final"] = R2f(s.y_real.values, s.pred.values)
        lo, hi, _ = boot_puentes(R2f, s.Puente.values, 2000, SEED, s.y_real.values, s.pred.values); row["R2_IC_inf"], row["R2_IC_sup"] = lo, hi
    f.append(row)
sub = pd.DataFrame(f); guardar(sub, "F_subconjuntos_por_metodo_modelo_final.csv"); print(sub.round(3).to_string())
mu = pd.read_csv(MOD / "VERIFICACION_METODO_UNICO" / "resultados_metodo_unico.csv"); guardar(mu, "F_metodo_unico_copia_origen.csv"); print(mu.round(3).to_string())

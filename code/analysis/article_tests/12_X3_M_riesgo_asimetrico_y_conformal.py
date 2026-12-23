# -*- coding: utf-8 -*-
"""Tarea adicional 3 (metricas asimetricas) e item M (factor de seguridad empirico / bandas conformales por puentes).
Entradas: predicciones LOBO de 8 modelos (guardadas), aplicabilidad_formulas_59_estribos.csv, merge_usgs (campo). Sin entrenar."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
plt = estilo()
P = pd.read_csv(LOBO / "predicciones_lobo_8_modelos.csv"); mods = list(P.columns[3:]); y = P.y_real.values; g = P.Puente.values
A = pd.read_csv(MOD / "CRITERIO_NORMATIVO" / "aplicabilidad_formulas_59_estribos.csv")
fo = {"Froehlich (K=1, datos del expediente)": A.dsh_Froehlich_Kf1.values, "HIRE (K=1)": A.dsh_HIRE_Kf1.values}

def lin_asim(y, p, w):  # subestimacion (y>p) pesa w, sobreestimacion pesa 1
    return np.mean(w * np.maximum(y - p, 0) + np.maximum(p - y, 0))
def pinball(y, p, tau=0.75):
    return np.mean(np.where(y >= p, tau * (y - p), (1 - tau) * (p - y)))
def lam90(y, p, q=0.9):
    return np.quantile(y / p, q)

def todo(y, p):
    return dict(MAE=np.mean(np.abs(p - y)), perdida_lineal_2a1=lin_asim(y, p, 2), perdida_lineal_3a1=lin_asim(y, p, 3), pinball_q075=pinball(y, p),
                pct_subest_gt25=100 * np.mean(p < .75 * y), pct_subest_gt50=100 * np.mean(p < .5 * y), pct_subpredicho=100 * np.mean(p < y),
                lambda_q90_para_10pct_subest=lam90(y, p))

filas = []
series = {m: P[m].values for m in mods}; series.update(fo)
ref = P[mods[0]].values
for nom, p in series.items():
    ok = ~np.isnan(p); r = todo(y[ok], p[ok]); r["modelo"] = nom; r["n"] = int(ok.sum())
    for k in ["MAE", "perdida_lineal_3a1", "pct_subest_gt25", "lambda_q90_para_10pct_subest"]:
        lo, hi, _ = boot_puentes(lambda a, b, k=k: todo(a, b)[k], g[ok], 1500, SEED, y[ok], p[ok]); r[k + "_IC_inf"], r[k + "_IC_sup"] = lo, hi
    filas.append(r)
T = pd.DataFrame(filas); cols = ["modelo", "n"] + [c for c in T.columns if c not in ("modelo", "n")]; T = T[cols]
guardar(T, "X3_metricas_asimetricas_por_modelo.csv")
print(T[["modelo", "n", "MAE", "perdida_lineal_2a1", "perdida_lineal_3a1", "pinball_q075", "pct_subest_gt25", "pct_subest_gt50", "lambda_q90_para_10pct_subest"]].round(3).to_string())

# modelo final frente a cada base: diferencia de perdida (final - otro) con IC por puentes (negativo = mejor el final)
fil = []
for m in mods[1:]:
    for nm, f in [("perdida_lineal_3a1", lambda a, b: lin_asim(a, b, 3)), ("pinball_q075", pinball), ("MAE", lambda a, b: np.mean(np.abs(a - b)))]:
        dif = lambda a, b, c, f=f: f(a, b) - f(a, c)
        v = dif(y, ref, P[m].values)
        lo, hi, _ = boot_puentes(dif, g, 2000, SEED, y, ref, P[m].values)
        fil.append(dict(comparado=m, perdida=nm, dif_final_menos_otro=v, IC_inf=lo, IC_sup=hi, final_mejor_IC_excluye_0=bool(hi < 0)))
D = pd.DataFrame(fil); guardar(D, "X3_final_vs_bases_diferencia_perdida.csv"); print(D.round(3).to_string())
# Sin el puente atipico
mk = ~np.array([bool(ATIPICO) and ATIPICO in s for s in g]); r57 = todo(y[mk], ref[mk]); print("57 sin SL:", {k: round(v, 3) for k, v in r57.items()})
guardar(pd.DataFrame([r57]), "X3_final_57_sin_puente_atipico.csv")

# Campo: ML vs formulas (78 sitios, en pies, mismo script de C)
m = pd.read_csv(MOD / "resultados" / "merge_usgs_sitios_4_formulas.csv"); yc = m.obs_ft.values; gc = m.bn.astype(str).values
fc = []
for nom, col in [("ML RF campo", "ml_ft"), ("Maryland", "maryland_ft"), ("HIRE", "hire_ft"), ("Froehlich", "froehlich_ft")]:
    p = m[col].values; r = todo(yc, p); r["modelo"] = nom
    lo, hi, _ = boot_puentes(lambda a, b: lin_asim(a, b, 3), gc, 1500, SEED, yc, p); r["perdida_lineal_3a1_IC_inf"], r["perdida_lineal_3a1_IC_sup"] = lo, hi
    lo, hi, _ = boot_puentes(lambda a, b: np.mean(b < .75 * a) * 100, gc, 1500, SEED, yc, p); r["pct_subest_gt25_IC_inf"], r["pct_subest_gt25_IC_sup"] = lo, hi
    fc.append(r)
FC = pd.DataFrame(fc); guardar(FC, "X3_campo_78_sitios_asimetricas.csv"); print(FC.round(3).to_string())

# ---------------- M: factor de seguridad empirico y cobertura validada por puentes (cross-conformal, deja un puente fuera)
def factor_cv(y, p, g, q, mask_calib=None):
    lam = y / p; out = np.empty(len(y)); pts = np.unique(g)
    for b in pts:
        t = g == b; c = ~t
        n = c.sum(); k = min(int(np.ceil((n + 1) * q)), n)
        out[t] = np.sort(lam[c])[k - 1]
    return out
res = []
for nom, mk in [("59 estribos", np.ones(59, bool)), ("57 sin puente atipico", mk)]:
    yy, pp, gg = y[mk], ref[mk], g[mk]
    for q in [0.8, 0.9, 0.95]:
        f = factor_cv(yy, pp, gg, q); cov = np.mean(yy <= pp * f)
        lo, hi, _ = boot_puentes(lambda a, b, h: np.mean(a <= b * h), gg, 2000, SEED, yy, pp, f)
        fglob = np.quantile(yy / pp, q)
        # aditivo: cuantil del error absoluto con un puente fuera
        ea = np.abs(yy - pp); fa = np.empty(len(yy))
        for b in np.unique(gg):
            t = gg == b; c = ~t; n = c.sum(); k = min(int(np.ceil((n + 1) * q)), n); fa[t] = np.sort(ea[c])[k - 1]
        covA = np.mean(np.abs(yy - pp) <= fa)
        res.append(dict(conjunto=nom, nivel_nominal=q, factor_multiplicativo_global=fglob, factor_cv_mediano=np.median(f), cobertura_unilateral_superior_cv=cov, cobertura_IC_inf=lo, cobertura_IC_sup=hi,
                        semiancho_aditivo_mediano=np.median(fa), cobertura_banda_aditiva_cv=covA))
R = pd.DataFrame(res); guardar(R, "M_factor_seguridad_empirico_y_cobertura.csv"); print(R.round(3).to_string())
# quantiles de lambda_i
lam = y / ref; print("quantiles lambda_i:", {q: round(float(np.quantile(lam, q)), 3) for q in [.5, .75, .8, .9, .95]})
fig, ax = plt.subplots(figsize=(6.5, 5)); xs = np.sort(ref)
ax.scatter(ref, y, c=np.where([bool(ATIPICO) and ATIPICO in s for s in g], "#d03b3b", "#3987e5"), s=26, edgecolor="white", lw=.5)
f90 = np.quantile(lam, .9); xx = np.geomspace(.2, 12, 100); ax.plot(xx, xx, "k--", lw=.8, label="1:1"); ax.plot(xx, xx * f90, color="#2b8a3e", label=f"predicción × {f90:.2f} (cuantil 0,90 de λᵢ)")
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("ds/h predicho (LOBO s3)"); ax.set_ylabel("ds/h del expediente"); ax.legend(); fig.tight_layout(); fig.savefig(FIG / "M_factor_seguridad_empirico.png", dpi=200)

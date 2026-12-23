# -*- coding: utf-8 -*-
"""Item K. Error de muestreo de pf con N muestras (formula) y comparacion empirica beta_min (5e4) vs beta_min_1e6 de las corridas guardadas.
Entradas: corridas.csv, beta_1e6.csv. No se corre Monte Carlo nuevo."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
from scipy.stats import norm
filas = []
for N in [5e4, 1e6]:
    for b in [2.0, 2.5, 3.0, 3.05, 3.5, 4.0]:
        pf = norm.cdf(-b); cv = np.sqrt((1 - pf) / (N * pf)); lo = pf * (1 - 1.96 * cv); hi = pf * (1 + 1.96 * cv)
        filas.append(dict(N=int(N), beta=b, pf=pf, muestras_con_falla_esperadas=N * pf, error_relativo_CV_pct=100 * cv,
                          beta_IC95_inf=-norm.ppf(hi), beta_IC95_sup=-norm.ppf(max(lo, 1e-300)), semiancho_beta=(-norm.ppf(lo) + norm.ppf(hi)) / 2 if lo > 0 else np.nan))
T = pd.DataFrame(filas); guardar(T, "K_error_muestreo_pf.csv"); print(T.round(5).to_string())
c = pd.read_csv(CAMP / "corridas.csv", usecols=["caso", "escenario", "variante", "algoritmo", "semilla", "beta_min", "cumple", "costo"])
b = pd.read_csv(CAMP / "beta_1e6.csv")
m = c.merge(b, on=["caso", "escenario", "variante", "algoritmo", "semilla"], how="inner")
print("corridas con beta 1e6:", len(m), "de", len(c)); print(m.groupby(["escenario", "variante"]).size().to_string())
m["dif"] = m.beta_min_1e6 - m.beta_min
r = []
for (e, v), s in m.groupby(["escenario", "variante"]):
    sf = s[s.cumple]
    r.append(dict(escenario=e, variante=v, n=len(s), n_factibles=len(sf), dif_media=sf["dif"].mean(), dif_DE=sf["dif"].std(), dif_min=sf["dif"].min(), dif_max=sf["dif"].max(),
                  beta1e6_minimo_factibles=sf.beta_min_1e6.min(), beta5e4_minimo_factibles=sf.beta_min.min(),
                  factibles_con_beta1e6_lt_3=int((sf.beta_min_1e6 < 3.0).sum()), factibles_con_beta1e6_lt_3_05=int((sf.beta_min_1e6 < 3.05).sum()),
                  infactibles_con_beta5e4_entre_295_y_3=int(((~s.cumple) & (s.beta_min >= 2.95) & (s.beta_min < 3.0)).sum())))
R = pd.DataFrame(r); guardar(R, "K_beta_5e4_vs_1e6_empirico.csv"); print(R.round(3).to_string())
# factibles en E3 con margen 3,0-3,05 de beta (5e4)
e3 = m[(m.escenario == "E3") & m.cumple]
print("E3 factibles:", len(e3), " beta5e4 en [3.0,3.05):", int(((e3.beta_min >= 3.0) & (e3.beta_min < 3.05)).sum()), " beta1e6<3:", int((e3.beta_min_1e6 < 3).sum()), " min 1e6:", e3.beta_min_1e6.min())

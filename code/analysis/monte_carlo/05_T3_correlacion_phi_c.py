# -*- coding: utf-8 -*-
"""05 - T3: sensibilidad de beta a la correlacion phi_f - c_f del suelo de cimentacion (rho = 0, -0,3, -0,5).
La campana supone phi_f y c_f independientes (rho = 0). Aqui se correlacionan las normales subyacentes de las dos
lognormales (z_cf <- rho z_phif + sqrt(1-rho^2) z_cf), con los MISMOS numeros aleatorios (semilla 3000) para todas las
rho. Geometrias fijas (E1, y las mejores corridas de E2 y E3 de cada algoritmo). Con cf = 0 la correlacion no tiene efecto.
IC95 de Monte Carlo: bootstrap pareado. Solo CPU, SIN optimizar. py -3.11 -P 05_T3_correlacion_phi_c.py (cwd = raíz de trabajo)"""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import _mc as M
import numpy as np, pandas as pd
o, ee = M.motor()
G = pd.read_csv(M.SAL + r"\01_geometrias.csv")
cf_caso = {c: float(ee.caso_base(c).cf) for c in G.caso.unique()}
print("estribos con c_f > 0:", sum(v > 0 for v in cf_caso.values()), "de", len(cf_caso))
filas = []
for i, g in G.iterrows():
    geom = {k: g[k] for k in M.GEOM}
    base = M.evaluar(g.caso, geom, rho=0.0)
    for rho in (-0.3, -0.5):
        e = M.evaluar(g.caso, geom, rho=rho)
        ic = M.ic_pareado(base["F"], e["F"])
        filas.append(dict(caso=g.caso, esc=g.esc, algoritmo=g.algoritmo, mejor_global=g.mejor_global, cf_t_m2=cf_caso[g.caso], rho=rho,
                          beta_rho0=base["beta_min"], beta_rho=e["beta_min"], delta_beta=e["beta_min"] - base["beta_min"],
                          delta_ic_lo=ic["D"][0], delta_ic_hi=ic["D"][1], base_cumple_b3=base["beta_min"] >= 3.0, var_cumple_b3=e["beta_min"] >= 3.0,
                          en_cota=abs(base["beta_min"]) > 4.1 or abs(e["beta_min"]) > 4.1))
D = pd.DataFrame(filas)
D["pasa_a_falla"] = D.base_cumple_b3 & ~D.var_cumple_b3
D["sube_a_cumple"] = ~D.base_cumple_b3 & D.var_cumple_b3
D.to_csv(M.SAL + r"\05_T3_detalle.csv", index=False, encoding="utf-8-sig")
R = []
for sub, x0 in (("mejor corrida global", D[D.mejor_global]), ("con c_f > 0", D[D.mejor_global & (D.cf_t_m2 > 0)])):
    for (esc, rho), x in x0.groupby(["esc", "rho"]):
        R.append(dict(subconjunto=sub, esc=esc, rho=rho, n=len(x), delta_mediana=x.delta_beta.median(), delta_min=x.delta_beta.min(),
                      delta_max=x.delta_beta.max(), n_pasa_a_falla=int(x.pasa_a_falla.sum()), n_sube_a_cumple=int(x.sube_a_cumple.sum()),
                      n_cumple_b3_con_rho=int(x.var_cumple_b3.sum()), n_cumple_b3_rho0=int(x.base_cumple_b3.sum())))
R = pd.DataFrame(R); R.to_csv(M.SAL + r"\05_T3_resumen.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 220)
print(R.round(3).to_string())
x = D[D.mejor_global & (D.esc == "E3") & (D.rho == -0.5)][["caso", "cf_t_m2", "beta_rho0", "beta_rho", "delta_beta", "delta_ic_lo", "delta_ic_hi"]]
print(x.round(3).to_string())
print("T3 COMPLETO")

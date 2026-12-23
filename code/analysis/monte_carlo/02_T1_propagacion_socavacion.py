# -*- coding: utf-8 -*-
"""02 - T1: propagacion del error de la socavacion hacia beta, geometria fija.
Para cada geometria (E1 expediente; E2 y E3 = mejor corrida factible de cada algoritmo) se recalcula beta_min con
5e4 muestras y NUMEROS ALEATORIOS COMUNES (semilla 3000, la de la campana; la socavacion no entra en el muestreo)
con la socavacion total S:
  (a) S del expediente (linea base);  (b) S_LOBO = S_exp * (pred_LOBO / ds_ha_real) del Modulo B, semilla 3
  (solo 9 de 14 estribos: los de puentes que estan en la base de entrenamiento y tienen fila en la tabla LOBO);
  (c) S_exp x 0,8 y x 1,2;  (d) S_exp x 0,64 y x 1,30 (rango del error LOBO observado: -36 % y +30 %).
Se escalan juntas la socavacion general y la local (la total cambia en el mismo factor).
IC95 de Monte Carlo: bootstrap pareado (4000) de las 5e4 muestras. Solo CPU. Sin optimizar.
py -3.11 -P 02_T1_propagacion_socavacion.py (cwd = raíz de trabajo)"""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import _mc as M
import numpy as np, pandas as pd

G = pd.read_csv(M.SAL + r"\01_geometrias.csv")
P = pd.read_csv(__import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "predicciones_lobo_8_modelos.csv"))
P = P.rename(columns={"XGBoost-PSO LOBO (final, s3)": "pred"})
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
from datos_externos import externo  # noqa: E402
# {caso: [clave de puente, margen]}: tabla externa no publicada (SOCAV_DATOS_EXTERNOS, mapa_caso_estribo.json)
MAPA = {c: tuple(v) for c, v in externo("mapa_caso_estribo").items()}
S3 = pd.read_csv(__import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "Supplementary_S3_datos_entrada_14_estribos.csv"), encoding="utf-8-sig")
S3 = S3.set_index("caso")
FACT = {}
filas_f = []
for c, (pu, es) in MAPA.items():
    r = P[(P.Puente == pu) & (P.Estribo == es)]
    assert len(r) == 1, (c, pu, es)
    f = float(r.pred.iloc[0] / r.y_real.iloc[0])
    FACT[c] = f
    filas_f.append(dict(caso=c, puente=pu, estribo=es, ds_ha_real=float(r.y_real.iloc[0]), ds_ha_pred_LOBO=float(r.pred.iloc[0]),
                        factor_pred_real=f, socavacion_expediente_m=S3.loc[c, "scour"],
                        socavacion_LOBO_m=S3.loc[c, "scour"] * f, ha_implicita_m=S3.loc[c, "scour"] / float(r.y_real.iloc[0])))
pd.DataFrame(filas_f).to_csv(M.SAL + r"\02_T1_factores_LOBO.csv", index=False, encoding="utf-8-sig")

VARS = [("b_LOBO", None), ("c_-20%", 0.8), ("c_+20%", 1.2), ("d_-36%", 0.64), ("d_+30%", 1.30)]
filas = []
for i, g in G.iterrows():
    geom = {k: g[k] for k in M.GEOM}
    base = M.evaluar(g.caso, geom)
    Fb = base["F"]
    for nombre, f in VARS:
        if nombre == "b_LOBO":
            if g.caso not in FACT:
                continue
            f = FACT[g.caso]
        e = M.evaluar(g.caso, geom, f_socavacion=f)
        ic = M.ic_pareado(Fb, e["F"])
        modo = max(M.MODOS, key=lambda k: e["F"][k].mean())
        filas.append(dict(caso=g.caso, esc=g.esc, algoritmo=g.algoritmo, mejor_global=g.mejor_global, variante=nombre, factor=f,
                          scour_total_m=e["scour_total"], scour_base_m=base["scour_total"],
                          beta_base=base["beta_min"], beta_base_ic_lo=ic["A"][0], beta_base_ic_hi=ic["A"][1],
                          beta_var=e["beta_min"], beta_var_ic_lo=ic["B"][0], beta_var_ic_hi=ic["B"][1],
                          delta_beta=e["beta_min"] - base["beta_min"], delta_ic_lo=ic["D"][0], delta_ic_hi=ic["D"][1],
                          modo_gobernante_var=modo, base_cumple_b3=base["beta_min"] >= 3.0, var_cumple_b3=e["beta_min"] >= 3.0,
                          desplante_margen_var=e["desplante"]["margen"], desplante_cumple_var=e["desplante"]["cumple"],
                          base_cota=abs(base["beta_min"]) > 4.1, var_cota=abs(e["beta_min"]) > 4.1))
    if i % 10 == 0:
        pd.DataFrame(filas).to_csv(M.SAL + r"\02_T1_detalle.csv", index=False, encoding="utf-8-sig")
        print("avance", i + 1, "de", len(G), flush=True)
D = pd.DataFrame(filas)
D["pasa_a_falla"] = D.base_cumple_b3 & ~D.var_cumple_b3
D.to_csv(M.SAL + r"\02_T1_detalle.csv", index=False, encoding="utf-8-sig")

# ---------------- resumen (mejor corrida global de E1/E2/E3)
def resumen(d, etiqueta):
    out = []
    for (esc, v), x in d.groupby(["esc", "variante"]):
        out.append(dict(subconjunto=etiqueta, esc=esc, variante=v, n_estribos=len(x), n_base_cumple_b3=int(x.base_cumple_b3.sum()),
                        n_var_cumple_b3=int(x.var_cumple_b3.sum()), n_pasa_a_falla=int(x.pasa_a_falla.sum()),
                        n_sube_a_cumple=int((~x.base_cumple_b3 & x.var_cumple_b3).sum()),
                        delta_mediana=x.delta_beta.median(), delta_min=x.delta_beta.min(), delta_max=x.delta_beta.max(),
                        beta_var_mediana=x.beta_var.median(), ancho_ic_delta_mediano=(x.delta_ic_hi - x.delta_ic_lo).median(),
                        n_en_cota=int((x.var_cota | x.base_cota).sum())))
    return out
Gl = D[D.mejor_global]
R = pd.DataFrame(resumen(Gl, "mejor corrida global"))
# subconjunto comparable: solo los 8 estribos con (b)
mapeados = [c for c in FACT]
R2 = pd.DataFrame(resumen(Gl[Gl.caso.isin(mapeados)], "solo estribos con LOBO"))
R3 = pd.DataFrame(resumen(D, "las 3 mejores corridas por algoritmo"))
pd.concat([R, R2, R3]).to_csv(M.SAL + r"\02_T1_resumen.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 250)
print(R2.drop(columns=["subconjunto"]).round(2).to_string())
print(R.drop(columns=["subconjunto"]).round(2).to_string())
print("T1 COMPLETO")

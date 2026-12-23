# -*- coding: utf-8 -*-
"""04 - T2b: por que beta_sli de ejemplo izquierdo no sube con el tamano? Una geometria muy grande (G3: B 16 m,
dentellon 3,5 x 1,5 m, fuera del espacio ampliado) y variaciones de UN parametro del suelo de cimentacion por vez
(c_f, phi_f) y de la socavacion; mas la mejor E3 de ejemplo derecho como referencia. Una evaluacion cada una, 5e4 muestras,
semilla 3000. Solo CPU, SIN optimizar. py -3.11 -P 04_T2b_sensibilidad_suelo_EJ_IZQ.py (cwd = raíz de trabajo)"""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import _mc as M
import numpy as np, pandas as pd
o, ee = M.motor()
G1 = pd.read_csv(M.SAL + r"\01_geometrias.csv")
g3 = dict(B=16.0, Lp=6.5, D=2.0, tinf=2.0, tsup=0.8, hc=0, ov=0, hdent=3.5, bdent=1.5)
g_izq_e2 = G1[(G1.caso == "EJ_IZQ") & (G1.esc == "E2") & G1.mejor_global].iloc[0]
g_der_e3 = G1[(G1.caso == "EJ_DER") & (G1.esc == "E3") & G1.mejor_global].iloc[0]

def correr(caso, geom, **cambios):
    c = ee.caso_base(caso)
    kw = dict(cambios)
    if "f_soc" in kw:
        f = kw.pop("f_soc"); kw.update(scour_general=float(c.scour_general) * f, scour_local=float(c.scour_local) * f,
                                       scour=float(c.scour) * f)
    kw.update({k: float(geom[k]) for k in M.GEOM})
    c = c.copiar(**kw)
    M.ULTIMO.clear()
    v = o.verificar_diseno(c, n_mc_beta=M.N_MC, calcular_beta_estatico=False)
    b = v["betas_sismo"]
    return dict(beta_sli=b["sli"], beta_ecc=b["ecc"], beta_bea=b["bea"], beta_min=v["beta_min"], dc_max=v["dc_max"])

filas = []
def anota(etq, caso, geom, **kw):
    r = correr(caso, geom, **kw); filas.append(dict(prueba=etq, caso=caso, **{k: round(v, 3) for k, v in r.items()}))
cf0, ph0 = ee.caso_base("EJ_IZQ").cf, ee.caso_base("EJ_IZQ").phif
anota("IZQ G3 datos del expediente", "EJ_IZQ", g3)
for cf in (2.2, 3.0, 5.0):
    anota(f"IZQ G3 c_f = {cf} t/m2 (expediente {cf0})", "EJ_IZQ", g3, cf=cf)
for ph in (22.0, 26.0, 30.0):
    anota(f"IZQ G3 phi_f = {ph} (expediente {ph0})", "EJ_IZQ", g3, phif=ph)
anota("IZQ G3 socavacion x0,5", "EJ_IZQ", g3, f_soc=0.5)
anota("IZQ G3 socavacion = 0", "EJ_IZQ", g3, f_soc=0.0001)
anota("IZQ mejor E2 (existente)", "EJ_IZQ", g_izq_e2)
anota("DER mejor E3 (existente, referencia)", "EJ_DER", g_der_e3)
anota("DER G3 (misma geometria grande)", "EJ_DER", g3)
R = pd.DataFrame(filas)
R.to_csv(M.SAL + r"\04_T2b_sensibilidad_suelo.csv", index=False, encoding="utf-8-sig")
print(R.to_string())

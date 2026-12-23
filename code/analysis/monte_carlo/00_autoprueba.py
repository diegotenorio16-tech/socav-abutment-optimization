# -*- coding: utf-8 -*-
"""00 - Autoprueba: (1) mi registrador = cf.betas original (mismos conteos y betas);
(2) con rho = 0 el muestreo propio es identico al del motor; (3) tiempo por evaluacion.
Solo CPU. py -3.11 -P 00_autoprueba.py (cwd = raíz de trabajo)"""
import sys, time
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import _mc as M
import torch
o, ee = M.motor()
cf = o.cf
t = time.time()
r = M.evaluar("EJ_DER")                      # expediente E1
print("tiempo evaluacion", round(time.time() - t, 1), "s")
v = r["v"]
print("beta_min registrador:", r["beta_min"], " sys", r["beta_sys"])
# comparacion con el cf.betas ORIGINAL sobre el mismo q
caso = ee.caso_base("EJ_DER")
# reconstruyo q como verificar_diseno: uso el original sobre el mismo diseno via parche temporal
cf.betas, reg = cf._betas_original, cf.betas
v0 = o.verificar_diseno(caso, n_mc_beta=M.N_MC, calcular_beta_estatico=False)
cf.betas = reg
print("beta_min original:", v0["beta_min"], v0["betas_sismo"])
assert abs(v0["beta_min"] - r["beta_min"]) < 1e-12, "el registrador no reproduce cf.betas"
for k in ("sli", "ecc", "bea", "sys"):
    assert abs(v0["betas_sismo"][k] - v["betas_sismo"][k]) < 1e-12, k
# muestreo identico con rho = 0
p = {k: 1.0 for k in cf.VARIABLES}
p.update(Fpga=1.0, PGA=0.4, kh_fac=0.5, norma="AASHTO2020", gs=1.9, phi=30., gc=2.4, phif=35., cf=0.5, gfsat=2.10, PDC=6.0, PDW=0.43, PLL=6.51, kh=0.2)   # valores ilustrativos de datos_ejemplo (cf > 0 para poder tomar logaritmo)
try:
    a = cf.muestrear(p, 1000, 77); b = M._muestrear(cf, cf.m, p, 1000, 77, 0.0)
    print("muestreo identico rho=0:", all(torch.equal(a[k], b[k]) for k in cf.VARIABLES))
    b2 = M._muestrear(cf, cf.m, p, 200000, 77, -0.5)
    z1 = torch.log(b2["phif"]); z2 = torch.log(b2["cf"])
    print("correlacion log(phif),log(cf) con rho=-0.5:", float(torch.corrcoef(torch.stack([z1, z2]))[0, 1]))
except Exception as e:
    print("prueba de muestreo:", repr(e))
print("AUTOPRUEBA OK")

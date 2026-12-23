# -*- coding: utf-8 -*-
"""03 - T2: diagnostico de ejemplo izquierdo en E3 (sin solucion factible).
(1) Limites de busqueda por estribo (estandar y ampliado) y que espacio uso realmente la campana (evidencia en corridas.csv).
(2) Evaluacion de geometrias muy grandes (dentro y ligeramente fuera de los limites) y lista de restricciones que fallan.
(3) Quien es el 'cuello': D/C de deslizamiento en la corrida menos infactible.
Solo CPU, una evaluacion por geometria, SIN optimizar. py -3.11 -P 03_T2_ejemplo_izq_E3.py (cwd = raíz de trabajo)"""
import sys, math
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import _mc as M
import numpy as np, pandas as pd

o, ee = M.motor()
de = o.de
casos = list(pd.read_csv(M.DEF + r"\E1_expediente.csv", encoding="utf-8-sig").caso)

# ---------------------------------------------------------------- (1) limites de busqueda
def espacio_de(caso_n, ampliado):
    c = ee.caso_base(caso_n)
    if ampliado:
        c = c.copiar(espacio_ampliado=True)
    d = o._resolver_caso_dict(c)
    for k in ("es_muro", "criterio", "beta_objetivo", "permitir_ciclopeo", "costos_unitarios", "cota_terreno", "lado_estribo",
              "scour_general", "scour_local", "cota_name", "cota_agua_media", "socavacion_sismo", "tipo_suelo", "L_puente", "esviaje"):
        d.pop(k, None)
    P = o.dp.preparar(d)
    return de.espacio(P), P
filas = []
for c in casos:
    for amp in (False, True):
        sp, P = espacio_de(c, amp)
        filas.append(dict(caso=c, ampliado=amp, H=P["H"], B_min=sp["B"][0], B_max=sp["B"][-1], Lp_max=sp["Lp"][-1], D_max=sp["D"][-1],
                          tinf_max=sp["tinf"][-1], tsup_max=sp["tsup"][-1], hdent_max=sp["hdent"][-1],
                          bdent="; ".join(map(str, sp["bdent"])) if "bdent" in sp else "0,60"))
L = pd.DataFrame(filas)
L.to_csv(M.SAL + r"\03_T2_limites_busqueda.csv", index=False, encoding="utf-8-sig")
print(L[L.caso.isin(["EJ_DER", "EJ_IZQ"])].round(2).to_string())

# evidencia del espacio usado por la campana: una corrida es 'ampliada con seguridad' si usa bdent distinto de 0 y 0,60,
# B > 1,6H o h_dent mayor que el tope estandar (con el espacio estandar eso es imposible)
c = pd.read_csv(M.DEF + r"\corridas.csv", usecols=["caso", "escenario", "variante", "algoritmo", "semilla", "cumple", "violacion",
                                                  "dc_max", "dc_max_etiqueta", "beta_min", "costo", *M.GEOM])
c["fila_csv"] = np.arange(len(c))
Lst = L[~L.ampliado].set_index("caso")
c["amp_seguro"] = ((~c.bdent.isin([0.0, 0.6])) | (c.B > c.caso.map(Lst.B_max) + 1e-9) | (c.hdent > c.caso.map(Lst.hdent_max) + 1e-9))
ev = c[c.escenario.isin(["E2", "E3"])].groupby(["caso", "escenario"]).agg(corridas=("amp_seguro", "size"), con_rango_ampliado_seguro=("amp_seguro", "sum"),
                                                                       fila_min=("fila_csv", "min"), fila_max=("fila_csv", "max"), factibles=("cumple", "sum")).reset_index()
ev["pct_ampliado_seguro"] = 100 * ev.con_rango_ampliado_seguro / ev.corridas
ev.to_csv(M.SAL + r"\03_T2_evidencia_espacio_usado.csv", index=False, encoding="utf-8-sig")
print(ev.round(1).to_string())
print("Corridas con espacio estandar imposible de explicar (seguro ampliado):", int(c.amp_seguro.sum()), "de", len(c))
sin_amp = c[~c.amp_seguro & c.escenario.isin(["E2", "E3"]) & (c.hdent > 0)]
print("E2/E3 con dentellon y bdent = 0,60 (compatibles con ambos):", len(sin_amp))

# ---------------------------------------------------------------- (2) geometrias grandes en EJ_IZQ
H = 6.5
G = {
 "G0 caso de ejemplo (datos_ejemplo)":     dict(B=4.40, Lp=1.45, D=0.75, tinf=0.80, tsup=0.35, hc=0, ov=0, hdent=0, bdent=0),
 "G1 tope del espacio ESTANDAR":           dict(B=11.65, Lp=5.80, D=1.80, tinf=1.80, tsup=0.80, hc=0, ov=0, hdent=2.25, bdent=0.60),
 "G2 tope del espacio AMPLIADO":           dict(B=14.60, Lp=6.00, D=1.80, tinf=1.80, tsup=0.80, hc=0, ov=0, hdent=2.75, bdent=1.50),
 "G3 ligeramente fuera (B 16; hd 3,5)":    dict(B=16.00, Lp=6.50, D=2.00, tinf=2.00, tsup=0.80, hc=0, ov=0, hdent=3.50, bdent=1.50),
 "G4 muy grande (B 20; D 2,5; hd 4)":      dict(B=20.00, Lp=8.00, D=2.50, tinf=2.50, tsup=0.80, hc=0, ov=0, hdent=4.00, bdent=2.00),
 "G5 peor corrida (menor violacion) E3":   None,
}
b = c[(c.caso == "EJ_IZQ") & (c.escenario == "E3")].sort_values("violacion").iloc[0]
G["G5 peor corrida (menor violacion) E3"] = {k: float(b[k]) for k in M.GEOM}
filas, filas_dc = [], []
for nombre, g in G.items():
    try:
        e = M.evaluar("EJ_IZQ", g)
    except Exception as ex:
        filas.append(dict(geometria=nombre, error=str(ex)[:200])); continue
    v = e["v"]
    dcs = sorted(v["dc_detalle"].items(), key=lambda kv: -kv[1])
    filas.append(dict(geometria=nombre, **g, beta_min=v["beta_min"], dc_max=v["dc_max"], dc_etiqueta=v["dc_max_etiqueta"],
                      desplante_margen_m=v["desplante"]["margen"], cumple_todo=v["cumple"], motivos=" | ".join(v["motivos"]),
                      dc_top3="; ".join(f"{k}={x:.4f}" for k, x in dcs[:3]),
                      dc_no_aplica_max=max((x["valor"] for x in (v["dc_no_aplica"] or {}).values()), default=np.nan),
                      beta_sli=v["betas_sismo"]["sli"], beta_ecc=v["betas_sismo"]["ecc"], beta_bea=v["betas_sismo"]["bea"]))
    for k, x in dcs:
        filas_dc.append(dict(geometria=nombre, verificacion=k, DC=x))
R = pd.DataFrame(filas)
R.to_csv(M.SAL + r"\03_T2_EJ_IZQ_geometrias_grandes.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(filas_dc).to_csv(M.SAL + r"\03_T2_EJ_IZQ_DC_detalle.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 140)
print(R[["geometria", "beta_min", "dc_max", "dc_etiqueta", "desplante_margen_m", "cumple_todo", "motivos", "dc_top3"]].to_string())
print("primera fila con rango ampliado seguro:", int(c[c.amp_seguro].fila_csv.min()), "; filas totales", len(c)); print("T2 parte 1-2 lista")

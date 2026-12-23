# -*- coding: utf-8 -*-
"""Item J. IC y pruebas de las medianas de costo E2/E1, E3/E2, E3/E1 y E2 vs EA; tabla de las tres convenciones.
Entradas: costos_por_expediente/escenarios_E1_E2_E3.csv, expediente_ajustado_vs_optimo.csv, tablas_tesis/escenarios_E1_E2_E3.csv, cifras.json, corridas.csv. Sin correr nada nuevo."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
import json
PUENTE = mapa_caso_puente()   # tabla externa no publicada (SOCAV_DATOS_EXTERNOS)
exp = pd.read_csv(CEXP / "escenarios_E1_E2_E3.csv").set_index("caso")
aj = pd.read_csv(CEXP / "expediente_ajustado_vs_optimo.csv").set_index("caso")
ref = pd.read_csv(CREF / "escenarios_E1_E2_E3.csv").set_index("caso")
ajr = pd.read_csv(CREF / "expediente_ajustado_vs_optimo.csv").set_index("caso")

def sign_exact(x):
    x = np.asarray(x); x = x[~np.isnan(x) & (x != 0)]; k = (x > 0).sum(); n = len(x)
    return stats.binomtest(int(k), n, .5).pvalue, int(k), n

def analisis(nombre, serie, hip="mediana = 0"):
    s = serie.dropna(); gg = s.index.map(PUENTE).values; v = s.values
    lo, hi, _ = boot_puentes(np.median, gg, NB, SEED, v)
    ps, kpos, nn = sign_exact(v)
    w = stats.wilcoxon(v) if len(v) > 5 else None
    # nivel puente: mediana de los estribos del puente
    sp = s.groupby(gg).median(); wp = stats.wilcoxon(sp.values) if len(sp) > 5 else None
    return dict(comparacion=nombre, n_estribos=len(v), puentes=len(sp), mediana_pct=np.median(v), min=v.min(), max=v.max(),
                n_negativos=int((v < 0).sum()), IC95_boot_puentes_inf=lo, IC95_boot_puentes_sup=hi,
                p_signos_exacto=ps, p_wilcoxon_estribos=w.pvalue if w else np.nan, p_wilcoxon_puentes=wp.pvalue if wp else np.nan,
                IC_incluye_0=bool(lo <= 0 <= hi))

filas = [analisis("E2 vs E1 (precios del expediente, mejor corrida)", exp.E2_E1_pct),
         analisis("E3 vs E2 (precios del expediente)", exp.E3_E2_pct),
         analisis("E3 vs E1 (precios del expediente)", exp.E3_E1_pct),
         analisis("E2 vs expediente ajustado EA (11 estribos con EA que cumple)", aj.E2_vs_EAdet_pct),
         analisis("E2 vs E1 (precios de referencia, mejor corrida)", ref.E2_E1_pct),
         analisis("E3 vs E2 (precios de referencia)", ref.E3_E2_pct),
         analisis("E3 vs E1 (precios de referencia)", ref.E3_E1_pct)]
# descomposicion por escenario (precios del expediente): E1 -> EA -> E2 -> E3
ok = aj.EA_det_cumple.astype(bool)
dec = pd.DataFrame({"E1_a_EA": (aj.EA_det / exp.E1 - 1) * 100, "EA_a_E2": aj.E2_vs_EAdet_pct, "E2_a_E3": exp.E3_E2_pct})[ok]
for c, nom in [("E1_a_EA", "E1 -> EA (agrandar el expediente lo minimo, 11 estribos)"), ("EA_a_E2", "EA -> E2 (efecto de optimizar, 11 estribos)"), ("E2_a_E3", "E2 -> E3 (costo de la confiabilidad, estribos con EA)")]:
    filas.append(analisis(nom, dec[c]))
T = pd.DataFrame(filas); guardar(T, "J_medianas_costo_IC_y_pruebas.csv"); print(T.round(4).to_string())
guardar(dec.reset_index(), "J_descomposicion_por_escenario_por_estribo.csv")

# tres convenciones
corr = pd.read_csv(CAMP / "corridas.csv", usecols=lambda c: c != "historial")
def medianas_todas(e, v):
    s = corr[(corr.escenario == e) & (corr.variante == v) & corr.cumple]; return s.groupby("caso").costo.median()
E1r = ref.E1
m2, m3 = medianas_todas("E2", "determinista"), medianas_todas("E3", "beta3.0")
rc = pd.DataFrame({"E2_E1": (m2 / E1r - 1) * 100, "E3_E1": (m3 / E1r - 1) * 100, "E3_E2": (m3 / m2 - 1) * 100})
cifras = json.load(open(CREF / "cifras.json"))["escenarios"]
conv = pd.DataFrame([
    dict(convencion="1. Articulo y tesis", precios="del propio expediente", corrida="mejor corrida factible por estribo (se reoptimiza con precios de referencia y se valora con los del expediente)",
         E2_vs_E1=exp.E2_E1_pct.median(), E3_vs_E2=exp.E3_E2_pct.median(), E3_vs_E1=exp.E3_E1_pct.median(), E2_vs_EA=aj.E2_vs_EAdet_pct.median(), fuente="costos_por_expediente/escenarios_E1_E2_E3.csv"),
    dict(convencion="2. cifras.json (tablas_tesis)", precios="de referencia", corrida="mejor corrida factible por estribo",
         E2_vs_E1=ref.E2_E1_pct.median(), E3_vs_E2=ref.E3_E2_pct.median(), E3_vs_E1=ref.E3_E1_pct.median(), E2_vs_EA=ajr.get("E2_vs_EAdet_pct", pd.Series(dtype=float)).median() if "E2_vs_EAdet_pct" in ajr else aj.E2_vs_EAdet_pct_ref.median(), fuente="tablas_tesis/escenarios_E1_E2_E3.csv; cifras.json"),
    dict(convencion="3. cifras definitivas de la campana (recalculada)", precios="de referencia", corrida="mediana de todas las corridas factibles por estribo",
         E2_vs_E1=rc.E2_E1.median(), E3_vs_E2=rc.E3_E2.median(), E3_vs_E1=rc.E3_E1.median(), E2_vs_EA=np.nan, fuente="corridas.csv + E1 de referencia")])
guardar(conv, "J_tres_convenciones.csv"); print(conv.drop(columns=["corrida", "fuente"]).round(2).to_string())
print("cifras.json:", cifras["E2_E1_mediana"], cifras["E3_E2_mediana"], cifras["E3_E1_mediana"], " n_E2<E1:", cifras["E2_menor_que_E1"])
print("N con E2<E1 (expediente):", int((exp.E2_E1_pct < 0).sum()), "de", len(exp), "; E2<E1 ref:", int((ref.E2_E1_pct < 0).sum()), "; casos con E3<E1:", exp.index[exp.E3_E1_pct < 0].tolist())

# -*- coding: utf-8 -*-
"""Item B. Rotulado del +- de 5 semillas, IC por puentes de la semilla 3 y estado del ensamble.
Entradas: VERIFICACION_CONVERGENCIA/resultados/resumen_pso_lobo_fitness.csv; predicciones LOBO s3.
NO se reentrena: el ensamble de 5 semillas exige las predicciones de las semillas 1,2,4,42, que NO estan guardadas."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *

V = MOD / "VERIFICACION_CONVERGENCIA" / "resultados"
s = pd.read_csv(V / "resumen_pso_lobo_fitness.csv")
filas = []
for col in ["R2_LOBO", "MAE_LOBO"]:
    x = s[col].values
    filas.append(dict(metrica=col, media=x.mean(), DE_ddof1=x.std(ddof=1), DE_ddof0=x.std(ddof=0),
                      min=x.min(), max=x.max(), amplitud=x.max() - x.min(),
                      IC95_t_de_la_media=f"[{x.mean()-stats.t.ppf(.975,4)*x.std(ddof=1)/np.sqrt(5):.4f}; {x.mean()+stats.t.ppf(.975,4)*x.std(ddof=1)/np.sqrt(5):.4f}]"))
t = pd.DataFrame(filas); guardar(t, "B_semillas_resumen.csv")
print(t.to_string())

# IC por puentes del modelo final (semilla 3) y comparacion con el CSV ampliado
d = cargar_pred()
y, p, g = d.y_real.values, d.pred.values, d.Puente.values
R2 = lambda yy, pp: 1 - np.sum((pp - yy) ** 2) / np.sum((yy - yy.mean()) ** 2)
lo, hi, k = boot_puentes(R2, g, NB, SEED, y, p)
ref = pd.read_csv(LOBO / "metricas_ampliadas_con_sin_puente_atipico.csv", index_col=0)
c59 = ref.columns[0]
out = pd.DataFrame([
    dict(medida="R2 semilla 3 (59 estribos)", valor=R2(y, p), IC95_inf=lo, IC95_sup=hi, remuestreos=k,
         IC_en_CSV_ampliado=f"[{ref.loc['R2_IC95_inf', c59]}; {ref.loc['R2_IC95_sup', c59]}]",
         coincide=bool(abs(lo - ref.loc['R2_IC95_inf', c59]) < 0.01 and abs(hi - ref.loc['R2_IC95_sup', c59]) < 0.01)),
])
# Anchura relativa del +- 0,006 frente al IC por puentes
out["ancho_IC_por_puentes"] = hi - lo
out["ancho_2xDE_semillas"] = 2 * t.loc[0, "DE_ddof1"]
out["razon_anchos"] = (hi - lo) / (2 * t.loc[0, "DE_ddof1"])
guardar(out, "B_IC_semilla3.csv"); print(out.T.to_string())

# La semilla 3 es la mejor de 5: sesgo de seleccion observable
print("R2 s3 - media de semillas =", s.R2_LOBO[s.semilla == 3].values[0] - s.R2_LOBO.mean())
print("Mejor de 5 vs mediana de las otras 4:", s.R2_LOBO.max(), np.median(s.R2_LOBO[s.semilla != 3]))

# Estado del ensamble
chk = []
for f in sorted(V.glob("PSO_LOBO_fitness_D0_s*.json")):
    import json
    j = json.load(open(f)); chk.append(dict(archivo=f.name, tiene_predicciones=any("pred" in k.lower() for k in j.keys()),
                                              claves=",".join(j.keys())))
c = pd.DataFrame(chk); guardar(c, "B_estado_predicciones_por_semilla.csv"); print(c.to_string())

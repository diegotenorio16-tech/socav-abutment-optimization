"""
=============================================================================
CONFIGURACION DEL MODULO A (prediccion ds/h) dentro de SOCAV-PERÚ
Prediccion de la profundidad de socavacion en estribos de puentes
mediante XGBoost + PSO.

Antes se llamaba config.py; se renombro a config_socavacion.py al fusionar con el
Modulo B, que ya tenia su propio config.py con el mismo nombre de archivo (el config.py
de la raiz es la continuacion del del Modulo B). UI_COLORS,
APP_NAME y MODULO_NOMBRE quedaron centralizados en ese config.py raiz (una
sola paleta, un solo titulo de ventana); aqui solo quedan los parametros
PROPIOS del modelo XGBoost+PSO: METODOS_CALCULO, RANGOS de Fr/L_h/d50_h,
metricas R2 y la ruta del .joblib (ahora en modelo_socavacion/, tambien
renombrada por la misma razon que core/ -> core_socavacion/).
=============================================================================
"""
from pathlib import Path

# === RUTAS (dentro de la app unificada) ===
PROJECT_ROOT = Path(__file__).resolve().parent
MODEL_PATH = PROJECT_ROOT / "modelo_socavacion" / "modelo_xgboost_pso_modulo_b.joblib"
METADATA_PATH = PROJECT_ROOT / "modelo_socavacion" / "metadata_modelo.json"

# === METADATOS DEL MODELO ===
# Se leen de modelo_socavacion/metadata_modelo.json (lo escribe entrenar_modelo_ejemplo.py, que genera un
# modelo de EJEMPLO SINTETICO; el modelo del articulo y sus metadatos no se distribuyen). Si el archivo no
# existe, quedan valores genericos y el modelo no se puede cargar hasta generarlo.
import json as _json

try:
    _META = _json.loads(METADATA_PATH.read_text(encoding="utf-8"))
except (OSError, ValueError):
    _META = {}

R2_PROMEDIO = float(_META.get("r2_lobo_promedio_reportado", 0.0))
R2_DESV_ESTANDAR = float(_META.get("r2_lobo_std_promedio_reportado", 0.0))
N_FILAS_ENTRENAMIENTO = int(_META.get("n_filas_entrenamiento", 0))
N_PUENTES = int(_META.get("n_puentes", 0))
EJEMPLO_SINTETICO = bool(_META.get("EJEMPLO_SINTETICO"))

# === METODOS DE CALCULO (orden fijo -- debe coincidir con el entrenamiento) ===
METODOS_CALCULO = ["Artamonov", "Froehlich", "HIRE", "Liu-Chang-Skinner", "Melville"]

# === RANGOS DE ENTRADA (limites fisicos generales; rango observado = metadatos del modelo) ===
_RD = _META.get("rangos_dataset", {})


def _rd(clave, i, defecto):
    try:
        return float(_RD[clave][i])
    except (KeyError, IndexError, TypeError, ValueError):
        return defecto


RANGOS = {
    "Fr":    dict(min=0.0, max=3.0,  dataset_min=_rd("Fr", 0, 0.0),    dataset_max=_rd("Fr", 1, 3.0),    etiqueta="Número de Froude (Fr)"),
    "L_h":   dict(min=0.0, max=80.0, dataset_min=_rd("L_h", 0, 0.0),   dataset_max=_rd("L_h", 1, 80.0),  etiqueta="L / h (long. estribo / tirante)"),
    "d50_h": dict(min=0.0, max=0.40, dataset_min=_rd("d50_h", 0, 0.0), dataset_max=_rd("d50_h", 1, 0.40), etiqueta="d50 / h (grano / tirante)"),
}
# Rango del tirante h (m) del conjunto de entrenamiento
_RT = _META.get("rango_tirante_m", [0.0, 100.0])
RANGO_TIRANTE = dict(dataset_min=float(_RT[0]), dataset_max=float(_RT[1]), etiqueta="Tirante h (m)")

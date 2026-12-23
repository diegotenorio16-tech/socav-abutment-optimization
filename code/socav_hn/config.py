"""
=============================================================================
CONFIGURACION GLOBAL -- SOCAV HN (app unificada)
SOCAV HN: prediccion de la socavacion local y diseno del estribo mediante
algoritmos de aprendizaje automatico y optimizacion metaheuristica.

Fusion  de dos modulos que eran independientes:
  - Modulo A: prediccion de ds/h
  - Modulo B: diseno del estribo

Este config.py es la CONTINUACION del config.py que ya tenia
el software previo de diseno de estribo (mismas llaves: PROJECT_ROOT, BETA_OBJETIVO,
N_MC_*, CASOS_EJEMPLO, RANGOS, UI_COLORS -- todo lo que backend/ y ui/
(pantalla_entrada.py, pantalla_optimizacion.py, backend/orquestador.py,
ui/styles.py, ui/diagrama_socavacion.py, ui/dialogo_html.py) siguen
importando sin cambios via "from config import ..."). Los parametros
PROPIOS del Modulo A (METODOS_CALCULO, RANGOS de Fr/L_h/d50_h, R2_*,
MODEL_PATH, etc.) viven aparte en config_socavacion.py -- ver ese archivo
para el detalle de por que se
separaron (ambos modulos tenian su propio config.py/core/ui con los
MISMOS nombres de archivo; fusionarlos exigia una de las dos rutas
renombrarse para evitar que un "import" le ganara al otro).
=============================================================================
"""
from pathlib import Path

# === NOMBRE DE LA SUITE (ya no lleva sufijo de modulo: ahora es 1 sola app) ===
APP_NAME = "SOCAV HN"
MODULO_NOMBRE = "Predicción de socavación y Diseño optimizado del estribo"

# === RUTAS DEL PROYECTO (Modulo B: diseno del estribo) ===
PROJECT_ROOT = Path(__file__).resolve().parent

# Scripts de experimentacion del articulo: ver code/analysis.
DISENO_ESTRIBO_ORIGEN = Path(".")  # scripts originales de experimentacion: ver code/analysis
BACKEND_MOTOR_DIR = PROJECT_ROOT / "backend" / "motor"
RESULTADOS_DIR = PROJECT_ROOT / "resultados"

# === BETA OBJETIVO Y PARAMETROS DE CONFIABILIDAD (de diseno_estribo.py) ===
BETA_OBJETIVO = 3.0          # AASHTO / Basha 2010a, 2010b
N_MC_FINAL = 1_000_000       # muestras Monte Carlo del calculo final de beta
N_MC_GA = 50_000             # muestras Monte Carlo usadas dentro del lazo GA (mas rapido)

# === CASOS REALES DE REFERENCIA (Puente de ejemplo, para precargar y comparar) ===
CASOS_EJEMPLO = ["Estribo derecho (DER)", "Estribo izquierdo (IZQ)"]

# === RANGOS "de sentido fisico" del Modulo B -> ver core/validador.py (RANGOS
# y RANGOS_COSTOS alla; CasoDiseno/validar_caso no dependen de este dict) ===
RANGOS: dict = {}

# === UI COLORS (paleta navy marino oscuro, UNICA para toda la app --
# idéntica en los dos software originales, asi que se fusiona sin
# aproximaciones ni cambios. NO modificar sin criterio de diseno.) ===
UI_COLORS = {
    'bg_primary':     '#0D1B2A',   # Azul muy oscuro (fondo general)
    'bg_secondary':   '#13243F',   # Azul oscuro intermedio
    'bg_tertiary':    '#1A2744',   # Azul oscuro medio (paneles)
    'accent_1':       '#2E86C1',   # Azul profesional (bordes / acentos)
    'accent_2':       '#1B3A6B',   # Azul marino (header)
    'accent_3':       '#5DADE2',   # Azul claro (resaltados)
    'success':        '#27AE60',   # Verde profesional
    'warning':        '#F39C12',   # Naranja profesional
    'danger':         '#E74C3C',   # Rojo profesional
    'info':           '#2471A3',   # Azul medio
    'text_primary':   '#FFFFFF',   # Blanco
    'text_secondary': '#AED6F1',   # Azul muy claro
    'highlight':      '#3498DB',   # Azul brillante
}

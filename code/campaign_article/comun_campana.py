# -*- coding: utf-8 -*-
"""Constantes y utilidades compartidas por los scripts de la campaña. Fuerza CPU antes de importar torch."""
import os, sys
os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
for _f in (sys.stdout, sys.stderr):                # consola cp1252/cp850: nunca fallar por un caracter
    try:
        _f.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
os.environ["SOCAV_DEVICE"] = "cpu"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True
import json
import hashlib
import platform
import datetime as dt

CAMP = os.path.dirname(os.path.abspath(__file__))
SOCAV = os.path.join(os.path.dirname(CAMP), "socav_hn")
if CAMP not in sys.path:
    sys.path.insert(0, CAMP)
import casos                                        # noqa: E402

ESTRIBOS = list(casos.ESTRIBOS)
ALGORITMOS = ["GA", "PSO", "GWO"]
ESCENARIOS = ["E2", "E3"]                           # E2 determinista, E3 con beta >= 3,0
POBLACIONES = {"pop40": 40, "pop90": 90}
SEMILLA_BASE = 1000                                 # semillas del análisis: 1000 + i
PRESUPUESTO = 10_000
SEMILLA_ORDEN = 20261219                            # aleatorización del orden de las tareas
SEMILLA_BETA_FINAL = 20261218
N_MC_FINAL = 1_000_000

ARCHIVOS_MOTOR = ["backend/motor/motor_estribo.py", "backend/motor/diseno_estribo.py", "backend/motor/confiabilidad.py",
                  "backend/motor/gwo.py", "backend/orquestador.py", "core/caso.py"]


def sha256_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sha_motor():
    """SHA-256 de los archivos del motor y, si hay uno propio, del módulo de casos."""
    mot = {a: sha256_archivo(os.path.join(SOCAV, *a.split("/"))) for a in ARCHIVOS_MOTOR}
    dat = {"casos": sha256_archivo(casos.ARCHIVO)}
    return mot, dat


def entorno():
    import numpy, scipy, pandas
    d = dict(python=sys.version.split()[0], numpy=numpy.__version__, scipy=scipy.__version__, pandas=pandas.__version__,
             plataforma=platform.platform(), cpu_count=os.cpu_count(), CUDA_VISIBLE_DEVICES=os.environ.get("CUDA_VISIBLE_DEVICES"),
             SOCAV_DEVICE=os.environ.get("SOCAV_DEVICE"))
    try:
        import torch
        d["torch"] = torch.__version__
        d["torch_cuda_disponible"] = bool(torch.cuda.is_available())
    except Exception as e:                       # pragma: no cover
        d["torch"] = f"no importable: {e}"
    return d


def ahora():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_contenido(d, excluir=("hash_contenido",)):
    """SHA-256 del JSON canónico del dict, sin los campos excluidos."""
    c = {k: v for k, v in d.items() if k not in excluir}
    return hashlib.sha256(json.dumps(c, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def escribir_json_atomico(ruta, obj):
    """Escribe a un temporal, fsync y os.replace (a prueba de cortes de luz: o queda el archivo viejo o el nuevo completo)."""
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ruta)


def tabla_semillas(n):
    return [SEMILLA_BASE + i for i in range(n)]

# -*- coding: utf-8 -*-
"""
ejecutor.py - ejecuta una lista de tareas (corridas) en paralelo con REANUDACIÓN y registro, a prueba de cortes de luz.

* Cada corrida termina escribiendo  <salida>\\runs\\<id>.json  de forma atómica (temporal + fsync + os.replace). Ese JSON es la
  marca de «corrida completa». El .npz con las curvas se escribe ANTES del JSON; si se corta la luz entre ambos, no hay JSON y
  la corrida se repite entera (las corridas son deterministas: misma semilla, mismo resultado).
* Al reanudar se salta toda tarea cuyo JSON exista, se pueda leer y tenga evaluaciones == presupuesto Y su .npz exista y se pueda leer completo.
* MANIFIESTO.json guarda el SHA-256 del motor y de los datos, el hash de la lista de tareas y el entorno. Al reanudar se compara;
  si el motor o la lista cambiaron, se aborta (salvo --forzar).
* Si un proceso hijo muere (BrokenProcessPool) se reconstruye el pool y se continúa con lo pendiente (hasta 6 reinicios; el 7.º error se propaga).
* corridas.csv se reconstruye desde los JSON cada 25 corridas y al final.
No hace nada por sí solo.
"""
import comun_campana as cc
import os, sys, json, time, random, glob
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool


def ruta_json(salida, tid):
    return os.path.join(salida, "runs", tid + ".json")


def completa(t, salida):
    p = ruta_json(salida, t["id"])
    if not os.path.exists(p):
        return False
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception:
        return False
    if not (int(d.get("evaluaciones", -1)) == int(t["presupuesto"]) and d.get("id") == t["id"]):
        return False
    npz = os.path.join(salida, "runs", t["id"] + ".npz")      # la curva de convergencia tambien debe estar y poder leerse
    try:
        import numpy as np
        with np.load(npz, allow_pickle=False) as z:
            for k in z.files:
                z[k]
    except Exception:
        return False
    return True


def trabajo(t, salida):
    """Se ejecuta en un proceso hijo. Una corrida completa + β final con 1e6 muestras (dentro de correr())."""
    import corredor_campana as c
    t0 = time.perf_counter()
    log = os.path.join(salida, "runs", t["id"] + ".npz")
    fila, _ = c.correr(t["caso"], t["esc"], t["alg"], t["semilla"], t["presupuesto"], cfg_nombre=t.get("cfg_nombre"),
                       sin_dentellon=bool(t.get("sin_dentellon", False)), ampliado=bool(t.get("ampliado", True)),
                       beta_final=True, guardar_log=log, cfg=t.get("cfg"))
    fila["id"] = t["id"]
    fila["bloque"] = t["bloque"]
    for k in ("config_id", "config_origen"):
        if k in t:
            fila[k] = t[k]
    fila["cfg_hash"] = cc.hash_contenido(dict(cfg=t.get("cfg"), alg=t["alg"]))[:12]
    fila["procesos"] = t.get("procesos", 1)
    fila["pid"] = os.getpid()
    fila["t_wall_total_s"] = round(time.perf_counter() - t0, 3)
    fila["fin"] = cc.ahora()
    fila["smoke"] = int(bool(t.get("smoke", False)))
    cc.escribir_json_atomico(ruta_json(salida, t["id"]), fila)
    return dict(id=t["id"], t_wall=fila["t_wall_total_s"], factible=fila.get("factible_final"), evals=fila["evaluaciones"],
                costo=fila["costo"], cpu_ms=fila["t_cpu_por_eval_ms"])


def consolidar(salida, nombre="corridas.csv"):
    import pandas as pd
    filas = []
    for p in sorted(glob.glob(os.path.join(salida, "runs", "*.json"))):
        try:
            filas.append(json.load(open(p, encoding="utf-8")))
        except Exception:
            continue                                  # JSON truncado: no cuenta (se repetirá)
    if not filas:
        return None
    df = pd.DataFrame(filas)
    out = os.path.join(salida, nombre)
    tmp = out + ".tmp"
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, out)
    return df


def manifiesto(salida, tareas, extra, forzar):
    mot, dat = cc.sha_motor()
    hash_tareas = cc.hash_contenido(dict(ids=sorted(t["id"] for t in tareas), pres=sorted({t["presupuesto"] for t in tareas}),
                                         cfg=sorted(cc.hash_contenido(dict(c=t.get("cfg"))) for t in tareas)))
    nuevo = dict(creado=cc.ahora(), sha256_motor=mot, sha256_datos=dat, hash_tareas=hash_tareas,
                 n_tareas=len(tareas), entorno=cc.entorno(), **extra)
    p = os.path.join(salida, "MANIFIESTO.json")
    if os.path.exists(p):
        viejo = json.load(open(p, encoding="utf-8"))
        problemas = []
        if viejo.get("sha256_motor") != mot or viejo.get("sha256_datos") != dat:
            problemas.append("el motor o los datos cambiaron desde que empezó la campaña")
        if viejo.get("hash_tareas") != hash_tareas:
            problemas.append("la lista de tareas (o la configuración) es distinta de la que empezó")
        if problemas and not forzar:
            raise RuntimeError("No se puede reanudar: " + "; ".join(problemas) + ". Use otra carpeta de salida o --forzar.")
        viejo.setdefault("reanudaciones", []).append(dict(fecha=cc.ahora(), problemas=problemas))
        cc.escribir_json_atomico(p, viejo)
        return viejo
    cc.escribir_json_atomico(p, nuevo)
    return nuevo


def ejecutar(tareas, salida, procesos=8, extra=None, forzar=False, aleatorizar=True, silencioso=False):
    os.makedirs(os.path.join(salida, "runs"), exist_ok=True)
    for tmp in glob.glob(os.path.join(salida, "runs", "*.tmp")) + glob.glob(os.path.join(salida, "*.tmp")):
        try:
            os.remove(tmp)                                 # restos de un corte de luz
        except OSError:
            pass
    ids = [t["id"] for t in tareas]
    assert len(ids) == len(set(ids)), "ids de tarea repetidos"
    manifiesto(salida, tareas, extra or {}, forzar)
    tareas = list(tareas)
    if aleatorizar:
        random.Random(cc.SEMILLA_ORDEN).shuffle(tareas)    # orden aleatorio con semilla fija (Protocolo, «Ejecución»)
    pendientes = [t for t in tareas if not completa(t, salida)]
    total = len(tareas)
    print(f"[{cc.ahora()}] tareas totales {total}; ya completas {total - len(pendientes)}; pendientes {len(pendientes)}; "
          f"procesos {procesos}; salida {salida}", flush=True)
    for t in pendientes:
        t["procesos"] = procesos
    log = open(os.path.join(salida, "registro.log"), "a", encoding="utf-8")
    log.write(f"[{cc.ahora()}] inicio/reanudación: pendientes {len(pendientes)} de {total}, procesos {procesos}\n"); log.flush()
    t_ini = time.perf_counter()
    hechas = 0
    ya = total - len(pendientes)
    reinicios = 0
    while pendientes:
        ex = ProcessPoolExecutor(max_workers=procesos)
        futs = {ex.submit(trabajo, t, salida): t for t in pendientes}
        try:
            for f in as_completed(futs):
                r = f.result()
                hechas += 1
                transc = time.perf_counter() - t_ini
                restantes = total - ya - hechas
                eta_h = (transc / hechas * restantes) / 3600 if hechas else float("nan")
                linea = (f"[{cc.ahora()}] {ya + hechas}/{total} {r['id']} factible={r['factible']} "
                         f"costo={r['costo']} {r['cpu_ms']} ms/ev t={r['t_wall']}s  ETA ~{eta_h:.2f} h")
                log.write(linea + "\n"); log.flush()
                if not silencioso:
                    print(linea, flush=True)
                if hechas % 25 == 0:
                    consolidar(salida)
            pendientes = []
        except BrokenProcessPool:
            reinicios += 1
            msg = f"[{cc.ahora()}] un proceso hijo murio. reinicio {reinicios}/6 del pool"
            print(msg, flush=True); log.write(msg + "\n"); log.flush()
            ex.shutdown(wait=False, cancel_futures=True)
            if reinicios > 6:
                raise
            pendientes = [t for t in pendientes if not completa(t, salida)]
            ya = total - len(pendientes)                             # completas en disco
            hechas = 0
            continue
        except KeyboardInterrupt:
            ex.shutdown(wait=False, cancel_futures=True)
            print("Interrumpido. Lo hecho queda guardado; vuelva a lanzar el mismo comando para reanudar.", flush=True)
            raise
        finally:
            ex.shutdown(wait=True, cancel_futures=False)
    df = consolidar(salida)
    msg = f"[{cc.ahora()}] terminado: {0 if df is None else len(df)} corridas en {salida}\\corridas.csv; {(time.perf_counter() - t_ini) / 3600:.3f} h de pared"
    print(msg, flush=True); log.write(msg + "\n"); log.close()
    return df


def tarea(bloque, caso, esc, alg, semilla, presupuesto, cfg, ampliado=True, sin_dentellon=False, cfg_nombre=None, **extra):
    tid = f"{bloque}__{caso}__{esc}__{alg}__{semilla}" + (f"__{extra['config_id']}" if "config_id" in extra else "")
    d = dict(id=tid, bloque=bloque, caso=caso, esc=esc, alg=alg, semilla=int(semilla), presupuesto=int(presupuesto), cfg=cfg,
             ampliado=bool(ampliado), sin_dentellon=bool(sin_dentellon), cfg_nombre=cfg_nombre)
    d.update(extra)
    return d

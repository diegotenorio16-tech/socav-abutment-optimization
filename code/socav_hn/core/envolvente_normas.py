# -*- coding: utf-8 -*-
"""
core/envolvente_normas.py

Opción de norma "Ambas: MTC 2018 y AASHTO LRFD 2020 (envolvente)", la opción
por defecto de la interfaz: el diseño debe cumplir A LA VEZ el Manual de
Puentes MTC 2018 y AASHTO LRFD 2020.

Cómo se hace, sin tocar el motor ni el orquestador (los importan las campañas
estadísticas en curso):

* Optimizar: durante la corrida se sustituye, bajo el mismo candado del
  orquestador, la función de evaluación del motor (diseno_estribo.evaluar_diseno)
  por una envolvente que evalúa cada diseño candidato DOS veces, con
  norma = "MTC2018" y con norma = "AASHTO2020", y devuelve la violación mayor
  (un diseño es factible solo si cumple las dos) y el costo mayor. El
  orquestador guarda esa función como "original" al empezar y la restituye al
  terminar; aquí se restituye la verdadera al salir. GA, PSO y GWO, la
  continuación sin factibles, el refinamiento local y el ajuste de
  factibilidad trabajan así, sin cambios, sobre la envolvente.
* Resultado: el diseño encontrado se verifica con cada norma
  (orquestador.verificar_diseno) y se arma un resultado con las dos columnas
  (por_norma), la envolvente de D/C por verificación (el máximo de las dos),
  la que gobierna en cada norma y el veredicto "Cumple ambas normas",
  "Cumple solo ..." o "No cumple".

El caso (CasoDiseno) viaja con norma = "MTC2018" (el validador del motor solo
acepta una norma) y con el atributo ambas_normas = True, que pone la interfaz.
"""
from __future__ import annotations

import math
import time

AMBAS = "AMBAS"
MTC = "MTC2018"
AASHTO = "AASHTO2020"
ORDEN = (MTC, AASHTO)
NOMBRE_CORTO = {MTC: "MTC 2018", AASHTO: "AASHTO 2020"}
NOMBRE_LARGO = {MTC: "Manual de Puentes MTC 2018", AASHTO: "AASHTO LRFD 2020"}
TEXTO_AMBAS = "Ambas: MTC 2018 y AASHTO LRFD 2020 (envolvente)"
NORMA_TEXTO_AMBAS = ("Normas: Manual de Puentes MTC 2018 y AASHTO LRFD 2020 a la vez "
                     "(en cada verificación gobierna la más exigente)")

TEXTO_OTRA_CIMENTACION = (
    "Con zapata superficial el programa no encontró una solución para estos datos. Considere otra solución de "
    "cimentación (por ejemplo, cimentación profunda con pilotes o caissons) o revise los datos del sitio "
    "(estudio de suelos, aceleración sísmica PGA, nivel de agua NAME y socavación). También puede probar con más "
    "iteraciones u otro algoritmo.")


# ------------------------------------------------------------------ marca en el caso
def es_ambas(caso) -> bool:
    return bool(getattr(caso, "ambas_normas", False))


def marcar(caso, ambas: bool = True):
    """Marca el caso como "ambas normas" (y le pone norma = MTC2018 con un
    material de apoyo, que el motor exige para el Manual)."""
    if ambas:
        if getattr(caso, "norma", None) != MTC or not getattr(caso, "suelo_mtc", None):
            caso = caso.copiar(norma=MTC, suelo_mtc=getattr(caso, "suelo_mtc", None) or "arena")
    try:
        caso.ambas_normas = bool(ambas)
    except Exception:  # noqa: BLE001
        pass
    return caso


def copiar(caso, **cambios):
    """caso.copiar() conservando la marca de ambas normas."""
    nuevo = caso.copiar(**cambios)
    if es_ambas(caso):
        try:
            nuevo.ambas_normas = True
        except Exception:  # noqa: BLE001
            pass
    return nuevo


def caso_con_norma(caso, norma: str):
    if norma == MTC:
        return caso.copiar(norma=MTC, suelo_mtc=getattr(caso, "suelo_mtc", None) or "arena")
    return caso.copiar(norma=AASHTO)


# ------------------------------------------------------------------ evaluación envolvente
def evaluador_envolvente(evaluar_original):
    """(costo, violación, info) envolvente de las dos normas para un diseño q."""
    def envoltura(q, *args, **kwargs):
        qm = dict(q)
        qm["norma"] = MTC
        if not qm.get("suelo_mtc"):
            qm["suelo_mtc"] = "arena"
        qa = dict(q)
        qa["norma"] = AASHTO
        c1, v1, i1 = evaluar_original(qm, *args, **kwargs)
        c2, v2, i2 = evaluar_original(qa, *args, **kwargs)
        v1 = float(v1) if (v1 == v1) else 10.0
        v2 = float(v2) if (v2 == v2) else 10.0
        v = max(v1, v2)
        c = max(float(c1), float(c2))
        info = None
        if i1 is not None or i2 is not None:
            info = dict(i1 or {})
            info["por_norma"] = {MTC: i1, AASHTO: i2}
            info["viol_por_norma"] = {MTC: v1, AASHTO: v2}
        return c, v, info
    return envoltura


def ejecutar_optimizacion(algoritmo: str, caso, *, n_mc_beta: int = 1_000_000,
                          calcular_beta_estatico: bool = True, **kwargs) -> dict:
    """Igual que backend.orquestador.ejecutar_optimizacion(), pero cada diseño
    candidato debe cumplir las dos normas. Devuelve el resultado con las dos
    columnas (ver resultado_ambas)."""
    from backend import orquestador as o
    de = o.de
    t0 = time.time()
    caso_m = marcar(caso, True)
    with o._CANDADO:                                   # RLock: el orquestador lo vuelve a tomar
        ev_verdadero = de.evaluar_diseno
        de.evaluar_diseno = evaluador_envolvente(ev_verdadero)
        try:
            # β final con pocas muestras: el β que se informa se calcula abajo, con cada norma
            r_opt = o.ejecutar_optimizacion(algoritmo, caso_m, n_mc_beta=2_000, calcular_beta_estatico=False,
                                            **kwargs)
        finally:
            de.evaluar_diseno = ev_verdadero
        geom = dict(r_opt.get("mejor_diseno") or {})
        res = resultado_ambas(caso_m, geom, n_mc_beta=n_mc_beta, calcular_beta_estatico=calcular_beta_estatico,
                              base=r_opt)
        if not res["cumple"]:
            res = _completar_factibilidad(algoritmo, caso_m, res, r_opt, n_mc_beta, calcular_beta_estatico, kwargs)
    res["tiempo_s"] = time.time() - t0
    return res


def _completar_factibilidad(algoritmo, caso_m, res, r_opt, n_mc_beta, calcular_beta_estatico, kwargs):
    """Si la búsqueda con la envolvente terminó sin un diseño que cumpla las dos normas:
    1) reparación local con la envolvente desde el mejor diseño encontrado (mueve una medida
       de la grilla hasta 6 pasos o dos medidas a la vez hasta 3 pasos cada una, bajando la
       violación ronda a ronda y luego el costo, con las mismas reglas de Deb);
    2) si no basta, segunda vía: se optimiza con la norma que falla, sola, y se repara con
       la envolvente desde su óptimo (el conjunto factible de las dos normas está contenido
       en el de cada una). Nunca se relaja ninguna verificación."""
    from backend import orquestador as o
    cb = kwargs.get("callback_progreso")

    def aviso(**info):
        if cb is not None:
            try:
                cb(0, kwargs.get("iteraciones") or 0, dict(costo=None, violacion=res.get("violacion"), factible=False,
                                                           evaluaciones=None, continua=True, **info))
            except Exception:  # noqa: BLE001
                pass
    falta = 100 * float(res.get("violacion") or 0)
    aviso(reparacion=True)
    g, n_ev = reparar_envolvente(caso_m, dict(r_opt.get("mejor_diseno") or {}))
    if g is not None:
        cand = resultado_ambas(caso_m, g, n_mc_beta=n_mc_beta, calcular_beta_estatico=calcular_beta_estatico,
                               base=r_opt)
        if cand["cumple"]:
            cand["segunda_via"] = dict(norma=None, evaluaciones=n_ev, texto=(
                f"al mejor diseño de la búsqueda con las dos normas le faltaba {falta:.2f} % para cumplir; una "
                f"reparación local con las dos normas ({n_ev} diseños evaluados) llevó al más barato que cumple"))
            return cand
    for n in [x for x in ORDEN if not res["cumple_por_norma"].get(x)]:
        aviso(segunda_via=NOMBRE_CORTO[n])
        r_n = o.ejecutar_optimizacion(algoritmo, caso_con_norma(caso_m, n), n_mc_beta=2_000,
                                      calcular_beta_estatico=False, **kwargs)
        g_n = dict(r_n.get("mejor_diseno") or {})
        cand = resultado_ambas(caso_m, g_n, n_mc_beta=n_mc_beta, calcular_beta_estatico=calcular_beta_estatico,
                               base=r_n)
        n_ev = 0
        if not cand["cumple"]:
            g2, n_ev = reparar_envolvente(caso_m, g_n)
            if g2 is None:
                continue
            cand = resultado_ambas(caso_m, g2, n_mc_beta=n_mc_beta, calcular_beta_estatico=calcular_beta_estatico,
                                   base=r_n)
        if cand["cumple"]:
            otra = NOMBRE_LARGO[[x for x in ORDEN if x != n][0]]
            cand["segunda_via"] = dict(norma=n, evaluaciones=n_ev, texto=(
                f"la búsqueda con las dos normas a la vez quedó a {falta:.2f} % de cumplir; se optimizó con "
                f"{NOMBRE_LARGO[n]} (la que gobernaba) y su diseño se ajustó para cumplir también {otra}"
                if n_ev else
                f"la búsqueda con las dos normas a la vez quedó a {falta:.2f} % de cumplir; se optimizó con "
                f"{NOMBRE_LARGO[n]} (la que gobernaba) y su diseño óptimo cumple también {otra}"))
            return cand
    return res


def reparar_envolvente(caso_m, geom: dict, max_rondas: int = 25, max_paso: int = 6, paso_par: int = 3):
    """Búsqueda local con la envolvente de las dos normas desde la geometría `geom`, en la
    misma grilla del optimizador y con los mismos parches del motor (precios, cota de
    terreno, f'c, fy, γw, β objetivo) y las mismas restricciones (desplante, asiento N).
    Devuelve (geometría que cumple las dos normas, evaluaciones) o (None, evaluaciones)."""
    import itertools
    import numpy as np
    from backend import orquestador as o
    from core.memoria_calculo import _parches_motor, preparar_caso_motor
    de = o.de
    cd = caso_m.a_dict()
    q, info = preparar_caso_motor(cd, {"mejor_diseno": geom})
    sp = o.espacio_ciclopeo(de.espacio(q, muro=False), bool(cd.get("permitir_ciclopeo", False)), q)
    claves = list(sp)
    ub = np.array([len(v) - 1 for v in sp.values()])
    x = np.array([int(np.argmin(np.abs(np.asarray(sp[k], float) - float(geom.get(k, q.get(k, 0.0)) or 0.0))))
                  for k in claves], float)
    n_ev = 0
    with o._CANDADO, _parches_motor(info) as (de_, m):
        beta0 = de.BETA_GA
        ev_v = de.evaluar_diseno
        try:
            de.BETA_GA = float(info["beta_obj"]) + 0.05
            ev = o._con_memoria(o._envolver_con_desplante(o._envolver_con_criterio(
                evaluador_envolvente(ev_v), info["criterio"])), claves)

            def evaluar(y):
                nonlocal n_ev
                n_ev += 1
                c, v, _ = ev(de.decodificar(q, sp, y))
                return (c, v)
            mejor = evaluar(x)
            libres = [i for i in range(len(claves)) if ub[i] > 0]
            for _ in range(max_rondas):
                if mejor[1] == 0:
                    break
                cand = None
                movs = [((i, d),) for i in libres for d in range(-max_paso, max_paso + 1) if d]
                pasos_par = [d for d in range(-paso_par, paso_par + 1) if d]
                movs += [((i, a), (j, b)) for i, j in itertools.combinations(libres, 2)
                         for a in pasos_par for b in pasos_par]
                for mv in movs:
                    y = x.copy()
                    for i, d in mv:
                        y[i] = min(max(y[i] + d, 0), ub[i])
                    if np.array_equal(y, x):
                        continue
                    f = evaluar(y)
                    if cand is None or de.mejor(f, cand[0]):
                        cand = (f, y)
                if cand is None or not de.mejor(cand[0], mejor):
                    break
                mejor, x = cand
            if mejor[1] > 0:
                return None, n_ev
            mejor, x = o._refinar_local(q, sp, x, mejor, lambda qq: ev(qq))
        finally:
            de.evaluar_diseno = ev_v
            de.BETA_GA = beta0
    if mejor[1] > 0:
        return None, n_ev
    qq = de.decodificar(q, sp, x)
    return {k: float(qq[k]) for k in claves + ["bdent"]}, n_ev


def _verificar_con(caso, norma: str, geom: dict, n_mc_beta: int, calcular_beta_estatico: bool) -> dict:
    from backend import orquestador as o
    c = caso_con_norma(caso, norma)
    if geom:
        cambios = {k: float(v) for k, v in geom.items() if k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov",
                                                                  "hdent", "bdent")}
        c = c.copiar(**cambios)
    try:
        r = o.verificar_diseno(c, n_mc_beta=n_mc_beta, calcular_beta_estatico=calcular_beta_estatico)
    except ValueError as exc:                          # geometría imposible (solo en diseños infactibles)
        return dict(cumple=False, motivos=[str(exc)], consejos=[], dc_detalle={}, dc_max=float("nan"),
                    dc_max_etiqueta="", error=str(exc), norma=norma, norma_texto="Norma: " + NOMBRE_LARGO[norma])
    r["norma"] = norma
    r["norma_texto"] = "Norma: " + NOMBRE_LARGO[norma]
    return r


def verificar_diseno(caso, n_mc_beta: int = 1_000_000, calcular_beta_estatico: bool = True) -> dict:
    """Modo Verificar con las dos normas lado a lado (mismo diseño del Paso 2)."""
    t0 = time.time()
    res = resultado_ambas(marcar(caso, True), None, n_mc_beta=n_mc_beta,
                          calcular_beta_estatico=calcular_beta_estatico, base=None)
    res["tiempo_s"] = time.time() - t0
    return res


def resultado_ambas(caso, geom, n_mc_beta=1_000_000, calcular_beta_estatico=True, base=None) -> dict:
    """Verifica el diseño con cada norma y arma el resultado con las dos columnas.
    base = resultado de la optimización (historial, parámetros...) o None (modo Verificar)."""
    por = {n: _verificar_con(caso, n, geom, n_mc_beta, calcular_beta_estatico) for n in ORDEN}
    rm, ra = por[MTC], por[AASHTO]
    # ---- envolvente de D/C por verificación (máximo de las dos normas)
    claves = list(dict.fromkeys(list((rm.get("dc_detalle") or {})) + list((ra.get("dc_detalle") or {}))))
    env, gob_por_clave = {}, {}
    for k in claves:
        vm = (rm.get("dc_detalle") or {}).get(k)
        va = (ra.get("dc_detalle") or {}).get(k)
        cands = [(v, n) for v, n in ((vm, MTC), (va, AASHTO)) if v is not None]
        v, n = max(cands, key=lambda t: t[0])
        env[k], gob_por_clave[k] = float(v), n
    norma_dc = MTC if float(rm.get("dc_max", -1) or -1) >= float(ra.get("dc_max", -1) or -1) else AASHTO
    r_gob = por[norma_dc]
    cumple_m, cumple_a = bool(rm.get("cumple")), bool(ra.get("cumple"))
    cumple = cumple_m and cumple_a
    # β: el menor de las dos normas en cada modo de falla
    betas_s, betas_s_det, betas_e, betas_e_det = {}, {}, {}, {}
    for clave_b, clave_det, dst, dst_det in (("betas_sismo", "betas_sismo_detalle", betas_s, betas_s_det),
                                             ("betas_estatico", "betas_estatico_detalle", betas_e, betas_e_det)):
        for n in ORDEN:
            for k, b in (por[n].get(clave_b) or {}).items():
                if k not in dst or b < dst[k]:
                    dst[k] = b
                    dst_det[k] = (por[n].get(clave_det) or {}).get(k)
    # costo, acero y cantidades: los de la norma que pide más (en la práctica son iguales)
    def _costo(r):
        c = r.get("costo")
        return float(c) if c is not None else -1.0
    r_costo = max((rm, ra), key=_costo)
    motivos, consejos = [], []
    for n in ORDEN:
        for x in por[n].get("motivos") or []:
            motivos.append(f"{NOMBRE_CORTO[n]}: {x}")
        for x in por[n].get("consejos") or []:
            if x not in consejos:
                consejos.append(x)
    res = dict(base or {})
    if base is None:
        res.update({k: r_gob.get(k) for k in ("modo", "algoritmo", "caso_nombre", "lado_estribo", "mejor_diseno",
                                              "historial", "parametros", "avisos_motor", "datos_usados",
                                              "criterio", "beta_objetivo")
                    if k in r_gob})
    else:
        res.pop("modo", None)
        if r_gob.get("mejor_diseno"):
            # la geometría que se verificó (puede venir de la reparación local o de la segunda vía)
            res["mejor_diseno"] = dict(r_gob["mejor_diseno"])
        par = dict(res.get("parametros") or {})
        par["n_mc_beta"] = n_mc_beta
        res["parametros"] = par
    res.update(
        norma=AMBAS,
        norma_texto=NORMA_TEXTO_AMBAS,
        por_norma=por,
        cumple_por_norma={MTC: cumple_m, AASHTO: cumple_a},
        veredicto_normas=veredicto(cumple_m, cumple_a),
        cumple=cumple,
        dc_detalle=env,
        dc_norma_por_clave=gob_por_clave,
        dc_max=float(r_gob.get("dc_max", float("nan"))),
        dc_max_etiqueta=r_gob.get("dc_max_etiqueta", ""),
        dc_max_norma=norma_dc,
        dc_no_aplica=r_gob.get("dc_no_aplica") or {},
        dc_volteo=r_gob.get("dc_volteo") or {},
        desplante=rm.get("desplante") or ra.get("desplante"),
        filas_extra=r_gob.get("filas_extra") or [],
        estructural=r_costo.get("estructural"),
        costo_desglose=r_costo.get("costo_desglose"),
        cantidades=r_costo.get("cantidades"),
        costo=(r_costo.get("costo") if cumple else None),
        costo_sin_filtrar=r_costo.get("costo"),
        betas_sismo=betas_s or None, betas_sismo_detalle=betas_s_det or None,
        betas_estatico=betas_e or None, betas_estatico_detalle=betas_e_det or None,
        motivos=motivos,
        consejos=consejos,
    )
    if betas_s:
        res["beta_min"] = min(betas_s.get(k, 99.0) for k in ("sli", "ecc", "bea"))
    if base is not None:
        # violación del optimizador (envolvente); si las verificaciones dicen otra cosa, mandan ellas
        if cumple:
            res["violacion"] = 0.0
        elif float(res.get("violacion", 0) or 0) <= 0:
            res["violacion"] = 1e-3
    else:
        res["violacion"] = 0.0 if cumple else float(len(motivos))
    if not cumple:
        res["mensaje_sin_solucion"] = mensaje_sin_solucion(res)
        res["consejo_sin_solucion"] = mensaje_sin_solucion(res, solo_consejo=True)
    return res


def veredicto(cumple_m: bool, cumple_a: bool) -> str:
    if cumple_m and cumple_a:
        return "Cumple ambas normas"
    if cumple_m:
        return "Cumple solo el Manual MTC 2018 (no cumple AASHTO LRFD 2020)"
    if cumple_a:
        return "Cumple solo AASHTO LRFD 2020 (no cumple el Manual MTC 2018)"
    return "No cumple ninguna de las dos normas"


# ------------------------------------------------------------------ textos
def _etq(clave: str) -> str:
    try:
        from ui.pantalla_optimizacion import etiqueta_dc_humana
        t = etiqueta_dc_humana(clave)
        return t.split(" [")[0]
    except Exception:  # noqa: BLE001
        return clave


COMBO_CORTO = {"RES_Ia": "Resistencia Ia", "RES_Ib": "Resistencia Ib", "EV_I_LL0": "Evento Extremo I sin carga viva",
               "EV_I": "Evento Extremo I", "SERV_I": "Servicio I"}
TIPO_CORTO = {"DC_e": "excentricidad", "DC_desl": "deslizamiento", "DC_q": "capacidad portante",
              "DC_interfaz": "corte en la interfaz zapata-ciclópeo", "DC_volteo": "volteo"}


def etiqueta_corta(clave: str) -> str:
    """'CON_EV_I_LL0_DC_desl' -> 'deslizamiento en Evento Extremo I sin carga viva'."""
    partes = clave.split("_", 1)
    if len(partes) == 2 and partes[0] in ("CON", "SIN"):
        for combo in sorted(COMBO_CORTO, key=len, reverse=True):
            if partes[1].startswith(combo + "_"):
                tipo = partes[1][len(combo) + 1:]
                if tipo in TIPO_CORTO:
                    return (f"{TIPO_CORTO[tipo]} en {COMBO_CORTO[combo]}"
                            + (" (etapa constructiva, sin tablero)" if partes[0] == "SIN" else ""))
    return _etq(clave)


def que_falla(r: dict, maximo: int = 3) -> list:
    """Verificaciones que no cumplen en un resultado de una sola norma (texto claro)."""
    out = []
    for k, v in sorted((r.get("dc_detalle") or {}).items(), key=lambda kv: -kv[1]):
        if 1.0 < v < 99.0:
            out.append(f"{etiqueta_corta(k)} (D/C = {v:.2f})")
        if len(out) >= maximo:
            break
    otros = [m for m in (r.get("motivos") or []) if not m.startswith("D/C máx")]
    for m in otros:
        if len(out) >= maximo + 2:
            break
        out.append(m)
    if r.get("error"):
        out.append(r["error"])
    return out


def gobierna(r: dict) -> str:
    """Verificación que gobierna en una norma: 'texto (D/C = x.xx)'."""
    det = r.get("dc_detalle") or {}
    if not det:
        return "-"
    k, v = max(det.items(), key=lambda kv: kv[1])
    return f"{etiqueta_corta(k)} (D/C = {v:.3f})"


def mensaje_sin_solucion(res: dict, solo_consejo: bool = False) -> str:
    """Mensaje claro cuando no hay diseño que cumpla las dos normas."""
    por = res.get("por_norma") or {}
    partes = []
    for n in ORDEN:
        r = por.get(n) or {}
        if r.get("cumple"):
            continue
        f = que_falla(r)
        partes.append(f"{NOMBRE_LARGO[n]}: " + ("; ".join(f) if f else "no cumple"))
    cab = ("No se encontró un diseño que cumpla a la vez el Manual de Puentes MTC 2018 y AASHTO LRFD 2020 con "
           "estos datos.")
    vered = res.get("veredicto_normas", "")
    if vered.startswith("Cumple solo"):
        cab += f" El mejor diseño encontrado {vered[0].lower()}{vered[1:]}."
    if solo_consejo:
        return cab + " " + TEXTO_OTRA_CIMENTACION
    lo_impide = (" Lo impide: " + " | ".join(partes) + ".") if partes else ""
    return cab + lo_impide + " " + TEXTO_OTRA_CIMENTACION


def filas_dos_normas(res: dict) -> list:
    """[(clave, etiqueta, D/C MTC o None, D/C AASHTO o None)] ordenadas por la envolvente."""
    por = res.get("por_norma") or {}
    dm = (por.get(MTC) or {}).get("dc_detalle") or {}
    da = (por.get(AASHTO) or {}).get("dc_detalle") or {}
    claves = list(dict.fromkeys(list(dm) + list(da)))
    claves.sort(key=lambda k: -max(dm.get(k, 0.0), da.get(k, 0.0)))
    return [(k, _etq(k), dm.get(k), da.get(k)) for k in claves]


def resumen_normas(res: dict) -> list:
    """[(norma corta, veredicto, D/C máx, gobierna, β mín con sismo)] para los recuadros."""
    out = []
    for n in ORDEN:
        r = (res.get("por_norma") or {}).get(n) or {}
        bs = r.get("betas_sismo") or {}
        vals = [bs[k] for k in ("sli", "ecc", "bea") if k in bs]
        out.append((NOMBRE_CORTO[n], "Cumple" if r.get("cumple") else "No cumple",
                    r.get("dc_max", float("nan")), gobierna(r), min(vals) if vals else None))
    return out


def resultado_para_memoria(res: dict, norma: str = MTC) -> dict:
    """Resultado de UNA norma (con el historial y los parámetros de la corrida)
    para la memoria paso a paso; conserva por_norma para la tabla de
    corroboración con las dos normas."""
    r_n = dict((res.get("por_norma") or {}).get(norma) or {})
    out = dict(res)
    for k in ("dc_detalle", "dc_max", "dc_max_etiqueta", "dc_no_aplica", "dc_volteo", "desplante", "filas_extra",
              "estructural", "costo_desglose", "cantidades", "betas_sismo", "betas_sismo_detalle", "betas_estatico",
              "betas_estatico_detalle", "beta_min", "avisos_motor", "datos_usados"):
        if k in r_n:
            out[k] = r_n[k]
    if res.get("modo") != "verificacion":
        out.pop("modo", None)
        out["motivos"] = res.get("motivos") or []
    out["norma_memoria"] = norma
    return out


def es_finito(x) -> bool:
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False

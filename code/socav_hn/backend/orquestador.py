# -*- coding: utf-8 -*-
"""
backend/orquestador.py
Capa desacoplada de la UI (Fase 1) que envuelve los optimizadores del motor
congelado (backend/motor/diseno_estribo.py: ga(), pso() y, cuando exista,
gwo()) con una funcion comun ejecutar_optimizacion(), un callback de
progreso iteracion-a-iteracion y un resultado estandarizado.

NO modifica nada de backend/motor/ (los 5 scripts siguen siendo una copia
congelada, sin editar: motor_estribo.py, confiabilidad.py, diseno_estribo.py,
datos_ejemplo.py y validacion_articulos.py -- este ultimo se copio en
Fase 1 porque diseno_estribo.py lo importa a nivel de modulo, `import
validacion_articulos as va`, y sin esa copia el import de diseno_estribo.py
rompe; ver la nota pendiente que dejo config.py en Fase 0).

criterio adoptado ( posteriores al documento de arquitectura
material no publicado) incorporadas aqui:

  1. Entrada de proposito general: ejecutar_optimizacion() recibe un dict
     (o un core.caso.CasoDiseno) con TODAS las variables editables -- no
     esta atado a ejemplo. "Cargar caso ejemplo" (CasoDiseno.desde_ejemplo)
     es solo una precarga de valores documentados; el usuario puede
     sobrescribir cualquier campo para correr otro puente.
  2. Las cargas de la superestructura (PDC, PDW, PLL+IM, BR) NO se
     recalculan aqui: son datos de entrada que el caso ya trae calculados
     externamente (ver core.caso.NOTA_CARGA_PEATONAL).
  3. Tres optimizadores: 'ga' y 'pso' (de diseno_estribo.py, ya congelados) y
     'gwo', conectado el  -- la funcion gwo() de
     material no publicado (Mirjalili, Mirjalili & Lewis,
     2014) se copio SIN modificar a backend/motor/gwo.py (mismo patron de
     "copia congelada" que los otros 5 scripts de backend/motor/) y este
     modulo la registra automaticamente al importarse (ver
     `registrar_gwo(_gwo_mod.gwo)` mas abajo), asi que
     `ejecutar_optimizacion('gwo', caso, ...)` funciona desde el arranque,
     igual que 'ga' y 'pso', sin que la UI tenga que llamar
     registrar_gwo() por su cuenta. registrar_gwo() se deja publica solo
     para permitir, en pruebas, sustituir la implementacion registrada
     (misma firma que ga()/pso(): fn(P, sp, n=<pop>, its=<iters>,
     seed=<seed>) -> ((costo, viol), X_idx), hist_df).

Nota de implementacion sobre el callback de progreso ("iteracion a
iteracion", pensado para una QThread con QProgressBar en la futura UI):
ga() y pso() en backend/motor/diseno_estribo.py NO tienen un parametro de
callback (son un bucle cerrado, sin hook) y la instruccion de la tarea es no
modificarlos. En vez de reimplementar sus operadores (riesgo de que el
resultado deje de ser "el mismo motor"), este modulo intercepta en tiempo de
ejecucion la funcion global `evaluar_diseno` del modulo `diseno_estribo`
(monkeypatch temporal, restaurado en un finally; el .py en disco no se
toca). Como ga()/pso() llaman a `evaluar_diseno(q)` resolviendo ese nombre
en el namespace del modulo en cada llamada (no es un parametro por
defecto), interceptarlo cuenta evaluaciones reales y permite emitir el
callback aproximadamente una vez por generacion/iteracion (cada `pop` o `n`
evaluaciones), con el mejor costo/violacion visto hasta ese punto -- esto SI
es progreso en vivo durante el calculo, no un replay posterior del
historial.
"""
from __future__ import annotations

import os
import sys
import math
import threading
import time
import functools
import copy
from typing import Callable, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(HERE)
for _p in (PROJECT_ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# El propio backend/motor/diseno_estribo.py (congelado) hace
# sys.path.insert(0, HERE) con su propio HERE = backend/motor/, asi que al
# importarlo sus imports internos ("import motor_estribo", "import
# datos_ejemplo", "import confiabilidad", "import validacion_articulos")
# resuelven dentro de backend/motor/ sin que este archivo los toque.
from backend.motor import diseno_estribo as de
from backend.motor import datos_ejemplo as dp
from backend.motor import confiabilidad as cf

# Correccion  (cierre del software, punto 1): backend/motor/gwo.py
# hace `import diseno_estribo as de` (nombre de modulo SIN paquete). Como
# backend/motor/ esta en sys.path, Python cargaba un SEGUNDO objeto-modulo
# "diseno_estribo", distinto de "backend.motor.diseno_estribo" (el `de` de
# aqui). Este archivo parchea PU, Z_TERRENO y evaluar_diseno solo en `de`,
# asi que GWO ignoraba los costos unitarios y la cota de terreno del usuario
# (usaba los de fabrica: Z_TERRENO = 3496.00) y su barra de progreso no
# avanzaba (el callback vive en el evaluar_diseno parcheado). Se registra el
# MISMO objeto-modulo bajo el nombre corto ANTES de importar gwo.py, y ademas
# se reasigna gwo.de por si "diseno_estribo" ya estuviera cargado por otra
# via. backend/motor/gwo.py no se modifica.
sys.modules.setdefault("diseno_estribo", de)
from backend.motor import gwo as _gwo_mod  # noqa: E402
_gwo_mod.de = de
from core.validador import caso_tiene_errores_bloqueantes, validar_parametros_optimizador

try:
    import config as _config
    BETA_OBJETIVO = _config.BETA_OBJETIVO
except Exception:  # pragma: no cover - permite usar este modulo sin config.py
    BETA_OBJETIVO = 3.0


# ------------------------------------------------------------- gancho GWO
_GWO_FN = None


def registrar_gwo(fn_gwo: Callable) -> None:
    """Registra la funcion gwo() del tercer optimizador (implementado en
    gwo.py) para
    que ejecutar_optimizacion('gwo', ...) funcione. Firma esperada, igual a
    ga()/pso(): fn(P, sp, n=<pop>, its=<iters>, seed=<seed>) ->
    ((costo, viol), X_idx), hist_df. No se llama a esta funcion desde este
    archivo; es responsabilidad de main.py (o de un script de prueba)
    importar el gwo() externo y registrarlo una vez que el proyecto confirme que
    esta listo."""
    global _GWO_FN
    _GWO_FN = fn_gwo


def gwo_disponible() -> bool:
    return _GWO_FN is not None


ALGORITMOS_DISPONIBLES = ("ga", "pso", "gwo")

# Registro automatico de GWO: backend/motor/gwo.py es la copia
# congelada, sin modificar, de la funcion gwo() de
# material no publicado. Se registra aqui mismo (en vez de
# dejarlo pendiente de que main.py/la UI llame registrar_gwo()) para que
# ejecutar_optimizacion('gwo', ...) funcione igual que 'ga'/'pso' desde que se
# importa este modulo.
registrar_gwo(_gwo_mod.gwo)


# ------------------------------------------------------- callback en vivo
def _envolver_con_progreso(evaluar_diseno_original, tamano_poblacion, total_iter, callback):
    """Monkeypatch temporal de diseno_estribo.evaluar_diseno: cuenta
    evaluaciones reales y llama a callback(iteracion, total_iter, info) cada
    `tamano_poblacion` evaluaciones (= 1 generacion/iteracion de GA/PSO/GWO),
    con el mejor (costo, violacion) visto hasta ese punto. Usa de.mejor()
    (ya existente, sin duplicar su criterio de comparacion de Deb)."""
    estado = dict(evals=0, mejor=None, iter_emitida=0)

    def envoltura(q, *args, **kwargs):
        resultado = evaluar_diseno_original(q, *args, **kwargs)
        c, v, _info = resultado
        estado["evals"] += 1
        candidato = (c, v)
        if estado["mejor"] is None or de.mejor(candidato, estado["mejor"]):
            estado["mejor"] = candidato
        if callback is not None and tamano_poblacion and estado["evals"] % tamano_poblacion == 0:
            it_actual = min(estado["evals"] // tamano_poblacion, total_iter) if total_iter else estado["evals"] // tamano_poblacion
            if it_actual > estado["iter_emitida"]:
                estado["iter_emitida"] = it_actual
                mejor_costo, mejor_viol = estado["mejor"]
                callback(it_actual, total_iter, dict(
                    costo=mejor_costo if mejor_viol == 0 else None,
                    violacion=mejor_viol,
                    factible=(mejor_viol == 0),
                    evaluaciones=estado["evals"],
                ))
        return resultado

    return envoltura


def _resolver_caso_dict(caso) -> dict:
    """Acepta un core.caso.CasoDiseno o un dict ya validado (misma llave que
    CasoDiseno.a_dict()) y devuelve una copia independiente."""
    if hasattr(caso, "a_dict"):
        return copy.deepcopy(caso.a_dict())
    return copy.deepcopy(dict(caso))


# ------------------------------------------------- una corrida a la vez
#  (v2): el orquestador parchea variables de modulo del motor
# (precios, cota de terreno, criterio, beta objetivo, f'c/fy) durante cada
# corrida. Si la interfaz lanzara dos corridas a la vez en hilos distintos se
# interferirian; este candado las pone en fila.
_CANDADO = threading.RLock()


def _en_fila(fn):
    @functools.wraps(fn)
    def envuelta(*a, **k):
        with _CANDADO:
            return fn(*a, **k)
    return envuelta


# --------------------------------------------------------- resultado final
@_en_fila
def ejecutar_optimizacion(
    algoritmo: str,
    caso,
    *,
    pop: Optional[int] = None,
    iteraciones: Optional[int] = None,
    seed: Optional[int] = None,
    n_mc_beta: int = 1_000_000,
    calcular_beta_estatico: bool = True,
    callback_progreso: Optional[Callable[[int, int, dict], None]] = None,
    refinar: bool = True,
    continuar_sin_factible: bool = False,
    ajuste_factibilidad: bool = False,
) -> dict:
    """Corre GA, PSO o GWO (una vez registrado, ver registrar_gwo) sobre un
    caso de diseno y devuelve un resultado estandarizado, independiente del
    algoritmo usado -- para que la UI (pantalla_optimizacion.py, Fase 3) no
    necesite saber que optimizador corrio.

    Parametros
    ----------
    algoritmo : 'ga' | 'pso' | 'gwo'
    caso : core.caso.CasoDiseno, o dict con las mismas llaves (ver
        CasoDiseno.a_dict(): geometria objetivo, suelo, sismo, cargas de
        superestructura PDC/PDW/PLL/BR ya calculadas externamente, costos
        unitarios y, opcionalmente, es_muro / cota_terreno).
    pop, iteraciones : tamano de poblacion/manada e iteraciones del
        optimizador; None usa el default de cada algoritmo (80/160 para GA,
        50/160 para PSO y GWO -- los mismos defaults de diseno_estribo.py).
    seed : semilla del optimizador (y de las corridas de confiabilidad
        final, offset +1000/+2000 para no repetir la misma secuencia). None
        (default) usa la semilla propia de cada algoritmo en
        diseno_estribo.py -- 2024 para ga(), 99 para pso() -- que es
        justamente la que reprodujo resultados/resultados.json; pasar un
        valor fijo aqui lo sobreescribe IGUAL para los dos algoritmos (util
        para comparar GA vs PSO con la misma semilla a proposito), pero deja
        de coincidir con esa corrida de referencia.
    n_mc_beta : muestras Monte Carlo para la confiabilidad FINAL del mejor
        diseno encontrado (no la reducida que usa el optimizador por dentro,
        N_MC_GA=50_000, para el filtro de penalizacion -- esa la fija
        evaluar_diseno() en diseno_estribo.py y no se cambia aqui).
    callback_progreso : callable(iteracion, total_iteraciones, info_dict),
        ver _envolver_con_progreso() para el detalle de cuando se llama.
    continuar_sin_factible : ( interfaz; False por defecto, así la
        campaña estadística no cambia) si el GA se detiene por estancamiento
        SIN haber encontrado ningún diseño factible, se vuelve a correr con la
        misma semilla y sin parada por estancamiento hasta el máximo de
        iteraciones. Las evaluaciones se guardan en memoria, así que las
        generaciones ya hechas se repiten casi sin costo (misma trayectoria).
    ajuste_factibilidad : si el mejor
        diseño final queda infactible por una violación pequeña
        (<= TOL_AJUSTE_FACTIBILIDAD), prueba subir B, D, Lp, t_inf (y el
        dentellón / ciclópeo si la grilla los permite) uno o dos pasos, solos
        o de a dos, y se queda con el más barato que cumple. No relaja nada.

    Devuelve
    --------
    dict(algoritmo, caso_nombre, mejor_diseno, costo, violacion, cumple,
         dc_max, dc_max_etiqueta, dc_detalle, betas_sismo, betas_estatico,
         beta_objetivo, historial, tiempo_s, parametros)
    """
    algoritmo = algoritmo.lower().strip()
    if algoritmo not in ALGORITMOS_DISPONIBLES:
        raise ValueError(f"algoritmo desconocido: {algoritmo!r} (usar uno de {ALGORITMOS_DISPONIBLES})")
    if algoritmo == "gwo" and _GWO_FN is None:
        raise NotImplementedError(
            "GWO aun no registrado. Llamar orquestador.registrar_gwo(fn) con la "
            "funcion gwo() de gwo.py (en "
            "paralelo) una vez que se confirme que esta "
            "lista; esta capa ya acepta un tercer optimizador sin cambios."
        )

    caso_dict = _resolver_caso_dict(caso)
    # Guarda dura del caso: mismo criterio
    # que la guarda de pop/iteraciones de abajo. Sin esto, un dato imposible
    # (gc = 0, H = NaN, beta >= phi...) llegaba al motor congelado y
    # terminaba en ZeroDivisionError / "arange: cannot compute length" o en
    # un resultado NaN sin explicacion.
    _error_caso = caso_tiene_errores_bloqueantes(caso_dict)
    if _error_caso:
        raise ValueError(_error_caso)
    es_muro = bool(caso_dict.pop("es_muro", False))
    criterio, beta_obj = _criterio_del_caso(caso_dict)
    permitir_cicl = bool(caso_dict.pop("permitir_ciclopeo", False))
    costos_unitarios = caso_dict.pop("costos_unitarios", None)
    # F8: con un precio unitario nulo el optimizador da "costo 0, cumple"
    # con una geometría arbitraria; para OPTIMIZAR se exigen precios > 0 (en el modo
    # verificación basta la advertencia de validar_caso).
    from core.validador import precios_invalidos_para_optimizar
    _error_precios = precios_invalidos_para_optimizar(costos_unitarios, permitir_cicl)
    if _error_precios:
        raise ValueError(_error_precios)
    cota_terreno = caso_dict.pop("cota_terreno", None)
    # metadato de UI (ver core.caso.LLAVES_META); el motor congelado no lo
    # usa, solo identifica cual estribo se esta calculando para la UI
    lado_estribo = caso_dict.pop("lado_estribo", None)
    # desglose de la socavacion (informativo; el motor usa solo "scour", la
    # total = general + local que arma la UI)
    scour_general = caso_dict.pop("scour_general", None)
    scour_local = caso_dict.pop("scour_local", None)
    # NAME editable (antes fijo en datos_ejemplo.NAME = 3494.00)
    cota_name = caso_dict.pop("cota_name", None)
    if cota_name is None:
        cota_name = dp.NAME
    cota_name = float(cota_name)
    if cota_terreno is None:
        # supuesto por defecto: terreno natural ~ cota de terreno al pie del
        # estribo (conservador cuando no se conoce Z_TERRENO real del sitio)
        cota_terreno = caso_dict.get("z_front")

    meta_aud = {k: caso_dict.pop(k, None) for k in ("cota_agua_media", "socavacion_sismo", "tipo_suelo",
                                                     "L_puente", "esviaje")}
    P = dp.preparar(caso_dict)  # completa hf, hf_eff, hw, heq, scour_used, gfront
    # NAME del usuario: misma formula que datos_ejemplo.preparar()
    # (hw = max(NAME - z_base, 0)), con la cota del caso en vez de la
    # constante del modulo. Con NAME = 3494.00 el resultado es identico.
    P["hw"] = max(cota_name - P["z_base"], 0.0)
    avisos_aud = _datos_auditoria(P, dict(meta_aud, scour_general=scour_general), cota_name)
    sp = de.espacio(P, muro=es_muro)
    sp = espacio_ciclopeo(sp, permitir_cicl, P)

    if algoritmo == "ga":
        n_pob, n_it = pop or 80, iteraciones or 160
        seed_usado = 2024 if seed is None else seed   # default nativo de de.ga()
    else:  # pso / gwo comparten los mismos defaults en diseno_estribo.py / diseno_estribo_con_gwo.py
        n_pob, n_it = pop or 50, iteraciones or 160
        seed_usado = 99 if seed is None else seed     # default nativo de de.pso()

    # Guarda dura ( bug real reportado por el proyecto: pop=1 ->
    # "list index out of range" en de.ga(), ver nota en core/validador.py):
    # el motor congelado NO valida sus propios hiperparametros, asi que esta
    # capa lo hace ANTES de llamar a ga()/pso()/gwo(). Se valida aqui (no
    # solo en la UI) para que CUALQUIER llamador de ejecutar_optimizacion()
    # -- la UI, un script de prueba, otro caller futuro -- reciba un
    # ValueError con mensaje claro en vez de un crash sin contexto.
    _error_params = validar_parametros_optimizador(n_pob, n_it)
    if _error_params:
        raise ValueError(_error_params)

    # f'c, fy y gamma_w del caso (cierre del software, punto 3). El motor
    # congelado los tenia FIJOS: diseno_estructural(p, fc=210.0, fy=4200.0)
    # se llama sin esos argumentos desde diseno_estribo.estructural(), y
    # motor_estribo.GW = 1.0 es una constante de modulo. Se conectan aqui,
    # sin editar el motor, con el mismo patron de parche temporal (restaurado
    # en el finally) que PU / Z_TERRENO. Con los valores por defecto (210,
    # 4200, 1.0) el calculo es identico al de antes, bit a bit.
    fc_caso = float(caso_dict.get("fc", 210.0))
    fy_caso = float(caso_dict.get("fy", 4200.0))
    gw_caso = float(caso_dict.get("gw", 1.0))
    m = de.m  # motor_estribo tal como lo importan diseno_estribo / confiabilidad / datos_ejemplo

    t0 = time.time()
    PU_original = dict(de.PU)
    ZT_original = de.Z_TERRENO
    ev_original = de.evaluar_diseno
    de_estr_original = m.diseno_estructural
    GW_original = m.GW
    BETA_GA_original = de.BETA_GA

    def _diseno_estructural_caso(p, fc=None, fy=None):
        return de_estr_original(p, fc=fc_caso if fc is None else fc, fy=fy_caso if fy is None else fy)

    try:
        # beta objetivo del caso (+0.05 por el error de muestreo con 5e4
        # muestras, el mismo margen que diseno_estribo.BETA_GA = 3.05)
        de.BETA_GA = beta_obj + 0.05
        if costos_unitarios:
            de.PU.update(costos_unitarios)
        de.Z_TERRENO = float(cota_terreno) if cota_terreno is not None else ZT_original
        m.diseno_estructural = _diseno_estructural_caso
        m.GW = gw_caso

        ev_cadena = _envolver_con_desplante(_envolver_con_criterio(ev_original, criterio))
        if continuar_sin_factible or ajuste_factibilidad:
            ev_cadena = _con_memoria(ev_cadena, list(sp))   # mismos resultados, sin repetir cálculos
        de.evaluar_diseno = _envolver_con_progreso(ev_cadena, n_pob, n_it, callback_progreso)
        if algoritmo == "ga":
            (bf, bx), hist = de.ga(P, sp, pop=n_pob, gens=n_it, seed=seed_usado)
        elif algoritmo == "pso":
            (bf, bx), hist = de.pso(P, sp, n=n_pob, its=n_it, seed=seed_usado)
        else:
            (bf, bx), hist = _GWO_FN(P, sp, n=n_pob, its=n_it, seed=seed_usado)
        continuacion = None
        if (algoritmo == "ga" and continuar_sin_factible and bf[1] > 0 and len(hist) < n_it):
            # Parada por estancamiento sin ningún diseño factible: se sigue
            # (misma semilla = misma trayectoria; las generaciones ya hechas
            # salen de la memoria) hasta el máximo de iteraciones.
            gen_parada = len(hist)
            if callback_progreso is not None:
                callback_progreso(gen_parada, n_it, dict(costo=None, violacion=bf[1], factible=False,
                                                         evaluaciones=None, continua=True))
            de.evaluar_diseno = _envolver_con_progreso(ev_cadena, n_pob, n_it, callback_progreso)
            (bf, bx), hist = de.ga(P, sp, pop=n_pob, gens=n_it, stall=n_it + 1, seed=seed_usado)
            continuacion = dict(generacion_parada=gen_parada, generaciones_totales=len(hist),
                                factible=bool(bf[1] == 0))
        de.evaluar_diseno = ev_original
        # Refinamiento local final: busqueda por coordenadas en
        # la misma grilla, con las mismas reglas de Deb y las mismas
        # restricciones. Resuelve los casos en que el algoritmo termina a una
        # distancia minima de la factibilidad (p. ej. D/C = 1.00001 en el
        # estribo IZQ) o puede bajar un poco mas el costo. Es determinista.
        refinamiento = None
        ev_ref = (ev_cadena if (continuar_sin_factible or ajuste_factibilidad)
                  else _envolver_con_desplante(_envolver_con_criterio(ev_original, criterio)))
        if refinar:
            antes = bf
            bf, bx = _refinar_local(P, sp, bx, bf, ev_ref)
            refinamiento = dict(costo_antes=float(antes[0]), viol_antes=float(antes[1]),
                                costo_despues=float(bf[0]), viol_despues=float(bf[1]))
        ajuste = None
        if ajuste_factibilidad and 0 < bf[1] <= TOL_AJUSTE_FACTIBILIDAD:
            antes = bf
            bf2, bx2, n_ev = _ajuste_factibilidad(P, sp, bx, bf, ev_ref)
            if bf2[1] == 0:
                bf, bx = _refinar_local(P, sp, bx2, bf2, ev_ref)   # bajar el costo sin perder factibilidad
            ajuste = dict(viol_antes=float(antes[1]), costo_antes=float(antes[0]), exito=bool(bf[1] == 0),
                          costo_despues=float(bf[0]) if bf[1] == 0 else None, evaluaciones=n_ev)

        # --- evaluacion final del mejor diseno, con los MISMOS parches
        # (gamma_w y f'c/fy afectan DC, beta y acero; PU/Z_TERRENO el costo)
        costo_total, viol_total = bf
        mejor_p = de.decodificar(P, sp, bx)
        cumple = (viol_total == 0)
        dc_max, dc_etiqueta, dc_detalle, dc_no_aplica = de.dc_ratios_completo(mejor_p)

        # Volteo (informativo): motor_estribo.verificar() ya calcula
        # DC_volteo = Mh/Mv en cada combinacion, pero dc_ratios() no lo usa
        # como restriccion (el volteo se controla por beta, "ot"). Se recoge
        # aqui solo para mostrarlo en la tabla DC del Paso 3.
        dc_volteo = {}
        for sin_p in (False, True):
            for k, r in m.verificar(mejor_p, sin_puente=sin_p).items():
                x = float(r["DC_volteo"])
                dc_volteo[f"{'SIN' if sin_p else 'CON'}_{k}_DC_volteo"] = x if (x == x and x >= 0) else 99.0

        try:
            costo_desglose = {k: float(v) for k, v in de.costo(mejor_p).items()}
        except Exception:  # noqa: BLE001 - informativo, no debe tumbar la corrida
            costo_desglose = None
        # acero por seccion (barra y espaciamiento), informativo para el
        # reporte; mismo diseno_estructural parcheado.
        try:
            estructural_opt = {
                sec: {kk: (float(vv) if (isinstance(vv, (int, float)) or hasattr(vv, "item")) else vv)
                      for kk, vv in r_.items() if kk != "M_por_combo"}
                for sec, r_ in de.estructural(mejor_p).items()}
        except Exception:  # noqa: BLE001
            estructural_opt = None

        betas_sismo = betas_estatico = None
        if cumple:
            betas_sismo = cf.betas(mejor_p, n=n_mc_beta, seed=seed_usado + 1000)
            if calcular_beta_estatico:
                betas_estatico = cf.betas(mejor_p, n=n_mc_beta, seed=seed_usado + 2000, sismo=False)
    finally:
        de.evaluar_diseno = ev_original
        de.PU.clear()
        de.PU.update(PU_original)
        de.Z_TERRENO = ZT_original
        m.diseno_estructural = de_estr_original
        m.GW = GW_original
        de.BETA_GA = BETA_GA_original

    return dict(
        algoritmo=algoritmo.upper(),
        caso_nombre=caso_dict.get("nombre", "(sin nombre)"),
        lado_estribo=lado_estribo,
        mejor_diseno={k: mejor_p[k] for k in list(sp) + ["bdent"]},
        costo=costo_total if cumple else None,
        costo_sin_filtrar=costo_total,
        violacion=viol_total,
        cumple=cumple,
        dc_max=dc_max,
        dc_max_etiqueta=dc_etiqueta,
        dc_detalle=dc_detalle,
        dc_no_aplica=dc_no_aplica,
        betas_sismo={k: v["beta"] for k, v in betas_sismo.items()} if betas_sismo else None,
        betas_sismo_detalle=betas_sismo,
        betas_estatico={k: v["beta"] for k, v in betas_estatico.items()} if betas_estatico else None,
        betas_estatico_detalle=betas_estatico,
        beta_objetivo=beta_obj,
        criterio=criterio,
        dc_volteo=dc_volteo,
        desplante=margen_desplante(mejor_p),
        estructural=estructural_opt,
        filas_extra=filas_adicionales(mejor_p, estructural_opt),
        refinamiento=refinamiento,
        continuacion_sin_factible=continuacion,
        ajuste_factibilidad=ajuste,
        avisos_motor=avisos_aud,
        costo_desglose=costo_desglose,
        cantidades=cantidades_obra(mejor_p, float(cota_terreno) if cota_terreno is not None else ZT_original,
                                   costo_desglose),
        historial=hist.to_dict("records"),
        tiempo_s=time.time() - t0,
        parametros=dict(pop=n_pob, iteraciones=n_it, seed=seed_usado, n_mc_beta=n_mc_beta, es_muro=es_muro,
                        criterio=criterio, beta_objetivo=beta_obj, permitir_ciclopeo=permitir_cicl),
        datos_usados=dict(
            cota_terreno=float(cota_terreno) if cota_terreno is not None else None,
            cota_name=cota_name, hw=float(P["hw"]),
            scour_total=float(P["scour_used"]), scour_general=scour_general, scour_local=scour_local,
            fc=fc_caso, fy=fy_caso, gw=gw_caso,
            costos_unitarios=dict(costos_unitarios) if costos_unitarios else dict(PU_original),
        ),
    )


def comparar_algoritmos(caso, algoritmos=("ga", "pso"), **kwargs) -> dict:
    """Corre varios algoritmos sobre el mismo caso (misma semilla por
    defecto salvo que kwargs la fije distinto) y devuelve un dict
    {ALGORITMO: resultado}, para la futura pantalla de comparacion GA vs PSO
    (vs GWO cuando este registrado)."""
    return {alg.upper(): ejecutar_optimizacion(alg, caso, **kwargs) for alg in algoritmos}


# ------------------------------------------------ cantidades de obra por m
def cantidades_obra(q, z_terreno: float, desglose: Optional[dict] = None) -> dict:
    """Cantidades de obra por metro de estribo, con las MISMAS formulas de
    diseno_estribo.costo() (no dependen de los precios unitarios):
    concreto de zapata = B*D + b_dent*h_dent; concreto de pantalla = suma de
    los elementos 1-6 de motor_estribo.geometria(); ciclopeo = (B+2ov)*hc;
    encofrado = 2*Hs (pantalla, dos caras) + 2*D (zapata, dos bordes);
    excavacion (y eliminacion) = (B + 2ov + 1)*(cota de terreno - fondo);
    relleno = (L talon - t2 + ov)*Hs; acero = kg del diseño estructural."""
    g = de.m.geometria(q)
    Hs = q["H"] - q["D"]
    hc = float(q.get("hc", 0.0) or 0.0)
    ov = float(q.get("ov", 0.0) or 0.0) if hc > 0 else 0.0
    Bt = q["B"] + 2 * ov
    Vz = q["B"] * q["D"] + q.get("bdent", 0.0) * q.get("hdent", 0.0)
    Vp = sum(g["dc"][k][0] for k in (1, 2, 3, 4, 5, 6))
    return dict(
        concreto_zapata_m3=float(Vz), concreto_pantalla_m3=float(Vp), ciclopeo_m3=float(Bt * hc),
        acero_kg=float((desglose or {}).get("acero_kg", float("nan"))),
        #  zanja y encofrado opcional del dentellón, como en de.costo()
        encofrado_pantalla_m2=float(2 * Hs), encofrado_zapata_m2=float(2 * q["D"] + de.dentellon_detalle(q)["enc_m2"]),
        excavacion_m3=float((Bt + 1.0) * max(z_terreno - (q["z_base"] - hc), 0.0) + de.dentellon_detalle(q)["V_exc"]),
        relleno_m3=float((g["Ltal"] - q["t2"] + ov) * Hs),
        dentellon_acero_kg=float((desglose or {}).get("dentellon_acero_kg", 0.0)),
        # informativos (concreto_zapata_m3 ya incluye el diente; eliminación = volumen excavado)
        concreto_dentellon_m3=float(q.get("bdent", 0.0) * q.get("hdent", 0.0)),
    )


# ------------------------------------------------ ciclopeo opcional
HC_MAX, OV_MAX = 1.50, 1.00


def espacio_ciclopeo(sp: dict, permitir: bool, P: dict) -> dict:
    """Concreto ciclopeo (falsa zapata) OPCIONAL (criterio de diseno, 
    v2). Sin permiso: hc = ov = 0 fijos. Con permiso: hc <= 1.50 m y
    ov <= 1.00 m, o lo que traiga el diseño de referencia si es mayor."""
    import numpy as _np
    sp = dict(sp)
    if not permitir:
        sp["hc"] = _np.array([0.0])
        sp["ov"] = _np.array([0.0])
        return sp
    hmax = max(HC_MAX, float(P.get("hc", 0.0) or 0.0))
    omax = max(OV_MAX, float(P.get("ov", 0.0) or 0.0))
    sp["hc"] = sp["hc"][sp["hc"] <= hmax + 1e-9]
    sp["ov"] = sp["ov"][sp["ov"] <= omax + 1e-9]
    return sp


# ------------------------------- memoria de evaluaciones y ajuste de factibilidad
#  (caso real del proyecto: ejemplo DER, GA 80 x 160, beta >= 3.0, sin
# ciclópeo; el GA paró por estancamiento en la generación 84 con D/C = 1.0001,
# violación 1.0e-4, y la interfaz decía "infactible"). Solo se activan desde la
# interfaz (ejecutar_optimizacion(..., continuar_sin_factible=True,
# ajuste_factibilidad=True)); con los valores por defecto nada cambia.
TOL_AJUSTE_FACTIBILIDAD = 0.05
_VARIABLES_AJUSTE = ("B", "D", "Lp", "tinf", "hdent", "hc")


def _con_memoria(evaluar, claves):
    """Guarda (costo, violación, info) por geometría: el evaluador del motor es
    determinista (semilla fija del Monte Carlo), así que repetir una geometría
    da exactamente lo mismo; aquí no se vuelve a calcular."""
    memo = {}

    def envoltura(q, *args, **kwargs):
        k = tuple(round(float(q[c]), 6) for c in claves) + (round(float(q.get("bdent", 0.0)), 6),)
        if args or kwargs:
            return evaluar(q, *args, **kwargs)
        if k not in memo:
            memo[k] = evaluar(q)
        return memo[k]
    return envoltura


def _ajuste_factibilidad(P, sp, bx, bf, evaluar, rondas=6):
    """Ajuste final de factibilidad, en dos etapas, quedándose siempre con el
    diseño MÁS BARATO que cumple:
    1) sube 1 o 2 pasos de la grilla B, D, Lp, t_inf (y h_dent / hc si la grilla
       los permite), solos o de a dos;
    2) si ninguno cumple: vecindario completo (cada variable ±1 y ±2 pasos, y
       pares de variables ±1 paso), bajando la violación ronda a ronda desde el
       menos infactible (hasta `rondas`). Con D/C = 1.0001 suele bastar mover
       dos medidas a la vez (por ejemplo, t_inf y t_sup).
    No relaja ninguna restricción. Devuelve (bf, bx, evaluaciones)."""
    import itertools as _it
    import numpy as _np
    claves = list(sp)
    ub = [len(v) - 1 for v in sp.values()]
    idx = [claves.index(k) for k in _VARIABLES_AJUSTE if k in claves and ub[claves.index(k)] > 0]
    todas = [i for i in range(len(claves)) if ub[i] > 0]
    x = _np.clip(_np.round(_np.asarray(bx, float)), 0, ub)
    actual = bf
    n_ev = 0

    def probar(x0, movs):
        nonlocal n_ev
        mejor_fact, mejor_inf = None, None
        for mv in movs:
            y = x0.copy()
            for k, d in mv:
                y[k] = min(max(y[k] + d, 0), ub[k])
            if _np.array_equal(y, x0):
                continue
            c, v, _ = evaluar(de.decodificar(P, sp, y))
            n_ev += 1
            if v == 0 and (mejor_fact is None or c < mejor_fact[0][0]):
                mejor_fact = ((c, v), y)
            elif v > 0 and (mejor_inf is None or v < mejor_inf[0][1]):
                mejor_inf = ((c, v), y)
        return mejor_fact, mejor_inf

    movs1 = [((k, d),) for k in idx for d in (1, 2)]
    movs1 += [((k1, d1), (k2, d2)) for k1, k2 in _it.combinations(idx, 2) for d1 in (1, 2) for d2 in (1, 2)]
    fact, inf = probar(x, movs1)
    if fact is not None:
        return fact[0], fact[1], n_ev
    movs2 = [((k, d),) for k in todas for d in (1, -1, 2, -2)]
    movs2 += [((k1, d1), (k2, d2)) for k1, k2 in _it.combinations(todas, 2) for d1 in (1, -1) for d2 in (1, -1)]
    for _ in range(rondas):
        fact, inf = probar(x, movs2)
        if fact is not None:
            return fact[0], fact[1], n_ev
        if inf is None or inf[0][1] >= actual[1]:
            break
        actual, x = inf
    return actual, x, n_ev


# ------------------------------------------------ refinamiento local final
def _refinar_local(P, sp, bx, bf, evaluar, pasos=(1, -1, 2, -2), max_pasadas=4):
    """Busqueda por coordenadas sobre los indices de la grilla del espacio de
    diseño: prueba mover cada variable 1 y 2 posiciones arriba y abajo,
    acepta el primer cambio que mejora segun las reglas de Deb
    (diseno_estribo.mejor) y repite hasta que no hay mejora (o max_pasadas).
    No sale de la grilla ni relaja ninguna restriccion."""
    import numpy as _np
    ub = [len(v) - 1 for v in sp.values()]
    x = _np.clip(_np.round(_np.asarray(bx, float)), 0, ub)
    mejor_f = bf
    for _ in range(max_pasadas):
        hubo = False
        for k in range(len(ub)):
            for d in pasos:
                y = x.copy()
                y[k] = min(max(y[k] + d, 0), ub[k])
                if y[k] == x[k]:
                    continue
                q = de.decodificar(P, sp, y)
                c, v, _ = evaluar(q)
                if de.mejor((c, v), mejor_f):
                    x, mejor_f, hubo = y, (c, v), True
                    break
        if not hubo:
            break
    # Si sigue infactible (p. ej. D/C = 1.00002), se prueban movimientos de DOS
    # variables a la vez (±1 paso cada una): la frontera de factibilidad suele
    # necesitar ajustar, por ejemplo, B y Lp juntos.
    if mejor_f[1] > 0:
        import itertools as _it
        for _ in range(3):
            hubo = False
            for k1, k2 in _it.combinations(range(len(ub)), 2):
                for d1, d2 in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                    y = x.copy()
                    y[k1] = min(max(y[k1] + d1, 0), ub[k1])
                    y[k2] = min(max(y[k2] + d2, 0), ub[k2])
                    if y[k1] == x[k1] and y[k2] == x[k2]:
                        continue
                    c, v, _ = evaluar(de.decodificar(P, sp, y))
                    if de.mejor((c, v), mejor_f):
                        x, mejor_f, hubo = y, (c, v), True
                        break
                if hubo:
                    break
            if not hubo or mejor_f[1] == 0:
                break
        if mejor_f[1] == 0:          # ya factible: una pasada simple más para bajar el costo
            return _refinar_local(P, sp, x, mejor_f, evaluar, pasos, max_pasadas)
    return mejor_f, x


# ------------------------------------------ criterio de diseño (con o sin beta)
CRITERIOS = ("confiabilidad", "determinista")


def _criterio_del_caso(caso_dict: dict):
    """Saca del caso el criterio de diseño:
    'confiabilidad' (por defecto: AASHTO LRFD + beta >= beta objetivo) o
    'determinista' (solo los criterios deterministas AASHTO LRFD, sin
    restriccion de beta; beta se sigue calculando e informando). Y el beta
    objetivo (3.0 por defecto) para la curva costo vs beta."""
    criterio = str(caso_dict.pop("criterio", "confiabilidad") or "confiabilidad").lower()
    if criterio not in CRITERIOS:
        raise ValueError(f"criterio desconocido: {criterio!r} (usar {CRITERIOS})")
    # F3: antes `float(x or BETA_OBJETIVO)` convertía beta = 0 en 3.0 en
    # silencio. Ahora solo None usa el valor por defecto y se valida beta >= 0.
    b = caso_dict.pop("beta_objetivo", None)
    beta_obj = BETA_OBJETIVO if b is None else float(b)
    if not math.isfinite(beta_obj) or beta_obj < 0:
        raise ValueError(f"beta objetivo inválido: {b!r} (debe ser un número >= 0)")
    return criterio, beta_obj


def _envolver_con_criterio(evaluar_original, criterio: str):
    """Con criterio 'determinista' llama al evaluador del motor con
    beta=False: el optimizador ya no exige beta (solo D/C, estructura,
    geometria y desplante)."""
    if criterio != "determinista":
        return evaluar_original

    def envoltura(q, *args, **kwargs):
        kwargs["beta"] = False
        return evaluar_original(q, *args, **kwargs)
    return envoltura


# ------------------------------------- criterio de desplante bajo la socavacion
# Desplante bajo la socavacion. Manual de Puentes MTC 2018,
# Art. 1.2.4 (p. 48): "el fondo de la cimentacion debera estar por debajo de la
# profundidad de socavacion maxima calculada, estimado en por lo menos 1.00 m
# (40.0 in)". AASHTO
# LRFD 2020, Art. 2.6.4.4.2 (p. 2-21), pide el fondo de la zapata bajo la
# socavacion, sin margen numerico. Nivel socavado = cota del terreno al pie
# (z_front) - socavacion total (general + local, la misma "scour" que usa el
# motor). Fondo de la cimentacion = z_base - hc (base del ciclopeo si existe).
# El dentellon NO se cuenta: es un diente local; si la socavacion llega bajo
# la zapata, la zapata queda descalzada aunque el diente siga enterrado.
MARGEN_DESPLANTE_SOCAVACION = 1.00


def _datos_auditoria(P: dict, caso_dict: dict, cota_name: float) -> list:
    """Completa P con los datos de las fichas de la auditoria normativa y
    devuelve avisos. Llaves del motor: z_agua (NAME, para B16), z_agua_media
    (C11.5.6), scour_sismo (C3.4.1), tipo_suelo (10.6.3.1.2a y 10.6.3.4),
    L_puente, esviaje y factor_N (4.7.4.4)."""
    avisos = []
    P["z_agua"] = cota_name
    hc = float(P.get("hc", 0.0) or 0.0)
    P["hw"] = max(cota_name - P["z_base"], 0.0)
    zam = caso_dict.get("cota_agua_media")
    if zam:
        P["z_agua_media"] = min(float(zam), cota_name)
    else:
        P["z_agua_media"] = None
        avisos.append("Sin cota de agua media: en Evento Extremo I se usa el NAME (conservador).")
    op = str(caso_dict.get("socavacion_sismo", "mitad") or "mitad")
    if op == "general":
        P["scour_sismo"] = float(caso_dict.get("scour_general") or 0.0)
    elif op == "total":
        P["scour_sismo"] = float(P["scour_used"])
    else:
        P["scour_sismo"] = 0.5 * float(P["scour_used"])
    P["tipo_suelo"] = str(caso_dict.get("tipo_suelo", "c-phi") or "c-phi")
    P["L_puente"] = caso_dict.get("L_puente")
    P["esviaje"] = caso_dict.get("esviaje", 0.0) or 0.0
    P["factor_N"] = 1.5
    return avisos


def filas_adicionales(q: dict, estructural: Optional[dict]) -> list:
    """Filas nuevas de la tabla D/C:
    (clave, etiqueta, valor, informativa). Cortante de cada seccion (5.7.3.4),
    asiento minimo de la cajuela (4.7.4.4) y sismo en etapa constructiva con la
    aceleracion dividida por 2 (3.10.10, informativo, fuera de la envolvente)."""
    m = de.m
    out = []
    for sec, nom in (("pantalla", "la pantalla"), ("talon", "el talón"), ("punta", "la punta")):
        e = (estructural or {}).get(sec)
        if e and float(e.get("phiVc", 0)) > 0:
            out.append((f"CORTE_{sec}", f"Cortante en {nom}, método {e.get('metodo_corte', '')}, "
                        f"β = {float(e.get('beta_corte', 2.0)):.2f} (AASHTO 5.7.3.4)",
                        float(e["Vu"]) / float(e["phiVc"]), False))
    N = m.asiento_minimo_N(q)
    if N:
        out.append(("ASIENTO_N", f"Asiento mínimo de la cajuela: N requerido {N['N_req']:.2f} m frente a "
                    f"{N['N_disp']:.2f} m disponibles (AASHTO 4.7.4.4)", float(N["DC"]), False))
    try:
        r = m.verificar(dict(q, PGA=q["PGA"] / 2.0), sin_puente=True)["EV_I"]
        for t, nom in (("DC_e", "excentricidad"), ("DC_desl", "deslizamiento"), ("DC_q", "presión")):
            extra = ""
            if t == "DC_q" and not r.get("q_aplica", True):
                extra = f"; no aplica: gobierna {r.get('q_motivo', '')}"
            out.append((f"SIN_EV_I_mitad_{t}", f"Etapa constructiva sin tablero, Evento Extremo I con "
                        f"aceleración/2: {nom} (informativo, AASHTO 3.10.10{extra})", float(r[t]), True))
    except Exception:  # noqa: BLE001
        pass
    return out


def margen_desplante(q) -> dict:
    """Margen (m) entre el nivel socavado y el fondo de la cimentacion."""
    hc = float(q.get("hc", 0.0) or 0.0)
    socav = float(q["scour_used"] if "scour_used" in q else q["scour"])
    nivel_socavado = float(q["z_front"]) - socav
    fondo = float(q["z_base"]) - hc
    margen = nivel_socavado - fondo
    return dict(margen=margen, minimo=MARGEN_DESPLANTE_SOCAVACION,
                cumple=bool(margen >= MARGEN_DESPLANTE_SOCAVACION - 1e-9),
                nivel_socavado=nivel_socavado, fondo_cimentacion=fondo, socavacion_total=socav)


def _envolver_con_desplante(evaluar_original):
    """Agrega la restriccion de desplante (margen >= 1.00 m) a la violacion
    del optimizador, con la misma regla de Deb (viol > 0 = infactible)."""
    def envoltura(q, *args, **kwargs):
        c, v, info = evaluar_original(q, *args, **kwargs)
        # Correccion  (v2): diseno_estribo.evaluar_diseno suma
        # Vu/phiVc - 1; cuando el acero no cabe, phiVc = 0 y con Vu < 0 la
        # violacion salia -inf, que las reglas de Deb tomaban como "la menos
        # infactible" y desviaba la busqueda. Se castiga como infactible.
        if not math.isfinite(v) or v < 0:
            v = 10.0
        d = margen_desplante(q)
        if not d["cumple"]:
            v = v + (MARGEN_DESPLANTE_SOCAVACION - d["margen"]) * 5 + 0.01
        N = de.m.asiento_minimo_N(q)                # AASHTO 4.7.4.4 (auditoria B4)
        if N and N["DC"] > 1.0:
            v = v + (N["DC"] - 1.0) + 0.01
        return c, v, info
    return envoltura


# --------------------------------------- verificacion de un diseño existente
ETIQUETAS_SECCION = {"pantalla": "Pantalla", "talon": "Talón de la zapata", "punta": "Punta de la zapata"}


def _consejos(dc_detalle: dict, desplante: dict, estructural: Optional[dict], betas: Optional[dict], q: dict,
              beta_obj: float = BETA_OBJETIVO) -> list:
    """Reglas simples y honestas: para cada verificacion que falla, que
    falla y hacia donde corregir. No inventa cifras: solo dice el D/C real."""
    salida = []
    peor = {}
    for k, v in dc_detalle.items():
        tipo = k.split("_DC_")[-1] if "_DC_" in k else k
        if v > 1.0 and v > peor.get(tipo, (0, ""))[0]:
            peor[tipo] = (v, k)
    if "desl" in peor:
        salida.append(f"Deslizamiento: D/C = {peor['desl'][0]:.2f} > 1.00. Aumente el ancho de la zapata B "
                      "(más peso y más fricción en la base) o agregue un dentellón bajo la zapata (empuje pasivo).")
    if "e" in peor:
        salida.append(f"Excentricidad: D/C = {peor['e'][0]:.2f} > 1.00 (la resultante cae demasiado lejos del "
                      "centro de la zapata). Alargue la zapata B, sobre todo el talón, para que el relleno "
                      "sobre el talón la equilibre.")
    if "q" in peor:
        salida.append(f"Presión sobre el suelo: D/C = {peor['q'][0]:.2f} > 1.00. Aumente el ancho B (más área "
                      "de apoyo) o apoye la zapata sobre concreto ciclópeo (hc) para repartir la carga.")
    if "interfaz" in peor:
        salida.append(f"Corte en la unión zapata-ciclópeo: D/C = {peor['interfaz'][0]:.2f} > 1.00. Revise el "
                      "ciclópeo (hc, ov) o aumente B.")
    if not desplante["cumple"]:
        salida.append(f"Desplante: la cimentación queda solo {desplante['margen']:.2f} m bajo el nivel socavado "
                      f"(mínimo {desplante['minimo']:.2f} m). Profundice la cimentación (cota de desplante más "
                      "baja o concreto ciclópeo hc).")
    for sec, r in (estructural or {}).items():
        nombre = ETIQUETAS_SECCION.get(sec, sec).lower()
        esp = "t_inf" if sec == "pantalla" else "D"
        if r.get("s", 1.0) < 0.10:
            salida.append(f"Acero de {nombre}: aun con la barra más gruesa el espaciamiento queda en "
                          f"{float(r['s']) * 100:.0f} cm (menos de 10 cm). Aumente el espesor ({esp}).")
        if not r.get("ok_corte", True):
            salida.append(f"Corte en {nombre}: Vu = {float(r['Vu']):.1f} t mayor que φVc = {float(r['phiVc']):.1f} t. "
                          f"Aumente el espesor ({esp}).")
    if q["tsup"] > q["tinf"]:
        salida.append("t_sup es mayor que t_inf: la pantalla debe ser más gruesa abajo que arriba.")
    if q["B"] - q["Lp"] - q["tinf"] < q["t2"] + 0.50:
        salida.append("El talón es demasiado corto (L talón < t2 + 0.50 m): aumente B o reduzca Lp.")
    if q["Lp"] > q["B"] / 2:
        salida.append("La punta Lp es mayor que la mitad de B: reduzca Lp o aumente B.")
    if betas:
        nombres = {"sli": "deslizamiento", "ecc": "excentricidad", "bea": "capacidad portante"}
        for k, nom in nombres.items():
            if k in betas and betas[k] < beta_obj:
                salida.append(f"Confiabilidad de {nom}: β = {betas[k]:.2f} < {beta_obj:.1f}. Se corrige "
                              "con lo mismo que su D/C (zapata más ancha, dentellón o ciclópeo).")
    return salida


@_en_fila
def verificar_diseno(caso, n_mc_beta: int = 1_000_000, sin_cimentacion_especial: bool = False,
                     calcular_beta_estatico: bool = True) -> dict:
    """MODO VERIFICACION: evalua un estribo
    YA DISEÑADO, tal cual lo escribio el usuario en el Paso 2 (B, Lp, D,
    t_sup, t_inf, t1, t2, e1, e2, b_par, h_par, h_losa y, si los puso,
    ciclopeo hc/ov y dentellon h_dent/b_dent), sin optimizar nada. Usa el
    MISMO motor y los mismos parches que ejecutar_optimizacion() (precios
    unitarios, cota de terreno, NAME, f'c, fy, gamma_w) y los mismos
    criterios de factibilidad que el optimizador (geometria, D/C <= 1,
    diseño estructural, beta >= 3.0 y desplante >= 1.00 m bajo la
    socavacion). Devuelve un dict con la misma forma que el resultado de
    una optimizacion (para reutilizar las pantallas y el PDF), con
    modo='verificacion' y ademas: motivos, consejos, estructural, desplante.

    sin_cimentacion_especial=True fuerza hc = ov = h_dent = 0 (como
    diseno_estribo.correr() evalua el expediente)."""
    t0 = time.time()
    caso_dict = _resolver_caso_dict(caso)
    _error_caso = caso_tiene_errores_bloqueantes(caso_dict)
    if _error_caso:
        raise ValueError(_error_caso)
    nombre = caso_dict.get("nombre", "(sin nombre)")
    lado_estribo = caso_dict.pop("lado_estribo", None)
    caso_dict.pop("es_muro", None)
    caso_dict.pop("permitir_ciclopeo", None)
    criterio, beta_obj = _criterio_del_caso(caso_dict)
    scour_general = caso_dict.pop("scour_general", None)
    scour_local = caso_dict.pop("scour_local", None)
    costos_unitarios = caso_dict.pop("costos_unitarios", None)
    cota_terreno = caso_dict.pop("cota_terreno", None)
    cota_name = caso_dict.pop("cota_name", None)
    cota_name = float(dp.NAME if cota_name is None else cota_name)
    if cota_terreno is None:
        cota_terreno = caso_dict.get("z_front")

    meta_aud = {k: caso_dict.pop(k, None) for k in ("cota_agua_media", "socavacion_sismo", "tipo_suelo",
                                                     "L_puente", "esviaje")}
    P = dp.preparar(caso_dict)
    P["hw"] = max(cota_name - P["z_base"], 0.0)
    avisos_aud = _datos_auditoria(P, dict(meta_aud, scour_general=scour_general), cota_name)
    q = dict(P)
    if sin_cimentacion_especial:
        q.update(hc=0.0, ov=0.0, hdent=0.0, bdent=0.0)
    q["hc"] = float(q.get("hc", 0.0) or 0.0)
    q["ov"] = float(q.get("ov", 0.0) or 0.0) if q["hc"] > 0 else 0.0
    q["hdent"] = float(q.get("hdent", 0.0) or 0.0)
    q["bdent"] = float(q.get("bdent", 0.0) or 0.0) if q["hdent"] > 0 else 0.0
    if q["hdent"] > 0 and q["bdent"] <= 0:
        q["bdent"] = 0.60
    # F9: geometrías imposibles. Con Lp + t_inf >= B el talón tiene
    # largo nulo o negativo y con t_sup > t_inf la cuña de la pantalla tiene área
    # negativa: el motor devolvía áreas negativas y D/C de 1 000 o más. Se bloquean.
    if q["Lp"] + q["tinf"] >= q["B"]:
        raise ValueError(f"Geometría imposible: Lp + t_inf = {q['Lp'] + q['tinf']:.2f} m es mayor o igual que "
                         f"B = {q['B']:.2f} m (no queda talón). Revise B, Lp y t_inf.")
    if q["tsup"] > q["tinf"]:
        raise ValueError(f"Geometría imposible: t_sup = {q['tsup']:.2f} m mayor que t_inf = {q['tinf']:.2f} m "
                         "(la pantalla tendría área negativa en la cuña). Revise los espesores.")

    fc_caso = float(caso_dict.get("fc", 210.0))
    fy_caso = float(caso_dict.get("fy", 4200.0))
    gw_caso = float(caso_dict.get("gw", 1.0))
    m = de.m
    PU_original = dict(de.PU)
    ZT_original = de.Z_TERRENO
    de_estr_original = m.diseno_estructural
    GW_original = m.GW

    def _diseno_estructural_caso(p, fc=None, fy=None):
        return de_estr_original(p, fc=fc_caso if fc is None else fc, fy=fy_caso if fy is None else fy)

    motivos = []
    est = None
    betas_estatico = None
    try:
        if costos_unitarios:
            de.PU.update(costos_unitarios)
        de.Z_TERRENO = float(cota_terreno) if cota_terreno is not None else ZT_original
        m.diseno_estructural = _diseno_estructural_caso
        m.GW = gw_caso

        dc_max, dc_lab, dc_det, dc_na = de.dc_ratios_completo(q)
        dc_volteo = {}
        for sin_p in (False, True):
            for k, r in m.verificar(q, sin_puente=sin_p).items():
                x = float(r["DC_volteo"])
                dc_volteo[f"{'SIN' if sin_p else 'CON'}_{k}_DC_volteo"] = x if (x == x and x >= 0) else 99.0
        try:
            est = de.estructural(q)
        except Exception:  # noqa: BLE001
            est = None
            motivos.append("no se pudo diseñar el acero con estas dimensiones")
        try:
            desglose = {k: float(v) for k, v in de.costo(q, est).items()} if est else None
        except Exception:  # noqa: BLE001
            desglose = None
        costo_total = desglose["total"] if desglose else None
        betas_sismo = cf.betas(q, n=n_mc_beta, seed=3000)
        if calcular_beta_estatico:
            betas_estatico = cf.betas(q, n=n_mc_beta, seed=3001, sismo=False)
    finally:
        de.PU.clear()
        de.PU.update(PU_original)
        de.Z_TERRENO = ZT_original
        m.diseno_estructural = de_estr_original
        m.GW = GW_original

    desplante = margen_desplante(q)
    betas = {k: v["beta"] for k, v in betas_sismo.items()}
    beta_min = min(betas["sli"], betas["ecc"], betas["bea"])
    if q["tsup"] > q["tinf"]:
        motivos.append("t_sup mayor que t_inf")
    if q["B"] - q["Lp"] - q["tinf"] < q["t2"] + 0.50:
        motivos.append("talón demasiado corto (L talón < t2 + 0.50 m)")
    if q["Lp"] > q["B"] / 2:
        motivos.append("punta mayor que la mitad de B")
    if q["hc"] > 0 and q["ov"] > q["hc"]:
        motivos.append("vuelo del ciclópeo mayor que su altura")
    if dc_max > 1.0:
        motivos.append(f"D/C máx = {dc_max:.3f} > 1.00")
    if est:
        for sec, r in est.items():
            nom = ETIQUETAS_SECCION[sec].lower()
            if r["s"] < 0.10:
                motivos.append(f"acero de {nom}: espaciamiento < 10 cm")
            if not r["ok_corte"]:
                motivos.append(f"corte en {nom}")
            if "ok_fis" in r and not r["ok_fis"]:
                motivos.append(f"fisuración en {nom}")
    if q.get("hdent", 0.0) > 0:                      # 
        _dd = de.dentellon_detalle(q)
        if not _dd["flex_ok"]:
            motivos.append("flexión en el dentellón (la sección no admite el acero)")
        if _dd["dc_corte"] > 1.0:
            motivos.append(f"corte en el dentellón (Vu/φVc = {_dd['dc_corte']:.2f})")
        if not _dd["ok_fis"]:                        # DENTELLON COMPLETO (solo con estructural_completa)
            motivos.append("fisuración en el dentellón (separación de barras mayor que la máxima, AASHTO 5.6.7)")
        if _dd["dc_junta"] > 1.0:
            motivos.append(f"cortante por fricción en la junta dentellón-zapata (Vu/φVni = {_dd['dc_junta']:.2f})")
        if not _dd["anclaje_ok"]:
            motivos.append("anclaje del acero del dentellón mayor que el espesor de la zapata")
    if criterio == "confiabilidad" and beta_min < beta_obj:
        motivos.append(f"β mínimo = {beta_min:.2f} < {beta_obj:.1f}")
    if not desplante["cumple"]:
        motivos.append(f"desplante bajo la socavación = {desplante['margen']:.2f} m < {desplante['minimo']:.2f} m")
    Nasi = de.m.asiento_minimo_N(q)
    if Nasi and Nasi["DC"] > 1.0:
        motivos.append(f"asiento de la cajuela N = {Nasi['N_disp']:.2f} m < {Nasi['N_req']:.2f} m (AASHTO 4.7.4.4)")
    cumple = not motivos

    estructural_txt = {}
    for sec, r in (est or {}).items():
        estructural_txt[sec] = {kk: (float(vv) if (isinstance(vv, (int, float)) or hasattr(vv, "item")) else vv)
                                for kk, vv in r.items() if kk != "M_por_combo"}

    geom = {k: float(q[k]) for k in ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")}
    return dict(
        modo="verificacion",
        algoritmo="VERIFICACIÓN",
        caso_nombre=nombre,
        lado_estribo=lado_estribo,
        mejor_diseno=geom,
        costo=costo_total,
        costo_sin_filtrar=costo_total,
        violacion=0.0 if cumple else float(len(motivos)),
        cumple=cumple,
        motivos=motivos,
        consejos=_consejos(dc_det, desplante, est, betas if criterio == "confiabilidad" else None, q, beta_obj),
        dc_max=float(dc_max), dc_max_etiqueta=dc_lab, dc_detalle=dc_det, dc_volteo=dc_volteo,
        dc_no_aplica=dc_na,
        betas_sismo=betas, betas_sismo_detalle=betas_sismo,
        betas_estatico={k: v["beta"] for k, v in betas_estatico.items()} if betas_estatico else None,
        betas_estatico_detalle=betas_estatico,
        beta_min=float(beta_min), beta_objetivo=beta_obj, criterio=criterio,
        estructural=estructural_txt,
        desplante=desplante,
        filas_extra=filas_adicionales(q, estructural_txt),
        avisos_motor=avisos_aud,
        costo_desglose=desglose,
        cantidades=cantidades_obra(q, float(cota_terreno) if cota_terreno is not None else ZT_original, desglose),
        historial=[],
        tiempo_s=time.time() - t0,
        parametros=dict(pop=0, iteraciones=0, seed=3000, n_mc_beta=n_mc_beta, es_muro=False,
                        criterio=criterio, beta_objetivo=beta_obj),
        datos_usados=dict(
            cota_terreno=float(cota_terreno) if cota_terreno is not None else None,
            cota_name=cota_name, hw=float(P["hw"]),
            scour_total=float(P["scour_used"]), scour_general=scour_general, scour_local=scour_local,
            fc=fc_caso, fy=fy_caso, gw=gw_caso,
            costos_unitarios=dict(costos_unitarios) if costos_unitarios else dict(PU_original),
        ),
    )


def evaluar_diseno_referencia(caso, n_mc_beta: int = 1_000_000) -> dict:
    """Diseño de referencia del Paso 4 = el diseño escrito en el Paso 2,
    verificado con verificar_diseno() (mismo motor, mismos precios). Para
    el caso de ejemplo es el estribo sintetico de referencia."""
    r = verificar_diseno(caso, n_mc_beta=n_mc_beta, calcular_beta_estatico=False)
    return dict(r, geometria=r["mejor_diseno"])


# Precios unitarios por defecto: valores ILUSTRATIVOS (S/, costos directos), no corresponden a ningun
# presupuesto de expediente; el usuario debe reemplazarlos por los de su proyecto.
COSTOS_EJEMPLO = dict(conc_zap=480.0, conc_pant=500.0, ciclopeo=400.0, acero=8.0,
                       enc_pant=65.0, enc_zap=60.0, excav=12.0, elimin=58.0, relleno=155.0)


def origen_precios(costos_unitarios: Optional[dict]) -> str:
    """Texto del origen de los precios unitarios usados en el costo."""
    cu = costos_unitarios or {}

    def iguales(ref):
        return all(abs(float(cu.get(k, v)) - v) < 1e-6 for k, v in ref.items())

    if iguales(COSTOS_EJEMPLO):
        return "a precios unitarios ilustrativos por defecto (reemplazar por los del proyecto)"
    return "a precios unitarios ingresados por el usuario"


def caso_validacion(caso) -> Optional[str]:
    """'ejemplo' si el caso es el caso de ejemplo sintetico
    cargados con su boton y sin cambios en la geometria ni en las cotas; None
    para cualquier otro puente (entonces no se menciona ningun expediente)."""
    d = _resolver_caso_dict(caso)
    nombre = str(d.get("nombre", "")).lower()
    claves = ("H", "B", "Lp", "D", "tinf", "tsup", "z_base")
    if nombre.startswith("puente de ejemplo"):
        refs, etiqueta = (dp.DER, dp.IZQ), "ejemplo"
    else:
        return None
    for ref in refs:
        if all(abs(float(d.get(k, -1e9)) - float(ref[k])) < 1e-6 for k in claves):
            return etiqueta
    return None


def es_caso_ejemplo(caso) -> bool:
    """True si el caso es el de validacion (ejemplo): nombre que empieza por
    'Puente de ejemplo' (lo pone CasoDiseno.desde_ejemplo) y geometria y cotas
    iguales a las del expediente DER o IZQ. Si el usuario cambio H, B, cotas,
    etc., ya no se rotula como ejemplo."""
    d = _resolver_caso_dict(caso)
    if not str(d.get("nombre", "")).lower().startswith("puente de ejemplo"):
        return False
    for ref in (dp.DER, dp.IZQ):
        if all(abs(float(d.get(k, -1e9)) - float(ref[k])) < 1e-6
               for k in ("H", "B", "Lp", "D", "tinf", "tsup", "z_base")):
            return True
    return False


def es_caso_ejemplo(caso) -> bool:  # noqa: F811 (compatibilidad)
    return caso_validacion(caso) == "ejemplo"

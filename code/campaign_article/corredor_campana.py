# -*- coding: utf-8 -*-
"""
corredor_campana.py - Corredor de la comparación GA / PSO / GWO del artículo.

No modifica el motor: importa backend.orquestador y aplica, mientras vive cada corrida, los mismos parches temporales que
orquestador.ejecutar_optimizacion() (precios, cota de terreno, beta objetivo, f'c/fy, gamma_w).
  * Contador de TODA llamada a la función objetivo y parada por presupuesto de evaluaciones (sin parada por estancamiento).
  * Población inicial común por hipercubo latino (la misma para los tres algoritmos, por semilla).
    Flujos: SeedSequence(semilla).spawn(2): [0] población inicial, [1] operadores.
  * Sin refinamiento local. Reglas de Deb (las del motor) para los tres algoritmos.
  * GA con élite sin reevaluar. GWO elitista (alfa, beta y delta = tres mejores soluciones históricas).
  * beta final con 1e6 muestras y semilla común.
Los casos se toman de casos.py (por omisión sintéticos).
"""
import os
os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
os.environ["SOCAV_DEVICE"] = "cpu"
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
import sys
sys.dont_write_bytecode = True
import time
import math
import hashlib
import json
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
SOCAV = os.path.join(os.path.dirname(AQUI), "socav_hn")
DEB_UNICO = True
GWO_ELITISTA = True     # alfa/beta/delta = las TRES MEJORES soluciones históricas (Mirjalili et al. 2014, pp. 49 y 51). False = líderes de la población actual, sin memoria.
for _p in (AQUI, SOCAV):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import torch  # noqa: E402
torch.set_num_threads(1)
from backend import orquestador as orq  # noqa: E402
import casos as ee  # noqa: E402  (PRECIOS_REFERENCIA y _caso_base)
from core.validador import caso_tiene_errores_bloqueantes, precios_invalidos_para_optimizar  # noqa: E402

de = orq.de
m = de.m
cf = orq.cf
dp = orq.dp

SEMILLA_BETA_FINAL = 20261218     # semilla común del beta final 
N_MC_FINAL = 1_000_000

CONFIG = dict(
    GA=dict(pop=40, pc=0.8, b=0.35, pm_extra=0.05, elite=2),
    PSO_A=dict(pop=40, w_max=0.72, w_min=0.72, c1=1.49, c2=1.49, vmax_frac=None),        # software hoy
    PSO_B=dict(pop=40, w_max=0.9, w_min=0.4, c1=2.0, c2=2.0, vmax_frac=0.5),             # protocolo
    GWO=dict(pop=40, q=1.0),
)


class Presupuesto(Exception):
    """Se agotó el presupuesto de evaluaciones."""


# ------------------------------------------------------------------ problema
class Problema:
    """Un estribo + un escenario, con los parches del motor aplicados mientras vive el objeto."""

    def __init__(self, nombre, escenario, sin_dentellon=False, ampliado=False, precios="referencia", caso=None):
        self.nombre, self.escenario = nombre, escenario
        c = caso if caso is not None else ee._caso_base(nombre)
        self.precios_exp = dict(c.costos_unitarios) if getattr(c, "costos_unitarios", None) else None
        if precios == "referencia":
            c = c.copiar(costos_unitarios=dict(ee.PRECIOS_REFERENCIA))
        if escenario == "E2":
            c = c.copiar(criterio="determinista")
        elif escenario == "E3":
            c = c.copiar(criterio="confiabilidad", beta_objetivo=3.0)
        else:
            raise ValueError(escenario)
        if sin_dentellon:
            c = c.copiar(permitir_dentellon=False)
        if ampliado:
            c = c.copiar(espacio_ampliado=True)
        self.caso = c
        self.ampliado, self.sin_dentellon = bool(ampliado), bool(sin_dentellon)

        # ---- réplica de ejecutar_optimizacion() del orquestador, sin modificarlo
        cd = orq._resolver_caso_dict(c)
        err = caso_tiene_errores_bloqueantes(cd)
        if err:
            raise ValueError(err)
        es_muro = bool(cd.pop("es_muro", False))
        self.criterio, self.beta_obj = orq._criterio_del_caso(cd)
        permitir_cicl = bool(cd.pop("permitir_ciclopeo", False))
        costos = cd.pop("costos_unitarios", None)
        e2 = precios_invalidos_para_optimizar(costos, permitir_cicl)
        if e2:
            raise ValueError(e2)
        cota_terreno = cd.pop("cota_terreno", None)
        cd.pop("lado_estribo", None)
        scour_general = cd.pop("scour_general", None)
        cd.pop("scour_local", None)
        cota_name = cd.pop("cota_name", None)
        cota_name = float(dp.NAME if cota_name is None else cota_name)
        if cota_terreno is None:
            cota_terreno = cd.get("z_front")
        meta = {k: cd.pop(k, None) for k in ("cota_agua_media", "socavacion_sismo", "tipo_suelo", "L_puente", "esviaje")}
        P = dp.preparar(cd)
        P["hw"] = max(cota_name - P["z_base"], 0.0)
        orq._datos_auditoria(P, dict(meta, scour_general=scour_general), cota_name)
        sp = de.espacio(P, muro=es_muro)
        sp = orq.espacio_ciclopeo(sp, permitir_cicl, P)
        self.P, self.sp = P, sp
        self.nv = len(sp)
        self.ub = np.array([len(v) - 1 for v in sp.values()], float)
        self.claves = list(sp)
        self.H = float(P["H"])
        self.permite_ciclopeo = permitir_cicl
        self.costos, self.cota_terreno = costos, cota_terreno
        self.fc = float(cd.get("fc", 210.0)); self.fy = float(cd.get("fy", 4200.0)); self.gw = float(cd.get("gw", 1.0))
        self._parchear()

    # parches temporales (idénticos a los del orquestador)
    def _parchear(self):
        self._PU0, self._ZT0 = dict(de.PU), de.Z_TERRENO
        self._est0, self._GW0, self._BG0 = m.diseno_estructural, m.GW, de.BETA_GA
        self._ev0 = de.evaluar_diseno
        fc, fy, est0 = self.fc, self.fy, self._est0

        def _estr(p, fc_=None, fy_=None):
            return est0(p, fc=fc if fc_ is None else fc_, fy=fy if fy_ is None else fy_)
        de.BETA_GA = self.beta_obj + 0.05
        if self.costos:
            de.PU.update(self.costos)
        de.Z_TERRENO = float(self.cota_terreno) if self.cota_terreno is not None else self._ZT0
        m.diseno_estructural = _estr
        m.GW = self.gw
        # contador independiente: llamadas reales a la función objetivo del motor
        self.raw_calls = 0
        ev0 = self._ev0
        outer = self

        def contada(q, *a, **k):
            outer.raw_calls += 1
            return ev0(q, *a, **k)
        self.ev_cadena = orq._envolver_con_desplante(orq._envolver_con_criterio(contada, self.criterio))

    def cerrar(self):
        de.PU.clear(); de.PU.update(self._PU0)
        de.Z_TERRENO = self._ZT0
        m.diseno_estructural = self._est0
        m.GW = self._GW0
        de.BETA_GA = self._BG0
        de.evaluar_diseno = self._ev0

    def decodificar(self, xi):
        return de.decodificar(self.P, self.sp, xi)

    def valorar_expediente(self, xi):
        """Costo directo (S/ por m) del diseño xi con los precios del propio expediente .
        Usa el mismo diseno_estribo.costo() del motor; restaura los precios de referencia al terminar."""
        if not self.precios_exp:
            return None
        q = self.decodificar(xi)
        est = de.estructural(q)
        pu = dict(de.PU)
        try:
            de.PU.update(self.precios_exp)
            c = de.costo(q, est)
        finally:
            de.PU.clear(); de.PU.update(pu)
        return dict(total=float(c["total"]), vol_concreto=float(c["vol_concreto"]), vol_ciclopeo=float(c["vol_ciclopeo"]),
                    acero_kg=float(c["acero_kg"]))

    def beta_final(self, xi, n=N_MC_FINAL, seed=SEMILLA_BETA_FINAL):
        q = self.decodificar(xi)
        b = cf.betas(q, n=n, seed=seed)
        return {k: v["beta"] for k, v in b.items()}


# ------------------------------------------------------------------ evaluador con contador
class Evaluador:
    """Función objetivo con contador . Cuenta TODA llamada, también las repetidas y las rechazadas por R1."""

    def __init__(self, prob, presupuesto):
        self.pb = prob
        self.budget = int(presupuesto)
        self.n = 0
        self.costos, self.viols, self.t_cpu, self.t_wall = [], [], [], []
        self.hashes = set()
        self.n_R1 = 0            # rechazadas por reglas geométricas (costo 1e9)
        self.n_mc = 0            # evaluaciones en las que se calculó beta (Monte Carlo 5e4)
        self.n_err = 0
        self.best = None         # (F, xi) mejor por reglas de Deb entre TODO lo evaluado
        self.best_info = None
        self.primera_factible = None
        self.curva = []          # (n, mejor costo factible o nan) cada 40 evaluaciones
        self._t0c = time.process_time()
        self._t0w = time.perf_counter()

    def __call__(self, x):
        if self.n >= self.budget:
            raise Presupuesto()
        pb = self.pb
        xi = np.clip(np.round(np.asarray(x, float)), 0, pb.ub)
        q = pb.decodificar(xi)
        try:
            c, v, info = pb.ev_cadena(q)
        except Exception as e:                      # no debe ocurrir; se registra y se castiga
            self.n_err += 1
            c, v, info = 1e9, 1e6, None
            self.ultimo_error = repr(e)
        self.n += 1
        if c >= 1e9 - 1:
            self.n_R1 += 1
        if info is not None and "betas" in info:
            self.n_mc += 1
        self.costos.append(float(c)); self.viols.append(float(v))
        self.t_cpu.append(time.process_time() - self._t0c); self.t_wall.append(time.perf_counter() - self._t0w)
        self.hashes.add(tuple(int(t) for t in xi))
        F = (float(c), float(v))
        if self.best is None or deb_mejor(F, self.best[0]):
            self.best = (F, xi.copy())
            self.best_info = info
        if v == 0 and self.primera_factible is None:
            self.primera_factible = self.n
        if self.n % 40 == 0 or self.n == self.budget:
            self.curva.append((self.n, self.best[0][0] if self.best[0][1] == 0 else float("nan")))
        return F


# ------------------------------------------------------------------ población inicial común
def semillas_flujos(semilla):
    ss = np.random.SeedSequence(int(semilla)).spawn(2)
    return ss[0], ss[1]


def lhs(rng, n, ub):
    X = np.empty((n, len(ub)))
    for j, u in enumerate(ub):
        X[:, j] = (rng.permutation(n) + rng.random(n)) / n * u
    return X


def poblacion_inicial(semilla, n, ub):
    s0, _ = semillas_flujos(semilla)
    return lhs(np.random.default_rng(s0), n, ub)


def _orden_antiguo(F, i):
    """Llave de orden alternativa (infactible, violación, costo). Solo se usa con DEB_UNICO=False."""
    return (F[i][1] > 0, F[i][1], F[i][0])


def deb_mejor(a, b):
    """UNICA regla de restricciones de los tres algoritmos (Deb 2000, p. 315; motor: diseno_estribo.mejor):
    (1) dos factibles: gana el de menor costo; (2) factible vs infactible: gana el factible; (3) dos infactibles: gana la menor violación.
    a, b = (costo, violación). Estricta: en un empate (costo igual o violación igual) devuelve False en ambos sentidos."""
    return bool(de.mejor(a, b))


def deb_ordenar(F, idx=None):
    """Índices ordenados del mejor al peor con deb_mejor (orden estable: en empate se conserva el índice menor).
    Lo usan GA (élite) y GWO (alfa, beta, delta); PSO y el torneo del GA comparan de a pares con deb_mejor."""
    import functools
    idx = list(range(len(F))) if idx is None else list(idx)
    if not DEB_UNICO:
        return sorted(idx, key=lambda i: _orden_antiguo(F, i))

    def cmp(i, j):
        if deb_mejor(F[i], F[j]):
            return -1
        if deb_mejor(F[j], F[i]):
            return 1
        return 0
    return sorted(idx, key=functools.cmp_to_key(cmp))


# ------------------------------------------------------------------ algoritmos
def ga(ev, ub, X0, rng, pop=40, pc=0.8, b=0.35, pm_extra=0.05, elite=2, pm_gen=None):
    nv = len(ub)
    pmut = (1.0 / nv + pm_extra) if pm_gen is None else float(pm_gen)
    X = X0[:pop].copy()
    F = [ev(x) for x in X]
    while True:
        order = deb_ordenar(F)
        newX = [X[order[k]].copy() for k in range(elite)]
        newF = [F[order[k]] for k in range(elite)]          # élite pasa con su aptitud, NO se reevalúa
        hijos = []

        def torneo():
            i, j = rng.integers(0, pop, 2)
            return X[i] if deb_mejor(F[i], F[j]) else X[j]
        while len(hijos) < pop - elite:
            a, bb = torneo(), torneo()
            if rng.random() < pc:
                u = rng.random(nv)
                beta = np.where(u <= 0.5, -b * np.log(u + 1e-12), b * np.log(1 - u + 1e-12))
                c1 = a + beta * np.abs(a - bb); c2 = bb + beta * np.abs(a - bb)
            else:
                c1, c2 = a.copy(), bb.copy()
            for c in (c1, c2):
                for k in range(nv):
                    if rng.random() < pmut:
                        s = rng.random() ** 4
                        t = (c[k]) / ub[k] if ub[k] > 0 else 0
                        c[k] = c[k] - s * c[k] if rng.random() < t else c[k] + s * (ub[k] - c[k])
                c[:] = np.clip(np.round(c), 0, ub)
                hijos.append(c)
        hijos = hijos[:pop - elite]
        for c in hijos:
            F_c = ev(c)                                       # puede lanzar Presupuesto
            newX.append(c); newF.append(F_c)
        X, F = np.array(newX), newF


def pso(ev, ub, X0, rng, pop=40, w_max=0.72, w_min=0.72, c1=1.49, c2=1.49, vmax_frac=None):
    nv = len(ub)
    X = X0[:pop].copy(); V = np.zeros_like(X)
    F = [ev(x) for x in X]
    Pb, Fb = X.copy(), list(F)
    gi = deb_ordenar(Fb)[0]
    G, FG = Pb[gi].copy(), Fb[gi]
    vmax = None if vmax_frac is None else vmax_frac * ub
    while True:
        w = w_max - (w_max - w_min) * min(ev.n / ev.budget, 1.0)
        r1, r2 = rng.random((pop, nv)), rng.random((pop, nv))
        V = w * V + c1 * r1 * (Pb - X) + c2 * r2 * (G - X)
        if vmax is not None:
            V = np.clip(V, -vmax, vmax)
        X = np.clip(X + V, 0, ub)
        for i in range(pop):
            Fi = ev(X[i])                                      # puede lanzar Presupuesto
            F[i] = Fi
            if deb_mejor(Fi, Fb[i]):
                Pb[i], Fb[i] = X[i].copy(), Fi
                if deb_mejor(Fi, FG):
                    G, FG = X[i].copy(), Fi


def _gwo_actualizar_lideres(lid, x, f):
    """Memoria de las tres mejores soluciones históricas (alfa, beta, delta) del GWO elitista (GWO elitista).
    lid = lista de hasta 3 pares (x, f) ordenada del mejor al peor con deb_mejor (criterio de Deb unificado).
    Inserta (x, f) en la primera posición k donde deb_mejor(f, f_k) es verdadero y desplaza hacia abajo a los demás
    (el antiguo alfa pasa a beta, etc.; el que sale del tercer lugar se descarta). Si la lista aún tiene menos de 3, se completa.
    Comparación ESTRICTA (empate no desplaza). Además, un punto cuyo diseño evaluado (posición redondeada a la grilla, que es lo
    que evalúa el evaluador) coincide con el de un líder ya guardado NO entra: las tres guardadas son tres soluciones distintas,
    no tres posiciones continuas que caen en el mismo diseño (en esta grilla discreta, sin esto alfa = beta = delta al converger).
    Interpretación propia: Mirjalili et al. (2014) dicen «save the first three best solutions
    obtained so far» (p. 49) pero no detallan en esas páginas el desempate ni cómo se desplaza la jerarquía con el criterio de Deb
    (el artículo trata las restricciones con penalización simple, pp. 54-55); el desplazamiento y el desempate de aquí son decisión de implementación."""
    clave = tuple(int(round(float(v))) for v in x)
    if any(clave == tuple(int(round(float(v))) for v in p[0]) for p in lid):
        return
    for k in range(len(lid)):
        if deb_mejor(f, lid[k][1]):
            lid.insert(k, (x.copy(), f))
            del lid[3:]
            return
    if len(lid) < 3:
        lid.append((x.copy(), f))


def gwo(ev, ub, X0, rng, pop=40, q=1.0):
    nv = len(ub)
    X = X0[:pop].copy()
    F = []
    lid = []                                               # memoria de alfa, beta, delta (solo se usa con GWO_ELITISTA)
    for x in X:
        F.append(ev(x))                                    # puede lanzar Presupuesto
        _gwo_actualizar_lideres(lid, x, F[-1])
    if GWO_ELITISTA and len(lid) < 3:
        # Población inicial con menos de 3 diseños distintos. Se completan beta/delta con réplicas del mejor (con 3 o más no cambia nada).
        import warnings
        warnings.warn(f"GWO elitista: la población inicial tiene solo {len(lid)} diseño(s) distinto(s); alfa/beta/delta se completan con réplicas del mejor")
        while len(lid) < 3:
            lid.append((lid[0][0].copy(), lid[0][1]))
    while True:
        t = min(ev.n / ev.budget, 1.0)
        a = 2.0 * (1.0 - t ** q)
        if GWO_ELITISTA:
            alpha, beta_w, delta = lid[0][0].copy(), lid[1][0].copy(), lid[2][0].copy()
        else:
            order = deb_ordenar(F)
            alpha, beta_w, delta = X[order[0]].copy(), X[order[1]].copy(), X[order[2]].copy()
        Xn = np.empty_like(X)
        for i in range(pop):
            x = X[i]
            comp = []
            for lider in (alpha, beta_w, delta):
                r1, r2 = rng.random(nv), rng.random(nv)
                A, C = 2 * a * r1 - a, 2 * r2
                comp.append(lider - A * np.abs(C * lider - x))
            Xn[i] = np.clip((comp[0] + comp[1] + comp[2]) / 3.0, 0, ub)
        X = Xn
        F = []
        for i in range(pop):
            F.append(ev(X[i]))                                 # puede lanzar Presupuesto
            _gwo_actualizar_lideres(lid, X[i], F[-1])


def config_poblacion(cfg_alg, pop):
    """Copia de la configuración de un algoritmo con OTRA población. No toca ningún operador (pc, pm, w, c, q...).
    pop = 40 o 90 (10 x 9 variables, Deb 2000, N = 10 n)."""
    c = dict(cfg_alg)
    c["pop"] = int(pop)
    return c


def _algoritmo(alg, cfg_nombre):
    if alg == "GA":
        return ga, CONFIG["GA"]
    if alg == "PSO":
        return pso, CONFIG[cfg_nombre]
    if alg == "GWO":
        return gwo, CONFIG["GWO"]
    raise ValueError(alg)


# ------------------------------------------------------------------ una corrida
def correr(caso_nombre, escenario, alg, semilla, presupuesto, cfg_nombre=None, sin_dentellon=False,
           ampliado=False, beta_final=True, caso=None, guardar_log=None, cfg=None):
    """Una corrida completa. Devuelve (fila, detalle). Aplica y restaura los parches del motor.
    cfg: dict opcional que REEMPLAZA la configuración por nombre (ajuste de parámetros y configuración congelada)."""
    cfg_nombre = cfg_nombre or ("PSO_B" if alg == "PSO" else alg)
    pb = Problema(caso_nombre, escenario, sin_dentellon=sin_dentellon, ampliado=ampliado, caso=caso)
    try:
        fn, cfg0 = _algoritmo(alg, cfg_nombre)
        cfg = dict(cfg0) if cfg is None else dict(cfg)
        ev = Evaluador(pb, presupuesto)
        X0 = poblacion_inicial(semilla, cfg["pop"], pb.ub)
        _, s1 = semillas_flujos(semilla)
        rng = np.random.default_rng(s1)
        c0, w0 = time.process_time(), time.perf_counter()
        try:
            fn(ev, pb.ub, X0, rng, **cfg)
        except Presupuesto:
            pass
        t_cpu, t_wall = time.process_time() - c0, time.perf_counter() - w0
        (cb, vb), xb = ev.best
        cumple = (vb == 0)
        fila = dict(caso=caso_nombre, escenario=escenario, algoritmo=alg, config=cfg_nombre, semilla=semilla,
                    presupuesto=presupuesto, sin_dentellon=int(sin_dentellon),
                    espacio="ampliado" if ampliado else "base", nv=pb.nv, H=pb.H,
                    evaluaciones=ev.n, llamadas_reales_motor=pb.raw_calls, disenos_unicos=len(ev.hashes),
                    rechazadas_R1=ev.n_R1, evals_con_MC=ev.n_mc, errores=ev.n_err,
                    n_factibles=int(sum(1 for v in ev.viols if v == 0)),
                    primera_factible=ev.primera_factible if ev.primera_factible is not None else float("nan"),
                    costo=cb if cumple else float("nan"), viol_mejor=vb, cumple_interno=int(cumple),
                    t_cpu_busqueda_s=round(t_cpu, 4), t_wall_busqueda_s=round(t_wall, 4),
                    t_cpu_por_eval_ms=round(1000 * t_cpu / max(ev.n, 1), 4),
                    pop_inicial_sha1=hashlib.sha1(np.round(X0, 12).tobytes()).hexdigest()[:12],
                    primeras40_sha1=hashlib.sha1(np.array(ev.costos[:40] + ev.viols[:40]).tobytes()).hexdigest()[:12])
        for nm in ("sli", "ecc", "bea"):
            fila[f"beta5e4_{nm}"] = float("nan")
        if cumple and ev.best_info and "betas" in ev.best_info:
            for nm in ("sli", "ecc", "bea"):
                fila[f"beta5e4_{nm}"] = ev.best_info["betas"].get(nm, float("nan"))
        fila["cfg_json"] = json.dumps(cfg, sort_keys=True)
        fila["dent_cfg"] = json.dumps(m.DENT, sort_keys=True)
        fila["deb_unico"] = int(DEB_UNICO)
        fila["costo_exp"] = float("nan")
        for nm in ("vol_concreto", "vol_ciclopeo", "acero_kg"):
            fila[nm] = float("nan")
        if cumple:
            vx = pb.valorar_expediente(xb)
            if vx:
                fila["costo_exp"] = vx["total"]
                for nm in ("vol_concreto", "vol_ciclopeo", "acero_kg"):
                    fila[nm] = vx[nm]
        fila.update({f"idx_{k}": int(xb[i]) for i, k in enumerate(pb.claves)})
        fila["geom"] = json.dumps({k: float(v) for k, v in pb.decodificar(xb).items() if k in
                                   ("B", "Lp", "D", "tinf", "tsup", "hc", "ov", "hdent", "bdent")})
        # beta final, 1e6 muestras, semilla común 
        for nm in ("sli", "ecc", "bea"):
            fila[f"beta1e6_{nm}"] = float("nan")
        fila["beta1e6_min"] = float("nan"); fila["t_beta_final_s"] = float("nan"); fila["factible_final"] = 0
        if beta_final and cumple:
            t0 = time.perf_counter()
            b = pb.beta_final(xb)
            fila["t_beta_final_s"] = round(time.perf_counter() - t0, 3)
            for nm in ("sli", "ecc", "bea"):
                fila[f"beta1e6_{nm}"] = b[nm]
            fila["beta1e6_min"] = min(b["sli"], b["ecc"], b["bea"])
            fila["factible_final"] = int(fila["beta1e6_min"] >= 3.0) if escenario == "E3" else 1
        # cortes de la curva (a 20 %, 50 %, 100 % del presupuesto)
        for frac in (0.2, 0.5, 1.0):
            k = int(round(frac * presupuesto))
            vals = [c for (n, c) in ev.curva if n <= k]
            fila[f"mejor_a_{k}"] = vals[-1] if vals else float("nan")
            fila[f"mejor_a_{int(round(frac * 100))}pct"] = vals[-1] if vals else float("nan")
        # curvas por bloque de 40 evaluaciones: mejor factible acumulado, n.º de factibles acumulado, CPU acumulado
        viols_a = np.array(ev.viols); costos_a = np.array(ev.costos)
        cum_fact = np.cumsum(viols_a == 0)
        pasos = np.arange(40, ev.n + 1, 40)
        if ev.n % 40 and (len(pasos) == 0 or pasos[-1] != ev.n):
            pasos = np.r_[pasos, ev.n]
        mejor_acum = []
        mejor = np.inf
        fact_costos = np.where(viols_a == 0, costos_a, np.inf)
        run_min = np.minimum.accumulate(fact_costos) if len(fact_costos) else fact_costos
        curvas = dict(n=pasos, mejor_factible=np.where(np.isfinite(run_min[pasos - 1]), run_min[pasos - 1], np.nan),
                      n_factibles=cum_fact[pasos - 1], t_cpu=np.array(ev.t_cpu)[pasos - 1])
        detalle = dict(costos=ev.costos, viols=ev.viols, t_cpu=ev.t_cpu, curva=ev.curva, curvas=curvas)
        if guardar_log:
            np.savez_compressed(guardar_log, n=curvas["n"].astype(np.int32), mejor_factible=curvas["mejor_factible"].astype(np.float64),
                                n_factibles=curvas["n_factibles"].astype(np.int32), t_cpu=curvas["t_cpu"].astype(np.float32))
        return fila, detalle
    finally:
        pb.cerrar()

# -*- coding: utf-8 -*-
"""
core/validador.py
Validacion de rangos fisicos razonables para los campos de CasoDiseno, en el
mismo espiritu (y mismo rol) que RANGOS/la validacion no bloqueante del
modulo A (config_socavacion.py): fuera de rango = advertencia,
NO bloqueo. Los NUMEROS de aqui son distintos (son variables de geotecnia/
sismicidad/costos de un estribo, no las variables adimensionales Fr/L_h/d50_h
de socavacion), pero el rol y el estilo (min/max + etiqueta + mensaje) se
replican a proposito.

el proyecto no ha fijado limites normativos exactos para cada campo (serian
pendientes de confirmacion caso por caso), asi que estos rangos son
"de sentido fisico" -- amplios a proposito para no bloquear casos reales --
y se documentan con su justificacion. Un valor fuera de rango NUNCA impide
ejecutar_optimizacion(); solo se reporta como advertencia para que el
usuario (o la futura UI) decida.
"""
from __future__ import annotations

import math
from typing import Optional

# Cada entrada: (min, max, etiqueta, nota). min/max son limites "de sentido
# fisico" (no un codigo normativo especifico); fuera de ese rango se advierte
# posible error de tipeo o un caso extremo que merece revision manual.
RANGOS: dict[str, dict] = {
    "H":    dict(min=1.0, max=25.0, etiqueta="H (altura total del estribo)", nota="m; estribos de puentes típicos entre 2 y 15 m"),
    "D":    dict(min=0.30, max=4.0, etiqueta="D (espesor de zapata)", nota="m"),
    "B":    dict(min=1.0, max=20.0, etiqueta="B (ancho de zapata)", nota="m"),
    "Lp":   dict(min=0.20, max=10.0, etiqueta="Lp (longitud de punta)", nota="m; debe ser < B/2 (ver evaluar_diseno)"),
    "tsup": dict(min=0.20, max=2.0, etiqueta="t_sup (espesor superior de pantalla)", nota="m"),
    "tinf": dict(min=0.20, max=3.0, etiqueta="t_inf (espesor inferior de pantalla)", nota="m; debe ser >= t_sup"),

    "phif": dict(min=0.0, max=45.0, etiqueta="phi_f (fricción del suelo de fundación)", nota="grados"),
    "cf":   dict(min=0.0, max=15.0, etiqueta="c_f (cohesión del suelo de fundación)", nota="t/m2 (0 a ~1.5 kg/cm2)"),
    "gf":   dict(min=1.0, max=2.3, etiqueta="gamma_f (peso unitario natural, fundación)", nota="t/m3"),
    "gfsat": dict(min=1.2, max=2.4, etiqueta="gamma_f,sat (peso unitario saturado, fundación)", nota="t/m3; debe ser >= gamma_f"),
    "qadm": dict(min=1.0, max=100.0, etiqueta="q_adm (presión admisible del suelo)", nota="t/m2 (~0.1 a 10 kg/cm2)"),
    "qR_EMS": dict(min=0.0, max=150.0, etiqueta="q_R EMS (presión resistente del EMS)", nota="t/m2, referencial"),

    "gs":  dict(min=1.3, max=2.3, etiqueta="gamma_s (relleno compactado)", nota="t/m3; AASHTO 3.5.1-1 típico 1.9-2.1"),
    "phi": dict(min=20.0, max=45.0, etiqueta="phi (fricción del relleno)", nota="grados"),
    "delta": dict(min=0.0, max=35.0, etiqueta="delta (fricción relleno-muro)", nota="grados; 0 es conservador"),
    "beta":  dict(min=-15.0, max=35.0, etiqueta="beta (pendiente del relleno sobre el talón)", nota="grados desde la horizontal; AASHTO 3.11.5.3/A11.3.1 exige beta < phi, si no la ecuación de Coulomb/M-O no es válida (ver relación lógica abajo); 0 = ejemplo real"),
    "theta": dict(min=60.0, max=120.0, etiqueta="theta (inclinación del paramento posterior)", nota="grados desde la horizontal, 90 = vertical (AASHTO 3.11.5.3); fuera de +-30 grados de la vertical el muro dejaría de ser un estribo/muro convencional, revisar; 90 = ejemplo real"),
    "gc":  dict(min=2.2, max=2.6, etiqueta="gamma_c (concreto armado)", nota="t/m3; AASHTO 3.5.1 = 2.40 típico"),
    "gw":  dict(min=0.95, max=1.05, etiqueta="gamma_w (agua)", nota="t/m3"),

    "PDC": dict(min=0.0, max=60.0, etiqueta="PDC (carga muerta de superestructura)", nota="t/m, por estribo; insumo externo, no se recalcula"),
    "PDW": dict(min=0.0, max=15.0, etiqueta="PDW (carga de carpeta asfáltica)", nota="t/m, por estribo; insumo externo"),
    "PLL": dict(min=0.0, max=40.0, etiqueta="PLL+IM (carga viva + impacto)", nota="t/m, por estribo; incluye peatonal si aplica (ver NOTA_CARGA_PEATONAL)"),
    "BR":  dict(min=0.0, max=10.0, etiqueta="BR (fuerza de frenado)", nota="t/m, por estribo"),
    "hBR": dict(min=0.0, max=4.0, etiqueta="h_BR (altura de aplicación de BR)", nota="m sobre la rasante"),

    "PGA":    dict(min=0.05, max=0.80, etiqueta="PGA", nota="g; E.030/Manual de Puentes MTC, Tr 475-1000"),
    "Fpga":   dict(min=0.8, max=1.6, etiqueta="F_pga (factor de sitio)", nota="AASHTO Tabla 3.10.3.2-1"),
    "kh_fac": dict(min=0.0, max=1.0, etiqueta="kh_fac (fracción de kh0 usada como kh)", nota="AASHTO 11.6.5.2.2; 0.5 = muro que admite desplazamiento, 1.0 = muro rígido/inmóvil"),

    "fc": dict(min=140.0, max=420.0, etiqueta="f'c (concreto)", nota="kg/cm2"),
    "fy": dict(min=2800.0, max=6000.0, etiqueta="fy (acero)", nota="kg/cm2; 4200 = grado 60 típico"),

    "scour": dict(min=0.0, max=10.0, etiqueta="socavación total de diseño", nota="m"),
    "scour_general": dict(min=0.0, max=8.0, etiqueta="socavación general", nota="m"),
    "scour_local": dict(min=0.0, max=8.0, etiqueta="socavación local", nota="m"),
}

# costos unitarios (S/ por unidad); todos deben ser > 0. Limite superior
# amplio (no hay un "rango normativo"; solo se advierte un posible error de
# tipeo, p.ej. un cero de mas).
RANGOS_COSTOS: dict[str, dict] = {
    "conc_zap":  dict(min=50.0, max=3000.0, etiqueta="concreto de zapata", nota="S/ por m3"),
    "conc_pant": dict(min=50.0, max=3000.0, etiqueta="concreto de pantalla", nota="S/ por m3"),
    "ciclopeo":  dict(min=50.0, max=3000.0, etiqueta="concreto ciclópeo", nota="S/ por m3"),
    "acero":     dict(min=1.0, max=30.0, etiqueta="acero de refuerzo", nota="S/ por kg"),
    "enc_pant":  dict(min=10.0, max=400.0, etiqueta="encofrado de pantalla", nota="S/ por m2"),
    "enc_zap":   dict(min=10.0, max=400.0, etiqueta="encofrado de zapata", nota="S/ por m2"),
    "excav":     dict(min=1.0, max=200.0, etiqueta="excavación", nota="S/ por m3"),
    "elimin":    dict(min=1.0, max=300.0, etiqueta="eliminación de material", nota="S/ por m3"),
    "relleno":   dict(min=10.0, max=600.0, etiqueta="relleno con material de préstamo", nota="S/ por m3"),
}


def _advertencias_de_dict(valores: dict, rangos: dict, prefijo: str = "") -> list[str]:
    avisos = []
    for campo, r in rangos.items():
        if campo not in valores or valores[campo] is None:
            continue
        try:
            v = float(valores[campo])
        except (TypeError, ValueError):
            avisos.append(f"{prefijo}{r['etiqueta']}: valor no numérico ({valores[campo]!r}).")
            continue
        if v < r["min"] or v > r["max"]:
            avisos.append(
                f"{prefijo}{r['etiqueta']} = {v:g} fuera del rango razonable "
                f"[{r['min']:g}, {r['max']:g}] ({r['nota']}). Verifique el dato; "
                f"no se bloquea la optimización."
            )
    return avisos


def validar_caso(caso) -> list[str]:
    """Devuelve una lista de advertencias (str), vacia si todo esta dentro de
    rango. NO lanza excepciones por valores fuera de rango (validacion no
    bloqueante, igual rol que RANGOS de config_socavacion.py); si lanza
    excepciones es solo por datos estructuralmente invalidos (ver abajo)."""
    d = caso.a_dict() if hasattr(caso, "a_dict") else dict(caso)

    avisos = _advertencias_de_dict(d, RANGOS)
    costos = d.get("costos_unitarios") or {}
    avisos += _advertencias_de_dict(costos, RANGOS_COSTOS, prefijo="costo unitario ")

    # relaciones logicas basicas entre campos (no cubiertas por un rango por
    # campo); mismo criterio no bloqueante.
    try:
        if float(d.get("tsup", 0)) > float(d.get("tinf", 0)):
            avisos.append("t_sup > t_inf: la pantalla sería más ancha arriba que abajo (inusual; revisar).")
    except (TypeError, ValueError):
        pass
    try:
        if float(d.get("Lp", 0)) > 0 and float(d.get("B", 0)) > 0 and float(d.get("Lp")) > float(d.get("B")) / 2:
            avisos.append("Lp > B/2: la punta ocupa más de la mitad del ancho de zapata (revisar geometría objetivo).")
    except (TypeError, ValueError):
        pass
    try:
        if float(d.get("gfsat", 0)) < float(d.get("gf", 0)):
            avisos.append("gamma_f,sat < gamma_f: el peso saturado debería ser mayor o igual al natural.")
    except (TypeError, ValueError):
        pass
    try:
        beta_v, phi_v = float(d.get("beta", 0)), float(d.get("phi", 0))
        if beta_v >= phi_v:
            avisos.append(
                f"beta ({beta_v:g} grados) >= phi ({phi_v:g} grados): la ecuación de Coulomb/Mononobe-Okabe "
                "(AASHTO 3.11.5.3 / A11.3.1) exige que la pendiente del relleno sea menor que su fricción "
                "interna; el resultado de Ka/Kae no es confiable."
            )
    except (TypeError, ValueError):
        pass
    if not d.get("nombre"):
        avisos.append("El caso no tiene nombre (campo 'nombre' vacío); se recomienda nombrarlo para los reportes.")

    # z_base/z_front en 0 (valor por defecto de un "Caso nuevo" sin llenar):
    # backend/motor/datos_ejemplo.py::preparar() calcula el tirante de agua
    # como hw = max(NAME - z_base, 0), con NAME ~3494 msnm (nivel de aguas
    # maximas del caso ejemplo); si z_base se deja en 0, hw sale ~3494 m de
    # columna de agua -- fisicamente absurdo -- y hace que TODAS las razones
    # demanda/capacidad del Paso 4 salgan en el valor centinela 99.000 (ver
    # ui/pantalla_optimizacion.py). Se advierte aqui, ANTES de optimizar.
    try:
        if float(d.get("z_base", 0)) == 0.0 and float(d.get("z_front", 0)) == 0.0:
            avisos.append(
                "z_base y z_front siguen en 0 (valores por defecto, no una cota real): "
                "el motor interpretará esto como una columna de agua irreal sobre el "
                "estribo y el Paso 4 'Optimización' mostrará 99.000 en todas las "
                "razones demanda/capacidad. Ingrese las cotas reales (msnm) o cargue "
                "'Caso ejemplo' antes de optimizar."
            )
    except (TypeError, ValueError):
        pass

    # --- combinaciones fisicamente incoherentes (AMPLIADO 
    # prueba de robustez): el motor las ACEPTABA en silencio. Siguen siendo
    # advertencias (no bloquean), igual criterio que el resto de esta funcion.
    try:
        z_base, z_front = float(d.get("z_base", 0)), float(d.get("z_front", 0))
        scour = float(d.get("scour", 0))
        if not (z_base == 0.0 and z_front == 0.0):
            if z_base >= z_front:
                avisos.append(
                    f"La cota de desplante z_base ({z_base:.2f} msnm) está a la altura o por "
                    f"encima del terreno al pie z_front ({z_front:.2f} msnm): la zapata no "
                    "quedaría enterrada. Revise las cotas."
                )
            elif z_front - scour < z_base:
                avisos.append(
                    f"El fondo socavado (z_front - socavación = {z_front - scour:.2f} msnm) queda "
                    f"por debajo del desplante de la zapata (z_base = {z_base:.2f} msnm): la "
                    "zapata quedaría descalzada. El motor solo anula el suelo frontal (empuje "
                    "pasivo); no modela el descalce. Revise la profundidad de desplante."
                )
        sg, sl = d.get("scour_general"), d.get("scour_local")
        if sg is not None and sl is not None and abs(float(sg) + float(sl) - scour) > 0.005:
            avisos.append(
                f"La socavación total ({scour:.2f} m) no coincide con general + local "
                f"({float(sg):.2f} + {float(sl):.2f} = {float(sg) + float(sl):.2f} m). "
                "El motor usa la total."
            )
        cn = d.get("cota_name")
        # F7: NAME sobre la rasante (corona del estribo)
        try:
            if cn is not None and not (z_base == 0.0 and z_front == 0.0) and float(cn) > z_base + float(d.get("H", 0)):
                avisos.append(
                    f"El NAME ({float(cn):.2f} msnm) queda sobre la corona del estribo "
                    f"(z_base + H = {z_base + float(d.get('H', 0)):.2f} msnm): el estribo quedaría sumergido. El "
                    "motor limita la subpresión a la altura sumergida del sistema; revise el NAME o la altura H.")
        except (TypeError, ValueError):
            pass
        if cn is not None and not (z_base == 0.0 and z_front == 0.0) and float(cn) - z_base > 30.0:
            avisos.append(
                f"El NAME ({float(cn):.2f} msnm) queda {float(cn) - z_base:.1f} m sobre la base de "
                "la zapata: revise que sea la cota del nivel de aguas máximas de ESTE puente."
            )
        ct = d.get("cota_terreno")
        if ct is not None and float(ct) < z_base:
            avisos.append(
                f"La cota de terreno para excavación ({float(ct):.2f} msnm) está por debajo del "
                f"desplante z_base ({z_base:.2f} msnm): el volumen de excavación saldría 0."
            )
    except (TypeError, ValueError):
        pass
    try:
        if float(d.get("delta", 0)) > float(d.get("phi", 0)):
            avisos.append(
                "δ (fricción relleno-muro) mayor que φ (fricción del relleno): físicamente δ no "
                "debería superar a φ (AASHTO 3.11.5.3 sugiere δ entre 0 y 2/3 φ)."
            )
    except (TypeError, ValueError):
        pass
    try:
        kh = float(d.get("kh_fac", 0)) * float(d.get("Fpga", 0)) * float(d.get("PGA", 0))
        theta_sis = math.degrees(math.atan(kh))
        if float(d.get("phi", 0)) - theta_sis - float(d.get("beta", 0)) < 0:
            avisos.append(
                f"Con kh = {kh:.3f} el ángulo sísmico ({theta_sis:.1f}°) más β supera a φ: la "
                "ecuación de Mononobe-Okabe (AASHTO A11.3.1) no tiene solución real y el motor "
                "recorta el término; Kae no es confiable. Revise PGA, F_pga y kh_fac."
            )
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    try:
        if d.get("es_muro") and any(float(d.get(k, 0)) > 0 for k in ("PDC", "PDW", "PLL", "BR")):
            avisos.append(
                "Marcó \"alero / muro de contención\" pero PDC, PDW, PLL+IM o BR no son 0: el "
                "motor SÍ aplicará esas cargas de puente al muro. Póngalas en 0 si no corresponden."
            )
    except (TypeError, ValueError):
        pass

    return avisos


# --------------------------------------------------- hiperparametros GA/PSO/GWO
# Minimos de sentido fisico/algoritmico para Poblacion/manada e Iteraciones
# (el proyecto, correccion  tras un bug real en vivo, ver backend/
# orquestador.py y ui/pantalla_entrada.py): no son valores arbitrarios, son
# el minimo que el MOTOR CONGELADO (backend/motor/diseno_estribo.py::ga())
# necesita para no romperse. ga() hace, cada generacion,
# `newX = [X[order[0]].copy(), X[order[1]].copy()]` (elitismo de los 2
# mejores) -- con pop=1 `order` tiene un solo elemento y `order[1]` lanza
# "list index out of range" (confirmado leyendo diseno_estribo.py linea 211;
# el traceback que ve el usuario senala backend/orquestador.py linea 252
# porque esa es la linea que LLAMA a de.ga(), no donde esta el error real).
# MIN_POBLACION=10 da margen real de diversidad genetica/de enjambre (2 es
# el minimo que no revienta, pero un GA/PSO/GWO con pop=2-9 no converge a
# nada util); MIN_ITERACIONES=5 es un minimo de sentido comun equivalente
# (con 1-2 generaciones el optimizador casi no se mueve del punto inicial).
MIN_POBLACION = 10
MIN_ITERACIONES = 5

# Tope MAXIMO: un
# valor muy alto NO rompe el motor (solo tarda mas), pero el proyecto quiere
# evitar que un error de tipeo (p.ej. un cero de mas) deje el software
# corriendo horas sin que el usuario se de cuenta. Los numeros no son
# arbitrarios: material no publicado
# prueba GA con pop en {40,80,120,160} (pop=120/160 dan costo medio IGUAL
# o PEOR que pop=80 -- no hay beneficio de subir) y PSO con n en
# {40,80,120,160} (n=160 solo mejora marginalmente) e iteraciones en
# {80,160,240,320} para ambos (PSO converge antes de la iteracion 80 en
# el problema real; its=160, el valor de produccion, "no aporta nada sobre
# its=80"). MAX_POBLACION=300 y MAX_ITERACIONES=500 quedan deliberadamente
# por encima del rango probado (160 / 320) para no bloquear una corrida de
# verificacion/investigacion legitima, pero bastante por debajo de "varias
# horas sin darse cuenta" para atrapar un error de tipeo real.
MAX_POBLACION = 300
MAX_ITERACIONES = 500


def validar_parametros_optimizador(pop: Optional[int], iteraciones: Optional[int]) -> Optional[str]:
    """Valida Poblacion/manada e Iteraciones ANTES de correr GA/PSO/GWO.
    A diferencia de validar_caso() (advertencias no bloqueantes), esto SI
    debe bloquear: un pop/iteraciones demasiado chico no es "un caso
    extremo que merece revision", es un valor que rompe el motor
    (pop=1) o que no tiene sentido para un algoritmo evolutivo/de enjambre;
    y uno demasiado grande probablemente es un error de tipeo que dejaria
    el software corriendo horas sin que el usuario se de cuenta.
    Devuelve un mensaje de error claro (listo para mostrar en la UI), o
    None si los valores son validos. pop/iteraciones en None (= "usar el
    default del algoritmo") siempre se considera valido."""
    if pop is not None and pop < MIN_POBLACION:
        return (
            f"Población/manada = {pop} es demasiado pequeña: GA/PSO/GWO necesitan "
            f"una población mínima para poder cruzar/mutar individuos y converger "
            f"(con poblaciones de 1 el motor ni siquiera puede ejecutar su elitismo "
            f"interno y falla). Use un valor >= {MIN_POBLACION} (valores de "
            f"producción validados por el estudio de sensibilidad: GA pop=80, "
            f"PSO/GWO n=50-80)."
        )
    if pop is not None and pop > MAX_POBLACION:
        return (
            f"Población/manada = {pop} supera el máximo permitido ({MAX_POBLACION}). "
            f"El estudio de sensibilidad de hiperparámetros muestra que valores "
            f"mayores a 160 no mejoran el resultado (pop=120/160 dan un costo medio "
            f"igual o peor que pop=80) y solo consumen tiempo de cómputo adicional "
            f"en proporción directa al tamaño de la población. Si escribió un cero "
            f"de más por error, corríjalo; si de verdad necesita un valor mayor para "
            f"una corrida de investigación puntual, ejecútela por script "
            f"(backend.orquestador.ejecutar_optimizacion), no desde esta pantalla."
        )
    if iteraciones is not None and iteraciones < MIN_ITERACIONES:
        return (
            f"Iteraciones = {iteraciones} es demasiado bajo: el algoritmo apenas "
            f"tendría tiempo de moverse del punto inicial. Use un valor >= "
            f"{MIN_ITERACIONES} (valor de producción validado: 160)."
        )
    if iteraciones is not None and iteraciones > MAX_ITERACIONES:
        return (
            f"Iteraciones = {iteraciones} supera el máximo permitido "
            f"({MAX_ITERACIONES}). El estudio de sensibilidad de hiperparámetros "
            f"muestra que el costo final no cambia entre 80, 160, 240 y 320 "
            f"iteraciones (el optimizador ya convergió antes de la iteración 80 en "
            f"los casos probados): valores mayores no mejoran el resultado y solo "
            f"consumen tiempo innecesario. Si escribió un cero de más por error, "
            f"corríjalo; si de verdad necesita un valor mayor para una corrida de "
            f"investigación puntual, ejecútela por script "
            f"(backend.orquestador.ejecutar_optimizacion), no desde esta pantalla."
        )
    return None


def caso_tiene_errores_bloqueantes(caso) -> Optional[str]:
    """A diferencia de validar_caso() (advertencias), esto SI debe bloquear:
    campos requeridos ausentes o con valores que rompen el motor de calculo
    (p.ej. H<=0 o B<=0, division por cero en motor_estribo.geometria()).
    Devuelve un mensaje de error, o None si el caso es ejecutable.

    CORRECCION  (pruebas de robustez de caja negra, pedidas por
    el proyecto pensando en la sustentacion): esta funcion existia pero NUNCA se
    llamaba desde la UI (ui/pantalla_entrada.py::_on_ejecutar() solo llamaba
    a validar_caso(), no bloqueante, y a validar_parametros_optimizador()).
    Resultado real reproducido: con H=0 (o negativo) en el Paso 3, el boton
    "Ejecutar optimizacion" igual se habilitaba y disparaba el QThread, que
    terminaba fallando adentro del motor con una excepcion tecnica cruda
    (ZeroDivisionError/degenerada, segun el punto exacto de division por H)
    en vez de un mensaje claro ANTES de correr. Ahora SI se llama desde
    _on_ejecutar(), igual criterio que validar_parametros_optimizador()."""
    d = caso.a_dict() if hasattr(caso, "a_dict") else dict(caso)

    # --- AMPLIADO  (segunda prueba de robustez, valores
    # "incorrectos" criterio de diseno antes de cerrar el software). Antes
    # solo se bloqueaban H/D/B/Lp/tsup/tinf <= 0 y qadm <= 0; las pruebas
    # mostraron que el motor ACEPTABA EN SILENCIO (y a veces daba "cumple"
    # con un costo absurdo) pesos unitarios negativos o nulos (gc = 0 ademas
    # se caia con ZeroDivisionError), cargas y costos negativos, angulos
    # imposibles (phi = 90, beta >= phi, theta = 0/180 -> Ka = NaN), y una
    # cajuela mas alta que el propio estribo. Estos bloqueos solo cubren lo
    # FISICAMENTE IMPOSIBLE o lo que el motor no puede evaluar; los rangos
    # "razonables" siguen siendo advertencias no bloqueantes (validar_caso).
    def _num(campo):
        v = d.get(campo)
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise _ErrorDato(f"'{campo}' debe ser numérico (recibido: {v!r}).")
        if not math.isfinite(x):
            raise _ErrorDato(f"'{campo}' debe ser un número finito (recibido: {v!r}).")
        return x

    try:
        for campo in ("H", "D", "B", "Lp", "tsup", "tinf"):
            if _num(campo) <= 0:
                return f"'{campo}' debe ser un número mayor que 0 (recibido: {d.get(campo)!r})."
        if _num("qadm") <= 0:
            return "'qadm' (presión admisible del suelo) debe ser mayor que 0."

        # cualquier otro numero del caso: finito (NaN/inf rompen el motor)
        for campo in ("z_base", "z_front", "scour", "bpar", "hpar", "e1", "e2", "t1", "t2",
                      "hlosa", "phif", "cf", "gf", "gfsat", "qR_EMS", "gs", "phi", "delta",
                      "beta", "theta", "gc", "gw", "PDC", "PDW", "PLL", "BR", "hBR",
                      "PGA", "Fpga", "kh_fac", "fc", "fy",
                      "scour_general", "scour_local", "cota_name"):
            if campo in d and d[campo] is not None:
                _num(campo)

        for campo, nombre in (("gc", "γ_c (peso unitario del concreto)"),
                              ("gs", "γ_s (peso unitario del relleno)"),
                              ("gf", "γ_f (peso unitario natural del suelo de fundación)"),
                              ("gfsat", "γ_f,sat (peso unitario saturado del suelo de fundación)"),
                              ("gw", "γ_w (peso unitario del agua)"),
                              ("fc", "f'c (resistencia del concreto)"),
                              ("fy", "fy (fluencia del acero)")):
            if campo in d and _num(campo) <= 0:
                return f"{nombre} debe ser mayor que 0 (recibido: {d[campo]!r})."

        for campo, nombre in (("scour", "La socavación de diseño"),
                              ("scour_general", "La socavación general"),
                              ("scour_local", "La socavación local"),
                              ("cf", "La cohesión c_f"),
                              ("PDC", "PDC"), ("PDW", "PDW"), ("PLL", "PLL+IM"), ("BR", "BR"),
                              ("hBR", "h_BR"), ("PGA", "PGA"), ("Fpga", "F_pga"),
                              ("kh_fac", "kh_fac"), ("bpar", "b_par"), ("hpar", "h_par"),
                              ("e1", "e1"), ("e2", "e2"), ("t1", "t1"), ("t2", "t2"),
                              ("hlosa", "h_losa"), ("qR_EMS", "q_R EMS")):
            if campo in d and d[campo] is not None and _num(campo) < 0:
                return f"{nombre}: no se admiten valores negativos (recibido: {d[campo]!r})."

        # F4: tipo de suelo de fundación solo de la lista del motor
        ts = d.get("tipo_suelo", "c-phi")
        ts = "c-phi" if ts is None else str(ts)
        if ts not in TIPOS_SUELO:
            return (f"Tipo de suelo de fundación inválido: {ts!r}. Use uno de {', '.join(TIPOS_SUELO)} "
                    "(c-phi = esfuerzos totales con c y φ; granular = drenado, sin c en el deslizamiento; "
                    "cohesivo = no drenado, φ = 0, c = Su).")
        #  norma de diseño y material de apoyo (Tabla 2.8.1.1.12.6-1 del Manual MTC 2018)
        try:
            import motor_estribo as _me            # mismo módulo que usa el orquestador (de.m)
        except Exception:  # noqa: BLE001
            from backend.motor import motor_estribo as _me
        try:
            _me.norma_de(d)
            if _me.norma_de(d) == _me.NORMA_MTC:
                _me.suelo_mtc(d)
        except ValueError as ex:
            return (f"{ex}. Norma: 'MTC2018' (Manual de Puentes MTC 2018) o 'AASHTO2020' (AASHTO LRFD 2020); "
                    "material de apoyo (solo MTC 2018): 'arcilla', 'arena' o 'roca'.")
        phi, phif = _num("phi"), _num("phif")
        if not (0 < phi < 90):
            return f"φ (fricción del relleno) debe estar entre 0° y 90° (recibido: {phi:g}°)."
        # F11: en el modo "cohesivo" (no drenado, φ = 0, c = Su) la
        # resistencia sale de c: c_f = 0 deja deslizamiento y capacidad en cero (D/C
        # centinela 99). Al revés, φ_f = 0 es válido en ese modo (el motor no usa φ_f).
        if ts == "cohesivo":
            if _num("cf") <= 0:
                return ("Suelo 'cohesivo' (no drenado, c = Su) con c_f = 0: la resistencia al "
                        "deslizamiento y la capacidad portante serían nulas. Ingrese Su > 0 o cambie el tipo de suelo.")
            if not (0 <= phif < 90):
                return f"φ_f debe estar entre 0° y 90° (recibido: {phif:g}°)."
        elif not (0 < phif < 90):
            return (
                f"φ_f (fricción del suelo de fundación) debe estar entre 0° y 90° (recibido: "
                f"{phif:g}°)." + (" Con φ_f = 0 el factor de capacidad portante Nc = (Nq-1)/tan φ_f "
                "no se puede evaluar en el motor." if phif == 0 else "")
            )
        theta = _num("theta")
        if not (0 < theta < 180):
            return f"θ (inclinación del paramento) debe estar entre 0° y 180° (recibido: {theta:g}°; 90° = vertical)."
        if _num("delta") < 0:
            return f"δ (fricción relleno-muro) no puede ser negativo (recibido: {d['delta']!r})."

        # Ka de Coulomb (AASHTO 3.11.5.3) con los angulos del caso: si no
        # da un numero real positivo, el motor devolveria NaN en todas las
        # verificaciones (p.ej. beta >= phi, theta = 0 o 180).
        try:
            from backend.motor import motor_estribo as _m
            ka = float(_m.ka_coulomb(phi, _num("delta"), _num("beta"), _num("theta")))
        except _ErrorDato:
            raise
        except Exception:
            ka = float("nan")
        if not math.isfinite(ka) or ka <= 0:
            return (
                f"Con φ = {phi:g}°, δ = {_num('delta'):g}°, β = {_num('beta'):g}° y "
                f"θ = {_num('theta'):g}° la ecuación de Coulomb (AASHTO 3.11.5.3) no tiene "
                "solución real (Ka no calculable). Revise: β debe ser menor que φ y θ "
                "cercano a 90° (paramento vertical)."
            )

        # cajuela / parapeto: deben caber dentro de la pantalla (H - D, con
        # el D minimo 0.60 m del espacio de busqueda de diseno_estribo.espacio)
        H = _num("H")
        if H <= 0.60:
            return (
                f"H = {H:g} m es menor o igual que el espesor mínimo de zapata del espacio de "
                "búsqueda (D_mín = 0.60 m): no queda altura para la pantalla del estribo."
            )
        alto_cajuela = sum(_num(c) for c in ("hpar", "e1", "e2") if c in d)
        if alto_cajuela >= H - 0.60:
            return (
                f"h_par + e1 + e2 = {alto_cajuela:.2f} m no cabe en el estribo: debe ser "
                f"menor que H - D_mín = {H:.2f} - 0.60 = {H - 0.60:.2f} m (no quedaría "
                "altura de pantalla)."
            )

        for k, v in (d.get("costos_unitarios") or {}).items():
            try:
                x = float(v)
            except (TypeError, ValueError):
                return f"Costo unitario '{k}' debe ser numérico (recibido: {v!r})."
            if not math.isfinite(x) or x < 0:
                return f"Costo unitario '{k}' no puede ser negativo ni no numérico (recibido: {v!r})."
    except _ErrorDato as exc:
        return str(exc)
    return None


class _ErrorDato(ValueError):
    """Uso interno de caso_tiene_errores_bloqueantes()."""


TIPOS_SUELO = ("c-phi", "granular", "cohesivo")

# Partidas que siempre entran al costo del estribo (el ciclópeo solo si se permite).
_PRECIOS_OBLIGATORIOS = ("conc_zap", "conc_pant", "acero", "enc_pant", "enc_zap", "excav", "elimin", "relleno")


def precios_invalidos_para_optimizar(costos_unitarios, permitir_ciclopeo: bool = False) -> Optional[str]:
    """F8: para OPTIMIZAR, los precios unitarios que entran al costo
    deben ser > 0; con un precio nulo el óptimo sale con "costo 0, cumple" y una
    geometría arbitraria. El ciclópeo solo se exige si está permitido. None = precios
    por defecto (válidos). En el modo verificación basta la advertencia de rango."""
    if not costos_unitarios:
        return None
    claves = _PRECIOS_OBLIGATORIOS + (("ciclopeo",) if permitir_ciclopeo else ())
    malos = []
    for k in claves:
        if k not in costos_unitarios:
            continue
        try:
            x = float(costos_unitarios[k])
        except (TypeError, ValueError):
            malos.append(k)
            continue
        if not math.isfinite(x) or x <= 0:
            malos.append(k)
    if malos:
        return ("Para optimizar, los precios unitarios deben ser mayores que 0; revise: " + ", ".join(malos)
                + ". Con un precio nulo el optimizador no puede comparar diseños por costo.")
    return None

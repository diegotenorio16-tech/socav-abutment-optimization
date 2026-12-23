# -*- coding: utf-8 -*-
"""
core/caso.py
CasoDiseno: estructura de datos de PROPOSITO GENERAL (no solo ejemplo) para
el diseno de un estribo (o alero/muro de contencion). Cada campo es editable
por el usuario desde la UI; `desde_ejemplo()` solo PRELLENA los valores ya
documentados en material no publicado / backend/motor/datos_ejemplo.py
("Cargar caso de validacion ejemplo"), sin impedir que se sobrescriban.

criterio adoptado ( posterior al documento de arquitectura
material no publicado):
  Las cargas de la superestructura (PDC, PDW, PLL+IM, BR) NO se recalculan
  dentro de este software -- se evita rehacer el analisis completo de la
  superestructura (alcance distinto). El usuario las ingresa ya calculadas
  externamente (Excel/SAP2000/etc.). Ver NOTA_CARGA_PEATONAL: debe mostrarse
  como ayuda visible en la pantalla de cargas de la UI (pantalla_entrada.py,
  Fase 3), recordando sumar la carga peatonal a PLL+IM si aplica, ANTES de
  ingresarla aqui -- el software no la calcula ni la verifica.

`a_dict()` devuelve el dict en el formato exacto que esperan
motor_estribo.py / datos_ejemplo.preparar() / confiabilidad.py / las
funciones de diseno_estribo.py (ga, pso, evaluar_diseno, costo, dc_ratios):
las mismas llaves que el dict `p` de datos_ejemplo.py, mas 3 llaves de
control que backend/orquestador.py separa antes de pasar el resto al motor
congelado: "es_muro", "costos_unitarios", "cota_terreno".
"""
from __future__ import annotations

import os
import sys
import copy
from dataclasses import fields, dataclass, field, asdict
from typing import Optional

# Asegura que el software previo de diseno de estribo (la raiz del proyecto, un nivel
# arriba de core/) este en sys.path, para que "from backend.motor import
# datos_ejemplo" resuelva aunque este archivo se importe de forma
# independiente (sin pasar antes por backend/orquestador.py).
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# Valores EXACTOS del caso ejemplo DER (mismo origen que el boton "Cargar
# caso ejemplo (DER)"), para que el caso por defecto y el boton den el MISMO
# resultado (cierre  punto 2: antes PDC/PDW/BR y z_front estaban
# redondeados a 4 decimales en los defaults y diferian en ~1e-5 del boton).
from backend.motor import datos_ejemplo as _dp  # noqa: E402

# AASHTO 3.6.1.6 (carga peatonal 366 kg/m2); confirmado tambien en el libro
# de Serquen, p.21. Mostrar literal en
# la pantalla de entrada de cargas de la UI.
NOTA_CARGA_PEATONAL = (
    "Si el puente tiene vereda peatonal, verifique que la carga peatonal "
    "(366 kg/m2, AASHTO 3.6.1.6; confirmado tambien en Serquen, p.21) ya "
    "este sumada a PLL+IM antes de ingresarla aqui. Este software NO calcula "
    "ni verifica automaticamente la carga peatonal, ni ninguna otra carga de "
    "la superestructura: PDC, PDW, PLL+IM y BR son datos de entrada que el "
    "usuario trae ya calculados (Excel, SAP2000 u otro software externo)."
)

# Llaves que NO pertenecen al dict `p` del motor (metadatos de orquestacion;
# backend/orquestador.py las separa con dict.pop antes de llamar a
# dp.preparar()/ga()/pso()).
LLAVES_META = ("es_muro", "costos_unitarios", "cota_terreno", "lado_estribo",
               "scour_general", "scour_local", "cota_name", "criterio", "beta_objetivo",
               "tipo_suelo", "cota_agua_media", "socavacion_sismo", "L_puente", "esviaje", "permitir_ciclopeo")

# Cota de terreno natural del caso de ejemplo (ilustrativa) para el volumen de excavacion
# (Z_TERRENO de backend/motor/diseno_estribo.py).
COTA_TERRENO_EJEMPLO = 3496.00

# NAME (nivel de aguas maximas extraordinarias) del caso de ejemplo (ilustrativo,
# = backend/motor/datos_ejemplo.NAME). Es un campo editable (cota_name) del Paso 2.
NAME_EJEMPLO = 3494.00

# Socavacion del caso de ejemplo (ilustrativa): general + local = total.
SOCAVACION_EJEMPLO = {
    "DER": dict(general=0.90, local=1.10),
    "IZQ": dict(general=0.60, local=0.60),
}

# Norma de diseño ( criterio adoptado: comparar Manual de Puentes MTC 2018
# y AASHTO LRFD 2020). Valores: "MTC2018" | "AASHTO2020" (motor_estribo.NORMAS).
# El DEFECTO del dataclass es "AASHTO2020" porque la campaña estadística AASHTO en
# curso construye sus casos con CasoDiseno y no pasa la norma; la interfaz fija
# "MTC2018" al crear o cargar un caso (la documentacion del proyecto).
NORMA_DEFECTO_CASO = "AASHTO2020"
# Material de apoyo de la zapata para la Tabla 2.8.1.1.12.6-1 del Manual MTC 2018
# (p. 247): "arcilla" (phi_tau 0.85, phi_b 0.50), "arena" (0.80, 0.45) o "roca"
# (phi_b 0.45; phi_tau 0.80 por falta de valor en la tabla). Suelo de cada estribo
# según su EMS (verificacion_norma_peruana/verificacion_norma_peruana.py, SUELO_MTC).
SUELO_MTC_EXPEDIENTES = {
    ("datos_ejemplo", "DER"): "arena", ("datos_ejemplo", "IZQ"): "arena",
    # Los modulos de datos de los expedientes de la campana del articulo no se
    # distribuyen; si se cuenta con ellos por otra via, anadir aqui su tipo de suelo.
}


@dataclass
class CasoDiseno:
    """Caso de diseno de un estribo (o alero/muro si es_muro=True). Todas las
    variables son editables; ninguna queda fija a ejemplo salvo que el
    usuario pulse "Cargar caso de validacion ejemplo" (desde_ejemplo)."""

    nombre: str = "Caso nuevo"
    es_muro: bool = False  # True: alero/muro de contencion (sin cajuela ni cargas de puente)

    # --- cual estribo se esta diseñando (metadato de UI, NO entra al motor;
    # ver LLAVES_META) -- criterio adoptado  OBLIGATORIO elegir
    # "Derecho" o "Izquierdo" antes de poder ejecutar la optimizacion (ver
    # ui/pantalla_entrada.py), para que nunca quede ambiguo cual de los dos
    # estribos se esta calculando. None = aun no elegido (bloquea el boton
    # "Ejecutar optimizacion" en la UI).
    lado_estribo: Optional[str] = None  # "Derecho" | "Izquierdo" | None

    # --- criterio de diseño ( criterio de diseno; metadato que el
    # orquestador saca antes de llamar al motor): "confiabilidad" = AASHTO
    # LRFD + beta >= beta_objetivo (lo de siempre); "determinista" = solo los
    # criterios deterministas AASHTO LRFD, sin restriccion de beta (beta se
    # informa igual). beta_objetivo permite la curva costo vs beta.
    criterio: str = "confiabilidad"
    beta_objetivo: float = 3.0

    # --- norma de diseño: "MTC2018" | "AASHTO2020". Llave del
    # motor (NO es metadato): pasa en el dict p hasta motor_estribo, que elige
    # factores de resistencia, kh y límites de excentricidad (norma_de()).
    # suelo_mtc: material de apoyo para la Tabla 2.8.1.1.12.6-1 del Manual
    # ("arcilla" | "arena" | "roca"; None = según tipo_suelo, conservador).
    norma: str = NORMA_DEFECTO_CASO
    suelo_mtc: Optional[str] = None
    # --- macizo rocoso:
    # capacidad portante por Hoek-Brown (AASHTO 10.6.3.2.3 y 10.4.6.4). roca_qu = resistencia
    # a compresión simple de la roca intacta (t/m2); roca_RMR89b = RMR básico de Bieniawski
    # 1989 con agua = 15 y sin ajuste por orientación (GSI = RMR89b − 5, Hoek et al. 1995);
    # roca_mi = constante mi (AASHTO Tabla 10.4.6.4-1); roca_D = factor de perturbación.
    # Sin estos datos el motor usa la fórmula de suelos (10.6.3.1.2a) y lo avisa.
    roca_qu: Optional[float] = None
    roca_RMR89b: Optional[float] = None
    roca_mi: Optional[float] = None
    roca_D: Optional[float] = None

    # --- datos de la auditoria normativa ---
    # tipo de suelo de fundacion: "c-phi" (esfuerzos totales con c y phi del
    # triaxial UU), "cohesivo" (no drenado, phi = 0, c = Su; AASHTO
    # 10.6.3.1.2a y 10.6.3.4) o "granular" (drenado, sin cohesion).
    # ejemplo: c-phi en esfuerzos totales con
    # el UU del EMS (valores ilustrativos); el caso phi = 0 queda como
    # escenario extremo de sensibilidad. Ver CRITERIOS_INGENIERILES_ADOPTADOS.md.
    tipo_suelo: str = "granular"
    # cota del nivel de agua medio para Evento Extremo I (AASHTO C11.5.6).
    # ejemplo: fondo minimo del cauce 3493.00 msnm como
    # aproximacion del nivel en estiaje (supuesto declarado); None = NAME.
    cota_agua_media: Optional[float] = 3492.80  # ilustrativa
    # socavacion en Evento Extremo I (AASHTO C3.4.1): "mitad" de la total,
    # "general" (degradacion) o "total" (conservador)
    socavacion_sismo: str = "mitad"
    # asiento minimo de la cajuela (AASHTO 4.7.4.4): longitud del puente (m) y
    # esviaje del apoyo (grados). ejemplo: L = 12 m, esviaje
    # 6.85 (DER) / 6.49 (IZQ), Excel hoja ESTRIBO celda N50.
    L_puente: Optional[float] = 12.0
    esviaje: float = 0.0

    # --- geometria objetivo / cotas del caso (editable) ---
    H: float = 7.00          # m, altura total (base de zapata a rasante)
    # z_base/z_front/scour: valores de ejemplo (Estribo Derecho,
    # backend/motor/datos_ejemplo.py) en vez de 0.0 -- con 0.0 el nivel de
    # agua de referencia del motor (NAME ~3494.00 msnm) implica una columna
    # de agua irreal sobre el estribo y las 5 verificaciones AASHTO salen en
    # el valor centinela 99.000 ("no calculable") en cualquier prueba donde
    # el usuario no presione antes "Cargar caso ejemplo" (criterio de diseno: que el caso por defecto ya sea un diseno valido
    # para poder probar/sustentar sin ese paso manual). H, D y B de abajo ya
    # seguian este mismo criterio (valores del caso de ejemplo DER); z_base/z_front/scour
    # quedaron en 0.0 por una inconsistencia real del codigo.
    z_base: float = _dp.DER["z_base"]  # msnm, cota de desplante (ilustrativa)
    z_front: float = _dp.DER["z_front"]  # msnm (ilustrativa)
    scour: float = 2.00      # m, socavacion TOTAL de diseno = general + local
    # Desglose de la socavacion total: la socavacion LOCAL se ingresa
    # (calculada con la formula del expediente: Froehlich, HIRE, Artamonov, etc.);
    # la total que usa el motor es
    # scour = scour_general + scour_local (la UI la calcula y no la deja
    # editar). Caso de ejemplo DER: 0.90 + 1.10 = 2.00 m.
    scour_general: float = 0.90  # m, socavacion general (Lischtvan-Lebediev)
    scour_local: float = 1.10    # m, socavacion local en el estribo (Froehlich)
    # msnm, NAME (nivel de aguas maximas extraordinarias). Fija el tirante de
    # agua sobre la base de la zapata: hw = max(NAME - z_base, 0). Antes era
    # una constante del motor (datos_ejemplo.NAME); ahora es editable.
    cota_name: float = NAME_EJEMPLO

    # geometria inicial/semilla (GA/PSO/GWO la redisena por completo; solo es
    # punto de partida / referencia para el reporte "real vs. optimo")
    D: float = 0.80
    B: float = 4.70
    Lp: float = 1.60
    tsup: float = 0.35
    tinf: float = 0.90

    # cajuela / parapeto (detalle constructivo del apoyo del tablero; se
    # pone en 0 automaticamente para muros/aleros, ver a_muro() en
    # datos_ejemplo.py y el flag es_muro)
    bpar: float = 0.25
    hpar: float = 1.10
    e1: float = 0.40
    e2: float = 0.60
    t1: float = 0.30
    t2: float = 0.30
    hlosa: float = 0.20

    # cimentacion especial OPCIONAL del diseño de referencia (
    # modo verificacion): concreto ciclopeo bajo la zapata (alto hc, vuelo ov
    # a cada lado) y dentellon (alto hdent, ancho bdent). 0 = no existe (caso
    # normal, y el de ejemplo). Solo se usan para VERIFICAR el diseño
    # escrito en el Paso 2 y en la referencia del Paso 4; el optimizador
    # vuelve a decidir hc, ov y hdent por su cuenta (diseno_estribo.espacio).
    hc: float = 0.0
    ov: float = 0.0
    hdent: float = 0.0
    bdent: float = 0.0
    # criterio de diseno: el mejoramiento con concreto ciclopeo
    # (falsa zapata) es OPCIONAL. False = el optimizador fija hc = ov = 0.
    # True: hc <= 1.50 m y ov <= 1.00 m (o lo que use el expediente, si es mas).
    # Por defecto False en un caso nuevo; True en el caso de ejemplo.
    permitir_ciclopeo: bool = False
    # Dentellón. Llaves del motor (pasan en p):
    # permitir_dentellon = False fija h_dent = 0 en el optimizador (variante "sin
    # dentellón" del estudio); encofrar_dentellon = True cobra el encofrado del
    # diente (por defecto 0: vaciado contra el terreno). diseno_estribo.dentellon_detalle.
    permitir_dentellon: bool = True
    encofrar_dentellon: bool = False
    # espacio de búsqueda ampliado: B <= 2.0·H, h_dent <= mín(0.40·H, 4 m),
    # b_dent 0.60-1.50 m (diseno_estribo.espacio). Por defecto False: grilla sin cambios.
    espacio_ampliado: bool = False

    # --- suelo de fundacion (editable) ---
    phif: float = 35.0      # grados, friccion del suelo de fundacion (EMS)
    cf: float = 0.0          # t/m2, cohesion del suelo de fundacion (EMS)
    gf: float = 1.90         # t/m3, peso unitario natural del suelo de fundacion
    gfsat: float = 2.10      # t/m3, peso unitario saturado del suelo de fundacion
    qadm: float = 25.0       # t/m2, presion admisible (control de Servicio I)
    qR_EMS: float = 30.0     # t/m2, presion resistente reportada por el EMS (referencial)

    # --- relleno estructural detras del estribo (editable) ---
    gs: float = 1.90         # t/m3, peso unitario del relleno compactado
    phi: float = 30.0        # grados, friccion del relleno
    delta: float = 0.0       # grados, friccion relleno-muro
    beta: float = 0.0        # grados, pendiente del relleno sobre el talon, desde la horizontal
                              # (AASHTO 3.11.5.3 / A11.3.1; "i" en kae_mo). 0 = caso de ejemplo.
    theta: float = 90.0      # grados, inclinacion del paramento posterior, desde la horizontal,
                              # 90 = vertical (AASHTO 3.11.5.3). 90 = caso de ejemplo.
    gc: float = 2.40         # t/m3, concreto armado
    gw: float = 1.0          # t/m3, peso unitario del agua

    # --- cargas de la superestructura: INSUMO EXTERNO, NO se recalculan ---
    # criterio adoptado:
    # antes estos 4 campos arrancaban en 0.000, obligando a volver a
    # escribirlos a mano en cada prueba del software. Se precargan aqui con
    # los valores ILUSTRATIVOS de ejemplo (backend/motor/datos_ejemplo.py::COMUN,
    # derivados de: DC_TOTAL/2/L_EST, DW_TOTAL/2/L_EST,
    # R_LL*M_PRES/L_EST, BR_TOTAL/L_EST con L_EST=7.00 m) -- son iguales para
    # DER e IZQ porque corresponden a la misma superestructura (un solo
    # tablero) repartida entre los dos estribos, no a la geometria propia de
    # cada lado. Sigue siendo un dato de entrada EDITABLE: para un caso
    # distinto de ejemplo el usuario debe sobrescribirlo con las cargas de
    # SU propio analisis de superestructura (ver NOTA_CARGA_PEATONAL y el
    # tooltip del bloque en ui/pantalla_entrada.py).
    PDC: float = _dp.DER["PDC"]  # t/m, carga muerta de la superestructura (por estribo)
    PDW: float = _dp.DER["PDW"]  # t/m, carga de la carpeta asfaltica (por estribo)
    PLL: float = _dp.DER["PLL"]  # t/m, PLL+IM: carga viva vehicular + impacto (ver NOTA_CARGA_PEATONAL)
    BR: float = _dp.DER["BR"]    # t/m, fuerza de frenado
    hBR: float = 1.80        # m, altura de aplicacion de BR sobre la rasante

    # --- sismicidad (editable) ---
    PGA: float = 0.25        # g, aceleracion maxima en roca (ilustrativa)
    Fpga: float = 1.20       # factor de sitio (AASHTO Tabla 3.10.3.2-1; ilustrativo)
    kh_fac: float = 0.5      # kh = kh_fac * Fpga * PGA (AASHTO 11.6.5.2.2)

    # --- materiales / normativa ---
    fc: float = 210.0        # kg/cm2, concreto (zapata/estribo)
    fy: float = 4200.0       # kg/cm2, acero

    # --- costos unitarios (editable; S/ por unidad; PU de diseno_estribo.py) ---
    costos_unitarios: dict = field(default_factory=lambda: dict(
        conc_zap=480.0, conc_pant=500.0, ciclopeo=400.0, acero=8.0,
        enc_pant=65.0, enc_zap=60.0, excav=12.0, elimin=58.0, relleno=155.0,   # S/, ilustrativos
    ))
    # msnm, cota de terreno natural usada para el volumen de excavacion
    # (Z_TERRENO de diseno_estribo.py). Por defecto el valor DOCUMENTADO de
    # ejemplo (3496.00, ver
    # COTA_TERRENO_EJEMPLO arriba), el mismo que trae "Cargar caso ejemplo":
    # antes el caso por defecto dejaba None (=> z_front = 3495.00) y daba un
    # costo distinto al del boton. None sigue permitido para otros puentes
    # (orquestador.py usa entonces z_front como supuesto).
    cota_terreno: Optional[float] = COTA_TERRENO_EJEMPLO

    # ------------------------------------------------------------------
    def a_dict(self) -> dict:
        """Dict `p` + llaves meta, listo para ejecutar_optimizacion()."""
        return asdict(self)

    def copiar(self, **cambios) -> "CasoDiseno":
        """Copia el caso con algunos campos sobrescritos (edicion del usuario
        sobre un caso precargado, p.ej. desde_ejemplo())."""
        d = asdict(self)
        d.update(cambios)
        return CasoDiseno(**d)

    # ------------------------------------------------------------------
    @classmethod
    def desde_ejemplo(cls, lado: str = "DER", muro: bool = False) -> "CasoDiseno":
        """Boton "Cargar caso de validacion ejemplo": prellena los valores
        reales documentados en material no publicado (derecho o izquierdo),
        tal como estan en backend/motor/datos_ejemplo.py (DER/IZQ, o
        MURO_DER_EXP/MURO_IZQ_EXP si muro=True). El usuario puede sobrescribir
        cualquier campo despues (p.ej. con .copiar(H=9.0, qadm=20.0, ...))."""
        from backend.motor import datos_ejemplo as dp

        lado = lado.upper()
        if lado not in ("DER", "IZQ"):
            raise ValueError("lado debe ser 'DER' o 'IZQ'")

        if muro:
            base = dp.a_muro(dp.DER if lado == "DER" else dp.IZQ)
            ref = dp.MURO_DER_EXP if lado == "DER" else dp.MURO_IZQ_EXP
            # geometria del alero (ilustrativa), el resto (suelo,
            # sismo, cotas) se hereda del estribo correspondiente
            p = copy.deepcopy(base)
            p.update(H=ref["H"], B=ref["B"], D=ref["D"], tsup=ref["tsup"],
                     tinf=ref["tinf"], Lp=ref["Lp"])
        else:
            p = copy.deepcopy(dp.DER if lado == "DER" else dp.IZQ)

        soc = SOCAVACION_EJEMPLO[lado]
        return cls(
            nombre="Puente de ejemplo, " + p["nombre"].lower() + (" (alero/muro)" if muro else ""),
            es_muro=bool(muro),
            lado_estribo=("Derecho" if lado == "DER" else "Izquierdo"),
            H=p["H"], z_base=p["z_base"], z_front=p["z_front"], scour=p["scour"],
            scour_general=soc["general"], scour_local=soc["local"],
            cota_name=dp.NAME,
            D=p["D"], B=p["B"], Lp=p["Lp"], tsup=p["tsup"], tinf=p["tinf"],
            bpar=p["bpar"], hpar=p["hpar"], e1=p["e1"], e2=p["e2"],
            t1=p["t1"], t2=p["t2"], hlosa=p["hlosa"],
            phif=p["phif"], cf=p["cf"], gf=p["gf"], gfsat=p["gfsat"],
            qadm=p["qadm"], qR_EMS=p["qR_EMS"],
            gs=p["gs"], phi=p["phi"], delta=p["delta"],
            beta=p.get("beta", 0.0), theta=p.get("theta", 90.0),
            gc=p["gc"], gw=p["gw"],
            PDC=p["PDC"], PDW=p["PDW"], PLL=p["PLL"], BR=p["BR"], hBR=p["hBR"],
            PGA=p["PGA"], Fpga=p["Fpga"], kh_fac=p["kh_fac"],
            fc=p["fc"], fy=p["fy"],
            # cota de terreno natural para el volumen de excavacion (Z_TERRENO
            # del expediente ejemplo:
            cota_terreno=COTA_TERRENO_EJEMPLO,
            tipo_suelo=p.get("tipo_suelo", "granular"), cota_agua_media=3492.80, socavacion_sismo="mitad", permitir_ciclopeo=True,
            L_puente=12.0, esviaje=0.0,
            suelo_mtc=SUELO_MTC_EXPEDIENTES[("datos_ejemplo", lado)],
        )

    @classmethod
    def casos_ejemplo(cls) -> dict:
        """Los 4 casos reales de ejemplo como CasoDiseno, para precargar de
        un tiro (p.ej. un combo "DER / IZQ / Muro DER / Muro IZQ" en la UI)."""
        return {
            "ESTRIBO_DER": cls.desde_ejemplo("DER", muro=False),
            "ESTRIBO_IZQ": cls.desde_ejemplo("IZQ", muro=False),
            "MURO_DER": cls.desde_ejemplo("DER", muro=True),
            "MURO_IZQ": cls.desde_ejemplo("IZQ", muro=True),
        }



def desde_modulo_datos(nombre_modulo: str, lado: str = "DER") -> "CasoDiseno":
    """Caso de diseño a partir de un modulo backend/motor/datos_<puente>.py con
    la misma estructura que datos_ejemplo.py (DER/IZQ, NAME, PU,
    Z_TERRENO, COTA_LECHO opcional, SOCAVACION opcional). Lee tambien, si
    existen, las constantes PERMITIR_CICLOPEO, L_PUENTE y ESVIAJE del modulo y,
    dentro de cada lado, las llaves cota_terreno / Z_TERRENO, scour_general /
    scour_local y cota_agua_media (valores por estribo). Sirve para sumar los
    puentes nuevos al estudio estadistico y a la biblioteca de casos."""
    import importlib
    mod = importlib.import_module(f"backend.motor.{nombre_modulo}")
    p = copy.deepcopy(mod.DER if lado.upper() == "DER" else mod.IZQ)
    total = float(p["scour"])
    if p.get("scour_general") is not None or p.get("scour_local") is not None:
        gen = float(p.get("scour_general") or 0.0)
        loc = float(p.get("scour_local") if p.get("scour_local") is not None else total - gen)
    else:
        soc = getattr(mod, "SOCAVACION", {}) or {}
        g0, l0 = float(soc.get("general", 0.0) or 0.0), float(soc.get("local", 0.0) or 0.0)
        gen = g0 if abs(g0 + l0 - total) < 1e-6 else 0.0
        loc = total - gen
    campos = {f.name for f in fields(CasoDiseno)}
    datos = {k: v for k, v in p.items() if k in campos}
    nombre_p = nombre_modulo.replace("datos_", "").replace("_", " ").title()
    datos.update(
        nombre=f"Puente {nombre_p}, {str(p.get('nombre', lado)).lower()}",
        lado_estribo=("Derecho" if lado.upper() == "DER" else "Izquierdo"),
        scour_general=gen, scour_local=loc, scour=gen + loc, cota_name=getattr(mod, "NAME"),
        costos_unitarios=dict(getattr(mod, "PU", CasoDiseno().costos_unitarios)),
        cota_terreno=p.get("cota_terreno", p.get("Z_TERRENO", getattr(mod, "Z_TERRENO", None))),
        cota_agua_media=p.get("cota_agua_media", getattr(mod, "COTA_LECHO", None)),
        tipo_suelo=p.get("tipo_suelo", "c-phi"),
        permitir_ciclopeo=bool(p.get("permitir_ciclopeo", getattr(mod, "PERMITIR_CICLOPEO", False))),
        L_puente=p.get("L_puente", getattr(mod, "L_PUENTE", None)),
        esviaje=float(p.get("esviaje", getattr(mod, "ESVIAJE", 0.0)) or 0.0),
        suelo_mtc=p.get("suelo_mtc", SUELO_MTC_EXPEDIENTES.get((nombre_modulo, lado.upper()))),
    )
    return CasoDiseno(**datos)


def modulo_fuera_de_alcance(nombre_modulo: str) -> bool:
    """True si el modulo declara FUERA_DE_ALCANCE (p. ej. un estribo con
    contrafuertes, fuera del alcance de estribos en voladizo)."""
    import importlib
    try:
        mod = importlib.import_module(f"backend.motor.{nombre_modulo}")
    except Exception:  # noqa: BLE001
        return True
    return bool(getattr(mod, "FUERA_DE_ALCANCE", False))


def caso_practico_ejemplo() -> "CasoDiseno":
    """Caso práctico de ejemplo: un caso completo y
    realista para usar el programa de punta a punta en el modo Diseñar. Son los
    datos del caso de ejemplo sintético, estribo derecho (H = 7.00 m,
    backend/motor/datos_ejemplo.py), con nombre propio de ejemplo y la geometría
    de partida del predimensionamiento clásico (la pantalla la aplica al cargarlo).
    Criterio con confiabilidad (beta >= 3.0) y ciclópeo permitido, como el caso de ejemplo."""
    return CasoDiseno.desde_ejemplo("DER").copiar(
        nombre="Caso práctico de ejemplo: estribo de 7 m (caso sintético, estribo derecho)")

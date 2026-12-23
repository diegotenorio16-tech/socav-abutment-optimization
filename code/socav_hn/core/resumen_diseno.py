# -*- coding: utf-8 -*-
"""
core/resumen_diseno.py

"Diseño recomendado para sus datos": un solo resumen, en lenguaje claro, del
resultado de una optimización (backend.orquestador.ejecutar_optimizacion). Lo
usan el recuadro de la pestaña Resultados del Paso 4, la tabla "Dimensiones
óptimas encontradas" (mismos valores) y la primera página de la memoria de
cálculo (core/memoria_calculo.py). No calcula nada nuevo: ordena lo que ya
devolvió el orquestador.
"""
from __future__ import annotations

import math

PASO = 0.05

TEXTO_SIN_SOLUCION = ("No se encontró un diseño que cumpla todo con estos datos; pruebe con más iteraciones, "
                      "active el ciclópeo o revise los datos del sitio. También puede marcar \"Ampliar el espacio de "
                      "búsqueda\" en el Paso 3 o comparar con la otra norma.")


def redondear(x, paso: float = PASO) -> float:
    """Redondeo al múltiplo de 0.05 m más cercano (las dimensiones del
    optimizador ya están en esa grilla; esto solo limpia decimales)."""
    try:
        return round(round(float(x) / paso) * paso, 2)
    except (TypeError, ValueError):
        return float("nan")


def falta_pct(violacion) -> float:
    """Cuánto le falta a un diseño infactible, en %: la violación del
    optimizador suma los excesos relativos sobre cada límite (p. ej. D/C =
    1.0001 da 0.0001 = 0.01 %). Es una medida aproximada, para orientar."""
    try:
        return max(float(violacion), 0.0) * 100.0
    except (TypeError, ValueError):
        return float("nan")


def texto_falta(violacion) -> str:
    p = falta_pct(violacion)
    if not math.isfinite(p):
        return "No cumple"
    if p >= 100:
        return "No cumple (lejos de cumplir)"
    return f"No cumple (falta {p:.2f} %)" if p < 1 else f"No cumple (falta {p:.1f} %)"


def dimensiones(resultado: dict) -> list:
    """[(clave, etiqueta clara, valor redondeado o None si no aplica)] en el
    orden en que se construye el estribo. Misma lista para el recuadro y la
    tabla de dimensiones."""
    d = resultado.get("mejor_diseno") or {}
    if not d:
        return []
    B, Lp, ti = redondear(d.get("B")), redondear(d.get("Lp")), redondear(d.get("tinf"))
    hd = redondear(d.get("hdent", 0.0))
    hc = redondear(d.get("hc", 0.0))
    return [
        ("B", "Ancho de zapata B", B),
        ("Lp", "Punta Lp", Lp),
        ("talon", "Talón (B − Lp − t_inf)", round(B - Lp - ti, 2)),
        ("D", "Espesor de zapata D", redondear(d.get("D"))),
        ("tinf", "Espesor de pantalla abajo t_inf", ti),
        ("tsup", "Espesor de pantalla arriba t_sup", redondear(d.get("tsup"))),
        ("hdent", "Dentellón (alto h_dent)", hd if hd > 0 else None),
        ("bdent", "Dentellón (ancho b_dent)", redondear(d.get("bdent", 0.0)) if hd > 0 else None),
        ("hc", "Ciclópeo (alto hc)", hc if hc > 0 else None),
        ("ov", "Ciclópeo (vuelo ov)", redondear(d.get("ov", 0.0)) if hc > 0 else None),
    ]


def beta_minimo(resultado: dict):
    bs = resultado.get("betas_sismo") or {}
    vals = [bs[k] for k in ("sli", "ecc", "bea") if k in bs]
    return min(vals) if vals else None


def acero(resultado: dict) -> list:
    """[(sección, texto)] con barra y espaciamiento, si el motor los dio."""
    est = resultado.get("estructural") or {}
    out = []
    for sec, nom in (("pantalla", "Pantalla"), ("talon", "Talón"), ("punta", "Punta")):
        e = est.get(sec) or {}
        if e.get("barra") and e.get("s"):
            out.append((nom, f"Ø {e['barra']}\" @ {float(e['s']) * 100:.0f} cm"))
    return out


def cantidades(resultado: dict) -> dict:
    cq = resultado.get("cantidades") or {}
    if not cq:
        return {}
    return dict(concreto=cq.get("concreto_zapata_m3", 0.0) + cq.get("concreto_pantalla_m3", 0.0),
                ciclopeo=cq.get("ciclopeo_m3", 0.0), acero=cq.get("acero_kg", float("nan")))


def que_falta(resultado: dict) -> list:
    """Qué verificaciones no cumplen (para un diseño infactible)."""
    if resultado.get("por_norma"):          #  con ambas normas, se dice en cuál
        from core.envolvente_normas import NOMBRE_CORTO, ORDEN, que_falla
        out = []
        for n in ORDEN:
            r = resultado["por_norma"].get(n) or {}
            if not r.get("cumple"):
                out += [f"{NOMBRE_CORTO[n]}: {x}" for x in que_falla(r)]
        return out
    out = []
    for k, v in sorted((resultado.get("dc_detalle") or {}).items(), key=lambda kv: -kv[1]):
        if 1.0 < v < 99.0:
            out.append(f"{k}: D/C = {v:.3f}")
        if len(out) >= 3:
            break
    dsp = resultado.get("desplante") or {}
    if dsp and not dsp.get("cumple", True):
        out.append(f"desplante bajo la socavación: margen {dsp.get('margen', 0):.2f} m (mínimo 1.00 m)")
    return out


def normas(resultado: dict) -> list:
    """ con la norma "Ambas", una línea por norma:
    [(norma, veredicto, D/C máx, verificación que gobierna, β mín con sismo)]."""
    if not resultado.get("por_norma"):
        return []
    from core.envolvente_normas import resumen_normas
    return resumen_normas(resultado)


def texto_norma_linea(fila, criterio: str = "determinista", bobj: float = 3.0) -> str:
    nom, ver, dc, gob, bmin = fila
    t = f"{nom}: {ver.lower()}"
    if dc is not None and dc == dc:
        t += f"; gobierna {gob}"
    if bmin is not None:
        t += f"; β mín con sismo = {bmin:.2f}" + (f" (objetivo {bobj:.1f})" if criterio == "confiabilidad"
                                                  else " (informativo)")
    return t


def resumen(resultado: dict) -> dict:
    """Todo lo que muestra el recuadro, ya en texto."""
    cumple = bool(resultado.get("cumple"))
    bmin = beta_minimo(resultado)
    crit = resultado.get("criterio", "confiabilidad")
    bobj = float(resultado.get("beta_objetivo", 3.0) or 3.0)
    if cumple:
        ver = f"CUMPLE · D/C máxima = {float(resultado.get('dc_max', float('nan'))):.3f}"
        if bmin is not None:
            ver += f" · β mínimo = {bmin:.2f}" + (f" (objetivo {bobj:.1f})" if crit == "confiabilidad" else
                                                 " (informativo, criterio determinista)")
    else:
        ver = texto_falta(resultado.get("violacion")).replace("No cumple", "NO CUMPLE")
    filas_normas = normas(resultado)
    if filas_normas:
        #  ambas normas a la vez
        ver = ("CUMPLE AMBAS NORMAS (Manual de Puentes MTC 2018 y AASHTO LRFD 2020)" if cumple
               else "NO CUMPLE: " + str(resultado.get("veredicto_normas", "")).lower())
    dims = []
    for clave, etq, val in dimensiones(resultado):
        if clave in ("bdent", "ov"):
            continue
        if clave == "hdent":
            txt = "no requiere" if val is None else (
                f"{val:.2f} m de alto × {redondear((resultado.get('mejor_diseno') or {}).get('bdent', 0.6)):.2f} m")
            dims.append(("Dentellón", txt))
        elif clave == "hc":
            txt = "no requiere" if val is None else (
                f"{val:.2f} m de alto, vuelo {redondear((resultado.get('mejor_diseno') or {}).get('ov', 0)):.2f} m")
            dims.append(("Concreto ciclópeo", txt))
        else:
            dims.append((etq, f"{val:.2f} m"))
    cq = cantidades(resultado)
    costo = resultado.get("costo")
    return dict(
        cumple=cumple, veredicto=ver, dimensiones=dims, acero=acero(resultado), cantidades=cq,
        costo=(float(costo) if (cumple and costo is not None) else None),
        algoritmo=resultado.get("algoritmo", ""), falta=que_falta(resultado) if not cumple else [],
        consejo=("" if cumple else (resultado.get("consejo_sin_solucion") or TEXTO_SIN_SOLUCION)),
        normas=[texto_norma_linea(f, crit, bobj) for f in filas_normas],
        norma=resultado.get("norma_texto", ""),
        ajuste=resultado.get("ajuste_factibilidad"), continuacion=resultado.get("continuacion_sin_factible"),
    )


def html(res: dict, colores: dict | None = None, origen: str = "") -> str:
    """Texto enriquecido para el recuadro de la interfaz."""
    c = colores or {}
    ok, mal = c.get("success", "#2ECC71"), c.get("danger", "#E74C3C")
    partes = [f"<p style='font-size:13pt'><b style='color:{ok if res['cumple'] else mal}'>{res['veredicto']}</b>"
              + (f" &nbsp;·&nbsp; {origen}" if origen else "") + "</p>"]
    if res.get("norma"):
        partes.append(f"<p>{res['norma']}</p>")
    if res.get("normas"):
        partes.append("<p>" + "<br>".join(f"<b>{t.split(':', 1)[0]}:</b>{t.split(':', 1)[1]}" for t in res["normas"])
                      + "</p>")
    if res["cumple"]:
        # sin <table>: QLabel calcula mal la altura de una tabla con ajuste de
        # línea y cortaba las filas siguientes; tres medidas por línea.
        items = [f"{e} = <b>{v}</b>" if v[0].isdigit() else f"{e}: <b>{v}</b>" for e, v in res["dimensiones"]]
        lineas = [" &nbsp;·&nbsp; ".join(items[i:i + 3]) for i in range(0, len(items), 3)]
        partes.append("<p style='font-size:11pt'>" + "<br>".join(lineas) + "</p>")
        if res["acero"]:
            partes.append("<p><b>Acero principal:</b> " + " · ".join(f"{s}: {t}" for s, t in res["acero"]) + "</p>")
        cq = res["cantidades"]
        if cq:
            t = f"<b>Cantidades por metro de estribo:</b> concreto {cq['concreto']:.2f} m³/m"
            if cq.get("ciclopeo"):
                t += f", ciclópeo {cq['ciclopeo']:.2f} m³/m"
            if math.isfinite(cq.get("acero", float("nan"))):
                t += f", acero {cq['acero']:.0f} kg/m"
            partes.append(f"<p>{t}</p>")
        if res["costo"] is not None:
            partes.append(f"<p style='font-size:12pt'><b>Costo directo: S/ {res['costo']:,.2f} por m</b></p>")
    else:
        if res["falta"]:
            partes.append("<p><b>Qué no cumple:</b> " + "; ".join(res["falta"]) + ".</p>")
        partes.append(f"<p><b>Qué probar:</b> {res['consejo']}</p>")
    return "".join(partes)


def filas_pdf(res: dict) -> list:
    """[[dato, valor]] para la primera página de la memoria de cálculo."""
    filas = [["Veredicto", res["veredicto"]]]
    if res.get("norma"):
        filas.append(["Norma de verificación", res["norma"].replace("Norma: ", "").replace("Normas: ", "")])
    for t in res.get("normas") or []:
        nom, resto = t.split(":", 1)
        filas.append([f"Resultado con {nom}", resto.strip()])
    if res["cumple"]:
        filas += [[e, v] for e, v in res["dimensiones"]]
        if res["acero"]:
            filas.append(["Acero principal", " · ".join(f"{s}: {t}" for s, t in res["acero"])])
        cq = res["cantidades"]
        if cq:
            t = f"concreto {cq['concreto']:.2f} m³/m"
            if cq.get("ciclopeo"):
                t += f", ciclópeo {cq['ciclopeo']:.2f} m³/m"
            if math.isfinite(cq.get("acero", float("nan"))):
                t += f", acero {cq['acero']:.0f} kg/m"
            filas.append(["Cantidades por metro", t])
        if res["costo"] is not None:
            filas.append(["Costo directo", f"S/ {res['costo']:,.2f} por m"])
    else:
        if res["falta"]:
            filas.append(["Qué no cumple", "; ".join(res["falta"])])
        filas.append(["Qué probar", res["consejo"]])
    return filas

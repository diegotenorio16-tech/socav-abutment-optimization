# -*- coding: utf-8 -*-
"""Lectura de tablas auxiliares que NO se publican con este repositorio.

Algunos scripts de analisis necesitan tablas que relacionan los casos de la campana con sus
fuentes (correspondencia caso-puente, region, metodo de calculo y tipo de suelo por estribo,
precios unitarios por expediente). Esas tablas se reconstruyen con la informacion de los
expedientes, que son de terceros y no se publican.

Uso: definir la variable de entorno SOCAV_DATOS_EXTERNOS con la carpeta que contiene los
archivos JSON listados abajo. Si falta la variable o el archivo, el script se detiene con un
mensaje claro. Formato esperado de cada archivo:

  mapa_caso_puente.json      {"<caso>": "<clave de puente>", ...}
  region_puente.json         {"<clave de puente>": "<region>", ...}
  meta_estribo.json          [["<clave de puente>", "<margen>", <cohesivo 0/1>, "<metodo>"], ...]
  precios_expedientes.json   {"<clave de puente>": {"conc_zap": .., "conc_pant": .., "ciclopeo": ..,
                              "acero": .., "enc_pant": .., "enc_zap": .., "excav": .., "elimin": ..,
                              "relleno": ..}, ...}
  estribos_campana.json      [["<clave de puente>", "<lado DER/IZQ>", "<modulo de datos>"], ...]
  mapa_caso_estribo.json     {"<caso>": ["<clave de puente>", "<margen Der/Izq>"], ...}
  modulos_dos_lados.json     ["<modulo de datos>", ...]
"""
import json
import os


def externo(nombre):
    carpeta = os.environ.get("SOCAV_DATOS_EXTERNOS", "").strip()
    if not carpeta:
        raise SystemExit("Falta la variable de entorno SOCAV_DATOS_EXTERNOS: este analisis necesita la tabla "
                         f"'{nombre}.json', que no se publica (datos de terceros, no se publican; ver "
                         "README.md, apartado de datos).")
    ruta = os.path.join(carpeta, nombre + ".json")
    if not os.path.isfile(ruta):
        raise SystemExit
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def meta_estribo():
    """{(puente, margen): {"cohesivo": int, "metodo": str}}"""
    return {(p, m): dict(cohesivo=c, metodo=met) for p, m, c, met in externo("meta_estribo")}


def mapa_caso_puente():
    """{caso de la campana: clave de puente}, en el orden de la campana."""
    return externo("mapa_caso_puente")


def region_puente():
    return externo("region_puente")


def precios_expedientes():
    """{clave de puente: {partida: precio unitario}}"""
    return externo("precios_expedientes")


def estribos_campana():
    """[(clave de puente, margen), ...]"""
    return [tuple(x) for x in externo("estribos_campana")]

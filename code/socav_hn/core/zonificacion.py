# -*- coding: utf-8 -*-
"""
core/zonificacion.py
Consulta de la zonificacion sismica E.030 (Anexo II) por departamento /
provincia / distrito, para autocompletar el factor Z como VALOR DE
REFERENCIA en la UI.

IMPORTANTE: esto es distinto del PGA del
Manual de Puentes MTC 2018, que es la fuente primaria para el diseno
sismico real del estribo (ver material no publicado). El Manual de Puentes usa su propio mapa de
isoaceleraciones (Tr=1000 anios) y NO tabula por distrito, por lo que el
PGA del Manual sigue siendo una entrada MANUAL del usuario -- esta funcion
NUNCA debe usarse para reemplazar ese valor, solo como dato de referencia /
default editable (p.ej. para poblar un campo que el usuario puede
sobrescribir).

Fuente de datos: core/zonificacion_e030.json, extraido del Anexo II de
E030_2025_OFICIAL_gob.pe.pdf (ver
material no publicado, para la
metodologia de extraccion, el conteo de distritos capturados y las
verificaciones cruzadas).
"""
from __future__ import annotations

import json
import os
import unicodedata
from functools import lru_cache
from typing import Optional, TypedDict

_AQUI = os.path.dirname(os.path.abspath(__file__))
_RUTA_JSON = os.path.join(_AQUI, "zonificacion_e030.json")


class ResultadoZona(TypedDict):
    encontrado: bool
    zona: Optional[int]
    Z: Optional[float]
    departamento: Optional[str]
    provincia: Optional[str]
    distrito: Optional[str]
    ambito_texto: Optional[str]
    mensaje: str


def _normalizar(texto: str) -> str:
    """Normaliza para comparacion: mayusculas, sin tildes, espacios
    colapsados. NO se usa para aproximar coincidencias "parecidas": solo
    para que diferencias triviales de tildes/mayusculas/espacios (p.ej.
    'Marí­a Parado de Bellido' vs 'MARIA PARADO DE BELLIDO') no generen un
    falso "no encontrado"."""
    if texto is None:
        return ""
    t = texto.strip().upper()
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = " ".join(t.split())
    return t


@lru_cache(maxsize=1)
def _cargar_datos() -> dict:
    with open(_RUTA_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data


@lru_cache(maxsize=1)
def _indice() -> dict:
    """Indice {(depto_norm, prov_norm, distrito_norm): registro} construido
    una sola vez a partir del JSON."""
    data = _cargar_datos()
    idx = {}
    for r in data["distritos"]:
        clave = (
            _normalizar(r["departamento"]),
            _normalizar(r["provincia"]),
            _normalizar(r["distrito"]),
        )
        idx[clave] = r
    return idx


def listar_departamentos() -> list[str]:
    """Lista de departamentos (tal como figuran en el Anexo II), para
    poblar el primer combo de la UI."""
    data = _cargar_datos()
    return sorted({r["departamento"] for r in data["distritos"]})


def listar_provincias(departamento: str) -> list[str]:
    """Provincias de un departamento dado (comparacion normalizada)."""
    dep_norm = _normalizar(departamento)
    data = _cargar_datos()
    return sorted({
        r["provincia"] for r in data["distritos"]
        if _normalizar(r["departamento"]) == dep_norm
    })


def listar_distritos(departamento: str, provincia: str) -> list[str]:
    """Distritos de una provincia dada (comparacion normalizada)."""
    dep_norm = _normalizar(departamento)
    prov_norm = _normalizar(provincia)
    data = _cargar_datos()
    return sorted({
        r["distrito"] for r in data["distritos"]
        if _normalizar(r["departamento"]) == dep_norm
        and _normalizar(r["provincia"]) == prov_norm
    })


def obtener_zona_e030(departamento: str, provincia: str, distrito: str) -> ResultadoZona:
    """Consulta la zona sismica E.030 (Anexo II) y el factor Z asociado
    (Tabla N 1) para un departamento/provincia/distrito dados.

    La busqueda es por coincidencia EXACTA tras normalizar tildes,
    mayusculas y espacios -- NO hace coincidencia aproximada/difusa. Si el
    nombre no calza exactamente con el Anexo II, devuelve
    encontrado=False y un mensaje explicito en vez de adivinar una zona.

    Devuelve un dict ResultadoZona:
      {"encontrado": bool, "zona": int|None, "Z": float|None,
       "departamento": str|None, "provincia": str|None, "distrito": str|None,
       "ambito_texto": str|None, "mensaje": str}
    """
    clave = (_normalizar(departamento), _normalizar(provincia), _normalizar(distrito))
    registro = _indice().get(clave)

    if registro is None:
        return ResultadoZona(
            encontrado=False,
            zona=None,
            Z=None,
            departamento=None,
            provincia=None,
            distrito=None,
            ambito_texto=None,
            mensaje=(
                f"No se encontró '{distrito}' / '{provincia}' / '{departamento}' "
                "en el Anexo II de la E.030 2025 (coincidencia exacta tras "
                "normalizar tildes/mayúsculas). Verifique la ortografía exacta "
                "o ingrese el factor Z manualmente: este software NO aproxima "
                "ni adivina una zona cuando el nombre no calza."
            ),
        )

    return ResultadoZona(
        encontrado=True,
        zona=registro["zona"],
        Z=registro["Z"],
        departamento=registro["departamento"],
        provincia=registro["provincia"],
        distrito=registro["distrito"],
        ambito_texto=registro.get("ambito_texto"),
        mensaje=(
            f"Zona {registro['zona']} (Z = {registro['Z']}), E.030 2025 Anexo II "
            f"(SOLO REFERENCIA). Para el diseño sísmico real del estribo use el "
            "PGA del Manual de Puentes MTC 2018 (entrada manual, no tabulado por "
            "distrito)."
        ),
    )

# -*- coding: utf-8 -*-
"""
Carga del modelo XGBoost + PSO (Modulo B) y calculo de la prediccion de
socavacion relativa (ds/h) a partir de las 5 variables de entrada.

El preprocesamiento (orden de columnas, one-hot del metodo) debe ser
IDENTICO al usado al entrenar en
modelo/entrenar_modelo_final.py -- por eso METODOS_CALCULO vive en config.py
y se importa en ambos lados en vez de duplicarse.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import joblib
import numpy as np

from config_socavacion import METODOS_CALCULO, MODEL_PATH, RANGOS
try:
    from config_socavacion import RANGO_TIRANTE
except ImportError:  # pragma: no cover
    RANGO_TIRANTE = dict(dataset_min=0.0, dataset_max=100.0, etiqueta="Tirante h (m)")

AVISO_FR_CERO = (
    "Fr = {fr:g}: sin flujo (Fr = 0) la socavación debería ser nula, pero el modelo de árboles "
    "(XGBoost) no lo sabe y devuelve el valor de la hoja más cercana del entrenamiento (Fr mínimo "
    "observado del entrenamiento). No use este resultado como socavación de diseño."
)
AVISO_NO_MONOTONO = (
    "El modelo es de árboles de decisión: fuera del rango del dataset su respuesta es plana y no "
    "necesariamente monótona (p. ej. ds/h puede bajar levemente al subir Fr o L/h)."
)


class ModeloNoDisponibleError(RuntimeError):
    pass


AVISO_DS_H_NEGATIVO = (
    "El modelo devolvió ds/h = {valor:.4f} (negativo, sin sentido físico): las variables "
    "están fuera del rango de entrenamiento. Se recortó a ds/h = 0; revise los datos de entrada."
)


@dataclass
class ResultadoPrediccion:
    ds_h: float                     # profundidad de socavacion relativa (adimensional), >= 0
    socavacion_absoluta_m: Optional[float]  # ds = (ds/h) * h, si el usuario dio h
    advertencias: list[str]
    # valor crudo del modelo antes de recortar negativos a 0 (punto 5l)
    ds_h_modelo: Optional[float] = None
    recortado: bool = False
    # Regla de dominio de validez: modelo vs Froehlich y valor
    # ADOPTADO (core_socavacion/dominio_validez.py). El adoptado es el que
    # pasa al diseño del estribo.
    dominio: Optional[object] = None

    @property
    def ds_h_adoptado(self) -> float:
        return self.dominio.ds_h_adoptado if self.dominio is not None else self.ds_h

    @property
    def socavacion_adoptada_m(self) -> Optional[float]:
        if self.dominio is not None and self.socavacion_absoluta_m is not None:
            return self.dominio.ds_adoptado_m
        return self.socavacion_absoluta_m


class PredictorSocavacion:
    """Envuelve el modelo XGBoost+PSO serializado para Modulo B."""

    def __init__(self, model_path=None) -> None:
        self.model_path = model_path or MODEL_PATH
        self._modelo = None

    # ---------------------------------------------------------------
    def cargar(self) -> None:
        if not self.model_path.exists():
            raise ModeloNoDisponibleError(
                f"No se encontro el modelo entrenado en:\n{self.model_path}\n\n"
                "El modelo del articulo no se distribuye (se entreno con datos de terceros). Para un modelo de EJEMPLO "
                "SINTETICO, ejecute:\npython modelo_socavacion/entrenar_modelo_ejemplo.py"
            )
        self._modelo = joblib.load(self.model_path)

    @property
    def disponible(self) -> bool:
        return self._modelo is not None

    # ---------------------------------------------------------------
    def construir_vector(self, fr: float, l_h: float, d50_h: float,
                          cohesivo: int, metodo: str) -> np.ndarray:
        if metodo not in METODOS_CALCULO:
            raise ValueError(f"Metodo desconocido: {metodo!r}. Opciones: {METODOS_CALCULO}")
        fila = [fr, l_h, d50_h, float(cohesivo)]
        fila += [1.0 if metodo == m else 0.0 for m in METODOS_CALCULO]
        return np.array([fila], dtype=float)

    # ---------------------------------------------------------------
    def validar_rangos(self, fr: float, l_h: float, d50_h: float) -> list[str]:
        """Devuelve advertencias (no bloqueantes) si algun valor cae fuera
        del rango observado en el dataset de entrenamiento (extrapolacion)."""
        avisos = []
        valores = dict(Fr=fr, L_h=l_h, d50_h=d50_h)
        for clave, val in valores.items():
            r = RANGOS[clave]
            if val < r["dataset_min"] or val > r["dataset_max"]:
                avisos.append(
                    f"{r['etiqueta']} = {val:g} está fuera del rango observado en el "
                    f"dataset de entrenamiento [{r['dataset_min']:g}, {r['dataset_max']:g}]. "
                    "La predicción en esa zona es una EXTRAPOLACIÓN, no una interpolación."
                )
        return avisos

    # ---------------------------------------------------------------
    def predecir(self, fr: float, l_h: float, d50_h: float, cohesivo: int,
                 metodo: str, tirante_h_m: Optional[float] = None, k1: float = 1.0,
                 theta: float = 90.0, forma: str = "", puente: str = "",
                 estribo: str = "") -> ResultadoPrediccion:
        if self._modelo is None:
            raise ModeloNoDisponibleError("El modelo no ha sido cargado. Llama a cargar() primero.")

        # Guarda: con NaN las comparaciones
        # de validar_rangos() dan False (sin advertencia) y XGBoost trata el
        # NaN como "dato faltante", devolviendo un ds/h aparentemente normal.
        # Los negativos no tienen sentido fisico para Fr, L/h ni d50/h.
        for nombre, val in (("Fr", fr), ("L/h", l_h), ("d50/h", d50_h)):
            if not math.isfinite(float(val)) or float(val) < 0:
                raise ValueError(
                    f"{nombre} = {val!r} no es válido: debe ser un número finito mayor o igual a 0."
                )
        if cohesivo not in (0, 1):
            raise ValueError(f"Tipo de suelo inválido: {cohesivo!r} (use 0 = granular o 1 = cohesivo).")
        # F12: el tirante es opcional (None = no ingresado), pero si se da
        # debe ser finito y > 0; antes un tirante negativo devolvía ds = None sin aviso.
        if tirante_h_m is not None:
            if not math.isfinite(float(tirante_h_m)) or float(tirante_h_m) <= 0:
                raise ValueError(
                    f"Tirante h = {tirante_h_m!r} no es válido: debe ser un número mayor que 0 (o dejarse sin ingresar)."
                )

        #  (dominio de validez): los avisos de "fuera de rango" de
        # validar_rangos() ya no se agregan aqui; ahora los presenta la regla
        # de dominio (dominio_validez.py), que dice que variable esta fuera,
        # su rango y que valor se adopta.
        advertencias = []
        if float(fr) == 0.0:
            advertencias.append(AVISO_FR_CERO.format(fr=fr))
        if tirante_h_m is not None and not (RANGO_TIRANTE["dataset_min"] <= float(tirante_h_m) <= RANGO_TIRANTE["dataset_max"]):
            advertencias.append(
                f"Tirante h = {float(tirante_h_m):g} m fuera del rango de los expedientes de entrenamiento "
                f"[{RANGO_TIRANTE['dataset_min']:g}, {RANGO_TIRANTE['dataset_max']:g}] m: la socavación absoluta "
                "ds = (ds/h)·h es una extrapolación; contrástela con el método de cálculo del expediente."
            )
        X = self.construir_vector(fr, l_h, d50_h, cohesivo, metodo)
        ds_h_modelo = float(self._modelo.predict(X)[0])
        # Cierre del software: un ds/h negativo no
        # tiene sentido fisico (aparece con entradas fuera del dataset, p.ej.
        # Fr = 0). Se recorta a 0 con un aviso VISIBLE, en vez de propagar un
        # valor negativo a la UI / al Paso 3.
        recortado = ds_h_modelo < 0
        ds_h = 0.0 if recortado else ds_h_modelo
        if recortado:
            advertencias.append(AVISO_DS_H_NEGATIVO.format(valor=ds_h_modelo))

        socavacion_absoluta = None
        if tirante_h_m is not None and tirante_h_m > 0:
            socavacion_absoluta = ds_h * tirante_h_m
            # Redondeo hacia arriba al multiplo de 0.05 m mas cercano (criterio de diseno): la socavacion de diseno NUNCA
            # debe redondearse hacia abajo -- un margen de pocos centimetros
            # (ej. 0.472 -> 0.45) puede dejar la zapata sin el empotramiento
            # que el calculo real exige. Ej.: 0.4722 -> 0.50; 0.27 -> 0.30.
            socavacion_absoluta = math.ceil(socavacion_absoluta / 0.05) * 0.05


        # ------------------------------------------------------------
        # NOTA PARA LA FASE SIGUIENTE:
        # cuando se integre el modulo de diseno del estribo, el valor que debe
        # pasarse como entrada de diseno es `resultado.socavacion_absoluta_m`
        # (la socavacion ABSOLUTA en metros, calculada aqui como ds_h * h)
        # si el usuario ingreso el tirante h; si no lo ingreso, el modulo de
        # diseno debe usar `resultado.ds_h` (socavacion relativa, adimensional)
        # y pedir/calcular el tirante h por su cuenta antes de dimensionar el
        # estribo. NO conectar todavia -- solo dejar documentado el contrato
        # de salida para cuando se retome esa fase.
        # ------------------------------------------------------------
        from core_socavacion.dominio_validez import evaluar
        dominio = evaluar(fr, l_h, d50_h, ds_h, k1=k1, theta=theta,
                          h=(tirante_h_m if socavacion_absoluta is not None else None),
                          forma=forma, puente=puente, estribo=estribo)
        return ResultadoPrediccion(
            ds_h=ds_h,
            socavacion_absoluta_m=socavacion_absoluta,
            advertencias=advertencias,
            ds_h_modelo=ds_h_modelo,
            recortado=recortado,
            dominio=dominio,
        )

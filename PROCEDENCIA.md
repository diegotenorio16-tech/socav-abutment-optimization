# Procedencia del código

## Origen
| Archivos | Origen |
|---|---|
| `code/socav_hn/backend/motor/motor_estribo.py`, `diseno_estribo.py`, `backend/orquestador.py` | Motor de la campaña del artículo, unido (tres vías) con la versión anonimizada publicada antes |
| Resto de `code/socav_hn/` | Sin cambios |
| `code/campaign_article/` | Scripts de la campaña, con los casos, rutas y notas internas retirados |
| `code/campaign_article/hiperparametros/` | Valores de control y valores elegidos por el reajuste (poblaciones 40 y 90) |

## Cambios al anonimizar
- Los casos reales se sustituyen por `casos.py` (sintéticos). Los casos propios se cargan con `SOCAV_CASOS`.
- Se retiraron la guarda de memoria, la orden manual de lanzamiento y la comprobación contra las huellas del motor privado. No intervienen en los resultados de una corrida.
- `lanzador.py` usa los hiperparámetros reajustados de cada población.

## Comprobaciones hechas por los autores con los datos privados (no repetibles sin ellos)
- Los 56 casos de evaluación de los diseños de partida y los 52 mejores óptimos se volvieron a evaluar con el motor de este repositorio: D/C, β y costos coinciden con los archivos de la campaña (diferencias menores que 1e-11).
- `comparacion_estadistica.py`, sobre los CSV anonimizados, da las mismas diferencias de mediana y la misma A de Vargha y Delaney que el análisis del artículo en las 60 comparaciones; los valores p no coinciden. La comparación con la búsqueda aleatoria coincide en las cifras mostradas.
- No se repitió ninguna corrida de optimización con los scripts de este repositorio.

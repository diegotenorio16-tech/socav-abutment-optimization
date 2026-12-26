# Scripts del artículo

Sin `--ejecutar`, los scripts de optimización solo cuentan las corridas.

| Archivo | Qué hace |
|---|---|
| `corredor_campana.py` | GA, PSO y GWO con el mismo evaluador, presupuesto, población inicial y reglas de Deb |
| `lanzador.py` | Campaña: casos x E2/E3 x 3 algoritmos x 10 semillas x población 40 y 90 |
| `reajuste.py` | Reajuste de hiperparámetros (12 configuraciones por algoritmo) |
| `busqueda_aleatoria.py` | Línea base de búsqueda aleatoria |
| `ejecutor.py`, `comun_campana.py` | Ejecución en paralelo reanudable y constantes |
| `comparacion_estadistica.py` | Wilcoxon, Holm, Vargha y Delaney, poblaciones y búsqueda aleatoria |
| `evaluar_disenos.py` | Evaluación de diseños fijos y sensibilidad (sin optimizar) |
| `casos.py` | Casos sintéticos y enganche para datos propios (`SOCAV_CASOS`) |
| `prueba_rapida.py` | Prueba del motor y los scripts, sin optimizar |

Entorno usado: Python 3.11, cómputo en CPU.

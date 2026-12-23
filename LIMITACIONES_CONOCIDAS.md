# Limitaciones conocidas

## Datos y reproducibilidad
- **Este repositorio no incluye datos de expedientes ni el modelo de socavación entrenado.** Solo trae un caso de ejemplo sintético (`datos_ejemplo.py`) y un script que genera un modelo de socavación sintético. Las cifras del artículo (por ejemplo R² por puente ≈ 0,45 del modelo de socavación) se obtienen con la base completa, que son datos de terceros y no se redistribuyen; con el ejemplo sintético no se reproducen y cualquier métrica sobre él carece de significado.
- **Sin los datos de entrada de los expedientes, las cifras del artículo no se reproducen con este repositorio.** Solo se publica el software; el modelo entrenado tampoco se publica.
- Los scripts de `code/analysis/` requieren los datos de los expedientes y solo se comprobaron por compilación. Las tablas auxiliares que relacionan los casos con sus fuentes (y los precios unitarios de los expedientes) se leen de una carpeta externa indicada por `SOCAV_DATOS_EXTERNOS`, que no se publica.
- Los precios unitarios por defecto del software son ilustrativos y no corresponden a ningún presupuesto.

## Modelo de socavación (módulo de predicción)
- El modelo del artículo se entrenó con una base pequeña de estribos de expedientes peruanos; validación dejando fuera un puente por vez (LOBO), con desempeño moderado. Los estribos de un mismo puente están correlacionados, de modo que el tamaño efectivo de la muestra es menor que el número de filas.
- En una parte de los estribos de esa base la longitud registrada es el ancho efectivo del cauce y no la del estribo: la importancia de L'/ya no es un efecto físico de la longitud. Pocos estribos están en lecho cohesivo.
- Con datos extranjeros (USGS y de laboratorio) el modelo no transfiere.
- El diseño acepta la socavación de cada expediente o la que el usuario ingrese.
- El modelo de ejemplo sintético que genera `entrenar_modelo_ejemplo.py` no tiene validez ingenieril.

## Motor de diseño del estribo
- No verifica estabilidad global del conjunto estribo-relleno-terreno, asentamientos, punzonamiento ni flexocompresión.
- No considera viento sobre la superestructura, temperatura, fluencia, contracción ni descenso rápido del agua en el relleno; no diseña parapeto, cajuela, losa de aproximación ni aleros.
- La presión de servicio se compara con la presión admisible del estudio de suelos: criterio de capacidad, no de deformación.
- El índice β usa variables independientes y no incluye la incertidumbre del modelo de socavación; la socavación es determinista.
- Algunos criterios de reporte (por ejemplo, informar «no aplica» el deslizamiento cuando gobierna la excentricidad) son criterios adoptados por los autores, sin artículo en AASHTO ni en el Manual del MTC; no convierten un «no cumple» en «cumple».
- Con el caso de ejemplo sintético, el diseño de partida no cumple todas las verificaciones; el optimizador halla un diseño factible.
- Los textos de la interfaz pueden conservar referencias a cifras de normas y a decisiones de modelación de los autores.

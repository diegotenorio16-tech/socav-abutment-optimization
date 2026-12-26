# Limitaciones conocidas

## Datos y reproducibilidad
- **Este repositorio no incluye datos de expedientes ni sus precios.** Solo trae casos sintéticos.
- **Con este repositorio solo no se reproduce ninguna cifra del artículo que dependa de los estribos:** verificación de los diseños de partida, costos, dimensiones, factibilidad, índice β y sensibilidad.
- Con los CSV anonimizados del material suplementario (no incluidos aquí) `code/campaign_article/comparacion_estadistica.py` rehace las diferencias de mediana entre algoritmos, la A de Vargha y Delaney y la comparación con la búsqueda aleatoria. Los valores p de Wilcoxon **no** salen de los costos relativos.
- No se incluyen los scripts de figuras ni el armador del material suplementario, que leen archivos privados.
- Los scripts de `code/analysis/` son de una etapa preliminar no publicada, necesitan datos que no se publican y no corresponden a las cifras del artículo.
- Los precios unitarios por defecto del software son ilustrativos.

## Socavación
- El software no contiene ningún módulo de predicción de socavación. La socavación entra al diseño solo como un valor calculado con la fórmula del expediente (por ejemplo Froehlich, Artamonov o HIRE) o ingresado por el usuario: la socavación local en el campo «Socavación local» del Paso 2 y la general en su campo; la total de diseño es la suma.
- No se dispone de socavación medida en los puentes estudiados: los valores de entrada son los calculados por fórmula en cada expediente y su exactitud depende de esa fórmula y de sus datos hidráulicos.
- La socavación se trata como determinista; el software no la verifica ni la corrige.

## Motor de diseño del estribo
- El motor modela el dentellón de forma completa por omisión. Quedan criterios propios, sin fuente leída, que el código lista en `DENT_PENDIENTES_DE_FUENTE` (`motor_estribo.py`); entre ellos, la fisuración del dentellón se calcula pero no restringe. `SOCAV_DENTELLON=original` activa el modelo anterior.
- No verifica estabilidad global del conjunto estribo-relleno-terreno, asentamientos, punzonamiento ni flexocompresión.
- No considera viento sobre la superestructura, temperatura, fluencia, contracción ni descenso rápido del agua en el relleno; no diseña parapeto, cajuela, losa de aproximación ni aleros.
- La presión de servicio se compara con la presión admisible del estudio de suelos: criterio de capacidad, no de deformación.
- El índice β usa variables independientes y no incluye la incertidumbre de la fórmula de socavación; la socavación es determinista.
- Algunos criterios de reporte (por ejemplo, informar «no aplica» el deslizamiento cuando gobierna la excentricidad) son criterios adoptados por los autores, sin artículo en AASHTO ni en el Manual del MTC; no convierten un «no cumple» en «cumple».
- Con el caso de ejemplo sintético, el diseño de partida no cumple todas las verificaciones; el optimizador halla un diseño factible.
- Los textos de la interfaz pueden conservar referencias a cifras de normas y a decisiones de modelación de los autores.

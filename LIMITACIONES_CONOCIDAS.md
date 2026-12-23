# Limitaciones conocidas

## Datos y reproducibilidad
- **Este repositorio no incluye datos de expedientes.** Solo trae un caso de ejemplo sintético (`datos_ejemplo.py`). Las cifras del artículo se obtienen con la base completa, que son datos de terceros y no se redistribuyen; con el ejemplo sintético no se reproducen y cualquier métrica sobre él carece de significado.
- **Sin los datos de entrada de los expedientes, las cifras del artículo no se reproducen con este repositorio.** Solo se publica el software.
- Los scripts de `code/analysis/` requieren los datos de los expedientes y solo se comprobaron por compilación. Las tablas auxiliares que relacionan los casos con sus fuentes (y los precios unitarios de los expedientes) se leen de una carpeta externa indicada por `SOCAV_DATOS_EXTERNOS`, que no se publica.
- Los precios unitarios por defecto del software son ilustrativos y no corresponden a ningún presupuesto.

## Socavación
- El software no contiene ningún módulo de predicción de socavación. La socavación entra al diseño solo como un valor calculado con la fórmula del expediente (por ejemplo Froehlich, Artamonov o HIRE) o ingresado por el usuario: la socavación local en el campo «Socavación local» del Paso 2 y la general en su campo; la total de diseño es la suma.
- No se dispone de socavación medida en los puentes estudiados: los valores de entrada son los calculados por fórmula en cada expediente y su exactitud depende de esa fórmula y de sus datos hidráulicos.
- La socavación se trata como determinista; el software no la verifica ni la corrige.

## Motor de diseño del estribo
- No verifica estabilidad global del conjunto estribo-relleno-terreno, asentamientos, punzonamiento ni flexocompresión.
- No considera viento sobre la superestructura, temperatura, fluencia, contracción ni descenso rápido del agua en el relleno; no diseña parapeto, cajuela, losa de aproximación ni aleros.
- La presión de servicio se compara con la presión admisible del estudio de suelos: criterio de capacidad, no de deformación.
- El índice β usa variables independientes y no incluye la incertidumbre de la fórmula de socavación; la socavación es determinista.
- Algunos criterios de reporte (por ejemplo, informar «no aplica» el deslizamiento cuando gobierna la excentricidad) son criterios adoptados por los autores, sin artículo en AASHTO ni en el Manual del MTC; no convierten un «no cumple» en «cumple».
- Con el caso de ejemplo sintético, el diseño de partida no cumple todas las verificaciones; el optimizador halla un diseño factible.
- Los textos de la interfaz pueden conservar referencias a cifras de normas y a decisiones de modelación de los autores.

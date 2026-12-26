# SOCAV HN: optimal design and reliability of bridge abutments under scour (EN / ES)

## English

**What it is.** Companion software of the manuscript *"Del tanteo a la optimización: Metaheurísticos para diseñar estribos de puentes peruanos con costo, socavación y confiabilidad"* (working title, in Spanish) (in preparation for *CivilEng*, MDPI; not yet submitted, no DOI). The scour depth of each abutment is an **input**, taken from its technical dossier. The software verifies cantilever abutments (AASHTO LRFD and the Peruvian MTC Bridge Manual), minimizes direct cost with GA, PSO and GWO, and estimates the reliability index by Monte Carlo simulation, in a PyQt5 desktop application. Scour enters the design only as a value computed by a formula of the dossier (e.g. Froehlich, Artamonov, HIRE) or typed in by the user; the software contains no scour-prediction module. GECOTRAN research group, School of Civil Engineering, Universidad Nacional de San Cristóbal de Huamanga (UNSCH), Ayacucho, Peru.

> **Scope.** SOCAV HN is a **research tool**; it does not replace the engineer of record or the hydraulic study.

### What is NOT included
- **Data.** The article's data come from technical dossiers of third parties. Neither the data nor the unit prices are redistributed. The manuscript's supplementary material carries the campaign runs as relative costs with anonymous abutment codes.
- **Reproducibility.** With this repository alone the article's figures **cannot** be reproduced, because the input data are missing. See `PROCEDENCIA.md` for what was checked and how.
- Executables, dossier PDFs, figure scripts and the supplementary-material builder.

The repository includes **synthetic example cases** (`code/socav_hn/backend/motor/datos_ejemplo.py`): invented abutments with illustrative prices, not corresponding to any dossier, bridge or company. They are for testing the software, not for design.

### Install and run
```bash
pip install -r requirements.txt            # Python 3.11; torch is needed for the reliability module (CPU is fine)
cd code/campaign_article
python prueba_rapida.py                    # quick test of the engine and scripts, no optimization
cd ../socav_hn
python ejemplo_verificar.py [--optimizar]  # check of the synthetic abutment; optional short GA
python main.py                             # GUI (PyQt5)
```
`code/campaign_article/` holds the scripts of the article (see its `README.md`). `code/analysis/` holds scripts of an earlier, unpublished stage.

### Limitations, citation, license
See `LIMITACIONES_CONOCIDAS.md` and `CITATION.cff` (version 0.2.0). Code license: MIT (`LICENSE`). Third-party data are not included in this repository.

---

## Español

**Qué es.** Software de acompañamiento del artículo *«Del tanteo a la optimización: Metaheurísticos para diseñar estribos de puentes peruanos con costo, socavación y confiabilidad»* (en preparación para *CivilEng*, MDPI; aún no enviado, sin DOI). La socavación de cada estribo es un **dato de entrada**, tomado de su expediente técnico. El software verifica estribos en voladizo (AASHTO LRFD y Manual de Puentes del MTC), minimiza el costo directo con GA, PSO y GWO y estima el índice de confiabilidad por simulación de Monte Carlo, en una aplicación de escritorio PyQt5. La socavación entra al diseño solo como un valor calculado con una fórmula del expediente (por ejemplo Froehlich, Artamonov o HIRE) o ingresado por el usuario; el software no contiene ningún módulo de predicción de socavación. Grupo de investigación GECOTRAN, Escuela Profesional de Ingeniería Civil, Universidad Nacional de San Cristóbal de Huamanga (UNSCH), Ayacucho, Perú.

> **Alcance.** SOCAV HN es una **herramienta de investigación**. No sustituye el cálculo ni la revisión de un ingeniero responsable, ni el estudio hidráulico del puente.

### Qué NO se incluye
- **Datos.** Los datos del artículo provienen de expedientes técnicos de terceros. No se redistribuyen ni los datos ni los precios unitarios. El material suplementario del artículo lleva las corridas de la campaña como costos relativos y con códigos anónimos de estribo.
- **Reproducibilidad.** Con este repositorio solo **no** se reproducen las cifras del artículo, porque faltan los datos de entrada. En `PROCEDENCIA.md` consta qué se comprobó y cómo.
- Ejecutables, PDF de expedientes, scripts de figuras y el armador del material suplementario.

Se incluyen **casos de ejemplo sintéticos** (`code/socav_hn/backend/motor/datos_ejemplo.py`): estribos inventados con precios ilustrativos, que no corresponden a ningún expediente, puente ni empresa. Sirven para probar el software; no sirven para diseñar.

### Contenido
```
code/
  socav_hn/          motor del estribo (backend/motor), orquestador, core/, interfaz PyQt5 y ejemplo_verificar.py
  campaign_article/  scripts del artículo: algoritmos, campaña, reajuste, búsqueda aleatoria, comparación estadística,
                     evaluación de diseños y sensibilidad, prueba rápida
  analysis/          scripts de una etapa preliminar no publicada
requirements.txt  LIMITACIONES_CONOCIDAS.md  PROCEDENCIA.md  MANIFIESTO.md  CITATION.cff  LICENSE
```

### Instalación
Python 3.11. `torch` es necesario para el módulo de confiabilidad (β por Monte Carlo) aunque se use en CPU.
```bash
pip install -r requirements.txt
```

### Prueba rápida y ejemplo
```bash
cd code/campaign_article
python prueba_rapida.py                  # motor y scripts sobre casos sintéticos, sin optimizar

cd ../socav_hn
python ejemplo_verificar.py              # verificación del estribo sintético; con --optimizar corre un GA corto
python main.py                           # interfaz (PyQt5)
```
Con el caso sintético, el diseño de partida no cumple todas las verificaciones.

### Limitaciones
Ver `LIMITACIONES_CONOCIDAS.md`. En resumen: el motor no verifica estabilidad global, asentamientos, punzonamiento ni flexocompresión; no considera viento, temperatura, fluencia, contracción ni descenso rápido del agua; no diseña parapeto, cajuela, losa de aproximación ni aleros; β usa variables independientes y socavación determinista. La interfaz usa sus propios GA, PSO y GWO; la campaña del artículo se corrió con `code/campaign_article/`, no con la interfaz.

### Cómo citar
Ver `CITATION.cff` (versión 0.2.0). Hasta que exista el DOI del artículo, citar este repositorio (2026). Licencia del código: MIT (`LICENSE`).

### Disponibilidad de datos
Los datos proceden de expedientes técnicos de terceros y no se redistribuyen; solo se publica el software. El material suplementario del artículo lleva las corridas de la campaña como costos relativos. Contacto: a través del autor de correspondencia del artículo.

# SOCAV HN: optimal design and reliability of bridge abutments under scour (EN / ES)

## English

**What it is.** Companion software of the manuscript *"Optimal design and reliability of cantilever bridge abutments under scour: Verification of 14 Peruvian abutments"* (in preparation for *CivilEng*, MDPI; not yet submitted, no DOI). The scour depth of each abutment is an **input**, taken from its technical dossier. The software verifies cantilever abutments (AASHTO LRFD and the Peruvian MTC Bridge Manual), minimizes direct cost with GA, PSO and GWO, and estimates the reliability index by Monte Carlo simulation, in a PyQt5 desktop application. Scour enters the design only as a value computed by a formula of the dossier (e.g. Froehlich, Artamonov, HIRE) or typed in by the user; the software contains no scour-prediction module. GECOTRAN research group, School of Civil Engineering, Universidad Nacional de San Cristóbal de Huamanga (UNSCH), Ayacucho, Peru.

> **Scope.** SOCAV HN is a **research tool**; it does not replace the engineer of record or the hydraulic study.

### What is NOT included
- **Data.** The article's data come from technical dossiers and theses of third parties and are not redistributed in this repository because of usage restrictions. Only the software is published. The manuscript's supplementary material carries the runs of the definitive campaign.
- **Reproducibility.** Without the input data of the dossiers, the article's figures cannot be reproduced with this repository. The software can be run and checked only on the synthetic example.
- Executables or dossier PDFs.

The repository includes a **synthetic example case** `code/socav_hn/backend/motor/datos_ejemplo.py`: a generic abutment with typical, illustrative, **invented** parameters, not corresponding to any dossier, bridge, company, or budget date (default unit prices are illustrative too). It is for testing the software, not for design. **It does not reproduce the article's figures.**

### Install and run the example
```bash
pip install -r requirements.txt            # Python 3.11; torch is needed for the reliability module (CPU is fine)
cd code/socav_hn
python ejemplo_verificar.py [--optimizar]  # deterministic check of the synthetic abutment; optional short GA
python main.py                             # GUI (PyQt5)
```
With the synthetic case, the starting design does not pass every check; the GA finds a feasible design. Scripts in `code/analysis/` need the dossier data (see `LEEME_ANALISIS.md`) and were only compiled.

### Limitations, citation, license
See `LIMITACIONES_CONOCIDAS.md` and `CITATION.cff` (version 0.1.0). Code license: MIT (`LICENSE`). Third-party data are not included in this repository.

---

## Español

**Qué es.** Software de acompañamiento del artículo *«Diseño óptimo y confiabilidad de estribos de puentes en voladizo con socavación: Verificación de 14 estribos peruanos»* (en preparación para *CivilEng*, MDPI; aún no enviado, sin DOI). La socavación de cada estribo es un **dato de entrada**, tomado de su expediente técnico. El software verifica estribos en voladizo (AASHTO LRFD y Manual de Puentes del MTC), minimiza el costo directo con GA, PSO y GWO y estima el índice de confiabilidad por simulación de Monte Carlo, en una aplicación de escritorio PyQt5. La socavación entra al diseño solo como un valor calculado con una fórmula del expediente (por ejemplo Froehlich, Artamonov o HIRE) o ingresado por el usuario; el software no contiene ningún módulo de predicción de socavación. Grupo de investigación GECOTRAN, Escuela Profesional de Ingeniería Civil, Universidad Nacional de San Cristóbal de Huamanga (UNSCH), Ayacucho, Perú.

> **Alcance.** SOCAV HN es una **herramienta de investigación**. No sustituye el cálculo ni la revisión de un ingeniero responsable, ni el estudio hidráulico del puente.

### Qué NO se incluye
- **Datos.** Los datos del artículo provienen de expedientes técnicos y tesis de terceros y no se redistribuyen en este repositorio por restricciones de uso. Solo se publica el software. El material suplementario del artículo lleva las corridas de la campaña definitiva.
- Ejecutables ni PDF de expedientes.
- **Reproducibilidad.** Sin los datos de entrada de los expedientes, las cifras del artículo no se pueden reproducir con este repositorio. El software solo se puede ejecutar y comprobar con el caso sintético.

Se incluye un **caso de ejemplo sintético** `code/socav_hn/backend/motor/datos_ejemplo.py`: un estribo genérico con parámetros típicos e ilustrativos, **inventados**, que no corresponden a ningún expediente, puente, empresa ni fecha de presupuesto (los precios unitarios por defecto también son ilustrativos). Sirve para probar el software; no sirve para diseñar. **Con él no se reproducen las cifras del artículo.**

### Contenido
```
code/
  socav_hn/        software de escritorio: backend/motor (motor del estribo, GA, PSO, GWO, confiabilidad,
                   datos_ejemplo.py), backend/orquestador.py, core/, ui/ (PyQt5), ejemplo_verificar.py
  analysis/        scripts de la campaña y de las pruebas del artículo (requieren los datos de los expedientes; ver LEEME_ANALISIS.md)
requirements.txt  LIMITACIONES_CONOCIDAS.md  CITATION.cff  LICENSE
```

### Instalación
Python 3.11. `torch` es necesario para el módulo de confiabilidad (β por Monte Carlo) aunque se use en CPU.
```bash
pip install -r requirements.txt
```

### Cómo correr el ejemplo
```bash
cd code/socav_hn
# 1. Verificación determinista del estribo del caso sintético (sin interfaz); con --optimizar corre un GA corto
python ejemplo_verificar.py
python ejemplo_verificar.py --optimizar

# 2. Interfaz gráfica (requiere PyQt5); la socavación local se escribe en el Paso 2 «Diseño del estribo»
python main.py
```
También (Linux/macOS: `PYTHONPATH=backend/motor python -c ...`; PowerShell: `$env:PYTHONPATH="backend/motor"`): `python -c "import sys; sys.stdout.reconfigure(encoding='utf-8', errors='replace'); from backend.motor import datos_ejemplo as dp, motor_estribo as m; r=m.verificar(dp.preparar(dp.DER)); print({k:round(float(v['DC_desl']),3) for k,v in r.items()})"`. Las salidas son relaciones demanda/capacidad (≤ 1 cumple) por combinación de carga. Con el caso sintético, el diseño de partida no cumple todas las verificaciones; el optimizador (GA) sí halla un diseño factible. La optimización completa (varias semillas) y el Monte Carlo de β con 10⁶ muestras son largos.

### Limitaciones
Ver `LIMITACIONES_CONOCIDAS.md`. En resumen: el motor no verifica estabilidad global, asentamientos, punzonamiento ni flexocompresión; no considera viento, temperatura, fluencia, contracción ni descenso rápido del agua; no diseña parapeto, cajuela, losa de aproximación ni aleros; β usa variables independientes y socavación determinista. Los scripts de `analysis/` solo se comprobaron por compilación (necesitan los datos de los expedientes).

### Cómo citar
Ver `CITATION.cff` (versión 0.1.0). Hasta que exista el DOI del artículo, citar este repositorio (2026). Licencia del código: MIT (`LICENSE`).

### Disponibilidad de datos
Los datos proceden de expedientes técnicos y tesis de terceros y no se redistribuyen por restricciones de uso; solo se publica el software. El material suplementario del artículo lleva las corridas de la campaña definitiva. Contacto: a través del autor de correspondencia del artículo.

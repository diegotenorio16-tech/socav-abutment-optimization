# -*- coding: utf-8 -*-
"""Item K (tabla de beta objetivo). Extrae de los PDF del disco las frases con beta objetivo y su pagina PDF.
Solo lee PDF (PyMuPDF). La tabla final del informe usa unicamente estas frases, con pagina del PDF (no la paginacion impresa)."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
import fitz, re, glob
D = __import__("os").path.join(__import__("os").environ.get("SOCAV_ROOT", "."), "01_ARTICULOS")
fs = [D + r"\Basha_2010_ConfiabilidadSismicaEstriboJBridgeEng.pdf", D + r"\Basha_2010_LRFDSismicoEstriboGeorisk.pdf", D + r"\Briaud_2014_RiesgoConfiabilidadSocavacionPuentes.pdf"]
pat = re.compile(r"(?:reliability index|β|target)[^.;]{0,90}?(?<![\d.,])([2-4][.,]\d{1,2}|[2-4])(?![\d])", re.I)
filas = []
for f in fs:
    doc = fitz.open(f)
    for i, pg in enumerate(doc):
        t = re.sub(r"\s+", " ", pg.get_text())
        for m in pat.finditer(t):
            if re.search(r"target|reliability index|safety", t[max(0, m.start() - 60):m.end() + 60], re.I):
                filas.append(dict(archivo=f.split("\\")[-1], pagina_pdf=i + 1, total_paginas_pdf=len(doc), fragmento=t[max(0, m.start() - 100):m.end() + 100]))
T = pd.DataFrame(filas).drop_duplicates(["archivo", "pagina_pdf", "fragmento"]); guardar(T, "K_beta_objetivo_fragmentos_pdf.csv"); print(len(T))

# -*- coding: utf-8 -*-
"""Item L. Busca en el .tex del articulo (solo lectura) verbos y giros causales o de superioridad que ninguna prueba contrasta."""
import sys; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from _comun import *
import re
txt = ART.read_text(encoding="utf-8").splitlines()
pats = [r"se explica", r"explica(n)? (por|la|el)", r"se debe", r"debido a", r"\bcausa\b", r"provoca", r"produce[n]?\b", r"demuestra", r"confirma", r"prueba que", r"supera con claridad",
        r"significativ", r"mejor(a|ar)\b", r"permite (reducir|ahorrar)", r"ahorro", r"garantiza", r"asegura", r"\bgracias a\b", r"por eso", r"atribu"]
rx = re.compile("|".join(pats), re.I); filas = []
for i, l in enumerate(txt, 1):
    s = l.strip()
    if s.startswith("%") or not rx.search(s):
        continue
    filas.append(dict(linea=i, patron=rx.search(s).group(0), texto=s[:220]))
T = pd.DataFrame(filas); guardar(T, "L_verbos_causales_candidatos.csv"); print(len(T))
# Lineas ya identificadas de forma manual (lectura del texto)
print(T.to_string(max_colwidth=130))
print([i for i, l in enumerate(txt, 1) if "confirmar con el equipo" in l])

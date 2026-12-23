# -*- coding: utf-8 -*-
"""
Punto de entrada UNICO de SOCAV-PERÚ (fusion  del modulo de socavacion
y el software previo de diseno de estribo en una sola app con flujo secuencial: Pantalla 1
predice ds/h -> Pantalla 2 recibe ese valor automaticamente como socavacion
de diseno del estribo). Lanza la ventana principal de PyQt5.

Ejecutar con Python 3.11:
    python main.py
"""
import sys
import io
import os

if sys.stdout is not None and hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
else:  # app sin consola (.exe windowed): sin salida estandar
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is not None and hasattr(sys.stderr, "buffer"):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
else:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# IMPORTANTE:
# precargar backend.orquestador (y por lo tanto torch/CUDA, via
# backend/motor/confiabilidad.py) ANTES de importar PyQt5, y en el HILO
# PRINCIPAL. En Windows, cargar por primera vez las DLLs nativas de PyTorch
# (c10.dll, etc.) falla con "OSError: [WinError 1114]..." si ya se cargaron
# antes muchas DLLs de Qt -- se agota el cupo de slots TLS implicitos de
# Windows (limite de 64 por proceso) antes de que PyTorch pueda cargar las
# suyas. Confirmado en pruebas: `import torch` ANTES de `import PyQt5`
# funciona; despues, falla. No se toca backend/motor/ (congelado) -- el
# orden de imports aqui es suficiente. Sigue aplicando igual en la app
# unificada porque backend/motor/confiabilidad.py no cambio.
try:
    import backend.orquestador  # noqa: F401,E402
except Exception as exc:  # pragma: no cover - se reporta igual al usuario al optimizar
    print(f"Aviso: no se pudo precargar backend.orquestador en el arranque: {exc}", file=sys.stderr)

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

from config import APP_NAME
from ui.main_window import MainWindow
from ui.styles import apply_global_theme


def main() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("UNSCH")

    apply_global_theme(app)

    window = MainWindow()
    window.show()

    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())

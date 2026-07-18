import os
import sys


def resource_path(relative_path):
    """
    Zwraca poprawną ścieżkę do pliku (np. .ui), niezależnie od tego, czy program:
    - działa jako zwykły skrypt Pythona (tryb deweloperski, `python src/main.py`), czy
    - został spakowany do .exe przez PyInstaller (wtedy pliki lądują w folderze
      tymczasowym wskazywanym przez sys._MEIPASS)
    """
    if hasattr(sys, "_MEIPASS"):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    return os.path.join(base_path, relative_path)

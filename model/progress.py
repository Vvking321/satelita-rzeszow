"""
Raportowanie postępu długich operacji (pobieranie, liczenie chmur, liczenie NDVI).

Klasy analizy nie wiedzą, czy działają w konsoli, czy w aplikacji. Dostają funkcję
progress(zrobione, wszystkie, komunikat) i tylko ją wywołują:
  * w konsoli (main.py) komunikat jest wypisywany na ekran — print_progress,
  * w aplikacji (gui/) ta sama funkcja przesuwa pasek postępu.
"""
from typing import Callable

ProgressCallback = Callable[[int, int, str], None]


def print_progress(done: int, total: int, message: str) -> None:
    print(message)

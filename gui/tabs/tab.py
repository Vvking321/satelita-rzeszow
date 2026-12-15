"""Klasa bazowa zakładki aplikacji. Każda zakładka ma tytuł i metodę render()."""
from abc import ABC, abstractmethod

import streamlit as st

from exceptions import DataSourceError, SatelliteProjectError
from gui.project import SatelliteProject


def show_error(error: SatelliteProjectError) -> None:
    """Czytelny komunikat o przewidzianym błędzie projektu (zamiast tracebacku)."""
    if isinstance(error, DataSourceError):
        st.error(f"**Brak połączenia z danymi** (`{type(error).__name__}`)\n\n{error}")
        st.caption("To, co już pobrane (wykresy, zapisane zdjęcia, zmiany zabudowy), działa bez internetu.")
    else:
        st.error(f"**{type(error).__name__}:** {error}")


class Tab(ABC):
    title: str = ""

    def __init__(self, project: SatelliteProject):
        self.project = project

    @abstractmethod
    def render(self) -> None:
        """Rysuje zawartość zakładki."""

    @staticmethod
    def run_safely(action, *args, **kwargs):
        """
        Wykonuje akcję przycisku. Jeśli rzuci przewidziany błąd projektu, pokazuje komunikat
        i zwraca None — reszta zakładki wyświetla się dalej.
        """
        try:
            return action(*args, **kwargs)
        except SatelliteProjectError as error:
            show_error(error)
            return None

    @staticmethod
    def explain(text: str) -> None:
        """Rozwijane okienko "Jak to działa?" — krótkie wyjaśnienie dla oglądającego."""
        with st.expander("Jak to działa?"):
            st.markdown(text)

    @staticmethod
    def months_in_order(data):
        """Wykresy sortują etykiety alfabetycznie — numer przed nazwą miesiąca trzyma kolejność."""
        data = data.copy()
        data.index = [f"{i:02d} {name}" for i, name in enumerate(data.index, start=1)]
        return data


class ProgressBar:
    """
    Pasek postępu Streamlit, który można przekazać jako `progress` do klas analizy.
    Te klasy wołają progress(zrobione, wszystkie, komunikat) — w konsoli to print,
    a tutaj przesunięcie paska.
    """

    def __init__(self, label: str):
        self._bar = st.progress(0.0, text=label)

    def __call__(self, done: int, total: int, message: str) -> None:
        self._bar.progress(min(1.0, done / total) if total else 1.0, text=message.strip())

    def finish(self, message: str) -> None:
        self._bar.progress(1.0, text=message)

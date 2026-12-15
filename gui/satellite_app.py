"""Główna klasa aplikacji: ustawia stronę, panel boczny i zakładki."""
import streamlit as st

from exceptions import SatelliteProjectError

from gui.index_legend import IndexLegend
from gui.project import SatelliteProject
from gui.tabs.changes_tab import ChangesTab
from gui.tabs.data_tab import DataTab
from gui.tabs.scene_browser_tab import SceneBrowserTab
from gui.tabs.tab import show_error
from gui.tabs.trend_tab import TrendTab
from model.area_of_interest import AreaOfInterest

AREAS = {"Rzeszów": AreaOfInterest.rzeszow, "Zalew Rzeszowski": AreaOfInterest.zalew_rzeszowski}
TABS = [DataTab, SceneBrowserTab, TrendTab, ChangesTab]


class SatelliteApp:
    def run(self) -> None:
        st.set_page_config(page_title="Satelita Rzeszów", layout="wide")
        st.title("Analiza zdjęć satelitarnych Sentinel-2")

        project = SatelliteProject(self._sidebar())
        tabs = [tab_class(project) for tab_class in TABS]
        for tab, container in zip(tabs, st.tabs([tab.title for tab in tabs])):
            with container:
                self._render_safely(tab)

    @staticmethod
    def _render_safely(tab) -> None:
        """
        Jedno miejsce obsługi błędów całej aplikacji: przewidziany błąd projektu
        (SatelliteProjectError i jego podklasy) pokazujemy jako czytelny komunikat,
        a pozostałe zakładki działają dalej. Nieprzewidziane błędy (błąd w kodzie)
        nie są ukrywane.
        """
        try:
            tab.render()
        except SatelliteProjectError as error:
            show_error(error)

    @staticmethod
    def _sidebar() -> AreaOfInterest:
        with st.sidebar:
            st.header("Ustawienia")
            area = AREAS[st.selectbox("Obszar", list(AREAS))]()
            st.caption(f"bbox: {area.bbox}")
            st.markdown(
                "**Źródło danych:** Earth Search (archiwum Sentinel-2 na AWS), standard STAC\n\n"
                "**Okres:** od 1.04.2018 do dziś\n\n"
                "**Użyteczne zdjęcie:** chmury ≤ 20% obszaru\n\n"
                "**Do analizy zieleni:** widoczne ≥ 70% (bez chmur i śniegu)")
            st.divider()
            IndexLegend.sidebar_glossary()
            st.divider()
            st.markdown(
                "**Jak zbudowana jest aplikacja**\n\n"
                "Zakładka (`gui/tabs`) → `SatelliteProject` → klasy projektu "
                "(pobieranie, baza, analiza). Te same klasy obsługują wersję konsolową `main.py`.")
        return area

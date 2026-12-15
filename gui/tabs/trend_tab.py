"""Zakładka "Zmiany w czasie": wskaźnik (NDVI/NDBI/NDWI) dla wszystkich zdjęć + wykresy."""
import streamlit as st

from gui.index_legend import IndexLegend
from gui.tabs.tab import ProgressBar, Tab
from indices.factory import AVAILABLE_INDICES, create_index


class TrendTab(Tab):
    title = "Zmiany w czasie"

    def render(self) -> None:
        index_name = st.radio("Wskaźnik", list(AVAILABLE_INDICES), horizontal=True,
                              format_func=str.upper, key="trend_index")
        index = create_index(index_name)
        with st.expander(f"Co to jest {index.name}?"):
            IndexLegend.card(index)

        if st.button(f"Przelicz {index.name} dla nowych zdjęć", type="primary"):
            bar = ProgressBar("Liczę wskaźnik…")
            done = self.run_safely(self.project.compute_index, index_name, progress=bar)
            if done is not None:
                bar.finish(f"Gotowe — policzono {done} zdjęć")

        series = self.project.index_series(index_name)
        if series.scenes.empty:
            st.info(f"Brak wyników {index.name} — kliknij „Przelicz”.")
            return

        profile = series.monthly_profile
        c1, c2, c3 = st.columns(3)
        c1.metric("Dni w analizie", len(series.scenes),
                  help="Jeden punkt na dzień — gdy przeleciały dwa satelity, liczy się lepsze zdjęcie.")
        best = profile["median"].dropna()
        c2.metric("Najwyżej (mediana)", f"{best.idxmax()}: {best.max():.3f}")
        c3.metric("Najniżej (mediana)", f"{best.idxmin()}: {best.min():.3f}")

        for chart in self.project.index_charts(series):
            st.image(str(chart))

        with st.expander("Dane w tabeli"):
            st.dataframe(series.scenes)
            st.download_button("Pobierz CSV", series.scenes.to_csv(index=False).encode("utf-8"),
                               file_name=f"{index.name.lower()}_{self.project.area.slug}.csv")

        self.explain(
            f"**Przelicz** bierze z bazy wszystkie użyteczne zdjęcia bez wyniku, dla każdego pobiera "
            f"2 kanały + maskę chmur w rozdzielczości 20 m, liczy {index.name} dla każdego piksela "
            f"i zapisuje w bazie jedną liczbę — średnią z widocznych pikseli. "
            f"Zdjęcia, na których widać mniej niż 70% miasta, są pomijane. "
            f"Klasy: `IndexTimeSeriesAnalyzer`, `{index.name}`, `SceneRepository` (tabela `index_results`).")

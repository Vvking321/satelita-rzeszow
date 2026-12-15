"""Zakładka "Przeglądarka zdjęć": wybór dnia, pobranie wycinka, zdjęcie + mapa wskaźnika."""
import streamlit as st

from gui.index_legend import IndexLegend
from gui.tabs.tab import Tab
from indices.factory import AVAILABLE_INDICES, create_index


class SceneBrowserTab(Tab):
    title = "Przeglądarka zdjęć"

    def render(self) -> None:
        scenes = self.project.usable_scenes()
        if not scenes:
            st.info("Brak użytecznych zdjęć w bazie — zacznij od zakładki „Dane”.")
            return

        labels = {self._label(scene): scene for scene in scenes}
        scene = labels[st.selectbox(f"Wybierz dzień ({len(scenes)} użytecznych zdjęć, od najnowszego)",
                                    list(labels))]

        if not self.project.is_downloaded(scene):
            st.caption("To zdjęcie nie jest jeszcze pobrane (ok. 5–20 MB, kilkanaście sekund).")
            if not st.button("Pobierz i przeanalizuj to zdjęcie", type="primary"):
                return

        with st.spinner("Pobieram wycinek Rzeszowa…"):
            raster = self.run_safely(self.project.load_scene, scene)
        if raster is None:
            return

        if raster.offset_correction:
            st.info(f"Metadane tego zdjęcia miały błędną poprawkę ESA — program wykrył to po danych "
                    f"i zastosował korektę {raster.offset_correction:+.1f} (klasa `ReflectanceCheck`).")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Widoczne do analizy", f"{raster.clear_percent:.1f}%")
        c2.metric("Chmury i cienie", f"{raster.cloud_percent:.1f}%")
        c3.metric("Śnieg", f"{raster.snow_percent:.1f}%")
        c4.metric("Brak danych", f"{raster.no_data_percent:.1f}%")
        if raster.clear_percent < self.project.min_valid_percent:
            st.warning(f"Widać tylko {raster.clear_percent:.0f}% obszaru (np. przez śnieg) — to zdjęcie "
                       f"jest pomijane w analizie zieleni w czasie (wymagane ≥ "
                       f"{self.project.min_valid_percent:.0f}%).")

        c5, c6, _, _ = st.columns(4)
        for column, name in ((c5, "ndvi"), (c6, "ndbi")):
            value = self.project.index_mean(raster, name)
            column.metric(f"Średni {name.upper()} (widoczne piksele)",
                          f"{value:.3f}" if value is not None else "—")

        index_name = st.radio("Mapa wskaźnika", list(AVAILABLE_INDICES), horizontal=True,
                              format_func=str.upper)
        left, middle, right = st.columns([4, 4, 3])
        left.image(self.project.true_color(raster), caption=f"Kolory naturalne, {scene.date}")
        middle.image(str(self.project.index_map_image(raster, index_name)))
        with right:
            IndexLegend.card(create_index(index_name))

        with st.expander("Maska chmur (SCL)"):
            st.image(str(self.project.cloud_mask_image(raster)))

        with st.expander("Opcje"):
            st.caption("Usuwa ten wycinek z dysku — przy następnym wyborze zostanie pobrany ponownie.")
            if st.button("Usuń pobrany wycinek z dysku"):
                self.project.forget_scene(scene)
                st.rerun()

        self.explain(
            "Program pobiera **tylko wycinek Rzeszowa** (ok. 1,5% kafla 110 × 110 km) i tylko potrzebne "
            "kanały — pliki są w formacie Cloud-Optimized GeoTIFF, więc da się czytać sam fragment. "
            "Pobrany wycinek zostaje na dysku (`data/cache`). Klasa: `SceneLoader`.\n\n"
            "**NDVI** = (podczerwień − czerwony) / (podczerwień + czerwony): im bliżej 1, tym więcej roślin. "
            "**NDBI** pokazuje zabudowę, **NDWI** wodę. Szare piksele są niewidoczne (chmury, śnieg, brak danych).\n\n"
            "**Chmury a śnieg:** lista dni i zakładka „Dane” oceniają zdjęcie po chmurach. Śnieg liczony jest "
            "osobno — zakrywa roślinność, więc zdjęcia, na których widać mniej niż 70% obszaru, "
            "nie trafiają do analizy zieleni w czasie. "
            "Klasy: `NDVI`, `NDBI`, `NDWI` (dziedziczą po `SpectralIndex`).")

    def _label(self, scene) -> str:
        hidden = scene.local_cloud_cover if scene.local_cloud_cover is not None else scene.cloud_cover
        mark = "  ✓ pobrane" if self.project.is_downloaded(scene) else ""
        return f"{scene.date} — {scene.platform}, chmury {hidden:.0f}%{mark}"

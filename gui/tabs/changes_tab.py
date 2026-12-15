"""Zakładka "Zmiany": obraz lata w dwóch latach, suwak przed/po i mapa nowej zabudowy."""
import streamlit as st

import config
from gui.before_after_slider import BeforeAfterSlider
from gui.tabs.tab import ProgressBar, Tab


def _ha(value: float) -> str:
    return f"{value:,.0f} ha".replace(",", " ")


class ChangesTab(Tab):
    title = "Zmiany zabudowy"

    def render(self) -> None:
        counts = self.project.summer_scene_counts()
        if len(counts) < 2:
            st.info("Potrzebne są użyteczne zdjęcia z co najmniej dwóch lat — zacznij od zakładki „Dane”.")
            return

        years = list(counts)
        c1, c2, c3 = st.columns(3)
        label = lambda year: f"{year} ({counts[year]} zdjęć z lata)"
        before = c1.selectbox("Rok „przed”", years, index=0, format_func=label)
        after = c2.selectbox("Rok „po”", years, index=len(years) - 1, format_func=label)
        threshold = c3.slider("Próg zabudowy (maks. NDVI w sezonie)", 0.30, 0.60, config.BUILT_UP_MAX_NDVI, 0.01,
                              help="Piksel jest zabudową, jeśli przez całe lato jego NDVI nie przekroczył progu.")
        if before >= after:
            st.warning("Rok „przed” musi być wcześniejszy niż rok „po”.")
            return

        missing = [year for year in (before, after) if not self.project.composite_exists(year)]
        if missing:
            st.caption("Obraz lata składa się z kilkunastu zdjęć z maja–września; pierwsze zbudowanie "
                       "pobiera je z internetu (kilka minut), potem jest zapisany na dysku.")
            if not st.button(f"Zbuduj obraz lata {' i '.join(map(str, missing))} i porównaj", type="primary"):
                self._explain()
                return
            for year in missing:
                bar = ProgressBar(f"Lato {year}: pobieram zdjęcia…")
                if self.run_safely(self.project.build_composite, year, progress=bar) is None:
                    return
                bar.finish(f"Lato {year}: gotowe")

        result = self.project.compare(before, after, threshold)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric(f"Zabudowa {before}", _ha(result.built_before_ha))
        m2.metric(f"Zabudowa {after}", _ha(result.built_after_ha), f"{result.net_change_percent:+.1f}%")
        m3.metric("Nowa zabudowa", _ha(result.new_ha))
        m4.metric("Oceniony obszar", f"{result.known_percent:.0f}%",
                  help="Piksele widoczne co najmniej 3 razy w obu latach.")

        before_img, after_img, change_map = self.project.change_images(result)
        left, right = st.columns([3, 2])
        with left:
            st.markdown(f"**Przesuń suwak: lato {before} ↔ lato {after}**")
            BeforeAfterSlider.render(before_img, after_img, f"lato {before}", f"lato {after}",
                                     result.after.max_ndvi.shape)
        with right:
            st.markdown("**Mapa zmian**")
            st.image(str(change_map))

        with st.expander("Z jakich zdjęć powstały obrazy lata"):
            for composite in (result.before, result.after):
                st.markdown(f"**{composite.year}:** {len(composite.scene_ids)} zdjęć — "
                            + ", ".join(sorted(sid.split('_')[2] for sid in composite.scene_ids)))
        self._explain()

    def _explain(self) -> None:
        self.explain(
            "1. **Obraz lata:** dla każdego roku program bierze do 12 najmniej zachmurzonych zdjęć z maja–września "
            "i dla każdego piksela zapamiętuje **najwyższy NDVI z całego sezonu**. Klasa: `SeasonCompositeBuilder`.\n"
            "2. **Zabudowa** to piksel, który ani razu się nie zazielenił (maks. NDVI < próg) i nie jest wodą. "
            "Dzięki temu pole po żniwach nie wygląda jak beton — w czerwcu było zielone. Klasa: `BuiltUpClassifier`.\n"
            "3. **Nowa zabudowa** = zabudowa w roku „po”, której nie było w roku „przed”. Pojedyncze, odosobnione "
            "piksele są odrzucane jako szum. Klasa: `ChangeDetector`.\n"
            "4. Piksel ma 20 × 20 m = 0,04 ha. Wyniki to szacunek — mieszane piksele (dom z ogrodem) "
            "mogą nie zostać uznane za zabudowę; próg można zmienić suwakiem.")

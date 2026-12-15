"""
Legenda wskaźników w aplikacji. Treść (nazwa, wzór, jak czytać wartości) pochodzi
z klas NDVI / NDBI / NDWI — tutaj jest tylko sposób jej wyświetlenia.
"""
import streamlit as st

from indices.factory import AVAILABLE_INDICES, create_index
from indices.spectral_index import SpectralIndex
from presentation.scene_image_exporter import INDEX_RAMPS


class IndexLegend:
    @staticmethod
    def card(index: SpectralIndex) -> None:
        """Karta jednego wskaźnika: nazwa, wzór, pasek kolorów jak na mapie i znaczenie wartości."""
        colors = ", ".join(INDEX_RAMPS[index.name])
        with st.container(border=True):
            st.markdown(f"**{index.name}** — {index.description}")
            st.caption(f"{index.full_name}  ·  wzór: {index.formula}")
            st.markdown(
                f'<div style="height:12px;border-radius:6px;background:linear-gradient(90deg,{colors});"></div>'
                '<div style="display:flex;justify-content:space-between;font-size:0.8em;opacity:0.7;">'
                "<span>mniej</span><span>więcej</span></div>",
                unsafe_allow_html=True)
            st.markdown("\n".join(f"- **{values}** — {meaning}" for values, meaning in index.value_guide))
            st.caption("Szare piksele na mapie: chmury, śnieg albo brak danych.")

    @staticmethod
    def sidebar_glossary() -> None:
        """Krótki słowniczek wszystkich wskaźników — w panelu bocznym, widoczny zawsze."""
        st.markdown("**Wskaźniki**")
        for name in AVAILABLE_INDICES:
            index = create_index(name)
            st.markdown(f"**{index.name}** — {index.description}  \n"
                        f"<small>{index.formula}</small>", unsafe_allow_html=True)
        st.caption("Każdy wskaźnik to wzór liczony dla każdego piksela; wynik od −1 do 1.")

"""Zapis wycinka sceny jako obrazka: kolory naturalne i maska chmur obok siebie."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, ListedColormap
from matplotlib.patches import Patch

from indices.spectral_index import SpectralIndex
from model.scene_raster import SceneRaster

_TEXT = "#191919"
_TEXT_SECONDARY = "#666666"

# Kolory do mapy maski: widoczne / chmury i cienie / śnieg / brak danych
_MASK_COLORS = ["#e9e9e9", "#257de0", "#7fd1c8", "#3a3a3a"]
_MASK_LABELS = ["widoczne", "chmury i cienie", "śnieg", "brak danych"]

# Skale jednobarwne (od jasnego = mało, do ciemnego = dużo) dla każdego wskaźnika.
INDEX_RAMPS = {
    "NDVI": ["#f4f1e6", "#d9e8c4", "#aed493", "#7cbb63", "#4c9b3d", "#25782a", "#0b5419"],
    "NDBI": ["#fbeee6", "#f7cfb5", "#f0a77f", "#e47d4e", "#c85a2b", "#9c3f17", "#6e2a0d"],
    "NDWI": ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"],
}
_HIDDEN_COLOR = "#bdbdbd"


class SceneImageExporter:
    """Zamienia tablice numpy na obrazy, które można pokazać na prezentacji."""

    def __init__(self, output_dir: Path):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def true_color(raster: SceneRaster) -> np.ndarray:
        """
        Kolory naturalne (RGB) z kanałów red, green, blue.

        Odbicie powierzchni rzadko przekracza 0.3, więc obraz jest rozjaśniany
        (rozciągnięcie do 2. i 98. percentyla), a potem lekko korygowany gammą.
        """
        rgb = np.dstack([raster.band("red"), raster.band("green"), raster.band("blue")])
        valid = np.isfinite(rgb).all(axis=2)
        if not valid.any():
            return np.zeros(rgb.shape, dtype=np.float32)
        low, high = np.percentile(rgb[valid], (2, 98))
        stretched = np.clip((rgb - low) / (high - low), 0, 1) ** 0.85
        stretched[~valid] = 0
        return stretched

    @staticmethod
    def mask_classes(raster: SceneRaster) -> np.ndarray:
        classes = np.zeros(raster.shape, dtype=np.uint8)
        classes[raster.cloud_mask] = 1
        classes[raster.snow_mask] = 2
        classes[raster.no_data_mask] = 3
        return classes

    def save_true_color(self, raster: SceneRaster, name: str | None = None) -> Path:
        path = self._output_dir / (name or f"zdjecie_{raster.date}.png")
        plt.imsave(path, self.true_color(raster))
        return path

    def save_index_map(self, raster: SceneRaster, index: SpectralIndex, area_name: str) -> Path:
        """Mapa wartości wskaźnika; piksele niewidoczne (chmury, śnieg, brak danych) na szaro."""
        values = index.compute(raster)
        finite = values[np.isfinite(values)]
        low, high = np.percentile(finite, (2, 98)) if finite.size else (-1, 1)

        cmap = LinearSegmentedColormap.from_list(index.name, INDEX_RAMPS.get(index.name, INDEX_RAMPS["NDWI"]))
        cmap.set_bad(_HIDDEN_COLOR)

        fig, ax = plt.subplots(figsize=(8.5, 8.2))
        image = ax.imshow(np.ma.masked_invalid(values), cmap=cmap, vmin=low, vmax=high, interpolation="nearest")
        bar = fig.colorbar(image, ax=ax, fraction=0.035, pad=0.02)
        bar.outline.set_visible(False)
        bar.ax.tick_params(colors=_TEXT_SECONDARY, length=0)
        bar.set_label(f"{index.name} — {index.description}", color=_TEXT_SECONDARY)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_title(f"{area_name}, {raster.date}: {index.name} = {index.formula}\n"
                     f"średnia {np.nanmean(values):.3f}; szare = niewidoczne (chmury, śnieg, brak danych)",
                     loc="left", color=_TEXT, fontsize=11)
        fig.tight_layout()
        path = self._output_dir / f"mapa_{index.name.lower()}_{raster.date}.png"
        fig.savefig(path, dpi=130)
        plt.close(fig)
        return path

    def save_with_cloud_mask(self, raster: SceneRaster, area_name: str) -> Path:
        """Dwa panele: zdjęcie i maska chmur — dobry slajd do wyjaśnienia, czym jest SCL."""
        fig, (left, right) = plt.subplots(1, 2, figsize=(13, 6.6))
        left.imshow(self.true_color(raster))
        left.set_title("kolory naturalne (B04, B03, B02)", color=_TEXT_SECONDARY, fontsize=10, loc="left")

        right.imshow(self.mask_classes(raster), cmap=ListedColormap(_MASK_COLORS), vmin=0, vmax=3,
                     interpolation="nearest")
        right.set_title(f"maska SCL — niewidoczne {raster.hidden_percent:.1f}% obszaru",
                        color=_TEXT_SECONDARY, fontsize=10, loc="left")
        right.legend(handles=[Patch(color=c, label=l) for c, l in zip(_MASK_COLORS, _MASK_LABELS)],
                     loc="lower right", fontsize=9, frameon=True, framealpha=0.9)

        for ax in (left, right):
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_visible(False)

        fig.suptitle(f"{area_name}, {raster.date} — {raster.scene_id}", x=0.01, ha="left",
                     color=_TEXT, fontsize=12)
        fig.tight_layout(rect=(0, 0, 1, 0.95))
        path = self._output_dir / f"zdjecie_{raster.date}_maska.png"
        fig.savefig(path, dpi=130)
        plt.close(fig)
        return path

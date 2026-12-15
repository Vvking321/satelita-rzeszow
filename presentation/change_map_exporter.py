"""Obrazy do analizy zmian: kolory naturalne sezonu (do suwaka przed/po) i mapa zmian zabudowy."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

from analysis.change_detector import ChangeResult
from analysis.season_composite import SeasonComposite

_TEXT = "#191919"
_TEXT_SECONDARY = "#666666"
EXISTING_COLOR = "#4a4a4a"   # zabudowa w obu latach
NEW_COLOR = "#e8590c"        # nowa zabudowa
REMOVED_COLOR = "#257de0"    # zabudowa, która zniknęła
UNKNOWN_COLOR = "#d9d9d9"    # za mało obserwacji


def _hex_to_rgb(color: str) -> np.ndarray:
    return np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255


class ChangeMapExporter:
    def __init__(self, output_dir: Path):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def season_rgb(composite: SeasonComposite) -> np.ndarray:
        """
        Kolory naturalne sezonu. Oba lata rozjaśniamy TAK SAMO (stała skala 0–0,25),
        żeby różnice na suwaku wynikały z terenu, a nie z obróbki obrazu.
        """
        rgb = np.clip(composite.rgb / 0.25, 0, 1) ** 0.8
        rgb[~np.isfinite(rgb).all(axis=2)] = 0.15
        return rgb

    def save_season_rgb(self, composite: SeasonComposite, area_slug: str) -> Path:
        path = self._output_dir / f"sezon_{area_slug}_{composite.year}.png"
        plt.imsave(path, self.season_rgb(composite))
        return path

    def change_image(self, result: ChangeResult) -> np.ndarray:
        """Wyblakłe tło (rok "po") + kolory: szara zabudowa, pomarańczowa nowa, niebieska zniknięta."""
        gray = self.season_rgb(result.after).mean(axis=2, keepdims=True)
        image = np.repeat(0.72 + 0.28 * gray, 3, axis=2)
        image[~result.known] = _hex_to_rgb(UNKNOWN_COLOR)
        image[result.known & result.built_before & result.built_after] = _hex_to_rgb(EXISTING_COLOR)
        image[result.new_built] = _hex_to_rgb(NEW_COLOR)
        image[result.removed_built] = _hex_to_rgb(REMOVED_COLOR)
        return image

    def save_change_map(self, result: ChangeResult, area_name: str, area_slug: str) -> Path:
        years = f"{result.before.year} → {result.after.year}"
        fig, ax = plt.subplots(figsize=(9, 9))
        ax.imshow(self.change_image(result), interpolation="nearest")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.legend(handles=[
            Patch(color=NEW_COLOR, label=f"nowa zabudowa: {result.new_ha:,.0f} ha".replace(",", " ")),
            Patch(color=EXISTING_COLOR, label="zabudowa w obu latach"),
            Patch(color=REMOVED_COLOR, label=f"zniknęła: {result.removed_ha:,.0f} ha".replace(",", " ")),
            Patch(color=UNKNOWN_COLOR, label="za mało obserwacji"),
        ], loc="lower right", fontsize=9, framealpha=0.92)
        ax.set_title(f"{area_name}: zmiany zabudowy {years}\n"
                     f"zabudowa = maks. NDVI w sezonie < {result.threshold:.2f} (nie zazieleniła się ani razu)",
                     loc="left", color=_TEXT, fontsize=11)
        fig.tight_layout()
        path = self._output_dir / f"zmiany_{area_slug}_{result.before.year}_{result.after.year}.png"
        fig.savefig(path, dpi=130)
        plt.close(fig)
        return path

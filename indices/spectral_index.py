"""
Klasa bazowa wskaźników spektralnych (NDVI, NDBI, NDWI).

Wszystkie trzy to tzw. znormalizowana różnica dwóch kanałów:

        (A - B) / (A + B)

Wynik zawsze mieści się w przedziale od -1 do 1. Różnią się tylko tym,
KTÓRE kanały porównujemy — dlatego podklasy podają jedynie dwa kanały i opis.
To klasyczny przykład polimorfizmu: reszta programu woła index.compute(raster)
i nie musi wiedzieć, czy to NDVI, czy NDBI.
"""
from abc import ABC, abstractmethod

import numpy as np

from model.scene_raster import SceneRaster


class SpectralIndex(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Krótka nazwa, np. 'NDVI' — zapisywana w bazie i na wykresach."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Co mierzy wskaźnik — jednym zdaniem, do wykresów i raportu."""

    @property
    @abstractmethod
    def full_name(self) -> str:
        """Pełna nazwa (angielska) i jej polskie znaczenie — do legendy w aplikacji."""

    @property
    @abstractmethod
    def value_guide(self) -> list[tuple[str, str]]:
        """Jak czytać wartości: lista (zakres, co oznacza), od najniższych do najwyższych."""

    @property
    @abstractmethod
    def band_a(self) -> str:
        """Kanał w liczniku ze znakiem plus."""

    @property
    @abstractmethod
    def band_b(self) -> str:
        """Kanał odejmowany."""

    @property
    def required_bands(self) -> tuple[str, str]:
        return (self.band_a, self.band_b)

    @property
    def formula(self) -> str:
        return f"({self.band_a} − {self.band_b}) / ({self.band_a} + {self.band_b})"

    def compute(self, raster: SceneRaster) -> np.ndarray:
        """
        Wartość wskaźnika dla każdego piksela. Piksele niewidoczne (chmury, cienie,
        śnieg, brak danych) dostają NaN, żeby nie zaburzały średnich.
        """
        a = raster.band(self.band_a)
        b = raster.band(self.band_b)
        with np.errstate(divide="ignore", invalid="ignore"):
            values = (a - b) / (a + b)
        values[~raster.clear_mask] = np.nan
        values[~np.isfinite(values)] = np.nan
        return np.clip(values, -1, 1)

    def __str__(self) -> str:
        return f"{self.name} = {self.formula}"

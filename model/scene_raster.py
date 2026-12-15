"""Piksele jednej sceny, przycięte do naszego obszaru."""
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from exceptions import MissingBandError

# Klasy z mapy SCL (Scene Classification Layer), którą ESA dołącza do każdego zdjęcia L2A.
SCL_NO_DATA = 0
SCL_DEFECTIVE = 1
SCL_CLOUD_SHADOW = 3
SCL_VEGETATION = 4
SCL_NOT_VEGETATED = 5
SCL_WATER = 6
SCL_CLOUD_MEDIUM = 8
SCL_CLOUD_HIGH = 9
SCL_CIRRUS = 10
SCL_SNOW = 11

# Kanały widzialne — w nich najciemniejsze piksele (woda, cienie) mają odbicie bliskie zeru,
# więc nadają się do kontroli poprawki ESA. W podczerwieni (nir, swir16) tak nie jest.
VISIBLE_BANDS = ("red", "green", "blue")

CLOUD_CLASSES = (SCL_CLOUD_SHADOW, SCL_CLOUD_MEDIUM, SCL_CLOUD_HIGH, SCL_CIRRUS)
NO_DATA_CLASSES = (SCL_NO_DATA, SCL_DEFECTIVE)


@dataclass
class SceneRaster:
    """
    Wycinek zdjęcia dla obszaru: kanały jako tablice numpy + maska klasyfikacji (SCL).

    bands — słownik: nazwa kanału -> tablica float32 ze współczynnikiem odbicia (0–1);
            NaN oznacza brak danych.
    scl   — tablica uint8 z klasą każdego piksela (chmura, woda, roślinność, ...).
    """

    scene_id: str
    date: str
    scl: np.ndarray
    bands: dict[str, np.ndarray] = field(default_factory=dict)
    crs: str = ""
    transform: tuple = ()           # transformacja piksel -> współrzędne (affine, 6 liczb)
    bounds_wgs84: tuple = ()        # (min_lon, min_lat, max_lon, max_lat) — do mapy
    offset_correction: float = 0.0  # korekta poprawki ESA dodana przez ReflectanceCheck (zwykle 0)

    @property
    def shape(self) -> tuple[int, int]:
        return self.scl.shape

    def band(self, name: str) -> np.ndarray:
        if name not in self.bands:
            raise MissingBandError(f"Kanał '{name}' nie został pobrany (dostępne: {', '.join(self.bands)})")
        return self.bands[name]

    # --- Maski ---------------------------------------------------------------
    @property
    def no_data_mask(self) -> np.ndarray:
        return np.isin(self.scl, NO_DATA_CLASSES)

    @property
    def cloud_mask(self) -> np.ndarray:
        """Chmury, cienie chmur i cirrus."""
        return np.isin(self.scl, CLOUD_CLASSES)

    @property
    def snow_mask(self) -> np.ndarray:
        return self.scl == SCL_SNOW

    @property
    def clear_mask(self) -> np.ndarray:
        """Piksele, które widać wyraźnie: są dane, nie ma chmur ani śniegu."""
        return ~(self.no_data_mask | self.cloud_mask | self.snow_mask)

    # --- Statystyki ----------------------------------------------------------
    @property
    def no_data_percent(self) -> float:
        return 100.0 * self.no_data_mask.mean()

    @property
    def cloud_percent(self) -> float:
        """Procent obszaru zasłonięty chmurami (liczony z pikseli, dla których są dane)."""
        valid = ~self.no_data_mask
        return 100.0 * self.cloud_mask[valid].mean() if valid.any() else 100.0

    @property
    def hidden_percent(self) -> float:
        """Procent obszaru, którego NIE widać: chmury + cienie + brak danych."""
        return 100.0 * (self.cloud_mask | self.no_data_mask).mean()

    @property
    def snow_percent(self) -> float:
        return 100.0 * self.snow_mask.mean()

    @property
    def clear_percent(self) -> float:
        """Procent obszaru widoczny do analizy roślinności: bez chmur, śniegu i braku danych."""
        return 100.0 * self.clear_mask.mean()

    @property
    def check_band(self) -> str | None:
        """Pierwszy dostępny kanał widzialny (do kontroli poprawki ESA) albo None."""
        return next((band for band in VISIBLE_BANDS if band in self.bands), None)

    @property
    def negative_reflectance_percent(self) -> float:
        """
        Procent widocznych pikseli kanału kontrolnego (czerwony / zielony / niebieski) z ujemnym
        odbiciem. Odbicie nie może być ujemne, więc duża wartość oznacza, że offset odjęto
        dwa razy (używa tego ReflectanceCheck).
        """
        if self.check_band is None or not self.clear_mask.any():
            return 0.0
        values = self.bands[self.check_band][self.clear_mask]
        return 100.0 * float(np.mean(values[np.isfinite(values)] < 0))

    # --- Zapis / odczyt (cache) ---------------------------------------------
    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        arrays = {f"band_{name}": data for name, data in self.bands.items()}
        np.savez_compressed(
            path, scl=self.scl, scene_id=self.scene_id, date=self.date, crs=self.crs,
            transform=np.array(self.transform), bounds_wgs84=np.array(self.bounds_wgs84),
            offset_correction=self.offset_correction, **arrays,
        )

    @classmethod
    def load(cls, path: Path) -> "SceneRaster":
        with np.load(path) as data:
            bands = {key[5:]: data[key] for key in data.files if key.startswith("band_")}
            return cls(
                scene_id=str(data["scene_id"]), date=str(data["date"]), scl=data["scl"], bands=bands,
                crs=str(data["crs"]), transform=tuple(data["transform"].tolist()),
                bounds_wgs84=tuple(data["bounds_wgs84"].tolist()),
                offset_correction=float(data["offset_correction"]) if "offset_correction" in data.files else 0.0,
            )

"""
Obraz sezonu: jedno "zdjęcie" złożone z wielu zdjęć z jednego lata.

Dlaczego nie jedno zdjęcie? Na pojedynczym zdjęciu pole po żniwach wygląda jak beton,
a część miasta może zasłaniać chmura. Dlatego dla wybranego roku bierzemy kilkanaście
najlepszych zdjęć z maja–września i dla KAŻDEGO PIKSELA liczymy:

  * maksymalny NDVI z sezonu — pole w którymś momencie się zazieleni (wysoki maks.),
    a dach, parking czy droga nie zazieleni się nigdy (niski maks.),
  * medianę NDWI — żeby odróżnić wodę,
  * medianę kolorów (RGB) — ładny obraz bez chmur do porównania "przed/po",
  * liczbę obserwacji — ile razy piksel był widoczny (bez chmur i śniegu).

Wynik zapisujemy w data/composites/<obszar>/<rok>.npz, więc liczy się tylko raz.
"""
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from acquisition.scene_loader import SceneLoader
from exceptions import NoScenesError, SatelliteProjectError
from database.scene_repository import SceneRepository
from indices.ndvi import NDVI
from indices.ndwi import NDWI
from model.area_of_interest import AreaOfInterest
from model.progress import ProgressCallback, print_progress


@dataclass
class SeasonComposite:
    year: int
    max_ndvi: np.ndarray          # najwyższy NDVI piksela w sezonie
    median_ndwi: np.ndarray       # typowy NDWI piksela w sezonie
    rgb: np.ndarray               # mediana kolorów (wys. x szer. x 3), odbicie 0–1
    observations: np.ndarray      # ile razy piksel był widoczny
    transform: tuple = ()
    bounds_wgs84: tuple = ()
    scene_ids: list = field(default_factory=list)

    @property
    def pixel_area_ha(self) -> float:
        """Powierzchnia jednego piksela w hektarach (20 m x 20 m = 0,04 ha)."""
        return abs(self.transform[0] * self.transform[4]) / 10_000

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, year=self.year, max_ndvi=self.max_ndvi, median_ndwi=self.median_ndwi,
                            rgb=self.rgb, observations=self.observations, transform=np.array(self.transform),
                            bounds_wgs84=np.array(self.bounds_wgs84), scene_ids=np.array(self.scene_ids))

    @classmethod
    def load(cls, path: Path) -> "SeasonComposite":
        with np.load(path) as d:
            return cls(year=int(d["year"]), max_ndvi=d["max_ndvi"], median_ndwi=d["median_ndwi"], rgb=d["rgb"],
                       observations=d["observations"], transform=tuple(d["transform"].tolist()),
                       bounds_wgs84=tuple(d["bounds_wgs84"].tolist()), scene_ids=d["scene_ids"].tolist())


class SeasonCompositeBuilder:
    BANDS = ("blue", "green", "red", "nir")
    MONTHS = (5, 9)            # maj–wrzesień
    MAX_SCENES = 12            # tyle najmniej zachmurzonych zdjęć z sezonu bierzemy

    def __init__(self, loader: SceneLoader, repository: SceneRepository, composites_dir: Path):
        self._loader = loader
        self._repository = repository
        self._dir = Path(composites_dir)

    def path(self, area: AreaOfInterest, year: int) -> Path:
        return self._dir / area.slug / f"{year}.npz"

    def exists(self, area: AreaOfInterest, year: int) -> bool:
        return self.path(area, year).exists()

    def build(self, area: AreaOfInterest, source_name: str, year: int, max_cloud: float,
              force: bool = False, progress: ProgressCallback = print_progress) -> SeasonComposite:
        path = self.path(area, year)
        if path.exists() and not force:
            return SeasonComposite.load(path)

        scenes = [s for s in self._repository.get_scenes(area, source_name, max_cloud)
                  if s.acquired.year == year and self.MONTHS[0] <= s.acquired.month <= self.MONTHS[1]]
        scenes = sorted(scenes, key=lambda s: s.local_cloud_cover if s.local_cloud_cover is not None
                        else s.cloud_cover)[:self.MAX_SCENES]
        if not scenes:
            raise NoScenesError(f"Brak użytecznych zdjęć z maja–września {year} r. "
                             f"(najpierw pobierz listę zdjęć i sprawdź chmury).")

        ndvi, ndwi, rgb, used, raster = [], [], [], [], None
        for number, scene in enumerate(sorted(scenes, key=lambda s: s.date), start=1):
            try:
                raster = self._loader.load(scene, area, bands=self.BANDS, resolution_m=20, use_cache=False)
            except SatelliteProjectError as error:  # błąd jednego zdjęcia nie przerywa całości
                progress(number, len(scenes), f"  [{number}/{len(scenes)}] {scene.date}  BŁĄD: {error}")
                continue
            hidden = ~raster.clear_mask
            colors = np.dstack([raster.band("red"), raster.band("green"), raster.band("blue")])
            colors[hidden] = np.nan
            ndvi.append(NDVI().compute(raster))
            ndwi.append(NDWI().compute(raster))
            rgb.append(colors)
            used.append(scene.scene_id)
            note = f", korekta offsetu {raster.offset_correction:+.1f}" if raster.offset_correction else ""
            progress(number, len(scenes), f"  [{number}/{len(scenes)}] {scene.date}: "
                                          f"widoczne {raster.clear_percent:.0f}% obszaru{note}")

        if not used:
            raise NoScenesError(f"Nie udało się pobrać żadnego zdjęcia z lata {year} r. "
                                f"(sprawdź połączenie z internetem).")

        with warnings.catch_warnings():  # piksel zawsze zasłonięty -> NaN, to zamierzone
            warnings.simplefilter("ignore", RuntimeWarning)
            composite = SeasonComposite(
                year=year,
                max_ndvi=np.nanmax(np.stack(ndvi), axis=0).astype(np.float32),
                median_ndwi=np.nanmedian(np.stack(ndwi), axis=0).astype(np.float32),
                rgb=np.nanmedian(np.stack(rgb), axis=0).astype(np.float32),
                observations=np.isfinite(np.stack(ndvi)).sum(axis=0).astype(np.uint8),
                transform=raster.transform, bounds_wgs84=raster.bounds_wgs84, scene_ids=used,
            )
        composite.save(path)
        return composite

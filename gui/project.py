"""
SatelliteProject — jedno miejsce, przez które aplikacja korzysta z całego projektu.

Aplikacja (zakładki w gui/tabs) nie zna szczegółów: nie pisze SQL-a, nie wie,
jak się pobiera wycinek. Woła tylko proste metody tej klasy, np.
project.download_scene_list() albo project.load_scene(scene).
Tutaj te metody wywołują istniejące klasy — dokładnie te same, których używa
wersja konsolowa (main.py). To wzorzec projektowy "fasada".
"""
from datetime import date
from pathlib import Path

import numpy as np

import config
from acquisition.availability_checker import AvailabilityChecker, AvailabilitySummary
from acquisition.local_cloud_estimator import CloudCheckStatus, EstimationResult, LocalCloudEstimator
from acquisition.scene_loader import SceneLoader
from analysis.change_detector import BuiltUpClassifier, ChangeDetector, ChangeResult
from analysis.index_time_series import IndexSeries, IndexTimeSeriesAnalyzer
from analysis.season_composite import SeasonComposite, SeasonCompositeBuilder
from data_sources.data_source import DataSource
from data_sources.earth_search_source import EarthSearchSource
from database.scene_repository import SceneRepository
from indices.factory import create_index
from model.area_of_interest import AreaOfInterest
from model.progress import ProgressCallback, print_progress
from model.scene import Scene
from model.scene_raster import SceneRaster
from presentation.change_map_exporter import ChangeMapExporter
from presentation.index_report import IndexReport
from presentation.scene_image_exporter import SceneImageExporter


class SatelliteProject:
    def __init__(self, area: AreaOfInterest, source: DataSource | None = None,
                 db_path: Path = config.DATABASE_PATH, cache_dir: Path = config.CACHE_DIR,
                 output_dir: Path = config.OUTPUT_DIR, composites_dir: Path = config.COMPOSITES_DIR):
        self.area = area
        self.source = source or EarthSearchSource()
        self.start_date = config.DEFAULT_START_DATE
        self.end_date = date.today().isoformat()
        self.max_cloud = config.MAX_CLOUD_COVER
        self.min_valid_percent = config.MIN_VALID_PERCENT
        self._db_path = db_path
        self._loader = SceneLoader(self.source, cache_dir)
        self._cache_dir = Path(cache_dir)
        self._exporter = SceneImageExporter(output_dir)
        self._output_dir = Path(output_dir)
        self._composites_dir = Path(composites_dir)
        self._change_exporter = ChangeMapExporter(output_dir)

    def _repository(self) -> SceneRepository:
        # Każda akcja otwiera bazę na chwilę i ją zamyka (aplikacja webowa działa w wielu wątkach).
        return SceneRepository(self._db_path)

    # --- Zakładka "Dane" ------------------------------------------------------
    def availability(self) -> AvailabilitySummary:
        with self._repository() as repo:
            checker = AvailabilityChecker(self.source, repo)
            return checker.summarize(self.area, self.start_date, self.end_date, self.max_cloud)

    def download_scene_list(self, progress: ProgressCallback = print_progress) -> int:
        """Przycisk "Pobierz nowe zdjęcia": pyta katalog STAC o listę scen i zapisuje ją w bazie."""
        with self._repository() as repo:
            return AvailabilityChecker(self.source, repo).update(self.area, self.start_date,
                                                                 self.end_date, progress)

    def cloud_check_status(self) -> CloudCheckStatus:
        with self._repository() as repo:
            return CloudCheckStatus(*repo.cloud_check_counts(self.area, self.source.name,
                                                              config.MAX_TILE_CLOUD_TO_CHECK,
                                                              self.start_date, self.end_date))

    def check_clouds(self, progress: ProgressCallback = print_progress) -> EstimationResult:
        """Przycisk "Sprawdź chmury nad miastem": maska SCL dla scen jeszcze niesprawdzonych."""
        with self._repository() as repo:
            estimator = LocalCloudEstimator(self._loader, repo)
            return estimator.run(self.area, self.source.name, self.start_date, self.end_date,
                                 config.MAX_TILE_CLOUD_TO_CHECK, self.max_cloud, progress=progress)

    # --- Zakładka "Przeglądarka zdjęć" ---------------------------------------
    def usable_scenes(self) -> list[Scene]:
        """Sceny z małym zachmurzeniem nad obszarem, od najnowszej."""
        with self._repository() as repo:
            scenes = repo.get_scenes(self.area, self.source.name, self.max_cloud)
        return [s for s in scenes if s.date >= self.start_date]

    def _cache_file(self, scene: Scene) -> Path:
        return self._cache_dir / self.area.slug / f"{scene.scene_id}.npz"

    def is_downloaded(self, scene: Scene) -> bool:
        return self._cache_file(scene).exists()

    def forget_scene(self, scene: Scene) -> None:
        """Usuwa pobrany wycinek z dysku — żeby pokazać pobieranie jeszcze raz."""
        self._cache_file(scene).unlink(missing_ok=True)

    def load_scene(self, scene: Scene) -> SceneRaster:
        """Przycisk "Pobierz i przeanalizuj": wycinek 10 m (drugi raz z dysku)."""
        return self._loader.load(scene, self.area)

    def true_color(self, raster: SceneRaster):
        return self._exporter.true_color(raster)

    def cloud_mask_image(self, raster: SceneRaster) -> Path:
        return self._exporter.save_with_cloud_mask(raster, self.area.name)

    def index_map_image(self, raster: SceneRaster, index_name: str) -> Path:
        return self._exporter.save_index_map(raster, create_index(index_name), self.area.name)

    def index_mean(self, raster: SceneRaster, index_name: str) -> float | None:
        """Średnia wskaźnika z widocznych pikseli (None, gdy nic nie widać)."""
        values = create_index(index_name).compute(raster)
        visible = values[np.isfinite(values)]
        return float(visible.mean()) if visible.size else None

    # --- Zakładka "Zmiany w czasie" -------------------------------------------
    def compute_index(self, index_name: str, progress: ProgressCallback = print_progress) -> int:
        """Przycisk "Przelicz": wskaźnik dla zdjęć, które go jeszcze nie mają."""
        with self._repository() as repo:
            analyzer = IndexTimeSeriesAnalyzer(self._loader, repo)
            return analyzer.update(self.area, self.source.name, create_index(index_name),
                                   self.start_date, self.end_date, self.max_cloud, progress=progress)

    def index_series(self, index_name: str) -> IndexSeries:
        with self._repository() as repo:
            analyzer = IndexTimeSeriesAnalyzer(self._loader, repo)
            return analyzer.series(self.area, self.source.name, create_index(index_name),
                                   self.min_valid_percent, self.start_date, self.end_date)

    def index_charts(self, series: IndexSeries) -> list[Path]:
        """Te same wykresy co w wersji konsolowej (klasa IndexReport)."""
        return IndexReport(series, self._output_dir).save_charts()

    # --- Zakładka "Zmiany" ------------------------------------------------------
    def _composite_builder(self, repo: SceneRepository) -> SeasonCompositeBuilder:
        return SeasonCompositeBuilder(self._loader, repo, self._composites_dir)

    def summer_scene_counts(self) -> dict[int, int]:
        """Ile użytecznych zdjęć z maja–września ma każdy rok (do wyboru lat)."""
        first, last = SeasonCompositeBuilder.MONTHS
        counts: dict[int, int] = {}
        for scene in self.usable_scenes():
            if first <= scene.acquired.month <= last:
                counts[scene.acquired.year] = counts.get(scene.acquired.year, 0) + 1
        return dict(sorted(counts.items()))

    def composite_exists(self, year: int) -> bool:
        return (self._composites_dir / self.area.slug / f"{year}.npz").exists()

    def build_composite(self, year: int, force: bool = False,
                        progress: ProgressCallback = print_progress) -> SeasonComposite:
        """Przycisk "Zbuduj obraz lata": kilkanaście zdjęć z sezonu -> jeden obraz."""
        with self._repository() as repo:
            return self._composite_builder(repo).build(self.area, self.source.name, year, self.max_cloud,
                                                       force=force, progress=progress)

    def compare(self, year_before: int, year_after: int, threshold: float) -> ChangeResult:
        before, after = self.build_composite(year_before), self.build_composite(year_after)
        return ChangeDetector(BuiltUpClassifier(max_ndvi_threshold=threshold)).compare(before, after)

    def change_images(self, result: ChangeResult) -> tuple[Path, Path, Path]:
        """(kolory lata "przed", kolory lata "po", mapa zmian)."""
        e, slug = self._change_exporter, self.area.slug
        return (e.save_season_rgb(result.before, slug), e.save_season_rgb(result.after, slug),
                e.save_change_map(result, self.area.name, slug))

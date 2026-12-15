"""
Dokładne zachmurzenie nad obszarem.

Problem: katalog podaje zachmurzenie całego kafla (~110 x 110 km). Kafel może być
w 60% zachmurzony, a nad Rzeszowem akurat czyste niebo — albo odwrotnie.

Rozwiązanie: dla każdej sceny pobieramy tylko maskę klasyfikacji (SCL, 20 m)
dla wycinka Rzeszowa (kilkadziesiąt KB) i liczymy, jaki procent miasta jest
niewidoczny. Wynik zapisujemy w bazie (kolumna local_cloud_cover), więc każdą
scenę sprawdzamy tylko raz.
"""
import time
from dataclasses import dataclass

from acquisition.scene_loader import SceneLoader
from database.scene_repository import SceneRepository
from exceptions import SatelliteProjectError
from model.area_of_interest import AreaOfInterest
from model.progress import ProgressCallback, print_progress


@dataclass
class CloudCheckStatus:
    """Ile zdjęć ma już policzone chmury nad obszarem, ile czeka, ile pominięto."""
    checked: int
    waiting: int
    skipped: int      # kafel zachmurzony powyżej progu — nie warto sprawdzać


@dataclass
class EstimationResult:
    checked: int = 0
    failed: int = 0
    gained_usable: int = 0   # sceny, które według kafla były złe, a nad miastem są dobre
    lost_usable: int = 0     # odwrotnie: kafel dobry, a nad miastem chmury


class LocalCloudEstimator:
    def __init__(self, loader: SceneLoader, repository: SceneRepository):
        self._loader = loader
        self._repository = repository

    def run(self, area: AreaOfInterest, source_name: str, start_date: str, end_date: str,
            max_tile_cloud: float, max_cloud: float, limit: int | None = None,
            progress: ProgressCallback = print_progress) -> EstimationResult:
        scenes = self._repository.get_scenes_to_check(area, source_name, max_tile_cloud, start_date, end_date)
        if limit:
            scenes = scenes[:limit]
        progress(0, len(scenes), f"Scen do sprawdzenia (kafel ≤ {max_tile_cloud:.0f}% chmur, "
                                 f"jeszcze niesprawdzone): {len(scenes)}")

        result = EstimationResult()
        started = time.time()
        for number, scene in enumerate(scenes, start=1):
            try:
                hidden = self._loader.load_cloud_mask(scene, area).hidden_percent
            except SatelliteProjectError as error:  # błąd jednego zdjęcia nie przerywa całości
                result.failed += 1
                progress(number, len(scenes), f"  [{number}/{len(scenes)}] {scene.date}  BŁĄD: {error}")
                continue

            self._repository.update_local_cloud_cover(scene.scene_id, area, round(hidden, 2))
            result.checked += 1
            usable_by_tile, usable_locally = scene.cloud_cover <= max_cloud, hidden <= max_cloud
            result.gained_usable += usable_locally and not usable_by_tile
            result.lost_usable += usable_by_tile and not usable_locally

            eta = (time.time() - started) / number * (len(scenes) - number)
            progress(number, len(scenes), f"  [{number}/{len(scenes)}] {scene.date} {scene.platform}: "
                     f"kafel {scene.cloud_cover:5.1f}% -> {area.name} {hidden:5.1f}%   (zostało ~{eta / 60:.0f} min)")
        return result

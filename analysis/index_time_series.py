"""
Analiza B: jak zmienia się wskaźnik (np. NDVI) w czasie.

Dla każdej użytecznej sceny pobieramy tylko dwa potrzebne kanały + maskę,
w rozdzielczości 20 m (4 razy mniej danych niż 10 m — do średniej dla miasta
to w zupełności wystarczy), liczymy wskaźnik dla każdego piksela i zapisujemy
w bazie JEDNĄ liczbę: średnią z widocznych pikseli. Samych pikseli nie trzymamy.
"""
import time
from dataclasses import dataclass

import pandas as pd

from acquisition.scene_loader import SceneLoader
from database.scene_repository import SceneRepository
from exceptions import SatelliteProjectError
from indices.spectral_index import SpectralIndex
from model.area_of_interest import AreaOfInterest
from model.progress import ProgressCallback, print_progress

MONTH_NAMES = ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"]
SUMMER_MONTHS = (6, 7, 8)


@dataclass
class IndexSeries:
    """Gotowy szereg czasowy wskaźnika + zestawienia do wykresów."""

    area: AreaOfInterest
    index: SpectralIndex
    scenes: pd.DataFrame        # jeden wiersz = jedna scena: date, value, valid_pixels_pct, …
    min_valid_pct: float

    @property
    def monthly_profile(self) -> pd.DataFrame:
        """Sezonowość: mediana i rozrzut (25.–75. percentyl) wartości w każdym miesiącu."""
        grouped = self.scenes.groupby("month")["value"]
        profile = pd.DataFrame({
            "median": grouped.median(),
            "q25": grouped.quantile(0.25),
            "q75": grouped.quantile(0.75),
            "scenes": grouped.size(),
        }).reindex(range(1, 13))
        profile.index = MONTH_NAMES
        return profile

    @property
    def summer_by_year(self) -> pd.DataFrame:
        """Średnia z miesięcy letnich (VI–VIII) w każdym roku — porównanie lat."""
        summer = self.scenes[self.scenes["month"].isin(SUMMER_MONTHS)]
        return summer.groupby("year")["value"].agg(["mean", "size"]).rename(columns={"size": "scenes"})


class IndexTimeSeriesAnalyzer:
    def __init__(self, loader: SceneLoader, repository: SceneRepository):
        self._loader = loader
        self._repository = repository

    def update(self, area: AreaOfInterest, source_name: str, index: SpectralIndex, start_date: str,
               end_date: str, max_cloud: float, limit: int | None = None,
               progress: ProgressCallback = print_progress) -> int:
        """Liczy wskaźnik dla scen, które jeszcze go nie mają. Zwraca liczbę policzonych scen."""
        scenes = self._repository.get_scenes_without_index(area, source_name, index.name,
                                                           max_cloud, start_date, end_date)
        if limit:
            scenes = scenes[:limit]
        progress(0, len(scenes), f"{index}: scen do policzenia: {len(scenes)}")

        done, started = 0, time.time()
        for number, scene in enumerate(scenes, start=1):
            try:
                raster = self._loader.load(scene, area, bands=index.required_bands,
                                           resolution_m=20, use_cache=False)
            except SatelliteProjectError as error:  # błąd jednego zdjęcia nie przerywa całości
                progress(number, len(scenes), f"  [{number}/{len(scenes)}] {scene.date}  BŁĄD: {error}")
                continue

            values = index.compute(raster)
            valid = ~pd.isna(values)
            valid_pct = 100.0 * valid.mean()
            mean_value = float(values[valid].mean()) if valid.any() else None
            self._repository.save_index_result(scene.scene_id, area, index.name, mean_value, round(valid_pct, 2))
            done += 1

            eta = (time.time() - started) / number * (len(scenes) - number)
            shown = f"{mean_value:.3f}" if mean_value is not None else "  —  "
            if raster.offset_correction:
                shown += f" (korekta offsetu {raster.offset_correction:+.1f})"
            progress(number, len(scenes), f"  [{number}/{len(scenes)}] {scene.date}: {index.name} = {shown}, "
                     f"widoczne {valid_pct:5.1f}%   (zostało ~{eta / 60:.0f} min)")
        return done

    def series(self, area: AreaOfInterest, source_name: str, index: SpectralIndex,
               min_valid_pct: float, start_date: str = "0000", end_date: str = "9999") -> IndexSeries:
        """
        Szereg czasowy z bazy. Odrzucamy sceny, na których widać mniej niż min_valid_pct
        obszaru (np. przez śnieg albo krawędź pasa przelotu) — średnia z małego
        fragmentu miasta nie byłaby porównywalna z resztą.
        Jeśli tego samego dnia są dwie sceny, bierzemy tę, na której widać więcej.
        """
        df = self._repository.index_series(area, source_name, index.name)
        df = df[(df["valid_pixels_pct"] >= min_valid_pct) & df["mean_value"].notna()
                & (df["date"] >= start_date) & (df["date"] <= end_date)]
        df = df.sort_values("valid_pixels_pct").drop_duplicates("date", keep="last").sort_values("date")
        df = df.rename(columns={"mean_value": "value"}).reset_index(drop=True)
        dates = pd.to_datetime(df["date"])
        df["year"], df["month"] = dates.dt.year, dates.dt.month
        return IndexSeries(area=area, index=index, scenes=df, min_valid_pct=min_valid_pct)

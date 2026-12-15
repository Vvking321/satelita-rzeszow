"""
Sprawdzanie dostępności zdjęć satelitarnych dla obszaru.

Odpowiada na pytania:
  * ile razy satelita sfotografował Rzeszów w danym okresie?
  * ile z tych zdjęć nadaje się do analizy (mało chmur)?
  * w których miesiącach zdjęć jest najwięcej, a w których najmniej?
  * jaka jest najnowsza użyteczna scena?
"""
from dataclasses import dataclass
from datetime import date

import pandas as pd

from data_sources.data_source import DataSource
from database.scene_repository import SceneRepository
from model.area_of_interest import AreaOfInterest
from model.progress import ProgressCallback, print_progress
from model.scene import Scene

MONTH_NAMES = ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"]


@dataclass
class AvailabilitySummary:
    """Wynik sprawdzenia dostępności — wszystko, co pokazujemy w raporcie."""

    area: AreaOfInterest
    source: str
    start_date: str
    end_date: str
    max_cloud: float
    days: pd.DataFrame              # jeden wiersz = jeden dzień ze zdjęciem
    usable_by_month: pd.DataFrame   # tabela rok x miesiąc: liczba użytecznych dni
    latest_usable: Scene | None

    @property
    def total_days(self) -> int:
        return len(self.days)

    @property
    def usable_days(self) -> int:
        return int(self.days["usable"].sum()) if not self.days.empty else 0

    @property
    def usable_days_by_tile(self) -> int:
        """Ile dni byłoby użytecznych, gdybyśmy patrzyli tylko na zachmurzenie całego kafla."""
        return int(self.days["usable_by_tile"].sum()) if not self.days.empty else 0

    @property
    def checked_locally_days(self) -> int:
        """Ile dni ma policzone zachmurzenie dokładnie nad obszarem."""
        return int(self.days["checked_locally"].sum()) if not self.days.empty else 0

    @property
    def usable_percent(self) -> float:
        return 100 * self.usable_days / self.total_days if self.total_days else 0.0

    @property
    def average_by_month(self) -> pd.Series:
        """Średnia liczba użytecznych dni w każdym miesiącu (uśredniona po latach)."""
        return self.usable_by_month.mean(axis=0)

    @property
    def longest_gap_days(self) -> int:
        """Najdłuższa przerwa (w dniach) między kolejnymi użytecznymi zdjęciami."""
        usable_dates = pd.to_datetime(self.days.loc[self.days["usable"], "date"])
        if len(usable_dates) < 2:
            return 0
        return int(usable_dates.diff().dt.days.max())


class AvailabilityChecker:
    """Pobiera listę scen ze źródła, zapisuje do bazy i liczy statystyki dostępności."""

    def __init__(self, source: DataSource, repository: SceneRepository):
        self._source = source
        self._repository = repository

    def update(self, area: AreaOfInterest, start_date: str, end_date: str,
               progress: ProgressCallback = print_progress) -> int:
        """
        Uzupełnia bazę o sceny z podanego okresu. Zwraca liczbę nowych scen.

        Pobieramy rok po roku. Lata już zakończone i raz pobrane są pomijane
        (ich lista scen się nie zmieni), bieżący rok jest zawsze odświeżany.
        """
        today = date.today()
        first_year, last_year = int(start_date[:4]), int(end_date[:4])
        new_total = 0

        years = range(first_year, last_year + 1)
        progress(0, len(years), f"Źródło: {self._source}, obszar: {area.name}, bbox = {area.bbox}")

        for number, year in enumerate(years, start=1):
            period = str(year)
            year_finished = year < today.year
            if year_finished and self._repository.is_period_fetched(area, self._source.name, period):
                progress(number, len(years), f"  {year}: już w bazie — pomijam")
                continue

            year_start = max(start_date, f"{year}-01-01")
            year_end = min(end_date, f"{year}-12-31")
            scenes = self._source.search(area, year_start, year_end)
            new = self._repository.save_scenes(scenes, area)
            new_total += new
            progress(number, len(years), f"  {year}: znaleziono {len(scenes)} scen, nowych w bazie: {new}")

            if year_finished and year_end == f"{year}-12-31":
                self._repository.mark_period_fetched(area, self._source.name, period)

        return new_total

    def summarize(self, area: AreaOfInterest, start_date: str, end_date: str,
                  max_cloud: float) -> AvailabilitySummary:
        """Liczy statystyki na podstawie scen zapisanych w bazie."""
        days = self._repository.daily_overview(area, self._source.name)
        days = days[(days["date"] >= start_date) & (days["date"] <= end_date)].reset_index(drop=True)
        days["usable"] = days["best_cloud_cover"] <= max_cloud
        days["usable_by_tile"] = days["best_tile_cloud_cover"] <= max_cloud

        usable_by_month = self._usable_by_month(days, start_date, end_date)
        usable_scenes = self._repository.get_scenes(area, self._source.name, max_cloud)
        usable_scenes = [s for s in usable_scenes if start_date <= s.date <= end_date]

        return AvailabilitySummary(
            area=area,
            source=self._source.name,
            start_date=start_date,
            end_date=end_date,
            max_cloud=max_cloud,
            days=days,
            usable_by_month=usable_by_month,
            latest_usable=usable_scenes[0] if usable_scenes else None,
        )

    @staticmethod
    def _usable_by_month(days: pd.DataFrame, start_date: str, end_date: str) -> pd.DataFrame:
        """
        Tabela przestawna: wiersze = lata, kolumny = miesiące, wartość = liczba użytecznych dni.
        Miesiące spoza analizowanego okresu (np. przyszłe) zostają puste (NaN), a nie 0,
        żeby nie zaniżały średnich.
        """
        years = range(int(start_date[:4]), int(end_date[:4]) + 1)
        table = pd.DataFrame(0.0, index=list(years), columns=range(1, 13))

        counts = days[days["usable"]].groupby(["year", "month"]).size()
        for (year, month), count in counts.items():
            table.loc[year, month] = count

        start_month, end_month = start_date[:7], end_date[:7]
        for year in years:
            for month in range(1, 13):
                if not (start_month <= f"{year}-{month:02d}" <= end_month):
                    table.loc[year, month] = float("nan")

        table.index.name = "rok"
        table.columns = MONTH_NAMES
        return table

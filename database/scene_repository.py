"""
Lokalna baza danych SQLite — "pamięć" projektu.

Po co baza?
  * nie odpytujemy API od zera przy każdym uruchomieniu (zamknięte lata są zapamiętane),
  * statystyki i wykresy budujemy zwykłymi zapytaniami SQL,
  * wyniki analiz (średnie NDVI/NDBI) będą zapisywane w tabeli index_results.

Cała baza to jeden plik: data/satelita.db — można go otworzyć np. w "DB Browser for SQLite".
"""
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from model.area_of_interest import AreaOfInterest
from model.scene import Scene

_SCHEMA = """
CREATE TABLE IF NOT EXISTS scenes (
    scene_id          TEXT NOT NULL,
    area              TEXT NOT NULL,
    source            TEXT NOT NULL,
    acquired          TEXT NOT NULL,   -- data i godzina zdjęcia (ISO 8601, UTC)
    date              TEXT NOT NULL,   -- sam dzień RRRR-MM-DD
    platform          TEXT NOT NULL,   -- sentinel-2a / 2b / 2c
    tile              TEXT NOT NULL,   -- kafel MGRS
    cloud_cover       REAL NOT NULL,   -- % chmur na całym kaflu
    local_cloud_cover REAL,            -- % obszaru niewidoczny (chmury, cienie, brak danych) z maski SCL
    thumbnail_url     TEXT,
    PRIMARY KEY (scene_id, area)
);

-- Które okresy (lata) mamy już pobrane z danego źródła.
CREATE TABLE IF NOT EXISTS fetch_log (
    area       TEXT NOT NULL,
    source     TEXT NOT NULL,
    period     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (area, source, period)
);

-- Ta sama scena bywa przetwarzana ponownie (np. S2B_34UEA_20190507_0_L2A … _5_L2A).
-- Widok zostawia tylko NAJNOWSZĄ wersję każdego zdjęcia (ten sam dzień, satelita i kafel).
CREATE VIEW IF NOT EXISTS latest_scenes AS
SELECT * FROM scenes s
WHERE s.scene_id = (
    SELECT MAX(s2.scene_id) FROM scenes s2
    WHERE s2.area = s.area AND s2.source = s.source AND s2.date = s.date
      AND s2.platform = s.platform AND s2.tile = s.tile
);

-- Wyniki analiz indeksów (NDVI, NDBI, NDWI) — wypełniane w kolejnym etapie.
CREATE TABLE IF NOT EXISTS index_results (
    scene_id   TEXT NOT NULL,
    area       TEXT NOT NULL,
    index_name TEXT NOT NULL,
    mean_value REAL,
    valid_pixels_pct REAL,
    PRIMARY KEY (scene_id, area, index_name)
);
"""


class SceneRepository:
    """Zapis i odczyt scen z bazy SQLite."""

    def __init__(self, db_path: Path | str):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.executescript(_SCHEMA)

    # --- Sceny ---------------------------------------------------------------
    def save_scenes(self, scenes: list[Scene], area: AreaOfInterest) -> int:
        """Zapisuje sceny (bez duplikatów). Zwraca liczbę NOWYCH scen."""
        before = self.count_scenes(area)
        self._conn.executemany(
            """INSERT INTO scenes (scene_id, area, source, acquired, date, platform, tile,
                                   cloud_cover, local_cloud_cover, thumbnail_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (scene_id, area) DO UPDATE SET cloud_cover = excluded.cloud_cover""",
            [
                (s.scene_id, area.name, s.source, s.acquired.isoformat(), s.date, s.platform,
                 s.tile, s.cloud_cover, s.local_cloud_cover, s.thumbnail_url)
                for s in scenes
            ],
        )
        self._conn.commit()
        return self.count_scenes(area) - before

    def count_scenes(self, area: AreaOfInterest, source: str | None = None) -> int:
        sql, params = "SELECT COUNT(*) FROM scenes WHERE area = ?", [area.name]
        if source:
            sql += " AND source = ?"
            params.append(source)
        return self._conn.execute(sql, params).fetchone()[0]

    def get_scenes(self, area: AreaOfInterest, source: str, max_cloud: float | None = None) -> list[Scene]:
        """
        Sceny dla obszaru, od najnowszej (bez duplikatów — tylko najnowsza wersja przetworzenia).
        Opcjonalnie tylko te z małym zachmurzeniem.
        """
        sql = """SELECT scene_id, acquired, platform, tile, cloud_cover, source,
                        thumbnail_url, local_cloud_cover
                 FROM latest_scenes WHERE area = ? AND source = ?"""
        params: list = [area.name, source]
        if max_cloud is not None:
            sql += " AND COALESCE(local_cloud_cover, cloud_cover) <= ?"
            params.append(max_cloud)
        sql += " ORDER BY acquired DESC"
        return [
            Scene(scene_id=r[0], acquired=datetime.fromisoformat(r[1]), platform=r[2], tile=r[3],
                  cloud_cover=r[4], source=r[5], thumbnail_url=r[6], local_cloud_cover=r[7])
            for r in self._conn.execute(sql, params)
        ]

    def get_scenes_to_check(self, area: AreaOfInterest, source: str, max_tile_cloud: float,
                            start_date: str, end_date: str) -> list[Scene]:
        """Sceny, dla których nie policzyliśmy jeszcze zachmurzenia nad obszarem."""
        return [
            s for s in self.get_scenes(area, source)
            if s.local_cloud_cover is None and s.cloud_cover <= max_tile_cloud
            and start_date <= s.date <= end_date
        ]

    def cloud_check_counts(self, area: AreaOfInterest, source: str, max_tile_cloud: float,
                           start_date: str, end_date: str) -> tuple[int, int, int]:
        """
        Stan sprawdzania chmur nad obszarem: (sprawdzone, czekające, pominięte).
        Pominięte = zachmurzenie całego kafla powyżej progu — nad miastem i tak byłyby chmury.
        """
        row = self._conn.execute(
            """SELECT SUM(local_cloud_cover IS NOT NULL),
                      SUM(local_cloud_cover IS NULL AND cloud_cover <= ?),
                      SUM(local_cloud_cover IS NULL AND cloud_cover > ?)
               FROM latest_scenes WHERE area = ? AND source = ? AND date BETWEEN ? AND ?""",
            (max_tile_cloud, max_tile_cloud, area.name, source, start_date, end_date),
        ).fetchone()
        return tuple(int(value or 0) for value in row)

    def update_local_cloud_cover(self, scene_id: str, area: AreaOfInterest, value: float) -> None:
        self._conn.execute(
            "UPDATE scenes SET local_cloud_cover = ? WHERE scene_id = ? AND area = ?",
            (value, scene_id, area.name),
        )
        self._conn.commit()

    # --- Wyniki wskaźników (NDVI, NDBI, NDWI) --------------------------------
    def save_index_result(self, scene_id: str, area: AreaOfInterest, index_name: str,
                          mean_value: float | None, valid_pixels_pct: float) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO index_results (scene_id, area, index_name, mean_value, valid_pixels_pct)
               VALUES (?, ?, ?, ?, ?)""",
            (scene_id, area.name, index_name, mean_value, valid_pixels_pct),
        )
        self._conn.commit()

    def delete_index_results(self, area: AreaOfInterest, index_name: str) -> int:
        """Usuwa wyniki wskaźnika, żeby policzyć je od nowa (np. po poprawce w kodzie)."""
        cursor = self._conn.execute("DELETE FROM index_results WHERE area = ? AND index_name = ?",
                                    (area.name, index_name))
        self._conn.commit()
        return cursor.rowcount

    def delete_index_results_for_dates(self, area: AreaOfInterest, index_name: str, dates: list[str]) -> int:
        """Usuwa wyniki wskaźnika tylko dla wybranych dni — żeby przeliczyć je ponownie."""
        cursor = self._conn.execute(
            f"""DELETE FROM index_results WHERE area = ? AND index_name = ? AND scene_id IN
                (SELECT scene_id FROM scenes WHERE area = ? AND date IN ({",".join("?" * len(dates))}))""",
            (area.name, index_name, area.name, *dates),
        )
        self._conn.commit()
        return cursor.rowcount

    def get_scenes_without_index(self, area: AreaOfInterest, source: str, index_name: str,
                                 max_cloud: float, start_date: str, end_date: str) -> list[Scene]:
        """Użyteczne sceny, dla których wskaźnik nie jest jeszcze policzony."""
        done = {row[0] for row in self._conn.execute(
            "SELECT scene_id FROM index_results WHERE area = ? AND index_name = ?", (area.name, index_name))}
        return [s for s in self.get_scenes(area, source, max_cloud)
                if s.scene_id not in done and start_date <= s.date <= end_date]

    def index_series(self, area: AreaOfInterest, source: str, index_name: str) -> pd.DataFrame:
        """Wyniki wskaźnika: jeden wiersz = jedna scena (data, satelita, średnia, % widocznych pikseli)."""
        sql = """
            SELECT s.date, s.platform, s.scene_id, r.mean_value, r.valid_pixels_pct
            FROM index_results r
            JOIN latest_scenes s ON s.scene_id = r.scene_id AND s.area = r.area
            WHERE r.area = ? AND s.source = ? AND r.index_name = ?
            ORDER BY s.date
        """
        return pd.read_sql_query(sql, self._conn, params=(area.name, source, index_name))

    # --- Rejestr pobrań ------------------------------------------------------
    def is_period_fetched(self, area: AreaOfInterest, source: str, period: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM fetch_log WHERE area = ? AND source = ? AND period = ?",
            (area.name, source, period),
        ).fetchone()
        return row is not None

    def mark_period_fetched(self, area: AreaOfInterest, source: str, period: str) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO fetch_log (area, source, period, fetched_at) VALUES (?, ?, ?, ?)",
            (area.name, source, period, datetime.now().isoformat(timespec="seconds")),
        )
        self._conn.commit()

    # --- Statystyki (SQL) ----------------------------------------------------
    def daily_overview(self, area: AreaOfInterest, source: str) -> pd.DataFrame:
        """
        Jeden wiersz = jeden dzień, w którym satelita sfotografował obszar.

        Duplikaty z ponownego przetwarzania odrzuca widok latest_scenes.
        Tego samego dnia mogą przelecieć 2 satelity albo obszar może leżeć na 2 kaflach —
        dlatego grupujemy po dniu i bierzemy NAJLEPSZĄ (najmniej zachmurzoną) scenę.
        """
        sql = """
            SELECT date,
                   CAST(substr(date, 1, 4) AS INTEGER)            AS year,
                   CAST(substr(date, 6, 2) AS INTEGER)            AS month,
                   MIN(COALESCE(local_cloud_cover, cloud_cover))  AS best_cloud_cover,
                   MIN(cloud_cover)                               AS best_tile_cloud_cover,
                   MAX(local_cloud_cover IS NOT NULL)             AS checked_locally,
                   COUNT(*)                                       AS scenes_that_day,
                   GROUP_CONCAT(DISTINCT platform)                AS platforms
            FROM latest_scenes
            WHERE area = ? AND source = ?
            GROUP BY date
            ORDER BY date
        """
        return pd.read_sql_query(sql, self._conn, params=(area.name, source))

    def close(self) -> None:
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

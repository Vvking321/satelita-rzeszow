"""Jedna scena satelitarna (jedno zdjęcie) — tylko metadane, bez pikseli."""
import re
from dataclasses import dataclass
from datetime import datetime

# Kafel siatki MGRS, np. "34UEA" — wyciągany z identyfikatora, jeśli brak w metadanych.
_TILE_PATTERN = re.compile(r"_T?(\d{2}[A-Z]{3})_")
_PLATFORM_PATTERN = re.compile(r"^S2([A-D])_")


@dataclass
class Scene:
    """
    Metadane jednej sceny Sentinel-2.

    cloud_cover        — zachmurzenie CAŁEGO kafla (ok. 110 x 110 km), podawane przez katalog.
    local_cloud_cover  — procent NASZEGO obszaru, którego nie widać (chmury, cienie chmur,
                         brak danych); liczony z maski SCL przez LocalCloudEstimator.
                         Jeśli jest znany, ma pierwszeństwo przed cloud_cover.
    """

    scene_id: str
    acquired: datetime
    platform: str          # np. "sentinel-2b"
    tile: str              # kafel MGRS, np. "34UEA"
    cloud_cover: float
    source: str            # z którego katalogu przyszła scena
    thumbnail_url: str | None = None
    local_cloud_cover: float | None = None

    @property
    def date(self) -> str:
        """Dzień wykonania zdjęcia w formacie RRRR-MM-DD."""
        return self.acquired.strftime("%Y-%m-%d")

    def is_usable(self, max_cloud: float) -> bool:
        """Czy scena nadaje się do analizy (mało chmur)?"""
        cloud = self.local_cloud_cover if self.local_cloud_cover is not None else self.cloud_cover
        return cloud <= max_cloud

    @classmethod
    def from_stac_item(cls, item: dict, source: str) -> "Scene":
        """
        Tworzy Scene z jednego elementu (Feature) odpowiedzi STAC API.

        Różne katalogi zapisują niektóre pola odrobinę inaczej,
        dlatego dla kafla i satelity jest kilka zapasowych sposobów odczytu.
        """
        props = item.get("properties", {})
        scene_id = item["id"]

        acquired = datetime.fromisoformat(props["datetime"].replace("Z", "+00:00"))

        platform = props.get("platform")
        if not platform:
            match = _PLATFORM_PATTERN.match(scene_id)
            platform = f"sentinel-2{match.group(1).lower()}" if match else "nieznany"

        tile = (props.get("grid:code") or "").replace("MGRS-", "") or props.get("s2:mgrs_tile")
        if not tile:
            match = _TILE_PATTERN.search(scene_id)
            tile = match.group(1) if match else "nieznany"

        cloud_cover = props.get("eo:cloud_cover")
        cloud_cover = float(cloud_cover) if cloud_cover is not None else 100.0

        thumbnail = item.get("assets", {}).get("thumbnail", {}).get("href")

        return cls(
            scene_id=scene_id,
            acquired=acquired,
            platform=platform.lower(),
            tile=tile,
            cloud_cover=cloud_cover,
            source=source,
            thumbnail_url=thumbnail,
        )

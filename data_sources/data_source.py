"""
Klasa bazowa dla źródeł zdjęć satelitarnych.

Oba źródła, z których korzystam (Earth Search i Copernicus), udostępniają dane
przez ten sam standard: STAC API (SpatioTemporal Asset Catalog). Dlatego cała
logika rozmowy z serwerem jest TUTAJ, a podklasy podają tylko adres serwera.

Jak wygląda pobieranie listy scen (odpowiedź na pytanie "skąd dane?"):
  1. Wysyłamy POST {api_url}/search z JSON-em:
       - collections: ["sentinel-2-l2a"]   (jaki produkt)
       - bbox: [min_lon, min_lat, max_lon, max_lat]   (gdzie)
       - datetime: "2023-01-01T00:00:00Z/2023-12-31T23:59:59Z"   (kiedy)
  2. Serwer zwraca GeoJSON (FeatureCollection) — listę scen z metadanymi,
     bez samych pikseli (te pobieramy dopiero później, tylko dla wybranych scen).
  3. Jeśli wyników jest więcej niż mieści się na stronie, odpowiedź zawiera
     link "next" — wysyłamy go i zbieramy kolejne strony.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass

import requests

import config
from exceptions import DataSourceError, MissingBandError
from model.area_of_interest import AreaOfInterest
from model.scene import Scene


@dataclass(frozen=True)
class BandFile:
    """
    Jeden plik z jednym kanałem zdjęcia (np. kanał czerwony sceny z 5 września).

    W pliku zapisane są liczby całkowite (DN). Współczynnik odbicia (0–1) to:
        odbicie = DN * scale + offset
    Od 2022 r. ESA zapisuje dane z przesunięciem (offset -0.1). Trzeba je uwzględnić
    dokładnie raz — inaczej wartości z różnych lat nie byłyby porównywalne.
    """

    band: str
    href: str
    scale: float
    offset: float


class DataSource(ABC):
    """Wspólny interfejs: 'daj mi listę scen dla obszaru i zakresu dat'."""

    MAX_PAGES = 500  # bezpiecznik przed nieskończoną pętlą

    def __init__(self, session: requests.Session | None = None):
        self._session = session or requests.Session()
        self._session.headers.update({"User-Agent": "satelita-rzeszow/1.0 (projekt studencki PRz)"})

    # --- To, co musi podać każda podklasa ----------------------------------
    @property
    @abstractmethod
    def name(self) -> str:
        """Krótka nazwa źródła zapisywana w bazie, np. 'earth-search'."""

    @property
    @abstractmethod
    def api_url(self) -> str:
        """Adres główny katalogu STAC."""

    @property
    def collection(self) -> str:
        return config.SENTINEL2_COLLECTION

    @property
    def supports_pixel_download(self) -> bool:
        """Czy z tego źródła da się pobierać piksele bez logowania (etap 2)."""
        return False

    @property
    def band_assets(self) -> dict[str, str]:
        """
        Nasza nazwa kanału -> nazwa pliku (assetu) w katalogu STAC.

        blue = B02 (niebieski), green = B03 (zielony), red = B04 (czerwony),
        nir = B08 (bliska podczerwień), swir16 = B11 (podczerwień krótkofalowa),
        scl = mapa klasyfikacji sceny (m.in. chmury, cienie, woda, śnieg).
        """
        return {name: name for name in ("blue", "green", "red", "nir", "swir16", "scl")}

    # --- Wspólna logika -----------------------------------------------------
    def search(self, area: AreaOfInterest, start_date: str, end_date: str) -> list[Scene]:
        """Zwraca wszystkie sceny Sentinel-2 L2A pokrywające obszar w danym okresie."""
        body = self._build_query(area, start_date, end_date)
        url, method = f"{self.api_url}/search", "POST"

        scenes: list[Scene] = []
        for _ in range(self.MAX_PAGES):
            page = self._request(method, url, body)
            scenes.extend(Scene.from_stac_item(item, self.name) for item in page.get("features", []))

            next_link = self._find_next_link(page)
            if next_link is None:
                break
            url = next_link["href"]
            method = next_link.get("method", "GET").upper()
            body = next_link.get("body") if method == "POST" else None
        return scenes

    def get_band_files(self, scene_id: str) -> dict[str, "BandFile"]:
        """
        Zwraca adresy plików z kanałami dla jednej sceny.

        GET {api_url}/collections/sentinel-2-l2a/items/{scene_id} — pełny opis sceny,
        w którym sekcja "assets" zawiera link do każdego kanału oraz informację,
        jak zamienić zapisane liczby całkowite na współczynnik odbicia (scale, offset).
        """
        url = f"{self.api_url}/collections/{self.collection}/items/{scene_id}"
        item = self._request("GET", url, None)
        assets = item.get("assets", {})
        # Earth Search dla części scen sam odejmuje offset przy tworzeniu plików, a w metadanych
        # kanału nadal widnieje -0.1. Odjęcie go drugi raz zaniżyłoby wszystko o 0.1
        # (wtedy np. NDVI roślinności wychodzi ~1.0). Flaga mówi, czy offset już zastosowano.
        offset_already_applied = bool(item.get("properties", {}).get("earthsearch:boa_offset_applied"))

        files = {}
        for band, asset_name in self.band_assets.items():
            asset = assets.get(asset_name)
            if asset is None:
                raise MissingBandError(f"Zdjęcie {scene_id} nie ma kanału '{asset_name}'")
            raster_info = (asset.get("raster:bands") or [{}])[0]
            files[band] = BandFile(
                band=band,
                href=asset["href"],
                scale=float(raster_info.get("scale", 1.0 if band == "scl" else 0.0001)),
                offset=0.0 if offset_already_applied else float(raster_info.get("offset", 0.0)),
            )
        return files

    def _build_query(self, area: AreaOfInterest, start_date: str, end_date: str) -> dict:
        """Treść zapytania STAC — warto ją pokazać prowadzącemu."""
        return {
            "collections": [self.collection],
            "bbox": area.bbox,
            "datetime": f"{start_date}T00:00:00Z/{end_date}T23:59:59Z",
            "limit": config.PAGE_SIZE,
        }

    def _request(self, method: str, url: str, body: dict | None) -> dict:
        """
        Jedno zapytanie HTTP. Każdy problem z siecią lub serwerem (brak internetu, przekroczony
        czas, odpowiedź 404/500, zepsuty JSON) zamieniamy na nasz DataSourceError.
        """
        try:
            if method == "POST":
                response = self._session.post(url, json=body, timeout=config.REQUEST_TIMEOUT_S)
            else:
                response = self._session.get(url, timeout=config.REQUEST_TIMEOUT_S)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as error:   # obejmuje też HTTPError i błędny JSON
            raise DataSourceError(f"Nie udało się połączyć z serwerem {self.name} ({self.api_url}). "
                                  f"Sprawdź połączenie z internetem. Szczegóły: {error}") from error

    @staticmethod
    def _find_next_link(page: dict) -> dict | None:
        for link in page.get("links", []):
            if link.get("rel") == "next":
                return link
        return None

    def __str__(self) -> str:
        return f"{self.name} ({self.api_url})"

"""Copernicus Data Space Ecosystem — oficjalna platforma danych programu Copernicus (UE/ESA)."""
import config
from data_sources.data_source import DataSource


class CopernicusSource(DataSource):
    """
    Oficjalne źródło danych Sentinel prowadzone na zlecenie Komisji Europejskiej.

    Przeszukiwanie katalogu (to, co robi ta klasa) nie wymaga logowania.
    Pobieranie samych plików z tego źródła wymaga konta i tokenu, a pliki są w formacie
    JPEG2000 (nie da się wygodnie czytać samego wycinka). Dlatego piksele pobieramy
    z Earth Search, a Copernicus służy do przeszukiwania i porównania katalogów.
    """

    @property
    def name(self) -> str:
        return "copernicus"

    @property
    def api_url(self) -> str:
        return config.COPERNICUS_STAC_URL

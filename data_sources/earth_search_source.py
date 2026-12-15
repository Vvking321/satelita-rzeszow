"""Earth Search — kopia archiwum Sentinel-2 na Amazon Web Services (AWS)."""
import config
from data_sources.data_source import DataSource


class EarthSearchSource(DataSource):
    """
    Katalog prowadzony przez firmę Element 84, dane trzymane w AWS (Open Data).

    Zalety: nie wymaga konta ani klucza; pliki są w formacie Cloud-Optimized
    GeoTIFF, więc później można czytać tylko wycinek Rzeszowa zamiast całego kafla.
    """

    @property
    def name(self) -> str:
        return "earth-search"

    @property
    def api_url(self) -> str:
        return config.EARTH_SEARCH_URL

    @property
    def supports_pixel_download(self) -> bool:
        return True

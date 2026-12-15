"""Obszar, który analizujemy (prostokąt na mapie)."""
import unicodedata
from dataclasses import dataclass

from exceptions import InvalidAreaError, UnknownOptionError


@dataclass(frozen=True)
class AreaOfInterest:
    """
    Prostokątny obszar zainteresowania (ang. bounding box, "bbox").

    Współrzędne w stopniach geograficznych (WGS84):
    min_lon, min_lat = lewy dolny róg, max_lon, max_lat = prawy górny róg.
    """

    name: str
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float

    def __post_init__(self):
        if self.min_lon >= self.max_lon or self.min_lat >= self.max_lat:
            raise InvalidAreaError(f"Niepoprawny prostokąt dla obszaru '{self.name}': "
                                   f"min_lon < max_lon i min_lat < max_lat")

    @property
    def bbox(self) -> list[float]:
        """Format wymagany przez STAC API: [min_lon, min_lat, max_lon, max_lat]."""
        return [self.min_lon, self.min_lat, self.max_lon, self.max_lat]

    @property
    def slug(self) -> str:
        """Nazwa bez polskich znaków i spacji — do nazw folderów, np. 'Zalew Rzeszowski' -> 'zalew_rzeszowski'."""
        ascii_name = unicodedata.normalize("NFKD", self.name.replace("ł", "l").replace("Ł", "L"))
        ascii_name = ascii_name.encode("ascii", "ignore").decode()
        return ascii_name.lower().replace(" ", "_")

    @property
    def center(self) -> tuple[float, float]:
        """Środek obszaru jako (lat, lon) — przyda się do mapy w raporcie."""
        return ((self.min_lat + self.max_lat) / 2, (self.min_lon + self.max_lon) / 2)

    # --- Gotowe obszary -----------------------------------------------------
    @classmethod
    def rzeszow(cls) -> "AreaOfInterest":
        """Rzeszów w obecnych granicach administracyjnych (w przybliżeniu)."""
        return cls("Rzeszów", 21.90, 49.98, 22.09, 50.10)

    @classmethod
    def zalew_rzeszowski(cls) -> "AreaOfInterest":
        """Zalew Rzeszowski na Wisłoku — do analizy wody (NDWI)."""
        return cls("Zalew Rzeszowski", 21.995, 50.010, 22.030, 50.030)

    @classmethod
    def by_name(cls, name: str) -> "AreaOfInterest":
        """Wybór obszaru po nazwie z linii poleceń."""
        areas = {"rzeszow": cls.rzeszow, "zalew": cls.zalew_rzeszowski}
        if name not in areas:
            raise UnknownOptionError("obszar", name, areas)
        return areas[name]()

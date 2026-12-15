"""Wybór wskaźnika po nazwie (np. z linii poleceń)."""
from indices.ndbi import NDBI
from indices.ndvi import NDVI
from indices.ndwi import NDWI
from exceptions import UnknownOptionError
from indices.spectral_index import SpectralIndex

AVAILABLE_INDICES = {"ndvi": NDVI, "ndbi": NDBI, "ndwi": NDWI}


def create_index(name: str) -> SpectralIndex:
    if name.lower() not in AVAILABLE_INDICES:
        raise UnknownOptionError("wskaźnik", name, AVAILABLE_INDICES)
    return AVAILABLE_INDICES[name.lower()]()

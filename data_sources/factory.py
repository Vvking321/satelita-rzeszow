"""Wybór źródła danych po nazwie (np. z linii poleceń)."""
from data_sources.copernicus_source import CopernicusSource
from data_sources.data_source import DataSource
from data_sources.earth_search_source import EarthSearchSource
from exceptions import UnknownOptionError

AVAILABLE_SOURCES = {
    "earth-search": EarthSearchSource,
    "copernicus": CopernicusSource,
}


def create_data_source(name: str) -> DataSource:
    if name not in AVAILABLE_SOURCES:
        raise UnknownOptionError("źródło danych", name, AVAILABLE_SOURCES)
    return AVAILABLE_SOURCES[name]()

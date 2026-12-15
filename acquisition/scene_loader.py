"""
Pobieranie pikseli: tylko wycinek naszego obszaru i tylko potrzebne kanały.

Jak to działa (warto umieć opowiedzieć):
  * Jedna scena Sentinel-2 to kafel ok. 110 x 110 km, a jeden kanał to ~100–200 MB.
    Rzeszów zajmuje ok. 1,5% tego kafla.
  * Pliki w Earth Search są w formacie Cloud-Optimized GeoTIFF (COG): obraz jest
    pocięty na małe bloki, a na początku pliku jest spis, gdzie leży który blok.
  * Biblioteka rasterio (GDAL) najpierw czyta ten spis, a potem przez HTTP Range
    pobiera tylko bloki pokrywające Rzeszów. Zamiast setek MB ściągamy kilka MB.
  * Kanały 20 m (swir16, scl) przeliczamy na siatkę 10 m, żeby wszystkie tablice
    miały ten sam rozmiar i piksel [i, j] oznaczał to samo miejsce w każdym kanale.
"""
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from rasterio.enums import Resampling
from rasterio.errors import RasterioError
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds
from rasterio.windows import bounds as window_bounds

from acquisition.reflectance_check import ReflectanceCheck
from data_sources.data_source import BandFile, DataSource
from exceptions import DataSourceError, PixelDownloadNotSupportedError
from model.area_of_interest import AreaOfInterest
from model.scene import Scene
from model.scene_raster import VISIBLE_BANDS, SceneRaster

try:  # błędy zgłaszane bezpośrednio przez GDAL (np. odpowiedź HTTP 404 przy czytaniu pliku)
    from rasterio._err import CPLE_BaseError
except ImportError:  # inna wersja rasterio
    CPLE_BaseError = RasterioError
_GDAL_ERRORS = (RasterioError, CPLE_BaseError, OSError)

# Ustawienia GDAL do wydajnego czytania plików przez internet.
_REMOTE_READ_OPTIONS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",   # nie listuj katalogu na serwerze
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",   # łącz sąsiednie bloki w jedno zapytanie
    "GDAL_HTTP_MULTIRANGE": "YES",
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_RETRY_DELAY": "2",
    "AWS_NO_SIGN_REQUEST": "YES",                  # dane publiczne, bez klucza
}


class SceneLoader:
    """Pobiera wycinek sceny dla obszaru i trzyma go w lokalnym cache (data/cache)."""

    DEFAULT_BANDS = ("blue", "green", "red", "nir", "swir16")

    def __init__(self, source: DataSource, cache_dir: Path):
        if not source.supports_pixel_download:
            raise PixelDownloadNotSupportedError(
                f"Źródło '{source.name}' nie pozwala pobierać pikseli bez logowania. Użyj earth-search.")
        self._source = source
        self._cache_dir = Path(cache_dir)

    def load(self, scene: Scene, area: AreaOfInterest, bands=DEFAULT_BANDS,
             resolution_m: int = 10, use_cache: bool = True) -> SceneRaster:
        """
        Wycinek (wybrane kanały + maska chmur).

        resolution_m=10 — pełna szczegółowość (mapy, obrazy); wynik trafia do cache.
        resolution_m=20 — 4 razy mniej pikseli do pobrania; wystarcza do średnich
                          dla całego miasta w długich szeregach czasowych.
        """
        cache_path = self._cache_dir / area.slug / f"{scene.scene_id}.npz"
        if use_cache and resolution_m == 10 and cache_path.exists():
            raster = SceneRaster.load(cache_path)
            if all(band in raster.bands for band in bands):
                return raster

        # Kontrola poprawki ESA potrzebuje kanału widzialnego. NDBI (swir16 + nir) go nie ma,
        # więc dobieramy kanał czerwony — tylko do kontroli (zob. reflectance_check.py).
        read_bands = tuple(bands)
        if not any(band in VISIBLE_BANDS for band in read_bands):
            read_bands += ("red",)

        files = self._source.get_band_files(scene.scene_id)
        raster = self._read(scene, area, [files[b] for b in read_bands], files["scl"],
                            reference=files["red"], scale_factor=resolution_m / 10)
        # Metadane nie zawsze są zgodne z plikiem — sprawdzamy same dane (zob. reflectance_check.py).
        ReflectanceCheck.apply(raster)
        if use_cache and resolution_m == 10:
            raster.save(cache_path)
        return raster

    def load_cloud_mask(self, scene: Scene, area: AreaOfInterest) -> SceneRaster:
        """Tylko maska klasyfikacji (SCL, 20 m) — szybko, do policzenia zachmurzenia nad obszarem."""
        files = self._source.get_band_files(scene.scene_id)
        return self._read(scene, area, [], files["scl"], reference=files["scl"])

    # --- Właściwe czytanie plików -------------------------------------------
    def _read(self, scene: Scene, area: AreaOfInterest, band_files: list[BandFile],
              scl_file: BandFile, reference: BandFile, scale_factor: float = 1.0) -> SceneRaster:
        try:
            with rasterio.Env(**_REMOTE_READ_OPTIONS):
                grid = _TargetGrid.for_area(reference.href, area, scale_factor)
                bands = {f.band: grid.read_reflectance(f) for f in band_files}
                scl = grid.read(scl_file.href, Resampling.nearest).astype(np.uint8)
        except _GDAL_ERRORS as error:
            # Błąd biblioteki (brak sieci, przerwane pobieranie, uszkodzony plik) -> nasz wyjątek.
            raise DataSourceError(f"Nie udało się pobrać pikseli zdjęcia {scene.scene_id}: {error}") from error

        return SceneRaster(
            scene_id=scene.scene_id, date=scene.date, scl=scl, bands=bands,
            crs=grid.crs, transform=tuple(grid.transform)[:6], bounds_wgs84=grid.bounds_wgs84,
        )


class _TargetGrid:
    """
    Siatka pikseli, do której dopasowujemy wszystkie kanały: wycinek obszaru
    w układzie współrzędnych zdjęcia (UTM) i w rozdzielczości pliku referencyjnego.
    """

    def __init__(self, crs, transform, shape, bounds):
        self.crs = str(crs)
        self.transform = transform
        self.shape = shape
        self.bounds = bounds  # w metrach, w układzie zdjęcia
        self.bounds_wgs84 = tuple(transform_bounds(crs, "EPSG:4326", *bounds))

    @classmethod
    def for_area(cls, reference_href: str, area: AreaOfInterest, scale_factor: float = 1.0) -> "_TargetGrid":
        """scale_factor=2 -> piksele 2 razy większe (np. 20 m zamiast 10 m)."""
        with rasterio.open(reference_href) as ref:
            # bbox podany w stopniach -> przeliczenie na metry w układzie zdjęcia (UTM 34N)
            area_bounds = transform_bounds("EPSG:4326", ref.crs, *area.bbox)
            window = from_bounds(*area_bounds, transform=ref.transform)
            window = Window(round(window.col_off), round(window.row_off),
                            round(window.width), round(window.height))
            shape = (round(window.height / scale_factor), round(window.width / scale_factor))
            transform = ref.window_transform(window) * Affine.scale(window.width / shape[1],
                                                                    window.height / shape[0])
            return cls(ref.crs, transform, shape, window_bounds(window, ref.transform))

    def read(self, href: str, resampling: Resampling) -> np.ndarray:
        """Czyta fragment pliku pokrywający siatkę, przeskalowany do jej rozmiaru."""
        with rasterio.open(href) as src:
            window = from_bounds(*self.bounds, transform=src.transform)
            return src.read(1, window=window, out_shape=self.shape, resampling=resampling)

    def read_reflectance(self, band_file: BandFile) -> np.ndarray:
        """Kanał jako współczynnik odbicia (float32), 0 w pliku = brak danych = NaN."""
        dn = self.read(band_file.href, Resampling.bilinear).astype(np.float32)
        reflectance = dn * band_file.scale + band_file.offset
        reflectance[dn == 0] = np.nan
        return reflectance

"""
Testy pobierania wycinka bez internetu: tworzymy małe, sztuczne pliki GeoTIFF
w tym samym układzie współrzędnych co prawdziwe zdjęcia (UTM 34N) i podajemy
je SceneLoaderowi zamiast adresów z serwera.

Wymaga biblioteki rasterio — bez niej testy są pomijane.
"""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

try:
    import rasterio
    from rasterio.transform import from_origin
except ImportError:  # pragma: no cover
    rasterio = None

from model.area_of_interest import AreaOfInterest
from model.scene import Scene

# Lewy górny róg sztucznego "kafla" (UTM 34N, metry) — obejmuje cały Rzeszów.
ORIGIN_X, ORIGIN_Y = 558_000, 5_556_000
SIZE_M = 26_000


def write_tif(path, data, resolution):
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[0], width=data.shape[1], count=1,
                       dtype=data.dtype, crs="EPSG:32634", nodata=0,
                       transform=from_origin(ORIGIN_X, ORIGIN_Y, resolution, resolution),
                       tiled=True, blockxsize=256, blockysize=256) as dst:
        dst.write(data, 1)


@unittest.skipIf(rasterio is None, "brak biblioteki rasterio")
class SceneLoaderTest(unittest.TestCase):
    def setUp(self):
        from data_sources.data_source import BandFile

        self.tmp = tempfile.TemporaryDirectory()
        folder = Path(self.tmp.name)
        n10, n20 = SIZE_M // 10, SIZE_M // 20

        # Kanały 10 m: wartość DN = 1000 + numer kolumny (łatwo sprawdzić, czy wycinek jest w dobrym miejscu)
        columns = np.tile(np.arange(n10, dtype=np.uint16), (n10, 1))
        for band in ("blue", "green", "red", "nir"):
            write_tif(folder / f"{band}.tif", (1000 + columns).astype(np.uint16), 10)
        write_tif(folder / "swir16.tif", np.full((n20, n20), 2500, dtype=np.uint16), 20)

        # Maska SCL 20 m: górna połowa sztucznego kafla = chmura (9), dolna = roślinność (4)
        scl = np.full((n20, n20), 4, dtype=np.uint8)
        scl[: n20 // 2, :] = 9
        write_tif(folder / "scl.tif", scl, 20)

        files = {b: BandFile(b, str(folder / f"{b}.tif"), 0.0001, -0.1)
                 for b in ("blue", "green", "red", "nir", "swir16")}
        files["scl"] = BandFile("scl", str(folder / "scl.tif"), 1.0, 0.0)

        class LocalSource:
            name = "test"
            supports_pixel_download = True

            def get_band_files(self, scene_id):
                self.calls = getattr(self, "calls", 0) + 1
                return files

        self.source = LocalSource()
        self.cache = folder / "cache"
        self.area = AreaOfInterest.rzeszow()
        self.scene = Scene("S2B_34UEA_20250914_0_L2A", datetime(2025, 9, 14, tzinfo=timezone.utc),
                           "sentinel-2b", "34UEA", 30.0, "test")

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_load_shape_values_and_cache(self):
        from acquisition.scene_loader import SceneLoader

        loader = SceneLoader(self.source, self.cache)
        raster = loader.load(self.scene, self.area)

        # Rzeszów ma ok. 13,5 x 13,4 km -> ok. 1350 x 1340 pikseli 10 m
        height, width = raster.shape
        self.assertTrue(1250 < width < 1450 and 1250 < height < 1450, raster.shape)
        for band in raster.bands.values():
            self.assertEqual(band.shape, raster.shape)

        # Skala i offset: DN 2500 -> 2500 * 0.0001 - 0.1 = 0.15
        self.assertAlmostEqual(float(np.nanmean(raster.band("swir16"))), 0.15, places=4)

        # Wycinek w dobrym miejscu: kolumna w pliku = (x - ORIGIN_X) / 10
        left_x = raster.transform[2]
        expected_dn = 1000 + (left_x - ORIGIN_X) / 10
        self.assertAlmostEqual(float(raster.band("red")[0, 0]), expected_dn * 0.0001 - 0.1, places=4)

        # Współrzędne geograficzne wycinka pokrywają się z obszarem
        for got, expected in zip(raster.bounds_wgs84, self.area.bbox):
            self.assertAlmostEqual(got, expected, delta=0.005)  # siatka UTM jest lekko obrócona

        # Drugie wczytanie z cache — bez pytania źródła o pliki
        calls = self.source.calls
        again = loader.load(self.scene, self.area)
        self.assertEqual(self.source.calls, calls)
        np.testing.assert_array_equal(again.scl, raster.scl)

    def test_lower_resolution_not_cached(self):
        from acquisition.scene_loader import SceneLoader

        loader = SceneLoader(self.source, self.cache)
        full = loader.load(self.scene, self.area, bands=("red", "nir"), use_cache=False)
        half = loader.load(self.scene, self.area, bands=("red", "nir"), resolution_m=20, use_cache=False)
        self.assertAlmostEqual(half.shape[0], full.shape[0] / 2, delta=1)
        self.assertAlmostEqual(half.shape[1], full.shape[1] / 2, delta=1)
        self.assertAlmostEqual(half.transform[0], 2 * full.transform[0], delta=0.1)  # piksel 20 m
        for got, expected in zip(half.bounds_wgs84, full.bounds_wgs84):
            self.assertAlmostEqual(got, expected, places=6)
        self.assertFalse(self.cache.exists() and any(self.cache.rglob("*.npz")))

    def test_red_added_for_infrared_only_index(self):
        """NDBI pobiera swir16 + nir; loader dobiera kanał czerwony do kontroli poprawki ESA."""
        from acquisition.scene_loader import SceneLoader
        raster = SceneLoader(self.source, self.cache).load(self.scene, self.area, bands=("swir16", "nir"),
                                                           resolution_m=20, use_cache=False)
        self.assertIn("red", raster.bands)
        self.assertEqual(raster.check_band, "red")

    def test_cloud_mask_percent(self):
        from acquisition.scene_loader import SceneLoader

        raster = SceneLoader(self.source, self.cache).load_cloud_mask(self.scene, self.area)
        self.assertEqual(raster.bands, {})
        # Granica chmury: y = ORIGIN_Y - SIZE_M/2; policz oczekiwany odsetek wierszy powyżej niej
        top_y = raster.transform[5]
        pixel = abs(raster.transform[4])
        boundary_y = ORIGIN_Y - SIZE_M / 2
        expected = 100 * np.clip((top_y - boundary_y) / (pixel * raster.shape[0]), 0, 1)
        self.assertAlmostEqual(raster.hidden_percent, expected, delta=1.0)
        self.assertGreater(raster.hidden_percent, 5)
        self.assertLess(raster.hidden_percent, 95)

    def test_image_export(self):
        from acquisition.scene_loader import SceneLoader
        from presentation.scene_image_exporter import SceneImageExporter

        raster = SceneLoader(self.source, self.cache).load(self.scene, self.area)
        exporter = SceneImageExporter(Path(self.tmp.name) / "out")
        self.assertTrue(exporter.save_true_color(raster).exists())
        self.assertTrue(exporter.save_with_cloud_mask(raster, self.area.name).exists())


class AreaSlugTest(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(AreaOfInterest.rzeszow().slug, "rzeszow")
        self.assertEqual(AreaOfInterest.zalew_rzeszowski().slug, "zalew_rzeszowski")


if __name__ == "__main__":
    unittest.main()

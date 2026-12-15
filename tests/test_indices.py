"""Testy wskaźników i szeregu czasowego — bez internetu (sztuczne wycinki)."""
import math
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from analysis.index_time_series import IndexTimeSeriesAnalyzer
from database.scene_repository import SceneRepository
from indices.factory import create_index
from indices.ndvi import NDVI
from model.area_of_interest import AreaOfInterest
from model.scene import Scene
from model.scene_raster import SCL_CLOUD_HIGH, SCL_SNOW, SCL_VEGETATION, SceneRaster


def raster_with(nir: float, red: float, scl_value=SCL_VEGETATION, shape=(4, 4), scene_id="x", date="2024-07-01"):
    scl = np.full(shape, scl_value, dtype=np.uint8)
    bands = {"nir": np.full(shape, nir, np.float32), "red": np.full(shape, red, np.float32)}
    return SceneRaster(scene_id=scene_id, date=date, scl=scl, bands=bands)


class IndexTest(unittest.TestCase):
    def test_ndvi_value(self):
        values = NDVI().compute(raster_with(nir=0.30, red=0.05))
        self.assertAlmostEqual(float(values[0, 0]), (0.30 - 0.05) / (0.30 + 0.05), places=5)

    def test_hidden_pixels_are_nan(self):
        raster = raster_with(nir=0.3, red=0.05)
        raster.scl[0, :] = SCL_CLOUD_HIGH
        raster.scl[1, :] = SCL_SNOW
        values = NDVI().compute(raster)
        self.assertTrue(np.isnan(values[:2]).all())
        self.assertTrue(np.isfinite(values[2:]).all())

    def test_polymorphism(self):
        for name, bands in (("ndvi", ("nir", "red")), ("ndbi", ("swir16", "nir")), ("ndwi", ("green", "nir"))):
            index = create_index(name)
            self.assertEqual(index.required_bands, bands)
            self.assertIn(bands[0], index.formula)

    def test_negative_reflectance_check(self):
        self.assertEqual(raster_with(nir=0.3, red=0.05).negative_reflectance_percent, 0)
        self.assertEqual(raster_with(nir=0.2, red=-0.04).negative_reflectance_percent, 100)


class ReflectanceCheckTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.red = rng.uniform(0.01, 0.15, (40, 40)).astype(np.float32)   # od ciemnej wody do dachów

    def raster(self, shift):
        r = raster_with(nir=0.3, red=0.05, shape=(40, 40))
        r.bands["red"] = self.red + np.float32(shift)
        r.bands["nir"] = r.bands["nir"] + np.float32(shift)
        return r

    def test_corrections(self):
        from acquisition.reflectance_check import ReflectanceCheck
        for shift, expected in ((0.0, 0.0), (-0.1, 0.1), (0.1, -0.1)):
            raster = self.raster(shift)
            self.assertAlmostEqual(ReflectanceCheck.apply(raster), expected)
            np.testing.assert_allclose(raster.bands["red"], self.red, atol=1e-6)

    def test_green_band_is_enough(self):
        """NDWI (green + nir) nie ma kanału czerwonego — kontrola działa na zielonym."""
        from acquisition.reflectance_check import ReflectanceCheck
        raster = raster_with(nir=0.3, red=0.05, shape=(40, 40))
        raster.bands = {"green": self.red - np.float32(0.1), "nir": np.full((40, 40), 0.2, np.float32)}
        self.assertEqual(raster.check_band, "green")
        self.assertAlmostEqual(ReflectanceCheck.apply(raster), 0.1)

    def test_infrared_only_is_not_judged(self):
        """W podczerwieni reguła nie działa — bez kanału widzialnego nic nie zmieniamy."""
        from acquisition.reflectance_check import ReflectanceCheck
        raster = raster_with(nir=0.3, red=0.05, shape=(40, 40))
        raster.bands = {"swir16": np.full((40, 40), 0.15, np.float32), "nir": np.full((40, 40), 0.12, np.float32)}
        self.assertIsNone(raster.check_band)
        self.assertEqual(ReflectanceCheck.apply(raster), 0.0)


class FakeLoader:
    """Udaje SceneLoader: NDVI zależy od miesiąca (wysokie latem), jedna scena prawie cała w chmurach."""

    def load(self, scene, area, bands, resolution_m, use_cache):
        assert resolution_m == 20 and use_cache is False
        month = scene.acquired.month
        nir = 0.20 + 0.15 * max(0.0, math.sin((month - 3) / 12 * 2 * math.pi))
        raster = raster_with(nir=nir, red=0.05, scene_id=scene.scene_id, date=scene.date, shape=(10, 10))
        if scene.scene_id == "cloudy":
            raster.scl[:8, :] = SCL_CLOUD_HIGH  # widać tylko 20%
        return raster


class TimeSeriesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = SceneRepository(Path(self.tmp.name) / "t.db")
        self.area = AreaOfInterest.rzeszow()
        scenes, day = [], datetime(2023, 1, 10, tzinfo=timezone.utc)
        for i in range(24):  # co ok. 30 dni przez 2 lata
            scenes.append(Scene(f"S2B_34UEA_{day:%Y%m%d}_0_L2A", day, "sentinel-2b", "34UEA", 5.0, "test"))
            day += timedelta(days=30)
        scenes.append(Scene("cloudy", datetime(2023, 7, 20, tzinfo=timezone.utc), "sentinel-2a", "34UEA", 5.0, "test"))
        self.repo.save_scenes(scenes, self.area)

    def tearDown(self):
        self.repo.close()
        self.tmp.cleanup()

    def test_update_and_series(self):
        analyzer = IndexTimeSeriesAnalyzer(FakeLoader(), self.repo)
        index = NDVI()
        self.assertEqual(analyzer.update(self.area, "test", index, "2023-01-01", "2024-12-31", 20), 25)
        self.assertEqual(analyzer.update(self.area, "test", index, "2023-01-01", "2024-12-31", 20), 0)

        series = analyzer.series(self.area, "test", index, min_valid_pct=70)
        self.assertEqual(len(series.scenes), 24)                    # scena "cloudy" odrzucona
        profile = series.monthly_profile["median"]
        self.assertGreater(profile["cze"], profile["sty"])          # latem zieleniej
        self.assertEqual(list(series.summer_by_year.index), [2023, 2024])


    def test_recompute_selected_dates(self):
        analyzer = IndexTimeSeriesAnalyzer(FakeLoader(), self.repo)
        analyzer.update(self.area, "test", NDVI(), "2023-01-01", "2024-12-31", 20)
        removed = self.repo.delete_index_results_for_dates(self.area, "NDVI", ["2023-01-10", "2023-02-09"])
        self.assertEqual(removed, 2)
        self.assertEqual(analyzer.update(self.area, "test", NDVI(), "2023-01-01", "2024-12-31", 20), 2)

    def test_report_without_summer_scenes(self):
        from presentation.index_report import IndexReport

        analyzer = IndexTimeSeriesAnalyzer(FakeLoader(), self.repo)
        analyzer.update(self.area, "test", NDVI(), "2023-10-01", "2023-12-31", 20)
        series = analyzer.series(self.area, "test", NDVI(), min_valid_pct=70)
        self.assertTrue(series.summer_by_year.empty)
        charts = IndexReport(series, Path(self.tmp.name) / "out").save_charts()
        self.assertEqual(len(charts), 2)   # bez wykresu lat — nie ma scen z lata


if __name__ == "__main__":
    unittest.main()

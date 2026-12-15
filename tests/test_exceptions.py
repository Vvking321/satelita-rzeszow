"""Testy własnych wyjątków: hierarchia, zamiana błędów bibliotek, odporność pętli i obsługa w aplikacji."""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import requests

from exceptions import (DataSourceError, IncompatibleDataError, InvalidAreaError, MissingBandError,
                        NoScenesError, PixelDownloadNotSupportedError, SatelliteProjectError,
                        UnknownOptionError)
from model.area_of_interest import AreaOfInterest
from model.scene import Scene
from tests.test_indices import raster_with


class HierarchyTest(unittest.TestCase):
    def test_all_inherit_from_base(self):
        for error in (InvalidAreaError, UnknownOptionError, DataSourceError, PixelDownloadNotSupportedError,
                      MissingBandError, NoScenesError, IncompatibleDataError):
            self.assertTrue(issubclass(error, SatelliteProjectError), error)
        self.assertTrue(issubclass(PixelDownloadNotSupportedError, DataSourceError))

    def test_compatible_with_builtin_exceptions(self):
        with self.assertRaises(ValueError):                 # InvalidAreaError to też ValueError
            AreaOfInterest("zły", 22.0, 50.0, 21.0, 51.0)
        with self.assertRaises(UnknownOptionError) as caught:
            AreaOfInterest.by_name("atlantyda")
        self.assertEqual(caught.exception.name, "atlantyda")
        self.assertIn("rzeszow", caught.exception.available)

    def test_factories(self):
        from data_sources.factory import create_data_source
        from indices.factory import create_index
        with self.assertRaises(UnknownOptionError):
            create_data_source("google")
        with self.assertRaises(UnknownOptionError):
            create_index("xyz")

    def test_missing_band(self):
        with self.assertRaises(MissingBandError):
            raster_with(nir=0.3, red=0.05).band("swir16")


class BrokenSession:
    """Udaje requests.Session, która zawsze kończy się błędem."""

    def __init__(self, error):
        self.error = error
        self.headers = {}

    def post(self, *args, **kwargs):
        raise self.error

    get = post


class Http500:
    def raise_for_status(self):
        raise requests.HTTPError("500 Server Error")


class DataSourceErrorTest(unittest.TestCase):
    def test_no_internet(self):
        from data_sources.earth_search_source import EarthSearchSource
        source = EarthSearchSource(BrokenSession(requests.ConnectionError("brak sieci")))
        with self.assertRaises(DataSourceError) as caught:
            source.search(AreaOfInterest.rzeszow(), "2024-01-01", "2024-01-31")
        self.assertIsInstance(caught.exception.__cause__, requests.ConnectionError)  # przyczyna zachowana

    def test_server_error(self):
        from data_sources.earth_search_source import EarthSearchSource

        class Session(BrokenSession):
            def get(self, *args, **kwargs):
                return Http500()

        with self.assertRaises(DataSourceError):
            EarthSearchSource(Session(None)).get_band_files("A")

    def test_copernicus_pixels_not_supported(self):
        from acquisition.scene_loader import SceneLoader
        from data_sources.copernicus_source import CopernicusSource
        with self.assertRaises(PixelDownloadNotSupportedError):
            SceneLoader(CopernicusSource(), Path(tempfile.gettempdir()))

    def test_broken_raster_file(self):
        from acquisition.scene_loader import SceneLoader
        from data_sources.data_source import BandFile

        class Source:
            name = "test"
            supports_pixel_download = True

            def get_band_files(self, scene_id):
                return {b: BandFile(b, "/nie/ma/takiego/pliku.tif", 0.0001, 0)
                        for b in ("blue", "green", "red", "nir", "swir16", "scl")}

        scene = Scene("X", datetime(2024, 7, 1, tzinfo=timezone.utc), "sentinel-2b", "34UEA", 0, "test")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(DataSourceError):
                SceneLoader(Source(), Path(tmp)).load(scene, AreaOfInterest.rzeszow())


class LoopResilienceTest(unittest.TestCase):
    """Błąd jednego zdjęcia nie przerywa pracy, ale błąd w kodzie nie jest ukrywany."""

    def setUp(self):
        from database.scene_repository import SceneRepository
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = SceneRepository(Path(self.tmp.name) / "t.db")
        self.area = AreaOfInterest.rzeszow()
        scenes = [Scene(f"S2B_34UEA_202407{d:02d}_0_L2A", datetime(2024, 7, d, tzinfo=timezone.utc),
                        "sentinel-2b", "34UEA", 5.0, "test") for d in (1, 11, 21)]
        self.repo.save_scenes(scenes, self.area)

    def tearDown(self):
        self.repo.close()
        self.tmp.cleanup()

    def test_one_failing_scene_is_skipped(self):
        from acquisition.local_cloud_estimator import LocalCloudEstimator

        class Loader:
            def load_cloud_mask(self, scene, area):
                if "20240711" in scene.scene_id:
                    raise DataSourceError("przerwane połączenie")
                return raster_with(nir=0.3, red=0.05)

        result = LocalCloudEstimator(Loader(), self.repo).run(self.area, "test", "2024-01-01", "2024-12-31",
                                                              80, 20, progress=lambda *a: None)
        self.assertEqual((result.checked, result.failed), (2, 1))

    def test_programming_error_is_not_hidden(self):
        from analysis.index_time_series import IndexTimeSeriesAnalyzer
        from indices.ndvi import NDVI

        class BuggyLoader:
            def load(self, *args, **kwargs):
                raise TypeError("błąd w kodzie")

        with self.assertRaises(TypeError):
            IndexTimeSeriesAnalyzer(BuggyLoader(), self.repo).update(
                self.area, "test", NDVI(), "2024-01-01", "2024-12-31", 20, progress=lambda *a: None)

    def test_no_scenes_for_season(self):
        from analysis.season_composite import SeasonCompositeBuilder
        builder = SeasonCompositeBuilder(None, self.repo, Path(self.tmp.name) / "c")
        with self.assertRaises(NoScenesError):
            builder.build(self.area, "test", 2019, max_cloud=20, progress=lambda *a: None)

    def test_incompatible_composites(self):
        from analysis.change_detector import BuiltUpClassifier, ChangeDetector
        from analysis.season_composite import SeasonComposite

        def composite(size):
            return SeasonComposite(2018, np.zeros((size, size)), np.zeros((size, size)),
                                   np.zeros((size, size, 3)), np.zeros((size, size), np.uint8))
        with self.assertRaises(IncompatibleDataError):
            ChangeDetector(BuiltUpClassifier()).compare(composite(4), composite(5))


class AppErrorHandlingTest(unittest.TestCase):
    def test_app_shows_message_instead_of_crash(self):
        from streamlit.testing.v1 import AppTest

        def app():
            from exceptions import DataSourceError, NoScenesError
            from gui.satellite_app import SatelliteApp

            class OfflineTab:
                def render(self):
                    raise DataSourceError("brak internetu")

            class EmptyTab:
                def render(self):
                    raise NoScenesError("brak zdjęć")

            SatelliteApp._render_safely(OfflineTab())
            SatelliteApp._render_safely(EmptyTab())

        at = AppTest.from_function(app).run()
        self.assertEqual(len(at.exception), 0)
        messages = [e.value for e in at.error]
        self.assertTrue(any("DataSourceError" in m and "brak internetu" in m for m in messages))
        self.assertTrue(any("NoScenesError" in m for m in messages))


if __name__ == "__main__":
    unittest.main()

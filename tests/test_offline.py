"""
Testy działające bez internetu: zamiast prawdziwego serwera STAC podstawiamy
"udawaną" sesję HTTP, która zwraca odpowiedzi w tym samym formacie.

Uruchomienie:  python -m unittest discover tests
"""
import tempfile
import unittest
from pathlib import Path

from acquisition.availability_checker import AvailabilityChecker
from data_sources.copernicus_source import CopernicusSource
from data_sources.earth_search_source import EarthSearchSource
from database.scene_repository import SceneRepository
from model.area_of_interest import AreaOfInterest
from model.scene import Scene


def earth_search_item(scene_id, dt, cloud, platform="sentinel-2b", tile="34UEA"):
    return {"type": "Feature", "id": scene_id,
            "properties": {"datetime": dt, "eo:cloud_cover": cloud, "platform": platform,
                           "grid:code": f"MGRS-{tile}"},
            "assets": {"thumbnail": {"href": f"https://example/{scene_id}.jpg"}}}


def copernicus_item(scene_id, dt, cloud):
    # brak platform i grid:code — muszą zostać odczytane z identyfikatora
    return {"type": "Feature", "id": scene_id,
            "properties": {"datetime": dt, "eo:cloud_cover": cloud}, "assets": {}}


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class FakeSession:
    """Udaje requests.Session: zwraca kolejne strony wyników i zapisuje zapytania."""

    def __init__(self, pages):
        self.pages = list(pages)
        self.headers = {}
        self.calls = []

    def post(self, url, json=None, timeout=None):
        self.calls.append(("POST", url, json))
        return FakeResponse(self.pages.pop(0))

    def get(self, url, timeout=None):
        self.calls.append(("GET", url, None))
        return FakeResponse(self.pages.pop(0))


class SceneParsingTest(unittest.TestCase):
    def test_earth_search_item(self):
        scene = Scene.from_stac_item(
            earth_search_item("S2B_34UEA_20230615_0_L2A", "2023-06-15T09:46:01Z", 12.5), "earth-search")
        self.assertEqual(scene.date, "2023-06-15")
        self.assertEqual(scene.tile, "34UEA")
        self.assertEqual(scene.platform, "sentinel-2b")
        self.assertTrue(scene.is_usable(20))
        self.assertFalse(scene.is_usable(10))

    def test_copernicus_item_fields_from_id(self):
        scene = Scene.from_stac_item(copernicus_item(
            "S2C_MSIL2A_20250704T093051_N0511_R136_T34UEA_20250704T120000",
            "2025-07-04T09:30:51.024Z", 3.0), "copernicus")
        self.assertEqual(scene.platform, "sentinel-2c")
        self.assertEqual(scene.tile, "34UEA")

    def test_invalid_area(self):
        with self.assertRaises(ValueError):
            AreaOfInterest("zły", 22.0, 50.0, 21.0, 51.0)


class DataSourceTest(unittest.TestCase):
    def test_pagination_post_and_get(self):
        area = AreaOfInterest.rzeszow()
        pages = [
            {"features": [earth_search_item("A", "2023-01-02T09:00:00Z", 5)],
             "links": [{"rel": "next", "href": "https://x/search", "method": "POST", "body": {"next": "t1"}}]},
            {"features": [earth_search_item("B", "2023-01-05T09:00:00Z", 80)],
             "links": [{"rel": "next", "href": "https://x/search?token=t2"}]},
            {"features": [earth_search_item("C", "2023-01-07T09:00:00Z", 15)], "links": []},
        ]
        session = FakeSession(pages)
        scenes = EarthSearchSource(session).search(area, "2023-01-01", "2023-01-31")

        self.assertEqual([s.scene_id for s in scenes], ["A", "B", "C"])
        first_query = session.calls[0][2]
        self.assertEqual(first_query["bbox"], area.bbox)
        self.assertEqual(first_query["collections"], ["sentinel-2-l2a"])
        self.assertEqual([c[0] for c in session.calls], ["POST", "POST", "GET"])

    def test_band_files_offset(self):
        def item(offset_applied):
            assets = {name: {"href": f"https://x/{name}.tif",
                             "raster:bands": [{"scale": 0.0001, "offset": -0.1}] if name != "scl" else [{}]}
                      for name in ("blue", "green", "red", "nir", "swir16", "scl")}
            return {"id": "A", "properties": {"earthsearch:boa_offset_applied": offset_applied}, "assets": assets}

        files = EarthSearchSource(FakeSession([item(False)])).get_band_files("A")
        self.assertEqual(files["red"].offset, -0.1)
        self.assertEqual(files["scl"].scale, 1.0)
        files = EarthSearchSource(FakeSession([item(True)])).get_band_files("A")
        self.assertEqual(files["red"].offset, 0.0)   # offset już zastosowany — nie odejmujemy drugi raz

    def test_copernicus_url(self):
        source = CopernicusSource(FakeSession([{"features": [], "links": []}]))
        source.search(AreaOfInterest.rzeszow(), "2024-01-01", "2024-01-31")
        self.assertTrue(source._session.calls[0][1].startswith("https://stac.dataspace.copernicus.eu"))


class AvailabilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = SceneRepository(Path(self.tmp.name) / "test.db")
        self.area = AreaOfInterest.rzeszow()

    def tearDown(self):
        self.repo.close()
        self.tmp.cleanup()

    def test_update_summary_and_cache(self):
        items = [
            earth_search_item("S1", "2023-03-01T09:40:00Z", 10, tile="34UEA"),
            earth_search_item("S2", "2023-03-01T09:40:05Z", 60, tile="34UFA"),  # ten sam dzień, inny kafel
            earth_search_item("S3", "2023-03-06T09:40:00Z", 90),
            earth_search_item("S4", "2023-04-10T09:40:00Z", 2, platform="sentinel-2a"),
        ]
        session = FakeSession([{"features": items, "links": []}])
        checker = AvailabilityChecker(EarthSearchSource(session), self.repo)

        self.assertEqual(checker.update(self.area, "2023-01-01", "2023-12-31"), 4)
        summary = checker.summarize(self.area, "2023-01-01", "2023-12-31", max_cloud=20)

        self.assertEqual(summary.total_days, 3)        # 2 sceny z 1 marca = 1 dzień
        self.assertEqual(summary.usable_days, 2)
        self.assertEqual(summary.usable_by_month.loc[2023, "mar"], 1)
        self.assertEqual(summary.usable_by_month.loc[2023, "kwi"], 1)
        self.assertEqual(summary.latest_usable.scene_id, "S4")
        self.assertEqual(summary.longest_gap_days, 40)

        # Drugie uruchomienie: zakończony rok 2023 jest w bazie, więc brak zapytań do API
        self.assertEqual(checker.update(self.area, "2023-01-01", "2023-12-31"), 0)
        self.assertEqual(len(session.calls), 1)

    def test_reprocessed_duplicates_are_ignored(self):
        items = [
            earth_search_item("S2B_34UEA_20190507_0_L2A", "2019-05-07T09:40:00Z", 50),
            earth_search_item("S2B_34UEA_20190507_1_L2A", "2019-05-07T09:40:00Z", 8),
            earth_search_item("S2A_34UEA_20190509_0_L2A", "2019-05-09T09:40:00Z", 30, platform="sentinel-2a"),
        ]
        checker = AvailabilityChecker(EarthSearchSource(FakeSession([{"features": items, "links": []}])), self.repo)
        checker.update(self.area, "2019-01-01", "2019-12-31")

        scenes = self.repo.get_scenes(self.area, "earth-search")
        self.assertEqual([s.scene_id for s in scenes], ["S2A_34UEA_20190509_0_L2A", "S2B_34UEA_20190507_1_L2A"])
        days = checker.summarize(self.area, "2019-01-01", "2019-12-31", 20).days
        self.assertEqual(days["scenes_that_day"].tolist(), [1, 1])


if __name__ == "__main__":
    unittest.main()

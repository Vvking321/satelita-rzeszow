"""Test fasady aplikacji (SatelliteProject) — bez internetu, na udawanym serwerze STAC."""
import tempfile
import unittest
from pathlib import Path

from data_sources.earth_search_source import EarthSearchSource
from model.area_of_interest import AreaOfInterest
from tests.test_offline import FakeSession, earth_search_item


class SatelliteProjectTest(unittest.TestCase):
    def test_download_and_availability(self):
        from gui.project import SatelliteProject

        items = [earth_search_item("S2B_34UEA_20240601_0_L2A", "2024-06-01T09:40:00Z", 5),
                 earth_search_item("S2B_34UEA_20240611_0_L2A", "2024-06-11T09:40:00Z", 90)]
        pages = [{"features": items if year == 2024 else [], "links": []} for year in range(2018, 2027)]
        with tempfile.TemporaryDirectory() as tmp:
            project = SatelliteProject(AreaOfInterest.rzeszow(), EarthSearchSource(FakeSession(pages)),
                                       db_path=Path(tmp) / "t.db", cache_dir=Path(tmp) / "c",
                                       output_dir=Path(tmp) / "o")
            project.end_date = "2026-12-13"
            calls = []
            new = project.download_scene_list(progress=lambda done, total, msg: calls.append((done, total)))

            self.assertEqual(new, 2)
            self.assertEqual(calls[-1][0], calls[-1][1])          # pasek doszedł do końca
            self.assertEqual(project.availability().usable_days, 1)
            status = project.cloud_check_status()                  # 5% -> czeka, 90% -> pominięte
            self.assertEqual((status.checked, status.waiting, status.skipped), (0, 1, 1))
            self.assertEqual([s.date for s in project.usable_scenes()], ["2024-06-01"])
            self.assertTrue(project.index_series("ndvi").scenes.empty)

            scene = project.usable_scenes()[0]
            cached = Path(tmp) / "c" / "rzeszow" / f"{scene.scene_id}.npz"
            cached.parent.mkdir(parents=True)
            cached.write_bytes(b"x")
            self.assertTrue(project.is_downloaded(scene))
            project.forget_scene(scene)
            self.assertFalse(project.is_downloaded(scene))


if __name__ == "__main__":
    unittest.main()

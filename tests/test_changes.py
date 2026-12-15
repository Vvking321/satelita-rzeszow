"""
Testy etapu 4 na sztucznym "mieście" 20 x 20 pikseli:
  kolumny 0–4   pole: zielone w czerwcu, gołe po żniwach w sierpniu  -> NIE zabudowa
  kolumny 5–9   droga: zawsze szara                                -> zabudowa w obu latach
  kolumny 10–14 nowe osiedle: łąka w 2018, beton w 2026            -> nowa zabudowa
  kolumny 15–19 woda                                               -> NIE zabudowa
"""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from analysis.change_detector import BuiltUpClassifier, ChangeDetector, remove_isolated
from analysis.season_composite import SeasonCompositeBuilder
from database.scene_repository import SceneRepository
from model.area_of_interest import AreaOfInterest
from model.scene import Scene
from model.scene_raster import SCL_CLOUD_HIGH, SCL_VEGETATION, SceneRaster

SHAPE = (20, 20)


class FakeLoader:
    def __init__(self):
        self.calls = 0

    def load(self, scene, area, bands, resolution_m, use_cache):
        self.calls += 1
        year, month = scene.acquired.year, scene.acquired.month
        red, nir, green = (np.full(SHAPE, 0.10, np.float32) for _ in range(3))
        nir[:] = 0.15                                   # domyślnie: szare (NDVI ~0.2)
        if month == 6:                                  # pole zielone tylko w czerwcu
            red[:, 0:5], nir[:, 0:5] = 0.04, 0.40
        if year == 2018:                                # łąka przed budową osiedla
            red[:, 10:15], nir[:, 10:15] = 0.04, 0.35
        green[:, 15:20], nir[:, 15:20], red[:, 15:20] = 0.08, 0.02, 0.05   # woda: NDWI > 0, NDVI < 0
        scl = np.full(SHAPE, SCL_VEGETATION, np.uint8)
        if scene.acquired.day == 20:                    # jedno zdjęcie z chmurą na górnej połowie
            scl[:10, :] = SCL_CLOUD_HIGH
        return SceneRaster(scene.scene_id, scene.date, scl,
                           {"red": red, "nir": nir, "green": green, "blue": red.copy()},
                           transform=(20.0, 0, 0, 0, -20.0, 0), bounds_wgs84=(21.9, 49.98, 22.09, 50.1))


class ChangeDetectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = SceneRepository(Path(self.tmp.name) / "t.db")
        self.area = AreaOfInterest.rzeszow()
        scenes = []
        for year in (2018, 2026):
            for month, day in ((6, 10), (7, 20), (8, 5), (8, 25), (1, 15)):   # styczeń poza sezonem
                when = datetime(year, month, day, tzinfo=timezone.utc)
                scenes.append(Scene(f"S2B_34UEA_{when:%Y%m%d}_0_L2A", when, "sentinel-2b", "34UEA", 5.0, "test"))
        self.repo.save_scenes(scenes, self.area)
        self.loader = FakeLoader()
        self.builder = SeasonCompositeBuilder(self.loader, self.repo, Path(self.tmp.name) / "composites")

    def tearDown(self):
        self.repo.close()
        self.tmp.cleanup()

    def build(self, year):
        return self.builder.build(self.area, "test", year, max_cloud=20, progress=lambda *a: None)

    def test_composite(self):
        composite = self.build(2018)
        self.assertEqual(len(composite.scene_ids), 4)            # bez stycznia
        self.assertGreater(composite.max_ndvi[0, 2], 0.7)         # pole: maks. z czerwca
        self.assertEqual(composite.observations[0, 0], 3)         # górna połowa: raz pod chmurą
        self.assertEqual(composite.observations[15, 0], 4)
        self.assertAlmostEqual(composite.pixel_area_ha, 0.04)

        calls = self.loader.calls
        self.build(2018)                                          # drugi raz z dysku
        self.assertEqual(self.loader.calls, calls)

    def test_change(self):
        result = ChangeDetector(BuiltUpClassifier(0.45, 3)).compare(self.build(2018), self.build(2026))
        self.assertFalse(result.built_after[:, 0:5].any())        # pole to nie beton
        self.assertTrue(result.built_before[:, 5:10].all())       # droga w obu latach
        self.assertTrue(result.new_built[:, 10:15].all())         # nowe osiedle
        self.assertFalse(result.new_built[:, :10].any())
        self.assertFalse(result.built_after[:, 15:20].any())      # woda to nie zabudowa
        self.assertAlmostEqual(result.new_ha, 20 * 5 * 0.04)      # 100 pikseli = 4 ha
        self.assertAlmostEqual(result.removed_ha, 0)

    def test_remove_isolated(self):
        mask = np.zeros((5, 5), bool)
        mask[0, 0] = True                     # samotny piksel -> usunięty
        mask[2:5, 2:5] = True                 # zwarty obszar -> zostaje
        cleaned = remove_isolated(mask)
        self.assertFalse(cleaned[0, 0])
        self.assertTrue(cleaned[2:5, 2:5].all())


if __name__ == "__main__":
    unittest.main()

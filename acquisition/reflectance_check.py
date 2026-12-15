"""
Kontrola jakości odbicia: czy poprawka ESA (offset -0,1) została uwzględniona dokładnie raz.

Metadane w katalogu nie zawsze zgadzają się z tym, jak zapisano plik. Dlatego sprawdzamy
same dane. W mieście zawsze są ciemne piksele (rzeka, cienie, las), więc w kanale
widzialnym (czerwony, zielony albo niebieski) najciemniejsze widoczne piksele powinny mieć
odbicie bliskie zeru:

  * dużo pikseli z odbiciem UJEMNYM  -> offset odjęto dwa razy -> dodajemy 0,1 z powrotem,
  * nawet najciemniejszy 1% powyżej 0,08 -> offsetu zabrakło    -> odejmujemy 0,1.

Odbicie fizycznie nie może być ujemne, a ciemna woda czy cień nie odbijają 8% światła,
więc oba przypadki są łatwe do rozpoznania. W podczerwieni (nir, swir16) ta reguła NIE działa —
tam nawet najciemniejsze piksele odbijają ok. 0,10 — dlatego SceneLoader dla NDBI
(swir16 + nir) dobiera kanał czerwony tylko do tej kontroli.
"""
import numpy as np

from model.scene_raster import SceneRaster

ESA_OFFSET = 0.1
MAX_NEGATIVE_PERCENT = 10.0
MAX_DARKEST_REFLECTANCE = 0.08


class ReflectanceCheck:
    @staticmethod
    def needed_correction(raster: SceneRaster) -> float:
        """Ile dodać do wszystkich kanałów: +0,1, -0,1 albo 0 (dane w porządku)."""
        if raster.check_band is None:           # brak kanału widzialnego — nie da się ocenić
            return 0.0
        values = raster.bands[raster.check_band][raster.clear_mask]
        values = values[np.isfinite(values)]
        if values.size < 100:                   # za mało widocznych pikseli, żeby ocenić
            return 0.0
        if raster.negative_reflectance_percent > MAX_NEGATIVE_PERCENT:
            return +ESA_OFFSET
        if np.percentile(values, 1) > MAX_DARKEST_REFLECTANCE:
            return -ESA_OFFSET
        return 0.0

    @classmethod
    def apply(cls, raster: SceneRaster) -> float:
        """Poprawia kanały w miejscu i zwraca zastosowaną korektę (zapisywaną w raster.offset_correction)."""
        correction = cls.needed_correction(raster)
        if correction:
            for name in raster.bands:
                raster.bands[name] = raster.bands[name] + np.float32(correction)
        raster.offset_correction = correction
        return correction

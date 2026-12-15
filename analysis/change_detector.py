"""
Analiza C: gdzie przybyło zabudowy między dwoma latami.

Zabudowa = piksel, który przez całe lato ANI RAZU się nie zazielenił
(maksymalny NDVI z sezonu poniżej progu) i nie jest wodą (mediana NDWI ≤ 0).
Dzięki temu pole po żniwach nie zostanie wzięte za beton — w czerwcu było zielone.

Porównujemy dwa obrazy sezonu (np. lato 2018 i lato 2026) piksel po pikselu:
  nowa zabudowa      = zabudowa w roku "po" i NIE zabudowa w roku "przed",
  zniknięta zabudowa = odwrotnie (zwykle mało — np. rozbiórki, ale też błędy klasyfikacji).
"""
from dataclasses import dataclass

import numpy as np

import config
from exceptions import IncompatibleDataError
from analysis.season_composite import SeasonComposite


def remove_isolated(mask: np.ndarray, min_neighbors: int = 2) -> np.ndarray:
    """
    Usuwa pojedyncze, odosobnione piksele (zwykle szum): piksel zostaje, jeśli wśród
    8 sąsiadów co najmniej `min_neighbors` też jest zaznaczonych.
    """
    padded = np.pad(mask.astype(np.uint8), 1)
    h, w = mask.shape
    neighbors = sum(padded[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                    for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0))
    return mask & (neighbors >= min_neighbors)


class BuiltUpClassifier:
    """Zamienia obraz sezonu na mapę: zabudowa tak / nie."""

    def __init__(self, max_ndvi_threshold: float = config.BUILT_UP_MAX_NDVI,
                 min_observations: int = config.MIN_OBSERVATIONS):
        self.max_ndvi_threshold = max_ndvi_threshold
        self.min_observations = min_observations

    def known(self, composite: SeasonComposite) -> np.ndarray:
        """Piksele widoczne wystarczająco często, żeby coś o nich powiedzieć."""
        return composite.observations >= self.min_observations

    def built_up(self, composite: SeasonComposite) -> np.ndarray:
        with np.errstate(invalid="ignore"):
            not_green = composite.max_ndvi < self.max_ndvi_threshold
            not_water = ~(composite.median_ndwi > 0)
        return self.known(composite) & not_green & not_water


@dataclass
class ChangeResult:
    before: SeasonComposite
    after: SeasonComposite
    built_before: np.ndarray
    built_after: np.ndarray
    known: np.ndarray          # piksele znane w obu latach — tylko je porównujemy
    threshold: float

    @property
    def new_built(self) -> np.ndarray:
        return remove_isolated(self.known & self.built_after & ~self.built_before)

    @property
    def removed_built(self) -> np.ndarray:
        return remove_isolated(self.known & self.built_before & ~self.built_after)

    def _ha(self, mask: np.ndarray) -> float:
        return float(mask.sum()) * self.after.pixel_area_ha

    @property
    def built_before_ha(self) -> float:
        return self._ha(self.known & self.built_before)

    @property
    def built_after_ha(self) -> float:
        return self._ha(self.known & self.built_after)

    @property
    def new_ha(self) -> float:
        return self._ha(self.new_built)

    @property
    def removed_ha(self) -> float:
        return self._ha(self.removed_built)

    @property
    def net_change_percent(self) -> float:
        return 100 * (self.built_after_ha - self.built_before_ha) / self.built_before_ha if self.built_before_ha else 0.0

    @property
    def known_percent(self) -> float:
        return 100 * float(self.known.mean())


class ChangeDetector:
    def __init__(self, classifier: BuiltUpClassifier):
        self._classifier = classifier

    def compare(self, before: SeasonComposite, after: SeasonComposite) -> ChangeResult:
        if before.max_ndvi.shape != after.max_ndvi.shape:
            raise IncompatibleDataError("Obrazy lata mają różne rozmiary — zbuduj je dla tego samego obszaru.")
        c = self._classifier
        return ChangeResult(
            before=before, after=after,
            built_before=c.built_up(before), built_after=c.built_up(after),
            known=c.known(before) & c.known(after), threshold=c.max_ndvi_threshold,
        )

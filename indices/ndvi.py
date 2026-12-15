from indices.spectral_index import SpectralIndex


class NDVI(SpectralIndex):
    """
    Normalized Difference Vegetation Index — wskaźnik zieleni.

    Zdrowe liście silnie odbijają bliską podczerwień (nir) i pochłaniają
    czerwień (red), więc im więcej roślinności, tym wyższa wartość.
    Orientacyjnie: woda < 0, beton i dachy 0–0.2, trawa i pola 0.3–0.6, las > 0.7.
    """

    name = "NDVI"
    description = "wskaźnik zieleni (roślinność)"
    full_name = "Normalized Difference Vegetation Index — znormalizowany wskaźnik roślinności"
    value_guide = [
        ("poniżej 0", "woda"),
        ("0 – 0,2", "beton, dachy, asfalt, goła ziemia"),
        ("0,2 – 0,5", "trawniki, pola, ogródki"),
        ("powyżej 0,5", "gęsta zieleń, las, zboże w pełni wzrostu"),
    ]
    band_a = "nir"
    band_b = "red"

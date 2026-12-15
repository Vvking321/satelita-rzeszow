from indices.spectral_index import SpectralIndex


class NDWI(SpectralIndex):
    """
    Normalized Difference Water Index (wg McFeetersa) — wskaźnik wody.

    Woda odbija światło zielone, a niemal całkowicie pochłania bliską podczerwień.
    Wartości dodatnie oznaczają wodę — przyda się do Zalewu Rzeszowskiego.
    """

    name = "NDWI"
    description = "wskaźnik wody"
    full_name = "Normalized Difference Water Index — znormalizowany wskaźnik wody"
    value_guide = [
        ("poniżej −0,3", "roślinność, suchy ląd"),
        ("−0,3 – 0", "zabudowa, wilgotna gleba"),
        ("powyżej 0", "woda (rzeka, zalew, stawy)"),
    ]
    band_a = "green"
    band_b = "nir"

from indices.spectral_index import SpectralIndex


class NDBI(SpectralIndex):
    """
    Normalized Difference Built-up Index — wskaźnik zabudowy.

    Beton, asfalt i dachy odbijają więcej podczerwieni krótkofalowej (swir16)
    niż bliskiej podczerwieni (nir); roślinność odwrotnie.
    Wartości dodatnie sugerują zabudowę, ujemne roślinność lub wodę.
    """

    name = "NDBI"
    description = "wskaźnik zabudowy (beton, dachy, asfalt)"
    full_name = "Normalized Difference Built-up Index — znormalizowany wskaźnik zabudowy"
    value_guide = [
        ("poniżej −0,2", "roślinność"),
        ("−0,2 – 0", "teren mieszany, woda"),
        ("powyżej 0", "zabudowa, asfalt — ale też goła ziemia, np. pola po żniwach"),
    ]
    band_a = "swir16"
    band_b = "nir"

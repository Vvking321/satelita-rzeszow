"""
Własne wyjątki projektu — wszystkie w jednym miejscu.

Hierarchia (każdy dziedziczy po SatelliteProjectError):

    SatelliteProjectError                 ← "błąd naszego projektu" (łapiemy go w aplikacji i w main.py)
    ├── InvalidAreaError                  ← zły prostokąt obszaru (np. min > max)
    ├── UnknownOptionError                ← nieznana nazwa obszaru / źródła / wskaźnika
    ├── DataSourceError                   ← problem z serwerem zdjęć albo z internetem
    │   └── PixelDownloadNotSupportedError← to źródło nie pozwala pobierać pikseli bez logowania
    ├── MissingBandError                  ← zdjęcie nie ma potrzebnego kanału
    ├── NoScenesError                     ← brak zdjęć do analizy (np. z lata danego roku)
    └── IncompatibleDataError             ← dane nie pasują do siebie (np. różne rozmiary obrazów)

Własne wyjątki:
  * Od razu widać, CZYJ to błąd: "except SatelliteProjectError" łapie tylko przewidziane
    problemy projektu, a prawdziwe błędy w kodzie (np. literówka -> NameError) nie są ukrywane.
  * Błędy bibliotek (requests, rasterio) zamieniamy na DataSourceError na granicy z biblioteką
    ("raise ... from error" zachowuje oryginalną przyczynę do debugowania).
  * Aplikacja może pokazać czytelny komunikat zamiast długiego śladu stosu (traceback).

Niektóre dziedziczą też po wbudowanych wyjątkach Pythona (ValueError, LookupError),
bo znaczą to samo — kod, który łapie np. ValueError, dalej działa.
"""


class SatelliteProjectError(Exception):
    """Klasa bazowa wszystkich przewidzianych błędów projektu."""


class InvalidAreaError(SatelliteProjectError, ValueError):
    """Niepoprawny prostokąt obszaru."""


class UnknownOptionError(SatelliteProjectError, ValueError):
    """Podano nazwę (obszaru, źródła, wskaźnika), której program nie zna."""

    def __init__(self, kind: str, name: str, available):
        self.kind = kind
        self.name = name
        self.available = list(available)
        super().__init__(f"Nieznany {kind} '{name}'. Dostępne: {', '.join(self.available)}")


class DataSourceError(SatelliteProjectError):
    """Nie udało się pobrać danych: brak internetu, błąd serwera, uszkodzony plik."""


class PixelDownloadNotSupportedError(DataSourceError):
    """Źródło pozwala przeszukiwać katalog, ale nie pobierać pikseli bez logowania."""


class MissingBandError(SatelliteProjectError, LookupError):
    """Zdjęcie nie ma kanału, którego potrzebuje analiza."""


class NoScenesError(SatelliteProjectError):
    """Brak zdjęć spełniających warunki analizy."""


class IncompatibleDataError(SatelliteProjectError, ValueError):
    """Dane nie pasują do siebie (np. obrazy lata o różnych rozmiarach)."""

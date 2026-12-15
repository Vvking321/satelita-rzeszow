"""
Ustawienia projektu w jednym miejscu.

Jeśli prowadzący zapyta "gdzie zmienić obszar / daty / próg chmur?" — tutaj.
"""
from pathlib import Path

# --- Ścieżki --------------------------------------------------------------
PROJECT_DIR = Path(__file__).parent
DATA_DIR = PROJECT_DIR / "data"
OUTPUT_DIR = PROJECT_DIR / "output"
DATABASE_PATH = DATA_DIR / "satelita.db"

# --- Zakres analizy -------------------------------------------------------
# Archiwum L2A w Earth Search jest pełne dopiero od wiosny 2018 r.
# (w 2017 r. tylko 49 dni ze zdjęciem, od 2019 r. ok. 145 dni rocznie).
DEFAULT_START_DATE = "2018-04-01"
DEFAULT_END_DATE = None  # None = do dzisiaj

# Scena jest "użyteczna", jeśli zachmurzenie kafla nie przekracza tego progu (%).
MAX_CLOUD_COVER = 20.0

# --- Źródła danych (katalogi STAC) ---------------------------------------
EARTH_SEARCH_URL = "https://earth-search.aws.element84.com/v1"
COPERNICUS_STAC_URL = "https://stac.dataspace.copernicus.eu/v1"
SENTINEL2_COLLECTION = "sentinel-2-l2a"

# --- Pobieranie pikseli (etap 2) -----------------------------------------
CACHE_DIR = DATA_DIR / "cache"

# Do policzenia zachmurzenia nad miastem pobieramy maskę chmur tylko dla scen,
# których kafel jest zachmurzony najwyżej w tylu procentach (reszty nie warto sprawdzać).
MAX_TILE_CLOUD_TO_CHECK = 80.0

# Ile procent obszaru może być bez danych (np. brzeg orbity), żeby scena się liczyła.
MAX_NODATA_PERCENT = 5.0

# --- Wskaźniki (etap 3) ---------------------------------------------------
# Scena liczy się w szeregu czasowym, jeśli widać na niej co najmniej tyle % obszaru
# (bez chmur, śniegu i brak danych) — średnia z małego fragmentu miasta byłaby myląca.
MIN_VALID_PERCENT = 70.0

# --- Zmiany zabudowy (etap 4) ---------------------------------------------
COMPOSITES_DIR = DATA_DIR / "composites"

# Piksel to zabudowa, jeśli jego NAJWYŻSZY NDVI w całym sezonie (maj–wrzesień)
# był niższy niż ten próg — czyli nie zazielenił się ani razu. Próg można zmieniać w aplikacji.
BUILT_UP_MAX_NDVI = 0.45

# Ile razy piksel musiał być widoczny w sezonie, żeby go oceniać.
MIN_OBSERVATIONS = 3

# Ile scen pobieramy jedną stroną zapytania.
PAGE_SIZE = 100
REQUEST_TIMEOUT_S = 60

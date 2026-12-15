# Analiza zdjęć satelitarnych Sentinel-2 — Rzeszów

Projekt na przedmiot **Techniki analizy danych** (Informatyka, sem. 5, PRz).

Program pobiera z internetowych katalogów listę zdjęć satelitarnych Sentinel-2
dla Rzeszowa, zapisuje je w lokalnej bazie SQLite, sprawdza, ile z nich nadaje się
do analizy (mało chmur), i prezentuje wyniki w postaci statystyk i wykresów.

---

## Szybki start

### Aplikacja z przyciskami (zalecane)

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

albo dwuklik na `uruchom_aplikacje.bat`. (Samo `streamlit run app.py` działa tylko wtedy,
gdy folder `Scripts` Pythona jest w zmiennej PATH — na Windowsie często nie jest.)

Otworzy się przeglądarka z aplikacją. Program działa na tym komputerze — przeglądarka
jest tylko oknem z przyciskami. Zakładki:

| Zakładka | Co można zrobić |
|---|---|
| Dane | „Pobierz nowe zdjęcia z katalogu”, „Sprawdź chmury nad miastem”, statystyki dostępności |
| Przeglądarka zdjęć | wybrać dzień → „Pobierz i przeanalizuj” → zdjęcie, mapa NDVI/NDBI/NDWI, maska chmur |
| Zmiany w czasie | „Przelicz NDVI/NDBI/NDWI dla nowych zdjęć”, wykresy w czasie i sezonowości, tabela + CSV |
| Zmiany zabudowy | wybór lat, „Zbuduj obraz lata i porównaj”, suwak przed/po, mapa nowej zabudowy, próg do regulacji |

Pod każdą zakładką jest okienko „Jak to działa?”, a w panelu bocznym legenda wskaźników.

### Wersja konsolowa (te same klasy, bez okna)

```bash

python main.py dostepnosc                 # etap 1: lista zdjęć z katalogu + statystyki
python main.py dostepnosc --offline       #         to samo, tylko z danych w bazie
python main.py chmury --limit 5           # etap 2: zachmurzenie nad Rzeszowem (próba na 5 scenach)
python main.py chmury                     #         wszystkie sceny (jednorazowo, ok. 15–25 min)
python main.py zdjecie                    # etap 2: wycinek najnowszej użytecznej sceny jako obraz
python main.py zdjecie --date 2025-09-14  #         wycinek z konkretnego dnia
python main.py indeks --index ndvi --limit 5   # etap 3: NDVI w czasie (próba na 5 scenach)
python main.py indeks --index ndvi        #         wszystkie użyteczne sceny + wykresy
python main.py indeks --index ndvi --offline   #    tylko wykresy z danych w bazie
python main.py indeks --index ndvi --od-nowa   #    usuń stare wyniki i policz wszystko od nowa
python main.py indeks --index ndwi --daty 2022-03-17,2022-10-08   # przelicz tylko wybrane dni
python main.py mapa --index ndvi --date 2026-08-16   # mapa wskaźnika dla jednej sceny
python main.py zmiany --przed 2018 --po 2026   # etap 4: nowa zabudowa (analiza C)

python -m unittest discover tests         # testy (nie wymagają internetu)
```

Wspólne opcje: `--area rzeszow|zalew`, `--source earth-search|copernicus`,
`--start`, `--end` (RRRR-MM-DD), `--max-cloud 20`.

Analiza startuje od 1.04.2018 — wcześniej archiwum L2A jest niepełne
(w 2017 r. tylko 49 dni ze zdjęciem, od 2019 r. ok. 145 dni rocznie).

Wyniki trafiają do folderu `output/`:

| Plik | Zawartość |
|---|---|
| `dostepnosc_kalendarz.png` | ile użytecznych dni było w każdym miesiącu każdego roku |
| `dostepnosc_miesiace.png` | średnia liczba użytecznych dni w miesiącu |
| `dostepnosc_dni.csv` | lista wszystkich dni ze zdjęciem i ich zachmurzeniem |
| `dostepnosc_miesiace.csv` | tabela rok × miesiąc |
| `zdjecie_RRRR-MM-DD.png` | wycinek Rzeszowa w kolorach naturalnych |
| `zdjecie_RRRR-MM-DD_maska.png` | zdjęcie obok maski chmur (SCL) |
| `ndvi_rzeszow_czas.png` | NDVI każdej sceny + średnia miesięczna, 2018–2026 |
| `ndvi_rzeszow_sezonowosc.png` | mediana NDVI w każdym miesiącu (wszystkie lata) |
| `ndvi_rzeszow_lato.png` | średni NDVI latem (VI–VIII) w kolejnych latach |
| `ndvi_rzeszow_*.csv` | te same dane w tabelach |
| `mapa_ndvi_RRRR-MM-DD.png` | mapa wskaźnika dla jednej sceny |
| `sezon_rzeszow_RRRR.png` | obraz lata (mediana kolorów z wielu zdjęć) |
| `zmiany_rzeszow_2018_2026.png` | mapa zmian zabudowy |

---

## Mapa projektu — gdzie co jest

```
satelita_rzeszow/
├── app.py                           ← START aplikacji: python -m streamlit run app.py
├── main.py                          ← wersja konsolowa: dostepnosc / chmury / zdjecie / indeks / mapa
├── config.py                        ← ustawienia: daty, próg chmur, adresy API
├── exceptions.py                    ← własne wyjątki projektu (hierarchia SatelliteProjectError)
│
├── gui/                             ← aplikacja z przyciskami (Streamlit)
│   ├── satellite_app.py             ← SatelliteApp: strona, panel boczny, lista zakładek
│   ├── project.py                   ← SatelliteProject: "fasada" — jedyne wejście aplikacji do projektu
│   ├── index_legend.py              ← IndexLegend: legenda NDVI / NDBI / NDWI
│   ├── before_after_slider.py       ← BeforeAfterSlider: suwak przed/po (HTML + JavaScript)
│   └── tabs/                        ← jedna klasa = jedna zakładka, wszystkie dziedziczą po Tab
│       ├── tab.py                   ← Tab (klasa bazowa) + ProgressBar (pasek postępu)
│       ├── data_tab.py              ← DataTab: „Dane”
│       ├── scene_browser_tab.py     ← SceneBrowserTab: „Przeglądarka zdjęć”
│       ├── trend_tab.py             ← TrendTab: „Zmiany w czasie”
│       └── changes_tab.py           ← ChangesTab: „Zmiany zabudowy”
│
├── model/                           ← "rzeczowniki" projektu
│   ├── area_of_interest.py          ← AreaOfInterest: analizowany obszar (prostokąt)
│   ├── scene.py                     ← Scene: metadane jednego zdjęcia
│   ├── scene_raster.py              ← SceneRaster: piksele wycinka + maski chmur
│   └── progress.py                  ← funkcja postępu: print w konsoli, pasek w aplikacji
│
├── data_sources/                    ← SKĄD bierzemy dane
│   ├── data_source.py               ← DataSource: klasa bazowa, rozmowa ze STAC API
│   ├── earth_search_source.py       ← EarthSearchSource: archiwum na AWS
│   ├── copernicus_source.py         ← CopernicusSource: oficjalny Copernicus (UE)
│   └── factory.py                   ← wybór źródła po nazwie
│
├── database/
│   └── scene_repository.py          ← SceneRepository: baza SQLite (zapis/odczyt/SQL)
│
├── acquisition/
│   ├── availability_checker.py      ← AvailabilityChecker: sprawdzanie dostępności zdjęć
│   ├── scene_loader.py              ← SceneLoader: pobieranie wycinka (tylko potrzebne kanały)
│   ├── reflectance_check.py         ← ReflectanceCheck: kontrola poprawki ESA na samych danych
│   └── local_cloud_estimator.py     ← LocalCloudEstimator: zachmurzenie nad samym obszarem
│
├── indices/                         ← wskaźniki spektralne (polimorfizm)
│   ├── spectral_index.py            ← SpectralIndex: klasa bazowa, wzór (A − B) / (A + B)
│   ├── ndvi.py  ndbi.py  ndwi.py    ← NDVI (zieleń), NDBI (zabudowa), NDWI (woda)
│   └── factory.py                   ← wybór wskaźnika po nazwie
│
├── analysis/
│   ├── index_time_series.py         ← IndexTimeSeriesAnalyzer: wskaźnik w czasie (analiza B)
│   ├── season_composite.py          ← SeasonCompositeBuilder: obraz lata z wielu zdjęć
│   └── change_detector.py           ← BuiltUpClassifier, ChangeDetector: nowa zabudowa (analiza C)
│
├── presentation/
│   ├── availability_report.py       ← AvailabilityReport: konsola, CSV, wykresy
│   ├── scene_image_exporter.py      ← SceneImageExporter: wycinek / mapa wskaźnika jako PNG
│   ├── index_report.py              ← IndexReport: wykresy NDVI w czasie i sezonowości
│   └── change_map_exporter.py       ← ChangeMapExporter: obraz lata i mapa zmian
│
├── tests/
│   ├── test_offline.py              ← testy bez internetu (udawany serwer STAC)
│   ├── test_raster.py               ← testy wycinania na sztucznych plikach GeoTIFF
│   ├── test_indices.py              ← testy wskaźników i szeregu czasowego
│   ├── test_changes.py              ← testy obrazu lata i wykrywania zmian (sztuczne "miasto")
│   ├── test_exceptions.py           ← testy wyjątków (m.in. brak internetu, błąd serwera)
│   └── test_app.py                  ← test fasady aplikacji
├── data/                            ← baza SQLite, data/cache (wycinki), data/composites (obrazy lata)
└── output/                          ← wyniki: wykresy i CSV
```

**Zasada:** jedna klasa = jedno zadanie = jeden plik o tej samej nazwie.

**Warstwy:** zakładka aplikacji → `SatelliteProject` → klasy pobierania, bazy i analizy.
Aplikacja nie zawiera żadnej logiki analizy — przycisk woła metodę fasady, a fasada te same
klasy, których używa `main.py`. Długie operacje dostają funkcję `progress`: w konsoli wypisuje
ona komunikat, w aplikacji przesuwa pasek postępu.

### Diagram klas

```mermaid
classDiagram
    class Tab {
        <<abstract>>
        +title
        +render()
    }
    Tab <|-- DataTab
    Tab <|-- SceneBrowserTab
    Tab <|-- TrendTab
    Tab <|-- ChangesTab
    SatelliteApp --> Tab : tworzy zakładki
    Tab --> SatelliteProject : wywołuje
    SatelliteProject --> AvailabilityChecker
    SatelliteProject --> LocalCloudEstimator
    SatelliteProject --> SceneLoader
    SatelliteProject --> IndexTimeSeriesAnalyzer

    class DataSource {
        <<abstract>>
        +name
        +api_url
        +search(area, start, end) list~Scene~
    }
    DataSource <|-- EarthSearchSource
    DataSource <|-- CopernicusSource

    class AvailabilityChecker {
        +update(area, start, end)
        +summarize(area, start, end, max_cloud) AvailabilitySummary
    }
    AvailabilityChecker --> DataSource : pobiera sceny
    AvailabilityChecker --> SceneRepository : zapisuje / czyta
    AvailabilityChecker ..> AvailabilitySummary : tworzy

    class SceneRepository {
        +save_scenes()
        +get_scenes()
        +daily_overview() DataFrame
    }
    SceneRepository ..> Scene

    class AvailabilityReport {
        +print_summary()
        +save_csv()
        +save_charts()
    }
    AvailabilityReport --> AvailabilitySummary

    class AreaOfInterest {
        +bbox
        +rzeszow()$
    }

    class SceneLoader {
        +load(scene, area) SceneRaster
        +load_cloud_mask(scene, area) SceneRaster
    }
    SceneLoader --> DataSource : get_band_files()
    SceneLoader ..> SceneRaster : tworzy

    class SceneRaster {
        +bands
        +scl
        +cloud_mask
        +hidden_percent
    }

    class LocalCloudEstimator {
        +run(area, ...)
    }
    LocalCloudEstimator --> SceneLoader
    LocalCloudEstimator --> SceneRepository : zapisuje local_cloud_cover

    class SceneImageExporter {
        +save_true_color(raster)
        +save_with_cloud_mask(raster)
        +save_index_map(raster, index)
    }
    SceneImageExporter --> SceneRaster

    class SpectralIndex {
        <<abstract>>
        +name
        +band_a
        +band_b
        +compute(raster) ndarray
    }
    SpectralIndex <|-- NDVI
    SpectralIndex <|-- NDBI
    SpectralIndex <|-- NDWI

    class IndexTimeSeriesAnalyzer {
        +update(area, source, index, ...)
        +series(area, source, index) IndexSeries
    }
    IndexTimeSeriesAnalyzer --> SceneLoader
    IndexTimeSeriesAnalyzer --> SpectralIndex
    IndexTimeSeriesAnalyzer --> SceneRepository : index_results
    IndexReport --> IndexSeries

    class SeasonCompositeBuilder {
        +build(area, source, year) SeasonComposite
    }
    SeasonCompositeBuilder --> SceneLoader
    class ChangeDetector {
        +compare(before, after) ChangeResult
    }
    ChangeDetector --> BuiltUpClassifier
    ChangeDetector ..> ChangeResult
    SatelliteProject --> SeasonCompositeBuilder
    SatelliteProject --> ChangeDetector
```

---

## Jak pobierane są dane (najczęstsze pytanie)

**Dane:** Sentinel-2, poziom **L2A** — zdjęcia z europejskiego programu Copernicus,
już po korekcji atmosferycznej (wartości to odbicie światła od powierzchni Ziemi).
Rozdzielczość 10 m, 13 kanałów spektralnych (m.in. czerwony, bliska podczerwień).

**Standard:** **STAC API** (SpatioTemporal Asset Catalog) — wspólny standard katalogów
zdjęć satelitarnych. Oba źródła go obsługują, dlatego w kodzie różnią się tylko adresem.

**Krok po kroku** (`data_sources/data_source.py`):

1. Wysyłamy zapytanie HTTP `POST https://earth-search.aws.element84.com/v1/search`:
   ```json
   {
     "collections": ["sentinel-2-l2a"],
     "bbox": [21.90, 49.98, 22.09, 50.10],
     "datetime": "2024-01-01T00:00:00Z/2024-12-31T23:59:59Z",
     "limit": 100
   }
   ```
2. Serwer zwraca **GeoJSON** — listę scen z metadanymi (data, satelita, % chmur, linki
   do plików). Same piksele **nie** są jeszcze pobierane.
3. Jeśli scen jest więcej niż 100, w odpowiedzi jest link `next` — pobieramy kolejne strony.
4. Każdy element zamieniamy na obiekt `Scene` i zapisujemy w SQLite.
   Przy kolejnym uruchomieniu zakończone lata nie są pobierane drugi raz.

**Dwa źródła do wyboru** (`--source`):

| | Earth Search (domyślne) | Copernicus Data Space |
|---|---|---|
| Kto prowadzi | Element 84, dane na AWS | Oficjalna platforma UE/ESA |
| Konto | niepotrzebne | wyszukiwanie: nie; pobieranie plików: darmowe konto |
| Format plików | Cloud-Optimized GeoTIFF | SAFE / JP2 |

**Duplikaty:** ta sama scena bywa przetwarzana przez ESA ponownie (np. `S2B_34UEA_20190507_0_L2A`
… `_5_L2A`). Widok SQL `latest_scenes` zostawia tylko najnowszą wersję każdego zdjęcia.

### Etap 2 — pobieranie pikseli (`acquisition/scene_loader.py`)

1. Dla wybranej sceny pobieramy jej pełny opis:
   `GET https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/<id>`.
   W sekcji `assets` jest link do pliku każdego kanału oraz `scale` i `offset`.
2. Przeliczamy prostokąt Rzeszowa ze stopni (WGS84) na metry w układzie zdjęcia (UTM 34N).
3. Pliki to **Cloud-Optimized GeoTIFF**: obraz pocięty na bloki ze spisem na początku pliku.
   `rasterio` czyta spis, a potem przez **HTTP Range** pobiera tylko bloki nad Rzeszowem —
   zamiast ok. 100–200 MB na kanał ściągamy kilka MB. (Rzeszów to ~1,5% kafla.)
4. Kanały 20 m (`swir16`, `scl`) przeliczamy na siatkę 10 m, żeby piksel `[i, j]`
   oznaczał to samo miejsce w każdym kanale. Wycinek ma ok. 1380 × 1350 pikseli.
5. Liczby z pliku zamieniamy na współczynnik odbicia: `odbicie = DN * scale + offset`.
   Od 2022 r. ESA zapisuje dane z przesunięciem −0,1. Uwaga: Earth Search dla części scen
   stosuje je już przy tworzeniu plików (flaga `earthsearch:boa_offset_applied`), choć
   w metadanych kanału nadal widnieje −0,1. Odjęcie go drugi raz zaniżało wszystkie kanały
   o 0,1 i dawało NDVI ≈ 1,0 — dlatego kod sprawdza tę flagę. Ponieważ metadane nie zawsze
   są zgodne z plikiem (6 z 333 zdjęć), `ReflectanceCheck` sprawdza też same dane: jeśli
   ponad 10% widocznych pikseli ma ujemne odbicie, offset odjęto dwa razy (+0,1); jeśli
   nawet najciemniejszy 1% pikseli ma odbicie > 0,08, offsetu zabrakło (−0,1).
   Kontrola używa kanału widzialnego (czerwony, zielony lub niebieski) — w podczerwieni
   ta reguła nie działa, więc dla NDBI (swir16 + nir) `SceneLoader` dobiera kanał czerwony.
6. Wynik zapisujemy w `data/cache/rzeszow/<id>.npz` — drugi raz nie pobieramy.

### Zachmurzenie nad samym miastem (`acquisition/local_cloud_estimator.py`)

`eo:cloud_cover` z katalogu dotyczy całego kafla (~110 × 110 km). Kafel może być w 60% zachmurzony,
a nad Rzeszowem czyste niebo — i odwrotnie. Dlatego dla każdej sceny pobieramy tylko maskę
**SCL** (Scene Classification Layer, 20 m — każdy piksel ma klasę: chmura, cień, woda, roślinność,
śnieg, brak danych…) i liczymy, jaki procent miasta jest niewidoczny (chmury, cienie, brak danych).
Wynik trafia do kolumny `local_cloud_cover` i ma pierwszeństwo przed zachmurzeniem kafla.

### Etap 3 — wskaźniki i sezonowość (`indices/`, `analysis/`)

Wskaźnik to wzór liczony dla każdego piksela z dwóch kanałów: `(A − B) / (A + B)`, wynik od −1 do 1.

| Wskaźnik | A | B | Co pokazuje |
|---|---|---|---|
| NDVI | nir (B08) | red (B04) | zieleń: las > 0,7, pola i trawa 0,3–0,6, beton 0–0,2, woda < 0 |
| NDBI | swir16 (B11) | nir (B08) | zabudowę (> 0); uwaga: gołą ziemię po żniwach też |
| NDWI | green (B03) | nir (B08) | wodę (> 0) |

Szereg czasowy (`python main.py indeks`): dla każdej użytecznej sceny pobieramy tylko 2 kanały
+ maskę w rozdzielczości 20 m (4× mniej danych), liczymy wskaźnik, odrzucamy piksele
z chmurami, śniegiem i bez danych, i zapisujemy w tabeli `index_results` jedną liczbę — średnią.
W wykresach pomijamy sceny, na których widać mniej niż 70% miasta (`MIN_VALID_PERCENT`);
jeśli tego samego dnia są dwa zdjęcia, liczy się to, na którym widać więcej. Linia na wykresie
w czasie to mediana miesięczna — odporna na pojedyncze nietypowe zdjęcia. Znane ograniczenie:
zdjęcie z 17.11.2021 ma NDVI 0,21 (inne listopadowe ok. 0,49) — prawdopodobnie mgła lub
zamglenie, którego maska SCL nie oznaczyła jako chmury.

### Etap 4 — zmiany zabudowy (`analysis/season_composite.py`, `analysis/change_detector.py`)

Na pojedynczym zdjęciu pole po żniwach wygląda jak beton. Dlatego dla każdego roku budujemy
**obraz lata**: do 12 najmniej zachmurzonych zdjęć z maja–września (20 m) i dla każdego piksela
zapamiętujemy **najwyższy NDVI z sezonu**, medianę NDWI, medianę kolorów i liczbę obserwacji.

- **Zabudowa** = piksel, który ani razu się nie zazielenił (maks. NDVI < 0,45, `BUILT_UP_MAX_NDVI`)
  i nie jest wodą (mediana NDWI ≤ 0); oceniamy tylko piksele widoczne ≥ 3 razy.
- **Nowa zabudowa** = zabudowa w roku „po”, której nie było w roku „przed”; odosobnione
  pojedyncze piksele są odrzucane jako szum. Piksel = 0,04 ha.
- Ograniczenia: mieszane piksele (dom z ogrodem) często nie są uznane za zabudowę, więc wynik
  to szacunek „trwale niezielonych powierzchni”, a nie dokładna powierzchnia budynków.

### Wyjątki (`exceptions.py`)

```
SatelliteProjectError                  ← klasa bazowa: "przewidziany błąd projektu"
├── InvalidAreaError                   ← zły prostokąt obszaru            (też ValueError)
├── UnknownOptionError                 ← nieznany obszar/źródło/wskaźnik  (też ValueError)
├── DataSourceError                    ← brak internetu, błąd serwera, uszkodzony plik
│   └── PixelDownloadNotSupportedError ← źródło nie pozwala pobierać pikseli bez logowania
├── MissingBandError                   ← brak potrzebnego kanału          (też LookupError)
├── NoScenesError                      ← brak zdjęć do analizy
└── IncompatibleDataError              ← dane nie pasują do siebie        (też ValueError)
```

| Gdzie | Co się dzieje |
|---|---|
| `data_source.py` → `_request()` | błędy biblioteki `requests` (brak sieci, HTTP 404/500) zamieniane na `DataSourceError` (`raise … from error`) |
| `scene_loader.py` → `_read()` | błędy biblioteki `rasterio`/GDAL przy czytaniu pliku → `DataSourceError` |
| pętle w `local_cloud_estimator.py`, `index_time_series.py`, `season_composite.py` | `except SatelliteProjectError` — błąd jednego zdjęcia jest zapisywany i pomijany, reszta liczy się dalej; błąd w kodzie (np. `TypeError`) NIE jest ukrywany |
| `gui/tabs/tab.py` → `run_safely()` | błąd akcji przycisku → czytelny komunikat, reszta zakładki działa |
| `gui/satellite_app.py` → `_render_safely()` | ostatnia linia obrony: błąd jednej zakładki nie psuje pozostałych |
| `main.py` | przewidziany błąd → krótki komunikat i kod wyjścia 1 zamiast tracebacku |

---

## Powiązanie z kartą przedmiotu

| Karta | Realizacja w projekcie |
|---|---|
| TK01 — źródła i formaty danych | 2 źródła STAC; formaty GeoJSON, GeoTIFF, CSV |
| TK02 — źródła lokalne, bazy danych | baza SQLite (tabele + widok), pliki CSV, cache .npz |
| TK03 — źródła zdalne (serwisy, katalogi) | zapytania HTTP do katalogów STAC |
| TK04 — analiza, filtrowanie, selekcja | usuwanie duplikatów, maska chmur SCL, odrzucanie zachmurzonych scen, statystyki, wskaźniki NDVI/NDBI/NDWI, szereg czasowy |
| TK05 — prezentacja wyników | aplikacja webowa (Streamlit: HTML/JS w przeglądarce), wykresy, mapy wskaźników |
| MEK01–MEK03 | obiektowy Python, automatyzacja całego procesu, wykresy |

---

## Plan dalszych etapów

- [x] Etap 1: pozyskanie listy scen, baza SQLite, dostępność zdjęć (analiza A)
- [x] Etap 2: `SceneLoader` — pobieranie wycinka Rzeszowa (tylko potrzebne kanały) + maska chmur
- [x] Etap 3: indeksy `NDVI`, `NDBI`, `NDWI` (klasa bazowa `SpectralIndex`) — sezonowość zieleni (B)
- [x] Etap 4: `ChangeDetector` — rozrost zabudowy 2018 → 2026 (C), obraz lata z maksymalnym NDVI
- [x] Etap 5: aplikacja z przyciskami (Streamlit) z suwakiem przed/po w HTML + JavaScript
- [ ] Opcjonalnie: Zalew Rzeszowski — powierzchnia wody (NDWI); obszar jest już do wyboru w aplikacji

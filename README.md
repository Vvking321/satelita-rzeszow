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

python main.py dostepnosc                 # lista zdjęć z katalogu + statystyki
python main.py dostepnosc --offline       #         to samo, tylko z danych w bazie
python main.py chmury --limit 5           # zachmurzenie nad Rzeszowem (próba na 5 scenach)
python main.py chmury                     #         wszystkie sceny (jednorazowo, ok. 15–25 min)
python main.py zdjecie                    # wycinek najnowszej użytecznej sceny jako obraz
python main.py zdjecie --date 2025-09-14  #         wycinek z konkretnego dnia
python main.py indeks --index ndvi --limit 5   # NDVI w czasie (próba na 5 scenach)
python main.py indeks --index ndvi        #         wszystkie użyteczne sceny + wykresy
python main.py indeks --index ndvi --offline   #    tylko wykresy z danych w bazie
python main.py indeks --index ndvi --od-nowa   #    usuń stare wyniki i policz wszystko od nowa
python main.py indeks --index ndwi --daty 2022-03-17,2022-10-08   # przelicz tylko wybrane dni
python main.py mapa --index ndvi --date 2026-08-16   # mapa wskaźnika dla jednej sceny
python main.py zmiany --przed 2018 --po 2026   # nowa zabudowa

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
│   ├── index_time_series.py         ← IndexTimeSeriesAnalyzer: wskaźnik w czasie
│   ├── season_composite.py          ← SeasonCompositeBuilder: obraz lata z wielu zdjęć
│   └── change_detector.py           ← BuiltUpClassifier, ChangeDetector: nowa zabudowa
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

---

## Jak pobierane są dane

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

### Zachmurzenie nad samym miastem (`acquisition/local_cloud_estimator.py`)

`eo:cloud_cover` z katalogu dotyczy całego kafla (~110 × 110 km). Kafel może być w 60% zachmurzony,
a nad Rzeszowem czyste niebo — i odwrotnie. Dlatego dla każdej sceny pobieramy tylko maskę
**SCL** (Scene Classification Layer, 20 m — każdy piksel ma klasę: chmura, cień, woda, roślinność,
śnieg, brak danych…) i liczymy, jaki procent miasta jest niewidoczny (chmury, cienie, brak danych).
Wynik trafia do kolumny `local_cloud_cover` i ma pierwszeństwo przed zachmurzeniem kafla.

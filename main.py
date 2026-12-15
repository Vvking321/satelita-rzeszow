"""
Punkt startowy projektu. Każda komenda to jeden etap analizy.

    python main.py dostepnosc              # etap 1: lista zdjęć z katalogu + statystyki dostępności
    python main.py chmury                  # etap 2: dokładne zachmurzenie nad Rzeszowem (maska SCL)
    python main.py zdjecie                 # etap 2: wycinek najnowszej użytecznej sceny jako obrazek
    python main.py zdjecie --date 2025-09-14
    python main.py indeks --index ndvi     # etap 3: wskaźnik w czasie + sezonowość (analiza B)
    python main.py mapa --index ndvi       # etap 3: mapa wskaźnika dla jednej sceny
    python main.py zmiany --przed 2018 --po 2026   # etap 4: nowa zabudowa (analiza C)

Wspólne opcje: --area rzeszow|zalew, --source earth-search|copernicus,
               --start RRRR-MM-DD, --end RRRR-MM-DD, --max-cloud 20
"""
import argparse
import sys
from datetime import date

import config
from acquisition.availability_checker import AvailabilityChecker
from acquisition.local_cloud_estimator import LocalCloudEstimator
from acquisition.scene_loader import SceneLoader
from analysis.change_detector import BuiltUpClassifier, ChangeDetector
from analysis.index_time_series import IndexTimeSeriesAnalyzer
from analysis.season_composite import SeasonCompositeBuilder
from data_sources.factory import AVAILABLE_SOURCES, create_data_source
from database.scene_repository import SceneRepository
from exceptions import SatelliteProjectError
from indices.factory import AVAILABLE_INDICES, create_index
from model.area_of_interest import AreaOfInterest
from presentation.availability_report import AvailabilityReport
from presentation.change_map_exporter import ChangeMapExporter
from presentation.index_report import IndexReport
from presentation.scene_image_exporter import SceneImageExporter


# --- Komendy -----------------------------------------------------------------
def run_availability(args, area, source, repository) -> None:
    """Etap 1: pobranie listy scen z katalogu STAC i statystyki dostępności."""
    checker = AvailabilityChecker(source, repository)
    if not args.offline:
        print(f"Nowych scen zapisanych w bazie: {checker.update(area, args.start, args.end)}")

    summary = checker.summarize(area, args.start, args.end, args.max_cloud)
    report = AvailabilityReport(summary, config.OUTPUT_DIR)
    report.print_summary()
    for path in report.save_csv() + report.save_charts():
        print(f"Zapisano: {path.relative_to(config.PROJECT_DIR)}")


def run_local_clouds(args, area, source, repository) -> None:
    """Etap 2: zachmurzenie liczone dokładnie nad obszarem, zapis do bazy."""
    loader = SceneLoader(source, config.CACHE_DIR)
    estimator = LocalCloudEstimator(loader, repository)
    result = estimator.run(area, source.name, args.start, args.end,
                           args.max_tile_cloud, args.max_cloud, args.limit)

    print(f"\nSprawdzono scen: {result.checked}, błędów: {result.failed}")
    print(f"Sceny 'odzyskane' (kafel zachmurzony, ale {area.name} widoczny): {result.gained_usable}")
    print(f"Sceny 'stracone' (kafel czysty, ale nad {area.name} chmury):    {result.lost_usable}")
    print("Uruchom 'python main.py dostepnosc --offline', żeby przeliczyć statystyki.")


def run_scene_image(args, area, source, repository) -> None:
    """Etap 2: pobranie wycinka jednej sceny i zapis jako obraz (kolory naturalne + maska)."""
    scenes = repository.get_scenes(area, source.name, max_cloud=args.max_cloud)
    if args.date:
        scenes = [s for s in scenes if s.date == args.date]
    if not scenes:
        print("Brak użytecznej sceny dla podanych warunków (sprawdź --date i --max-cloud).")
        return

    scene = scenes[0]
    print(f"Pobieram wycinek: {scene.scene_id} ({scene.date}) …")
    raster = SceneLoader(source, config.CACHE_DIR).load(scene, area)
    if raster.offset_correction:
        print(f"Uwaga: dane miały błędną poprawkę ESA — zastosowano korektę {raster.offset_correction:+.1f}")
    print(f"Rozmiar wycinka: {raster.shape[1]} x {raster.shape[0]} pikseli (10 m), "
          f"niewidoczne: {raster.hidden_percent:.1f}%, śnieg: {raster.snow_percent:.1f}%")

    exporter = SceneImageExporter(config.OUTPUT_DIR)
    for path in (exporter.save_true_color(raster), exporter.save_with_cloud_mask(raster, area.name)):
        print(f"Zapisano: {path.relative_to(config.PROJECT_DIR)}")


def run_index_series(args, area, source, repository) -> None:
    """Etap 3: wskaźnik (NDVI/NDBI/NDWI) dla każdej użytecznej sceny + wykresy."""
    index = create_index(args.index)
    analyzer = IndexTimeSeriesAnalyzer(SceneLoader(source, config.CACHE_DIR), repository)
    if args.od_nowa:
        print(f"Usunięto stare wyniki {index.name}: {repository.delete_index_results(area, index.name)}")
    elif args.daty:
        dates = [d.strip() for d in args.daty.split(",") if d.strip()]
        removed = repository.delete_index_results_for_dates(area, index.name, dates)
        print(f"Usunięto wyniki {index.name} dla {len(dates)} dni ({removed} zdjęć) — zostaną policzone ponownie")
    if not args.offline:
        analyzer.update(area, source.name, index, args.start, args.end, args.max_cloud, args.limit)

    series = analyzer.series(area, source.name, index, args.min_valid, args.start, args.end)
    report = IndexReport(series, config.OUTPUT_DIR)
    report.print_summary()
    for path in report.save_csv() + report.save_charts():
        print(f"Zapisano: {path.relative_to(config.PROJECT_DIR)}")


def run_index_map(args, area, source, repository) -> None:
    """Etap 3: mapa wskaźnika dla jednej sceny (pełna rozdzielczość 10 m)."""
    index = create_index(args.index)
    scenes = repository.get_scenes(area, source.name, max_cloud=args.max_cloud)
    scenes = [s for s in scenes if s.date == args.date] if args.date else scenes
    if not scenes:
        print("Brak użytecznej sceny dla podanych warunków (sprawdź --date i --max-cloud).")
        return

    raster = SceneLoader(source, config.CACHE_DIR).load(scenes[0], area)
    path = SceneImageExporter(config.OUTPUT_DIR).save_index_map(raster, index, area.name)
    print(f"Zapisano: {path.relative_to(config.PROJECT_DIR)}")


def run_changes(args, area, source, repository) -> None:
    """Etap 4: obraz lata w dwóch latach i mapa nowej zabudowy."""
    builder = SeasonCompositeBuilder(SceneLoader(source, config.CACHE_DIR), repository, config.COMPOSITES_DIR)
    composites = [builder.build(area, source.name, year, args.max_cloud, force=args.od_nowa)
                  for year in (args.przed, args.po)]
    result = ChangeDetector(BuiltUpClassifier(args.prog)).compare(*composites)

    print(f"\nZabudowa {args.przed}: {result.built_before_ha:.0f} ha, {args.po}: {result.built_after_ha:.0f} ha "
          f"({result.net_change_percent:+.1f}%)")
    print(f"Nowa zabudowa: {result.new_ha:.0f} ha, zniknęła: {result.removed_ha:.0f} ha "
          f"(oceniony obszar: {result.known_percent:.0f}%)")
    path = ChangeMapExporter(config.OUTPUT_DIR).save_change_map(result, area.name, area.slug)
    print(f"Zapisano: {path.relative_to(config.PROJECT_DIR)}")


COMMANDS = {
    "dostepnosc": run_availability,
    "chmury": run_local_clouds,
    "zdjecie": run_scene_image,
    "indeks": run_index_series,
    "mapa": run_index_map,
    "zmiany": run_changes,
}


# --- Argumenty ---------------------------------------------------------------
def parse_arguments() -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--area", default="rzeszow", help="obszar: rzeszow | zalew")
    common.add_argument("--source", default="earth-search", choices=AVAILABLE_SOURCES)
    common.add_argument("--start", default=config.DEFAULT_START_DATE, help="RRRR-MM-DD")
    common.add_argument("--end", default=config.DEFAULT_END_DATE or date.today().isoformat())
    common.add_argument("--max-cloud", type=float, default=config.MAX_CLOUD_COVER,
                        help="maks. zachmurzenie, przy którym scena jest użyteczna (%%)")

    parser = argparse.ArgumentParser(description="Analiza zdjęć satelitarnych Sentinel-2 dla Rzeszowa")
    commands = parser.add_subparsers(dest="command", required=True)

    availability = commands.add_parser("dostepnosc", parents=[common], help="dostępność zdjęć")
    availability.add_argument("--offline", action="store_true", help="nie łącz się z API, licz z bazy")

    clouds = commands.add_parser("chmury", parents=[common], help="zachmurzenie nad obszarem")
    clouds.add_argument("--max-tile-cloud", type=float, default=config.MAX_TILE_CLOUD_TO_CHECK,
                        help="sprawdzaj tylko sceny z zachmurzeniem kafla do tylu %%")
    clouds.add_argument("--limit", type=int, help="sprawdź najwyżej tyle scen (np. na próbę)")

    image = commands.add_parser("zdjecie", parents=[common], help="wycinek sceny jako obraz")
    image.add_argument("--date", help="dzień sceny RRRR-MM-DD (domyślnie najnowsza użyteczna)")

    series = commands.add_parser("indeks", parents=[common], help="wskaźnik w czasie (analiza B)")
    series.add_argument("--index", default="ndvi", choices=AVAILABLE_INDICES)
    series.add_argument("--min-valid", type=float, default=config.MIN_VALID_PERCENT,
                        help="pomiń sceny, na których widać mniej niż tyle %% obszaru")
    series.add_argument("--limit", type=int, help="policz najwyżej tyle scen (np. na próbę)")
    series.add_argument("--offline", action="store_true", help="tylko wykresy z danych w bazie")
    series.add_argument("--od-nowa", action="store_true", help="usuń stare wyniki i policz wszystko od nowa")
    series.add_argument("--daty", help="przelicz ponownie tylko te dni, np. 2022-03-17,2022-10-08")

    index_map = commands.add_parser("mapa", parents=[common], help="mapa wskaźnika dla jednej sceny")
    index_map.add_argument("--index", default="ndvi", choices=AVAILABLE_INDICES)
    index_map.add_argument("--date", help="dzień sceny RRRR-MM-DD (domyślnie najnowsza użyteczna)")

    changes = commands.add_parser("zmiany", parents=[common], help="nowa zabudowa między dwoma latami")
    changes.add_argument("--przed", type=int, default=2018)
    changes.add_argument("--po", type=int, default=date.today().year)
    changes.add_argument("--prog", type=float, default=config.BUILT_UP_MAX_NDVI,
                         help="zabudowa = maks. NDVI w sezonie poniżej tego progu")
    changes.add_argument("--od-nowa", action="store_true", help="zbuduj obrazy lata od nowa")

    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    area = AreaOfInterest.by_name(args.area)
    source = create_data_source(args.source)

    with SceneRepository(config.DATABASE_PATH) as repository:
        COMMANDS[args.command](args, area, source, repository)


if __name__ == "__main__":
    try:
        main()
    except SatelliteProjectError as error:   # przewidziany błąd -> krótki komunikat zamiast tracebacku
        print(f"\nBłąd ({type(error).__name__}): {error}", file=sys.stderr)
        sys.exit(1)

"""Prezentacja szeregu czasowego wskaźnika: konsola, CSV i trzy wykresy PNG."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from analysis.index_time_series import IndexSeries

_SERIES = "#257de0"
_SERIES_LIGHT = "#9dc8f7"
_TEXT = "#191919"
_TEXT_SECONDARY = "#666666"
_GRID = "#e6e6e6"


def _style(ax, title: str, ylabel: str) -> None:
    ax.set_title(title, loc="left", color=_TEXT, fontsize=12)
    ax.set_ylabel(ylabel, color=_TEXT_SECONDARY)
    ax.tick_params(colors=_TEXT_SECONDARY, length=0)
    ax.grid(axis="y", color=_GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(_GRID)


class IndexReport:
    def __init__(self, series: IndexSeries, output_dir: Path):
        self._s = series
        self._name = series.index.name
        self._prefix = f"{self._name.lower()}_{series.area.slug}"
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def print_summary(self) -> None:
        s, df = self._s, self._s.scenes
        print()
        print("=" * 64)
        print(f" {self._name} — {s.area.name.upper()}: {s.index.description}")
        print(f" {s.index}")
        print("=" * 64)
        if df.empty:
            print(" Brak policzonych scen. Uruchom bez --offline.")
            return
        print(f" Dni w analizie: {len(df)} (widoczne ≥ {s.min_valid_pct:.0f}% obszaru), "
              f"{df['date'].iloc[0]} … {df['date'].iloc[-1]}")
        profile = s.monthly_profile["median"].dropna()
        print(f" Sezonowość: najwyżej w {profile.idxmax()} ({profile.max():.3f}), "
              f"najniżej w {profile.idxmin()} ({profile.min():.3f})")
        summer = s.summer_by_year
        if len(summer) >= 2:
            first, last = summer.index[0], summer.index[-1]
            print(f" Lato (VI–VIII): {first} = {summer.loc[first, 'mean']:.3f}, "
                  f"{last} = {summer.loc[last, 'mean']:.3f}")
        print("=" * 64)

    def save_csv(self) -> list[Path]:
        scenes_path = self._output_dir / f"{self._prefix}_sceny.csv"
        profile_path = self._output_dir / f"{self._prefix}_miesiace.csv"
        summer_path = self._output_dir / f"{self._prefix}_lato.csv"
        self._s.scenes.to_csv(scenes_path, index=False)
        self._s.monthly_profile.to_csv(profile_path)
        self._s.summer_by_year.to_csv(summer_path)
        return [scenes_path, profile_path, summer_path]

    def save_charts(self) -> list[Path]:
        if self._s.scenes.empty:
            return []
        charts = [self._timeline(), self._seasonality()]
        if not self._s.summer_by_year.empty:  # wykres lat tylko, gdy są sceny z lata
            charts.append(self._summer_by_year())
        return charts

    # --- Wykresy -------------------------------------------------------------
    def _timeline(self) -> Path:
        """
        Każda kropka to jedna scena; linia to MEDIANA miesięczna — odporna na pojedyncze
        nietypowe zdjęcia (np. mgła, której maska chmur nie wykryła).
        """
        df = self._s.scenes
        dates = pd.to_datetime(df["date"])
        monthly = df.set_index(dates)["value"].resample("MS").median()

        fig, ax = plt.subplots(figsize=(12, 4.2))
        ax.scatter(dates, df["value"], s=14, color=_SERIES_LIGHT, label="pojedyncza scena", zorder=2)
        ax.plot(monthly.index + pd.Timedelta(days=14), monthly.values, color=_SERIES, linewidth=2,
                label="mediana miesięczna", zorder=3)
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.legend(loc="lower right", bbox_to_anchor=(1, 1), ncol=2, frameon=False, fontsize=9,
                  labelcolor=_TEXT_SECONDARY)
        _style(ax, f"{self._s.area.name}: {self._name} w czasie (średnia dla miasta)", self._name)
        return self._save(fig, "czas")

    def _seasonality(self) -> Path:
        """Mediana w każdym miesiącu (wszystkie lata razem) + rozrzut 25.–75. percentyl."""
        profile = self._s.monthly_profile
        x = range(12)
        fig, ax = plt.subplots(figsize=(10, 4.2))
        ax.vlines(x, profile["q25"], profile["q75"], color=_SERIES_LIGHT, linewidth=6, zorder=2,
                  label="połowa scen (25.–75. percentyl)")
        ax.plot(x, profile["median"], color=_SERIES, linewidth=2, marker="o", markersize=6, zorder=3,
                label="mediana")
        counts = profile["scenes"].fillna(0).astype(int)
        ax.set_xticks(list(x), [f"{month}\nn={n}" for month, n in zip(profile.index, counts)])
        ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=_TEXT_SECONDARY)
        _style(ax, f"{self._s.area.name}: sezonowość {self._name} "
                   f"({self._s.scenes['year'].min()}–{self._s.scenes['year'].max()})", self._name)
        return self._save(fig, "sezonowosc")

    def _summer_by_year(self) -> Path:
        """
        Średnia z lata w każdym roku — czy miasto jest bardziej, czy mniej zielone?
        Podpis n = liczba scen w lecie danego roku (im mniej, tym mniej pewna średnia).
        """
        summer = self._s.summer_by_year
        fig, ax = plt.subplots(figsize=(10, 4.2))
        ax.plot(summer.index, summer["mean"], color=_SERIES, linewidth=2, marker="o", markersize=7)
        for year in (summer.index[0], summer.index[-1]):
            ax.annotate(f"{summer.loc[year, 'mean']:.3f}", (year, summer.loc[year, "mean"]),
                        textcoords="offset points", xytext=(0, 9), ha="center", fontsize=9, color=_TEXT)
        ax.set_xticks(list(summer.index), [f"{year}\nn={n}" for year, n in summer["scenes"].items()])
        low, high = summer["mean"].min(), summer["mean"].max()
        pad = max(0.02, (high - low) * 0.5)
        ax.set_ylim(low - pad, high + pad)
        _style(ax, f"{self._s.area.name}: średni {self._name} latem (VI–VIII) w kolejnych latach", self._name)
        return self._save(fig, "lato")

    def _save(self, fig, suffix: str) -> Path:
        fig.tight_layout()
        path = self._output_dir / f"{self._prefix}_{suffix}.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

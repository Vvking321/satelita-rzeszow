"""Prezentacja wyników sprawdzania dostępności: konsola, CSV i wykresy PNG."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # rysowanie do plików, bez okna
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

from acquisition.availability_checker import AvailabilitySummary

# Kolory: jedna barwa (niebieski) od jasnego do ciemnego = "więcej" (skala sekwencyjna).
_BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
_BAR_COLOR = "#257de0"
_TEXT = "#191919"
_TEXT_SECONDARY = "#666666"
_GRID = "#e6e6e6"


class AvailabilityReport:
    """Zamienia AvailabilitySummary na czytelny wynik."""

    def __init__(self, summary: AvailabilitySummary, output_dir: Path):
        self._s = summary
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def print_summary(self) -> None:
        s = self._s
        print()
        print("=" * 64)
        print(f" DOSTĘPNOŚĆ ZDJĘĆ SENTINEL-2 — {s.area.name.upper()}")
        print(f" okres: {s.start_date} … {s.end_date}   źródło: {s.source}")
        print("=" * 64)
        if s.total_days == 0:
            print(" Brak scen w bazie dla tego okresu.")
            return
        print(f" Dni, w których satelita sfotografował obszar: {s.total_days}")
        print(f" Dni z użytecznym zdjęciem (chmury ≤ {s.max_cloud:.0f}%):  "
              f"{s.usable_days} ({s.usable_percent:.1f}%)")
        if s.checked_locally_days:
            print(f"   (zachmurzenie nad obszarem sprawdzone dla {s.checked_locally_days} dni; "
                  f"licząc tylko zachmurzenie całego kafla byłoby {s.usable_days_by_tile} dni)")
        print(f" Najdłuższa przerwa bez użytecznego zdjęcia:   {s.longest_gap_days} dni")

        avg = s.average_by_month.dropna()
        if not avg.empty:
            print(f" Najlepszy miesiąc: {avg.idxmax()} (średnio {avg.max():.1f} użytecznych dni)")
            print(f" Najgorszy miesiąc: {avg.idxmin()} (średnio {avg.min():.1f} użytecznych dni)")

        if s.latest_usable:
            scene = s.latest_usable
            print(f" Najnowsza użyteczna scena: {scene.date}, {scene.platform}, "
                  f"chmury {scene.cloud_cover:.1f}% (kafel {scene.tile})")
            print(f"   id: {scene.scene_id}")
        print("=" * 64)

    def save_csv(self) -> list[Path]:
        days_path = self._output_dir / "dostepnosc_dni.csv"
        months_path = self._output_dir / "dostepnosc_miesiace.csv"
        self._s.days.to_csv(days_path, index=False)
        self._s.usable_by_month.to_csv(months_path)
        return [days_path, months_path]

    def save_charts(self) -> list[Path]:
        if self._s.total_days == 0:
            return []
        return [self._save_heatmap(), self._save_monthly_bars()]

    # --- Wykresy -------------------------------------------------------------
    def _save_heatmap(self) -> Path:
        """Kalendarz: ile użytecznych dni było w każdym miesiącu każdego roku."""
        table = self._s.usable_by_month
        cmap = LinearSegmentedColormap.from_list("blue", _BLUE_RAMP)
        cmap.set_bad("#f4f4f4")

        fig, ax = plt.subplots(figsize=(10, 0.55 * len(table) + 1.8))
        image = ax.imshow(table.values, cmap=cmap, aspect="auto", vmin=0)

        for row in range(table.shape[0]):
            for col in range(table.shape[1]):
                value = table.values[row, col]
                if value != value:  # NaN — miesiąc poza okresem
                    continue
                dark_cell = value > 0.55 * max(1, table.max().max())
                ax.text(col, row, f"{int(value)}", ha="center", va="center", fontsize=9,
                        color="white" if dark_cell else _TEXT)

        ax.set_xticks(range(12), table.columns)
        ax.set_yticks(range(len(table)), table.index)
        ax.tick_params(length=0, colors=_TEXT_SECONDARY)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_xticks([x - 0.5 for x in range(1, 12)], minor=True)
        ax.set_yticks([y - 0.5 for y in range(1, len(table))], minor=True)
        ax.grid(which="minor", color="white", linewidth=2)
        ax.tick_params(which="minor", length=0)

        bar = fig.colorbar(image, ax=ax, fraction=0.03, pad=0.02)
        bar.outline.set_visible(False)
        bar.ax.tick_params(colors=_TEXT_SECONDARY, length=0)
        bar.set_label("użyteczne dni", color=_TEXT_SECONDARY)

        ax.set_title(f"{self._s.area.name}: dni z użytecznym zdjęciem Sentinel-2 "
                     f"(chmury ≤ {self._s.max_cloud:.0f}%)", loc="left", color=_TEXT, fontsize=12)
        fig.tight_layout()
        path = self._output_dir / "dostepnosc_kalendarz.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

    def _save_monthly_bars(self) -> Path:
        """Średnia liczba użytecznych dni w miesiącu — widać, kiedy chmury przeszkadzają najbardziej."""
        avg = self._s.average_by_month
        fig, ax = plt.subplots(figsize=(10, 4))
        ax.bar(range(12), avg.fillna(0).values, color=_BAR_COLOR, width=0.6)

        best = int(avg.fillna(-1).values.argmax())
        ax.annotate(f"{avg.iloc[best]:.1f}", (best, avg.iloc[best]), textcoords="offset points",
                    xytext=(0, 4), ha="center", fontsize=9, color=_TEXT)

        ax.set_xticks(range(12), avg.index)
        ax.set_ylabel("średnio użytecznych dni", color=_TEXT_SECONDARY)
        ax.tick_params(colors=_TEXT_SECONDARY, length=0)
        ax.grid(axis="y", color=_GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(_GRID)
        ax.set_title(f"{self._s.area.name}: średnia liczba użytecznych dni w miesiącu "
                     f"({self._s.start_date[:4]}–{self._s.end_date[:4]})",
                     loc="left", color=_TEXT, fontsize=12)
        fig.tight_layout()
        path = self._output_dir / "dostepnosc_miesiace.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

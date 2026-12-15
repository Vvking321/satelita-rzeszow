"""Zakładka "Dane": pobieranie listy zdjęć, sprawdzanie chmur, statystyki dostępności."""
import streamlit as st

import config
from gui.tabs.tab import ProgressBar, Tab


class DataTab(Tab):
    title = "Dane"

    def render(self) -> None:
        st.subheader("Pozyskanie danych")
        left, right = st.columns(2)

        if left.button("Pobierz nowe zdjęcia z katalogu", type="primary"):
            bar = ProgressBar("Łączę się z katalogiem STAC…")
            new = self.run_safely(self.project.download_scene_list, progress=bar)
            if new == 0:
                bar.finish("Gotowe — brak nowych zdjęć od ostatniego pobrania.")
            elif new:
                bar.finish(f"Gotowe — nowych zdjęć w bazie: {new}. "
                           f"Kliknij „Sprawdź chmury nad miastem”, żeby je ocenić.")

        if right.button("Sprawdź chmury nad miastem"):
            bar = ProgressBar("Pobieram maski chmur (SCL)…")
            result = self.run_safely(self.project.check_clouds, progress=bar)
            if result is not None and result.checked + result.failed == 0:
                bar.finish("Gotowe — wszystkie zdjęcia są już sprawdzone, nie ma nic nowego.")
            elif result is not None:
                bar.finish(f"Gotowe — sprawdzono {result.checked} zdjęć, błędów: {result.failed}")
                st.success(f"Zdjęcia, które według całego kafla miały za dużo chmur, a nad Rzeszowem było "
                           f"czysto: {result.gained_usable}. Odwrotnie (kafel czysty, nad miastem "
                           f"chmury): {result.lost_usable}.")

        # Opisy pod przyciskami — liczone PO akcjach, więc pokazują aktualny stan bazy.
        summary = self.project.availability()
        status = self.project.cloud_check_status()
        latest_day = summary.days["date"].iloc[-1] if summary.total_days else "—"
        left.caption(f"Pyta katalog STAC o zdjęcia, których nie ma jeszcze w bazie. "
                     f"W bazie: {summary.total_days} dni ze zdjęciem, najnowsze: {latest_day}.")
        right.caption(f"Liczy chmury nad samym miastem z maski SCL (każde zdjęcie raz). "
                      f"Sprawdzone: {status.checked} · czeka: {status.waiting} · pominięte: {status.skipped} "
                      f"(cały kafel zachmurzony > {config.MAX_TILE_CLOUD_TO_CHECK:.0f}%).")
        if summary.total_days == 0:
            st.info("Baza jest pusta — kliknij „Pobierz nowe zdjęcia z katalogu”.")
            return

        st.subheader("Dostępność zdjęć")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Dni ze zdjęciem", summary.total_days)
        c2.metric(f"Bez chmur (chmury ≤ {summary.max_cloud:.0f}%)", summary.usable_days,
                  f"{summary.usable_percent:.1f}% wszystkich", delta_color="off")
        c3.metric("Najdłuższa przerwa", f"{summary.longest_gap_days} dni")
        latest = summary.latest_usable
        c4.metric("Najnowsze użyteczne", latest.date if latest else "—")

        st.markdown("**Średnia liczba użytecznych dni w miesiącu**")
        st.bar_chart(self.months_in_order(summary.average_by_month.rename("użyteczne dni")))

        st.markdown("**Użyteczne dni w każdym miesiącu każdego roku**")
        st.dataframe(summary.usable_by_month.style.format("{:.0f}", na_rep="").background_gradient(
            cmap="Blues", axis=None))

        self.explain(
            "1. **Pobierz nowe zdjęcia** wysyła zapytanie do katalogu STAC (Earth Search): "
            "obszar Rzeszowa, zakres dat → odpowiedź JSON z listą zdjęć. Lista trafia do bazy SQLite. "
            "Klasy: `EarthSearchSource`, `AvailabilityChecker`, `SceneRepository`.\n"
            "2. **Sprawdź chmury** pobiera dla każdego zdjęcia mapę klas SCL (tylko wycinek miasta) "
            "i liczy, jaki procent Rzeszowa zasłaniają chmury. Klasa: `LocalCloudEstimator`.\n"
            "3. Zdjęcie jest **użyteczne**, gdy chmury, ich cienie i brak danych zasłaniają najwyżej 20% miasta. "
            "Śnieg nie jest tu liczony — sprawdzamy go dopiero przy analizie zieleni.")

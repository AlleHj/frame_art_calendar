# Version: 2026-12-11 - Förhandsgranskning med väderprognos, tidsfokus, flerdagarsband, Gemensam-rad och elpris-kvartsgraf
"""Genererar en fristående HTML-förhandsgranskning direkt från Pillow-motorn i renderer.py."""

from __future__ import annotations

import base64
import pathlib
import sys
from datetime import date, datetime, timedelta

try:
    from custom_components.frame_art_calendar.const import (
        FONT_SCALE_NORMAL,
        INTEGRATION_VERSION,
        RESOLUTION_FHD,
        SCANDINAVIAN_PALETTE,
        SHARED_CAT_HOMEWORK,
        SHARED_CAT_OTHER,
        SHARED_CAT_PACK,
        SHARED_CAT_SCHEMA,
        THEME_CHARCOAL_CANVAS,
        THEME_GALLERY_WHITE,
        THEME_NORDIC_LINEN,
        THEME_WARM_SAND,
    )
    from custom_components.frame_art_calendar.renderer import (
        CalendarRenderPayload,
        DayWeatherForecast,
        HeaderSensorPill,
        LegendItem,
        RenderDayColumn,
        RenderEvent,
        RenderPersonRow,
        RenderSharedRow,
        RenderSpanningBar,
        SharedDayCell,
        SharedDayEntry,
        SpotPriceSeries,
        render_calendar_image,
    )
except ModuleNotFoundError:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    from custom_components.frame_art_calendar.const import (
        FONT_SCALE_NORMAL,
        INTEGRATION_VERSION,
        RESOLUTION_FHD,
        SCANDINAVIAN_PALETTE,
        SHARED_CAT_HOMEWORK,
        SHARED_CAT_OTHER,
        SHARED_CAT_PACK,
        SHARED_CAT_SCHEMA,
        THEME_CHARCOAL_CANVAS,
        THEME_GALLERY_WHITE,
        THEME_NORDIC_LINEN,
        THEME_WARM_SAND,
    )
    from custom_components.frame_art_calendar.renderer import (
        CalendarRenderPayload,
        DayWeatherForecast,
        HeaderSensorPill,
        LegendItem,
        RenderDayColumn,
        RenderEvent,
        RenderPersonRow,
        RenderSharedRow,
        RenderSpanningBar,
        SharedDayCell,
        SharedDayEntry,
        SpotPriceSeries,
        render_calendar_image,
    )

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

PREVIEW_DIR = REPO_ROOT / "preview"
PREVIEW_HTML_PATH = PREVIEW_DIR / "tv_preview.html"

_THEME_METADATA: tuple[tuple[str, str, str, str], ...] = (
    (
        THEME_WARM_SAND,
        "Varm sand",
        "Varm skandinavisk sandton med mjuk papperstextur",
        "1_varm_sand.jpg",
    ),
    (
        THEME_NORDIC_LINEN,
        "Nordiskt linne",
        "Ljust linnepapper med fin fibrig pappersstruktur",
        "2_nordiskt_linne.jpg",
    ),
    (
        THEME_GALLERY_WHITE,
        "Gallerivit",
        "Krispigt konstgalleripapper med hög kontrast",
        "3_gallerivit.jpg",
    ),
    (
        THEME_CHARCOAL_CANVAS,
        "Mörk kolduk",
        "Dämpad mörk kolduk för bländfri kvällsbelysning",
        "4_mork_kolduk.jpg",
    ),
)


def build_showcase_payload(theme: str = THEME_WARM_SAND) -> CalendarRenderPayload:
    """Bygger ett komplett och realistiskt svenskt familjeunderlag med alla aktiva funktioner.

    Inkluderar 5 familjemedlemmar (sorteras A–Ö av renderaren), 7 dagars namnsdagar,
    helgdag/advent, utetemperatur med väderikon, innetemperatur, husets effekt i kW,
    elspotpris, den sammanhållna el- och kostnadspanelen (kWh idag, kr idag, kWh månad)
    samt den smygande skandinaviska hustomten längs horisontlinjen.
    """
    today = date(2026, 12, 10)
    rendered_at = datetime(2026, 12, 10, 14, 30)
    window = tuple(today + timedelta(days=offset) for offset in range(7))

    namedays = (
        "Malin, Malena",
        "Daniel, Daniela",
        "Alexander, Alexis",
        "Lucia",
        "Sten, Sixten",
        "Gottfrid",
        "Assar",
    )
    holidays: dict[date, str] = {
        window[3]: "Tredje advent · Luciadagen",
    }

    daily_wx = (
        DayWeatherForecast(condition="partlycloudy", temperature=1.0, templow=-3.0),
        DayWeatherForecast(condition="snowy", temperature=-1.0, templow=-5.0),
        DayWeatherForecast(condition="sunny", temperature=0.0, templow=-4.0),
        DayWeatherForecast(condition="cloudy", temperature=2.0, templow=-1.0),
        DayWeatherForecast(condition="rainy", temperature=4.0, templow=1.0),
        DayWeatherForecast(condition="partlycloudy", temperature=3.0, templow=-1.0),
        DayWeatherForecast(condition="sunny", temperature=2.0, templow=-2.0),
    )

    day_headers = tuple(
        RenderDayColumn(
            target_date=d,
            is_holiday=(d in holidays or d.weekday() == 6),
            holiday_label=holidays.get(d),
            nameday=namedays[idx],
            weather=daily_wx[idx],
        )
        for idx, d in enumerate(window)
    )

    c_alex = SCANDINAVIAN_PALETTE[0]
    c_lina = SCANDINAVIAN_PALETTE[1]
    c_allea = SCANDINAVIAN_PALETTE[2]
    c_vera = SCANDINAVIAN_PALETTE[3]
    c_vincent = SCANDINAVIAN_PALETTE[4]

    def _empty_week() -> dict[date, tuple[list[RenderEvent], list[RenderEvent]]]:
        """Skapar tomma dagslistor (heldagar, tidsatta) för alla 7 dagar i fönstret."""
        return {d: ([], []) for d in window}

    # Alexander
    alex_days = _empty_week()
    alex_days[window[0]][1].append(
        RenderEvent(
            summary="Projektmöte",
            start=datetime(2026, 12, 10, 9, 0),
            end=datetime(2026, 12, 10, 10, 30),
            all_day=False,
            accent_colors=(c_alex,),
            calendar_labels=("Alexander",),
            time_status="past",
        )
    )
    alex_days[window[0]][1].append(
        RenderEvent(
            summary="Budgetgenomgång",
            start=datetime(2026, 12, 10, 14, 0),
            end=datetime(2026, 12, 10, 15, 30),
            all_day=False,
            accent_colors=(c_alex,),
            calendar_labels=("Alexander",),
            time_status="active",
        )
    )
    alex_days[window[1]][1].append(
        RenderEvent(
            summary="Padel med Jonas",
            start=datetime(2026, 12, 11, 17, 0),
            end=datetime(2026, 12, 11, 18, 30),
            all_day=False,
            accent_colors=(c_alex,),
            calendar_labels=("Alexander",),
            location="Padelhallen",
        )
    )
    alex_days[window[2]][0].append(
        RenderEvent(
            summary="Alexanders namnsdag",
            start=window[2],
            end=window[3],
            all_day=True,
            accent_colors=(c_alex,),
            calendar_labels=("Alexander",),
        )
    )
    alex_days[window[6]][1].append(
        RenderEvent(
            summary="Jobbresa till Halmstad",
            start=datetime(2026, 12, 16, 7, 30),
            end=datetime(2026, 12, 16, 16, 0),
            all_day=False,
            accent_colors=(c_alex,),
            calendar_labels=("Alexander",),
        )
    )

    # Allea
    allea_days = _empty_week()
    allea_days[window[0]][1].append(
        RenderEvent(
            summary="Dansuppvisning genrep",
            start=datetime(2026, 12, 10, 16, 30),
            end=datetime(2026, 12, 10, 18, 0),
            all_day=False,
            accent_colors=(c_allea,),
            calendar_labels=("Allea",),
            location="Kulturhuset",
            time_status="next",
        )
    )
    allea_days[window[0]][1].append(
        RenderEvent(
            summary="Kvällsrepetition hemma",
            start=datetime(2026, 12, 10, 19, 0),
            end=datetime(2026, 12, 10, 20, 0),
            all_day=False,
            accent_colors=(c_allea,),
            calendar_labels=("Allea",),
        )
    )
    allea_days[window[3]][1].append(
        RenderEvent(
            summary="Luciatåg i kyrkan",
            start=datetime(2026, 12, 13, 16, 0),
            end=datetime(2026, 12, 13, 17, 30),
            all_day=False,
            accent_colors=(c_allea,),
            calendar_labels=("Allea",),
        )
    )
    allea_days[window[5]][1].append(
        RenderEvent(
            summary="Tandläkaren",
            start=datetime(2026, 12, 15, 13, 15),
            end=datetime(2026, 12, 15, 14, 0),
            all_day=False,
            accent_colors=(c_allea,),
            calendar_labels=("Allea",),
            location="Folktandvården",
        )
    )

    # Lina
    lina_days = _empty_week()
    lina_days[window[0]][0].append(
        RenderEvent(
            summary="Hemarbete",
            start=window[0],
            end=window[1],
            all_day=True,
            accent_colors=(c_lina,),
            calendar_labels=("Lina",),
        )
    )
    lina_days[window[1]][1].append(
        RenderEvent(
            summary="Julbord med jobbet",
            start=datetime(2026, 12, 11, 18, 30),
            end=datetime(2026, 12, 11, 22, 0),
            all_day=False,
            accent_colors=(c_lina,),
            calendar_labels=("Lina",),
            location="Stadshotellet",
        )
    )
    lina_days[window[3]][1].append(
        RenderEvent(
            summary="Adventsfika hos mormor & morfar",
            start=datetime(2026, 12, 13, 13, 30),
            end=datetime(2026, 12, 13, 15, 30),
            all_day=False,
            accent_colors=(c_lina,),
            calendar_labels=("Lina",),
        )
    )
    lina_days[window[5]][1].append(
        RenderEvent(
            summary="Yoga & rörlighet",
            start=datetime(2026, 12, 15, 18, 30),
            end=datetime(2026, 12, 15, 19, 30),
            all_day=False,
            accent_colors=(c_lina,),
            calendar_labels=("Lina",),
        )
    )

    # Vera
    vera_days = _empty_week()
    vera_days[window[2]][1].append(
        RenderEvent(
            summary="Simskola avslutning",
            start=datetime(2026, 12, 12, 13, 40),
            end=datetime(2026, 12, 12, 14, 30),
            all_day=False,
            accent_colors=(c_vera,),
            calendar_labels=("Vera",),
            location="Simhallen",
        )
    )
    vera_days[window[4]][1].append(
        RenderEvent(
            summary="Fotboll inomhus",
            start=datetime(2026, 12, 14, 18, 0),
            end=datetime(2026, 12, 14, 19, 0),
            all_day=False,
            accent_colors=(c_vera,),
            calendar_labels=("Vera",),
            location="Idrottshallen",
        )
    )
    vera_days[window[6]][1].append(
        RenderEvent(
            summary="Dackegymnastik",
            start=datetime(2026, 12, 16, 17, 45),
            end=datetime(2026, 12, 16, 18, 45),
            all_day=False,
            accent_colors=(c_vera,),
            calendar_labels=("Vera",),
        )
    )

    # Vincent
    vincent_days = _empty_week()
    vincent_days[window[0]][1].append(
        RenderEvent(
            summary="Innebandyträning",
            start=datetime(2026, 12, 10, 17, 30),
            end=datetime(2026, 12, 10, 18, 45),
            all_day=False,
            accent_colors=(c_vincent,),
            calendar_labels=("Vincent",),
            location="Sporthallen B",
        )
    )
    vincent_days[window[2]][0].append(
        RenderEvent(
            summary="Kompiskalas hos Liam",
            start=window[2],
            end=window[3],
            all_day=True,
            accent_colors=(c_vincent,),
            calendar_labels=("Vincent",),
            is_birthday=True,
        )
    )
    vincent_days[window[6]][1].append(
        RenderEvent(
            summary="Dackegymnastik",
            start=datetime(2026, 12, 16, 17, 45),
            end=datetime(2026, 12, 16, 18, 45),
            all_day=False,
            accent_colors=(c_vincent,),
            calendar_labels=("Vincent",),
        )
    )

    def _to_person_row(
        label: str,
        color: str,
        day_map: dict[date, tuple[list[RenderEvent], list[RenderEvent]]],
        max_events: int = 2,
    ) -> RenderPersonRow:
        """Omvandlar en persons veckokarta till en typad RenderPersonRow.

        ``max_events`` motsvarar kalenderns inställning "Max antal händelser per dag"
        och styr både synliga händelser per ruta och radens vikt i höjdfördelningen.
        """
        return RenderPersonRow(
            label=label,
            color=color,
            max_events=max_events,
            day_cells=tuple(
                RenderDayColumn(
                    target_date=d,
                    all_day_events=tuple(day_map[d][0]),
                    timed_events=tuple(day_map[d][1]),
                )
                for d in window
            ),
        )

    # Olika max per kalender så att den viktade radhöjden + flerdagarsband syns
    alex_row = _to_person_row("Alexander", c_alex, alex_days, max_events=3)
    alex_row_with_span = RenderPersonRow(
        label=alex_row.label,
        color=alex_row.color,
        day_cells=alex_row.day_cells,
        max_events=alex_row.max_events,
        spanning_bars=(
            RenderSpanningBar(
                summary="Konferens i Göteborg",
                start_col=3,
                end_col=5,
                color=c_alex,
            ),
        ),
    )
    person_rows = (
        _to_person_row("Vincent", c_vincent, vincent_days, max_events=1),
        _to_person_row("Lina", c_lina, lina_days, max_events=3),
        alex_row_with_span,
        _to_person_row("Vera", c_vera, vera_days, max_events=2),
        _to_person_row("Allea", c_allea, allea_days, max_events=1),
    )

    # Neutral rad "Gemensam" längst ner för schema, läxor, ta med & övrigt
    shared_row = RenderSharedRow(
        label="Gemensam",
        max_events=4,
        day_cells=(
            SharedDayCell(
                target_date=window[0],
                entries=(
                    SharedDayEntry(
                        category=SHARED_CAT_SCHEMA,
                        names=("Vera", "Vincent"),
                        text="Skola",
                        time_label="08:10–14:30",
                    ),
                    SharedDayEntry(
                        category=SHARED_CAT_HOMEWORK,
                        names=("Vera",),
                        text="Glosor kap. 3",
                    ),
                    SharedDayEntry(
                        category=SHARED_CAT_PACK,
                        names=(),
                        text="Matsäck till skogen",
                    ),
                ),
            ),
            SharedDayCell(
                target_date=window[1],
                entries=(
                    SharedDayEntry(
                        category=SHARED_CAT_SCHEMA,
                        names=("Vera", "Vincent"),
                        text="Skola",
                        time_label="08:10–13:40",
                    ),
                    SharedDayEntry(
                        category=SHARED_CAT_OTHER,
                        names=(),
                        text="Lämna biblioteksböcker",
                    ),
                ),
            ),
            SharedDayCell(target_date=window[2], entries=()),
            SharedDayCell(
                target_date=window[3], entries=(), hidden_schema_for_holiday=True
            ),
            SharedDayCell(
                target_date=window[4],
                entries=(
                    SharedDayEntry(
                        category=SHARED_CAT_SCHEMA,
                        names=("Vera", "Vincent"),
                        text="Skola",
                        time_label="08:10–14:30",
                    ),
                    SharedDayEntry(
                        category=SHARED_CAT_PACK,
                        names=("Vincent",),
                        text="Gympakläder",
                    ),
                ),
            ),
            SharedDayCell(
                target_date=window[5],
                entries=(
                    SharedDayEntry(
                        category=SHARED_CAT_SCHEMA,
                        names=("Vera",),
                        text="Skola",
                        time_label="08:10–14:30",
                    ),
                ),
            ),
            SharedDayCell(target_date=window[6], entries=()),
        ),
    )

    # Realistisk svensk 96-kvarts elpriskurva för bottengrafen (öre/kWh)
    hourly_base = (
        42,
        38,
        35,
        33,
        36,
        48,
        76,
        118,
        146,
        134,
        112,
        96,
        88,
        84,
        82,
        92,
        128,
        168,
        174,
        152,
        124,
        98,
        72,
        54,
    )
    quarter_vals = tuple(
        float(hourly_base[h] + ((q - 1.5) * 2.5)) for h in range(24) for q in range(4)
    )
    spot_price_series = SpotPriceSeries(
        values=quarter_vals,
        unit="öre/kWh",
        current_index=14 * 4 + 2,
        is_quarterly=True,
        label="Elpris",
        current_value=84.0,
    )

    legend_items = (
        LegendItem("Alexander", c_alex),
        LegendItem("Allea", c_allea),
        LegendItem("Lina", c_lina),
        LegendItem("Vera", c_vera),
        LegendItem("Vincent", c_vincent),
    )

    sensor_pills = (
        HeaderSensorPill(
            kind="outdoor",
            label="Ute",
            value_text="-1,8 °C",
            numeric_value=-1.8,
            unit="°C",
            weather_state="partlycloudy",
        ),
        HeaderSensorPill(
            kind="indoor",
            label="Inne",
            value_text="21,4 °C",
            numeric_value=21.4,
            unit="°C",
        ),
        HeaderSensorPill(
            kind="house_power",
            label="Effekt",
            value_text="2,4 kW",
            numeric_value=2.4,
            unit="kW",
        ),
        HeaderSensorPill(
            kind="spot_price",
            label="Elpris",
            value_text="84 öre/kWh",
            numeric_value=84.0,
            unit="öre/kWh",
        ),
        HeaderSensorPill(
            kind="energy_today",
            label="Köpt el idag",
            value_text="34,6 kWh",
            numeric_value=34.6,
            unit="kWh",
        ),
        HeaderSensorPill(
            kind="cost_today",
            label="Kostnad idag",
            value_text="58 kr",
            numeric_value=58.0,
            unit="kr",
        ),
        HeaderSensorPill(
            kind="energy_month",
            label="Köpt denna månad",
            value_text="412 kWh",
            numeric_value=412.0,
            unit="kWh",
        ),
    )

    return CalendarRenderPayload(
        today=today,
        rendered_at=rendered_at,
        days=day_headers,
        person_rows=person_rows,
        shared_row=shared_row,
        spot_price_series=spot_price_series,
        resolution=RESOLUTION_FHD,
        theme=theme,
        font_scale=FONT_SCALE_NORMAL,
        language="sv",
        show_week_numbers=True,
        show_seasonal_santa=True,
        nameday_today=namedays[0],
        legend_items=legend_items,
        sensor_pills=sensor_pills,
    )


def render_all_theme_jpegs() -> dict[str, bytes]:
    """Renderar pixel-exakta 1920x1080 JPEG-bilder för samtliga 4 teman via renderer.py."""
    return {
        theme_key: render_calendar_image(build_showcase_payload(theme=theme_key))
        for theme_key, _, _, _ in _THEME_METADATA
    }


def build_tv_preview_html(
    jpegs_by_theme: dict[str, bytes] | None = None,
) -> str:
    """Renderar samtliga 4 teman via renderer.py och bygger en fristående HTML-fil."""
    rendered_jpegs = jpegs_by_theme or render_all_theme_jpegs()
    encoded_by_theme: dict[str, str] = {
        theme_key: base64.b64encode(rendered_jpegs[theme_key]).decode("ascii")
        for theme_key, _, _, _ in _THEME_METADATA
    }

    theme_buttons_html = "\n".join(
        f'          <button type="button" class="pill-btn{" active" if idx == 0 else ""}" '
        f'data-theme="{key}" title="{desc}">{title}</button>'
        for idx, (key, title, desc, _) in enumerate(_THEME_METADATA)
    )

    js_images_entries = ",\n        ".join(
        f'"{key}": "data:image/jpeg;base64,{encoded_by_theme[key]}"'
        for key, _, _, _ in _THEME_METADATA
    )

    default_src = f"data:image/jpeg;base64,{encoded_by_theme[_THEME_METADATA[0][0]]}"

    return f"""<!DOCTYPE html>
<html lang="sv">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Väggkalender – Pixel-exakt TV-förhandsgranskning (Samsung The Frame)</title>
  <style>
    :root {{
      --wall-top: #e8e3da;
      --wall-bottom: #d6cfc3;
      --bezel-outer: #5c402c;
      --bezel-mid: #74533a;
      --bezel-inner: #3b281b;
      --panel-bg: rgba(25, 23, 21, 0.88);
      --panel-border: rgba(255, 255, 255, 0.14);
      --accent: #c86d51;
    }}

    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}

    body {{
      min-height: 100vh;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at 50% 18%, var(--wall-top) 0%, var(--wall-bottom) 100%);
      color: #1f1d1a;
      display: flex;
      flex-direction: column;
      align-items: center;
      transition: background 0.25s ease;
    }}

    body.wall-dark {{
      --wall-top: #262523;
      --wall-bottom: #141312;
    }}

    body.bezel-oak {{
      --bezel-outer: #b89872;
      --bezel-mid: #cdb08c;
      --bezel-inner: #8a6d4b;
    }}

    body.bezel-black {{
      --bezel-outer: #1d1d1f;
      --bezel-mid: #2f2f32;
      --bezel-inner: #0d0d0e;
    }}

    body.bezel-white {{
      --bezel-outer: #e7e5e0;
      --bezel-mid: #f7f6f2;
      --bezel-inner: #c4c0b8;
    }}

    .toolbar {{
      width: 100%;
      background: var(--panel-bg);
      backdrop-filter: blur(12px);
      color: #f5f2ec;
      border-bottom: 1px solid var(--panel-border);
      padding: 10px 20px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      position: sticky;
      top: 0;
      z-index: 20;
    }}

    .brand {{
      display: flex;
      align-items: baseline;
      gap: 10px;
    }}

    .brand h1 {{
      font-size: 15px;
      font-weight: 650;
      letter-spacing: 0.01em;
    }}

    .brand .badge {{
      font-size: 11px;
      padding: 2px 8px;
      border-radius: 999px;
      background: rgba(200, 109, 81, 0.24);
      border: 1px solid rgba(200, 109, 81, 0.55);
      color: #ffd9cc;
    }}

    .controls {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 14px;
    }}

    .control-group {{
      display: flex;
      align-items: center;
      gap: 6px;
    }}

    .group-label {{
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: rgba(245, 242, 236, 0.62);
      margin-right: 2px;
    }}

    .pill-btn {{
      appearance: none;
      border: 1px solid rgba(255, 255, 255, 0.16);
      background: rgba(255, 255, 255, 0.07);
      color: #f3efe8;
      font-size: 12px;
      font-weight: 500;
      padding: 5px 11px;
      border-radius: 999px;
      cursor: pointer;
      transition: all 0.16s ease;
    }}

    .pill-btn:hover {{
      background: rgba(255, 255, 255, 0.15);
    }}

    .pill-btn.active {{
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
      font-weight: 600;
    }}

    .stage {{
      flex: 1;
      width: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 28px 32px 24px;
    }}

    /* Samsung The Frame magnetram med realistisk fasning och väggskugga */
    .the-frame-tv {{
      width: min(94vw, calc((100vh - 135px) * (16 / 9)));
      max-width: 1720px;
      padding: clamp(12px, 1.35vw, 24px);
      background: linear-gradient(145deg, var(--bezel-mid) 0%, var(--bezel-outer) 52%, var(--bezel-inner) 100%);
      border-radius: 3px;
      box-shadow:
        0 30px 65px rgba(0, 0, 0, 0.34),
        0 8px 20px rgba(0, 0, 0, 0.22),
        inset 0 1px 1px rgba(255, 255, 255, 0.22);
      position: relative;
      transition: all 0.22s ease;
    }}

    .bezel-lip {{
      padding: 3px;
      background: var(--bezel-inner);
      box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.65);
    }}

    .screen-wrap {{
      position: relative;
      width: 100%;
      aspect-ratio: 16 / 9;
      background: #121212;
      overflow: hidden;
    }}

    /* Subtil antireflex-känsla (Matte Display) ovanpå den äkta Pillow-JPEG-bilden */
    .screen-wrap::after {{
      content: "";
      position: absolute;
      inset: 0;
      pointer-events: none;
      box-shadow: inset 0 0 18px rgba(0, 0, 0, 0.14);
    }}

    #tv-screen-img {{
      display: block;
      width: 100%;
      height: 100%;
      object-fit: fill;
      user-select: none;
    }}

    /* Läget "Exakt TV-yta (utan ram)" och "1:1 1920x1080 pixlar" */
    body.mode-raw {{
      background: #0f0f10;
    }}

    body.mode-raw .stage {{
      padding: 12px;
    }}

    body.mode-raw .the-frame-tv {{
      padding: 0;
      background: none;
      box-shadow: 0 12px 36px rgba(0, 0, 0, 0.6);
      width: min(98vw, calc((100vh - 82px) * (16 / 9)));
      max-width: 1920px;
    }}

    body.mode-raw .bezel-lip {{
      padding: 0;
      box-shadow: none;
    }}

    body.mode-raw .screen-wrap::after {{
      display: none;
    }}

    body.mode-pixel1to1 {{
      background: #0f0f10;
    }}

    body.mode-pixel1to1 .stage {{
      padding: 16px;
      overflow: auto;
      align-items: flex-start;
      justify-content: flex-start;
    }}

    body.mode-pixel1to1 .the-frame-tv {{
      width: 1920px;
      max-width: none;
      padding: 0;
      background: none;
      box-shadow: none;
    }}

    body.mode-pixel1to1 .bezel-lip {{
      padding: 0;
      box-shadow: none;
    }}

    body.mode-pixel1to1 .screen-wrap::after {{
      display: none;
    }}

    .caption {{
      margin-top: 12px;
      font-size: 12px;
      color: rgba(31, 29, 26, 0.68);
      text-align: center;
    }}

    body.wall-dark .caption,
    body.mode-raw .caption,
    body.mode-pixel1to1 .caption {{
      color: rgba(245, 242, 236, 0.62);
    }}
  </style>
</head>
<body class="bezel-walnut">
  <header class="toolbar">
    <div class="brand">
      <h1>Väggkalender · Samsung The Frame</h1>
      <span class="badge">Pixel-exakt JPEG från renderer.py · v{INTEGRATION_VERSION}</span>
    </div>

    <div class="controls">
      <div class="control-group" id="theme-group">
        <span class="group-label">Konsttema:</span>
{theme_buttons_html}
      </div>

      <div class="control-group" id="view-group">
        <span class="group-label">Visning:</span>
        <button type="button" class="pill-btn active" data-view="framed">The Frame på vägg</button>
        <button type="button" class="pill-btn" data-view="raw">Ren TV-bild</button>
        <button type="button" class="pill-btn" data-view="pixel1to1">1:1 (1920×1080 px)</button>
      </div>

      <div class="control-group" id="bezel-group">
        <span class="group-label">Ram &amp; vägg:</span>
        <button type="button" class="pill-btn active" data-bezel="walnut">Valnöt</button>
        <button type="button" class="pill-btn" data-bezel="oak">Ljus ek</button>
        <button type="button" class="pill-btn" data-bezel="black">Svart</button>
        <button type="button" class="pill-btn" data-bezel="white">Vit</button>
        <button type="button" class="pill-btn" id="wall-toggle" title="Växla mellan dagsljusvägg och kvällsbelysning">Kvällsvägg</button>
      </div>
    </div>
  </header>

  <main class="stage">
    <div class="the-frame-tv">
      <div class="bezel-lip">
        <div class="screen-wrap">
          <img id="tv-screen-img" src="{default_src}" width="1920" height="1080" alt="Exakt 1920x1080-rendering från Väggkalender">
        </div>
      </div>
    </div>
    <p class="caption">
      Bilden ovan är <strong>inte</strong> en CSS-kopia – den är renderad direkt av produktionsmotorn
      <code>custom_components/frame_art_calendar/renderer.py</code> (1920×1080 JPEG 4:4:4) och uppdateras automatiskt vid utveckling och testkörning.
    </p>
  </main>

  <script>
    (() => {{
      const THEME_IMAGES = {{
        {js_images_entries}
      }};

      const imgEl = document.getElementById("tv-screen-img");
      const themeBtns = document.querySelectorAll("#theme-group .pill-btn");
      const viewBtns = document.querySelectorAll("#view-group .pill-btn");
      const bezelBtns = document.querySelectorAll("#bezel-group .pill-btn[data-bezel]");
      const wallToggle = document.getElementById("wall-toggle");

      themeBtns.forEach((btn) => {{
        btn.addEventListener("click", () => {{
          const key = btn.dataset.theme;
          if (!key || !THEME_IMAGES[key]) return;
          imgEl.src = THEME_IMAGES[key];
          themeBtns.forEach((b) => b.classList.toggle("active", b === btn));
        }});
      }});

      viewBtns.forEach((btn) => {{
        btn.addEventListener("click", () => {{
          const mode = btn.dataset.view;
          document.body.classList.remove("mode-raw", "mode-pixel1to1");
          if (mode === "raw") document.body.classList.add("mode-raw");
          if (mode === "pixel1to1") document.body.classList.add("mode-pixel1to1");
          viewBtns.forEach((b) => b.classList.toggle("active", b === btn));
        }});
      }});

      bezelBtns.forEach((btn) => {{
        btn.addEventListener("click", () => {{
          const bezel = btn.dataset.bezel;
          document.body.classList.remove("bezel-walnut", "bezel-oak", "bezel-black", "bezel-white");
          document.body.classList.add("bezel-" + bezel);
          bezelBtns.forEach((b) => b.classList.toggle("active", b === btn));
        }});
      }});

      wallToggle.addEventListener("click", () => {{
        const dark = document.body.classList.toggle("wall-dark");
        wallToggle.classList.toggle("active", dark);
      }});
    }})();
  </script>
</body>
</html>
"""


def write_tv_preview_html(
    output_path: pathlib.Path = PREVIEW_HTML_PATH,
) -> pathlib.Path:
    """Skriver preview/tv_preview.html samt de 4 klickbara .jpg-bilderna i preview/."""
    jpegs_by_theme = render_all_theme_jpegs()
    html_content = build_tv_preview_html(jpegs_by_theme)
    output_dir = output_path.parent
    output_dir.mkdir(parents=True, exist_ok=True)

    for theme_key, _, _, filename in _THEME_METADATA:
        jpg_path = output_dir / filename
        raw_bytes = jpegs_by_theme[theme_key]
        if not jpg_path.is_file() or jpg_path.read_bytes() != raw_bytes:
            jpg_path.write_bytes(raw_bytes)

    if (
        not output_path.is_file()
        or output_path.read_text(encoding="utf-8") != html_content
    ):
        output_path.write_text(html_content, encoding="utf-8")
    return output_path


if __name__ == "__main__":
    written = write_tv_preview_html()
    print(f"Skapade pixel-exakt TV-förhandsgranskning: {written}")

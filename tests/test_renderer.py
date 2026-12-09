# Version: 2026-12-09 - Visuella och geometriska enhetstester för teman och Pillow-designmotor
"""Enhetstester för Task 2: färgteman, pastelltoning och supersamplad Pillow-rendering."""

from __future__ import annotations

import io
import pathlib
from datetime import date, datetime, timedelta

import pytest
from PIL import Image, ImageStat

from custom_components.frame_art_calendar.const import (
    FONT_SCALE_COMPACT,
    FONT_SCALE_LARGE,
    FONT_SCALE_NORMAL,
    RESOLUTION_4K,
    RESOLUTION_FHD,
    SCANDINAVIAN_PALETTE,
    THEME_CHARCOAL_CANVAS,
    THEME_GALLERY_WHITE,
    THEME_NORDIC_LINEN,
    THEME_OPTIONS,
    THEME_WARM_SAND,
)
from custom_components.frame_art_calendar.renderer import (
    FONT_SANS_REGULAR,
    CalendarRenderPayload,
    HeaderSensorPill,
    LegendItem,
    RenderDayColumn,
    RenderEvent,
    RenderPersonRow,
    _compute_santa_day_progress,
    _load_font,
    _normalize_and_sort_person_rows,
    _truncate_text,
    _wrap_text_lines,
    render_calendar_image,
)
from custom_components.frame_art_calendar.themes import (
    SPOT_COLOR_HIGH,
    SPOT_COLOR_LOW,
    SPOT_COLOR_MEDIUM,
    blend_rgb,
    compute_event_card_colors,
    compute_spot_price_indicator_color,
    get_font_scale_factor,
    get_theme,
)


def _build_swedish_family_payload(
    *,
    resolution: str = RESOLUTION_FHD,
    theme: str = THEME_NORDIC_LINEN,
    font_scale: str = FONT_SCALE_NORMAL,
    language: str = "sv",
) -> CalendarRenderPayload:
    """Skapar ett realistiskt 7-dagars testunderlag för en 6-personers svensk familj."""
    # Välj 28 december så att månadsskiftet till 1 januari också testas i samma vy
    today = date(2026, 12, 28)
    rendered_at = datetime(2026, 12, 28, 15, 20)

    family = [
        LegendItem("Alexander", SCANDINAVIAN_PALETTE[0]),
        LegendItem("Lina", SCANDINAVIAN_PALETTE[1]),
        LegendItem("Elvira", SCANDINAVIAN_PALETTE[2]),
        LegendItem("Alvin", SCANDINAVIAN_PALETTE[3]),
        LegendItem("Vincent", SCANDINAVIAN_PALETTE[4]),
        LegendItem("Vera", SCANDINAVIAN_PALETTE[5]),
    ]

    namedays = [
        "Värnlösa barns dag",
        "Natalia",
        "Abel, Set",
        "Sylvester",
        "Nyårsdagen",
        "Svea",
        "Alfred, Alfrida",
    ]

    # Dag 0 (Idag): Heldag + födelsedag + sammanslagen familjeaktivitet + platsrad
    day0 = RenderDayColumn(
        target_date=today,
        nameday=namedays[0],
        all_day_events=(
            RenderEvent(
                summary="Vera fyller 7 år!",
                start=today,
                end=today + timedelta(days=1),
                all_day=True,
                accent_colors=(SCANDINAVIAN_PALETTE[5],),
                calendar_labels=("Vera",),
                is_birthday=True,
            ),
            RenderEvent(
                summary="Jullov hela familjen ÅÄÖ åäö",
                start=today,
                end=today + timedelta(days=1),
                all_day=True,
                accent_colors=(SCANDINAVIAN_PALETTE[0], SCANDINAVIAN_PALETTE[1]),
                calendar_labels=("Alexander", "Lina"),
            ),
        ),
        timed_events=(
            RenderEvent(
                summary="Fotbollsträning inomhus med föräldramöte",
                start=datetime(2026, 12, 28, 17, 30),
                end=datetime(2026, 12, 28, 19, 0),
                all_day=False,
                accent_colors=(
                    SCANDINAVIAN_PALETTE[2],
                    SCANDINAVIAN_PALETTE[3],
                    SCANDINAVIAN_PALETTE[4],
                ),
                calendar_labels=("Elvira", "Alvin", "Vincent"),
                location="Björkhallen A-plan",
            ),
            RenderEvent(
                summary="Födelsedagsmiddag hos mormor & morfar i Ängelholm",
                start=datetime(2026, 12, 28, 19, 30),
                end=datetime(2026, 12, 28, 21, 30),
                all_day=False,
                accent_colors=tuple(SCANDINAVIAN_PALETTE[:6]),
                calendar_labels=(
                    "Alexander",
                    "Lina",
                    "Elvira",
                    "Alvin",
                    "Vincent",
                    "Vera",
                ),
                location="Storgatan 14",
            ),
        ),
    )

    # Dag 1 (Imorgon): >10 händelser för att verifiera overflow-indikatorn (+X händelser till)
    overflow_events = tuple(
        RenderEvent(
            summary=f"Aktivitet {idx + 1}: Simskola & träning åäö",
            start=datetime(2026, 12, 29, 8 + (idx % 12), 0),
            end=datetime(2026, 12, 29, 8 + (idx % 12), 45),
            all_day=False,
            accent_colors=(SCANDINAVIAN_PALETTE[idx % 6],),
            calendar_labels=(family[idx % 6].label,),
            location="Simhallen" if idx % 2 == 0 else None,
        )
        for idx in range(12)
    )
    day1 = RenderDayColumn(
        target_date=today + timedelta(days=1),
        nameday=namedays[1],
        timed_events=overflow_events,
    )

    # Dag 2: Helt tom dag (verifierar lugn pappersyta med centrerat streck)
    day2 = RenderDayColumn(
        target_date=today + timedelta(days=2),
        nameday=namedays[2],
    )

    # Dag 3: Nyårsafton med extremt långt sammansatt ord
    day3 = RenderDayColumn(
        target_date=today + timedelta(days=3),
        nameday=namedays[3],
        timed_events=(
            RenderEvent(
                summary="Nyårsförberedelseplaneringsmötesgenomgång",
                start=datetime(2026, 12, 31, 14, 0),
                end=datetime(2026, 12, 31, 14, 0),
                all_day=False,
                accent_colors=(SCANDINAVIAN_PALETTE[0],),
                calendar_labels=("Alexander",),
            ),
        ),
    )

    # Dag 4: 1 januari (månadsskifte + röd helgdag!)
    day4 = RenderDayColumn(
        target_date=today + timedelta(days=4),
        is_holiday=True,
        nameday=namedays[4],
        all_day_events=(
            RenderEvent(
                summary="Nyårsdagen",
                start=today + timedelta(days=4),
                end=today + timedelta(days=5),
                all_day=True,
                accent_colors=(SCANDINAVIAN_PALETTE[7],),
                is_holiday=True,
            ),
        ),
    )

    # Dag 5 & Dag 6
    day5 = RenderDayColumn(
        target_date=today + timedelta(days=5),
        nameday=namedays[5],
        timed_events=(
            RenderEvent(
                summary="Skridskoåkning",
                start=datetime(2027, 1, 2, 11, 0),
                end=datetime(2027, 1, 2, 13, 0),
                all_day=False,
                accent_colors=(SCANDINAVIAN_PALETTE[1], SCANDINAVIAN_PALETTE[5]),
            ),
        ),
    )
    day6 = RenderDayColumn(
        target_date=today + timedelta(days=6),  # Söndag
        nameday=namedays[6],
    )

    pills = (
        HeaderSensorPill(
            kind="outdoor",
            label="Ute",
            value_text="-3,4 °C",
            numeric_value=-3.4,
            unit="°C",
            weather_state="snowy",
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
            value_text="18,4 kWh",
            numeric_value=18.4,
            unit="kWh",
        ),
        HeaderSensorPill(
            kind="cost_today",
            label="Kostnad idag",
            value_text="34,50 kr",
            numeric_value=34.5,
            unit="kr",
        ),
        HeaderSensorPill(
            kind="energy_month",
            label="Köpt denna månad",
            value_text="412,6 kWh",
            numeric_value=412.6,
            unit="kWh",
        ),
    )

    # Skapa explicita personrader i osorterad ordning för att testa A–Ö-sortering
    person_rows = (
        RenderPersonRow(
            label="Lina",
            color=SCANDINAVIAN_PALETTE[1],
            day_cells=(day0, day2, day3, day4, day5, day6, day1),
        ),
        RenderPersonRow(
            label="Alexander",
            color=SCANDINAVIAN_PALETTE[0],
            day_cells=(day0, day1, day2, day3, day4, day5, day6),
        ),
        RenderPersonRow(
            label="Elvira",
            color=SCANDINAVIAN_PALETTE[2],
            day_cells=(day0, day2, day5, day3, day4, day6, day1),
        ),
    )

    header_days = tuple(
        RenderDayColumn(
            target_date=today + timedelta(days=idx),
            is_holiday=(idx == 4),
            holiday_label="Nyårsdagen" if idx == 4 else None,
            nameday=namedays[idx],
        )
        for idx in range(7)
    )

    return CalendarRenderPayload(
        today=today,
        rendered_at=rendered_at,
        days=header_days,
        person_rows=person_rows,
        resolution=resolution,
        theme=theme,
        font_scale=font_scale,
        language=language,
        show_week_numbers=True,
        max_events_per_day=8,
        nameday_today="Värnlösa barns dag",
        legend_items=tuple(family),
        sensor_pills=pills,
    )


def test_themes_and_spot_price_colors() -> None:
    """Verifierar alla färgteman, pastelltoning och elprisets statusprick."""
    assert get_theme(None).key == THEME_NORDIC_LINEN
    assert get_theme("okänt_tema").key == THEME_NORDIC_LINEN
    assert get_theme(THEME_CHARCOAL_CANVAS).is_dark is True
    assert get_font_scale_factor(None) == 1.0
    assert get_font_scale_factor(FONT_SCALE_LARGE) == 1.15

    assert blend_rgb((255, 255, 255), (0, 0, 0), 0.5) == (128, 128, 128)

    # Sammanslagen kortfärg med duplicerad hex ska dedupliceras
    card_colors = compute_event_card_colors(
        get_theme(THEME_NORDIC_LINEN),
        ["#C86D51", "#5F8575", "#C86D51"],
        is_today=True,
    )
    assert len(card_colors.stripe_colors) == 2

    fallback_colors = compute_event_card_colors(get_theme(THEME_WARM_SAND), [])
    assert len(fallback_colors.stripe_colors) == 1

    assert compute_spot_price_indicator_color(None, "öre/kWh") is None
    assert compute_spot_price_indicator_color(55.0, "öre/kWh") == SPOT_COLOR_LOW
    assert compute_spot_price_indicator_color(120.0, "öre/kWh") == SPOT_COLOR_MEDIUM
    assert compute_spot_price_indicator_color(210.0, "öre/kWh") == SPOT_COLOR_HIGH
    # Verifiera kr/kWh-normalisering (1.95 kr/kWh = 195 öre/kWh -> HÖG)
    assert compute_spot_price_indicator_color(0.45, "kr/kWh") == SPOT_COLOR_LOW
    assert compute_spot_price_indicator_color(1.25, "SEK/kWh") == SPOT_COLOR_MEDIUM
    assert compute_spot_price_indicator_color(1.95, "kr/kWh") == SPOT_COLOR_HIGH


def test_render_1080p_and_save_reference_image(tmp_path: pathlib.Path) -> None:
    """Verifierar att 1920x1080-rendering ger skarp JPEG med innehåll i alla tre zoner."""
    payload = _build_swedish_family_payload(resolution=RESOLUTION_FHD)
    jpeg_bytes = render_calendar_image(payload)
    assert len(jpeg_bytes) > 50_000

    out_file = tmp_path / "vaggkalender_1080p.jpg"
    out_file.write_bytes(jpeg_bytes)
    assert out_file.is_file()

    with Image.open(io.BytesIO(jpeg_bytes)) as img:
        assert img.format == "JPEG"
        assert img.mode == "RGB"
        assert img.size == (1920, 1080)

        # Kontrollera att samtliga 3 layoutzoner (sidhuvud, matris, sidfot) innehåller grafik
        header_stat = ImageStat.Stat(img.crop((44, 44, 1876, 160)))
        matrix_stat = ImageStat.Stat(img.crop((44, 176, 1876, 1000)))
        footer_stat = ImageStat.Stat(img.crop((1400, 1005, 1876, 1045)))

        assert max(header_stat.stddev) > 4.0
        assert max(matrix_stat.stddev) > 6.0
        assert max(footer_stat.stddev) > 1.5


def test_render_4k_uhd_exact_dimensions() -> None:
    """Verifierar att 3840x2160-rendering (2.0x skalning) har exakta 4K-dimensioner."""
    payload = _build_swedish_family_payload(
        resolution=RESOLUTION_4K,
        theme=THEME_CHARCOAL_CANVAS,
    )
    jpeg_bytes = render_calendar_image(payload)
    with Image.open(io.BytesIO(jpeg_bytes)) as img:
        assert img.size == (3840, 2160)
        stat = ImageStat.Stat(img)
        # Charcoal canvas är mörkt men aldrig helt kolsvart (0,0,0) och har tydlig kontrast
        assert 15.0 < sum(stat.mean) / 3 < 90.0
        assert max(stat.stddev) > 8.0


@pytest.mark.parametrize("theme_key", THEME_OPTIONS)
@pytest.mark.parametrize(
    "font_scale",
    [FONT_SCALE_COMPACT, FONT_SCALE_NORMAL, FONT_SCALE_LARGE],
)
def test_all_themes_and_font_scales_render_cleanly(
    theme_key: str,
    font_scale: str,
) -> None:
    """Verifierar att samtliga fyra teman och tre textskalor renderar utan fel."""
    payload = _build_swedish_family_payload(
        resolution=RESOLUTION_FHD,
        theme=theme_key,
        font_scale=font_scale,
    )
    jpeg_bytes = render_calendar_image(payload)
    with Image.open(io.BytesIO(jpeg_bytes)) as img:
        assert img.size == (1920, 1080)


def test_unavailable_sensors_english_and_sunny_weather() -> None:
    """Verifierar defensiv rendering vid unavailable-sensorer, engelska och få dagar."""
    today = date(2026, 12, 9)
    payload = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 9, 8, 5),
        days=(),  # Verifierar att motorn fyller ut till 7 tomma dagar automatiskt
        resolution="okänd_upplösning",
        theme=THEME_GALLERY_WHITE,
        language="en",
        show_week_numbers=False,
        nameday_today=None,
        legend_items=(),
        sensor_pills=(
            HeaderSensorPill(
                kind="outdoor",
                label="Out",
                value_text="—",
                weather_state="sunny",
            ),
        ),
    )
    jpeg_bytes = render_calendar_image(payload)
    with Image.open(io.BytesIO(jpeg_bytes)) as img:
        assert img.size == (1920, 1080)

    # Testa även enbart den sammanhållna elöversiktspanelen (utan primärkapslar)
    only_energy_payload = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 9, 8, 5),
        days=(),
        theme=THEME_GALLERY_WHITE,
        sensor_pills=(
            HeaderSensorPill(
                kind="energy_today",
                label="Köpt el idag",
                value_text="18,4 kWh",
            ),
            HeaderSensorPill(
                kind="cost_today",
                label="Kostnad idag",
                value_text="34,50 kr",
            ),
        ),
    )
    only_energy_jpeg = render_calendar_image(only_energy_payload)
    with Image.open(io.BytesIO(only_energy_jpeg)) as img_en:
        assert img_en.size == (1920, 1080)


def test_text_wrapping_and_truncation_edge_cases() -> None:
    """Verifierar kantfall vid texttrunkering och ordradbrytning."""
    font = _load_font(FONT_SANS_REGULAR, 16)
    assert _truncate_text("", font, 100) == ""
    assert _truncate_text("Kort", font, 2) == ""
    truncated = _truncate_text(
        "En väldigt lång mening som måste kortas av snyggt", font, 110
    )
    assert truncated.endswith("…")

    assert _wrap_text_lines("", font, 100, max_lines=2) == []
    lines = _wrap_text_lines(
        "Föräldramöte och terminsavslutning i skolan med fika",
        font,
        140,
        max_lines=2,
    )
    assert len(lines) == 2


def test_horizontal_person_row_alphabetical_sorting_and_six_people() -> None:
    """Verifierar att personrader alltid sorteras i svensk A–Ö-ordning samt 6-personerslayout."""
    today = date(2026, 12, 9)
    unsorted_rows = (
        RenderPersonRow(label="Lina", color="#5F8575"),
        RenderPersonRow(label="Alexander", color="#C86D51"),
        RenderPersonRow(label="Elvira", color="#4A7499"),
    )
    sorted_rows = _normalize_and_sort_person_rows(today, unsorted_rows, (), ())
    assert [row.label for row in sorted_rows] == ["Alexander", "Elvira", "Lina"]

    # Testa även 6 familjemedlemmar i kompakt läge
    six_rows = tuple(
        RenderPersonRow(
            label=name,
            color=SCANDINAVIAN_PALETTE[idx],
            day_cells=(
                RenderDayColumn(
                    target_date=today,
                    timed_events=(
                        RenderEvent(
                            summary=f"{name} träning",
                            start=datetime(2026, 12, 9, 17, 0),
                            end=datetime(2026, 12, 9, 18, 0),
                            all_day=False,
                            accent_colors=(SCANDINAVIAN_PALETTE[idx],),
                        ),
                    ),
                ),
            ),
        )
        for idx, name in enumerate(
            ["Vincent", "Lina", "Alexander", "Vera", "Elvira", "Alvin"]
        )
    )
    payload = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 9, 16, 0),
        days=(),
        person_rows=six_rows,
    )
    jpeg_bytes = render_calendar_image(payload)
    with Image.open(io.BytesIO(jpeg_bytes)) as img:
        assert img.size == (1920, 1080)


def test_seasonal_santa_day_progression_and_themes() -> None:
    """Verifierar att hustomten vandrar från vänster (morgon) till höger (kväll)."""
    assert _compute_santa_day_progress(datetime(2026, 12, 9, 5, 30)) == 0.0
    assert _compute_santa_day_progress(datetime(2026, 12, 9, 6, 0)) == 0.0
    assert _compute_santa_day_progress(datetime(2026, 12, 9, 14, 0)) == 0.5
    assert _compute_santa_day_progress(datetime(2026, 12, 9, 22, 0)) == 1.0
    assert _compute_santa_day_progress(datetime(2026, 12, 9, 23, 45)) == 1.0

    base = _build_swedish_family_payload()
    morning_bytes = render_calendar_image(
        CalendarRenderPayload(
            today=base.today,
            rendered_at=datetime(2026, 12, 24, 7, 0),
            days=base.days,
            person_rows=base.person_rows,
            show_seasonal_santa=True,
            nameday_today="Eva",
            sensor_pills=base.sensor_pills,
        )
    )
    evening_bytes = render_calendar_image(
        CalendarRenderPayload(
            today=base.today,
            rendered_at=datetime(2026, 12, 24, 21, 0),
            days=base.days,
            person_rows=base.person_rows,
            show_seasonal_santa=True,
            nameday_today="Eva",
            sensor_pills=base.sensor_pills,
        )
    )
    # Hustomten har vandrat från morgonposition till kvällsposition längs horisontlinjen
    with (
        Image.open(io.BytesIO(morning_bytes)) as img_m,
        Image.open(io.BytesIO(evening_bytes)) as img_e,
    ):
        left_band_m = ImageStat.Stat(img_m.crop((380, 108, 520, 155)))
        left_band_e = ImageStat.Stat(img_e.crop((380, 108, 520, 155)))
        assert max(left_band_m.stddev) > max(left_band_e.stddev) + 3.0

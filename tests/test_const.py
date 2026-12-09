# Version: 2026-12-09 - Enhetstester för konstanter, språkformatering, typsnitt och språkfiler
"""Enhetstester för Task 1: konstanter, typsnitt och synkroniserade översättningar."""

from __future__ import annotations

import json
import pathlib
from datetime import date, datetime
from typing import Any

from PIL import ImageFont

from custom_components.frame_art_calendar.const import (
    DOMAIN,
    RESOLUTION_4K,
    RESOLUTION_FHD,
    RESOLUTION_PROFILES,
    SCANDINAVIAN_PALETTE,
    format_cell_overflow,
    format_column_day_label,
    format_header_date,
    format_more_events,
    format_nameday_subtitle,
    format_short_month,
    format_updated_footer,
    format_week_badge,
    format_week_event_count,
    hex_to_rgb,
    normalize_language,
    rgb_to_hex,
    slugify_host,
    swedish_sort_key,
)

COMPONENT_DIR = (
    pathlib.Path(__file__).resolve().parents[1]
    / "custom_components"
    / "frame_art_calendar"
)


def _collect_json_key_paths(data: dict[str, Any], prefix: str = "") -> set[str]:
    """Samlar rekursivt alla nyckelsökvägar i ett JSON-uppslagsverk."""
    paths: set[str] = set()
    for key, value in data.items():
        current = f"{prefix}.{key}" if prefix else key
        paths.add(current)
        if isinstance(value, dict):
            paths.update(_collect_json_key_paths(value, current))
    return paths


def test_manifest_and_translations_synced() -> None:
    """Verifierar manifest.json samt att strings.json, en.json och sv.json har identiska nycklar."""
    manifest = json.loads((COMPONENT_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == DOMAIN
    assert manifest["name"] == "Väggkalender"
    assert "categories" not in manifest
    assert manifest["requirements"] == ["samsungframetv[async]>=4.0.0"]

    strings = json.loads((COMPONENT_DIR / "strings.json").read_text(encoding="utf-8"))
    en_trans = json.loads(
        (COMPONENT_DIR / "translations" / "en.json").read_text(encoding="utf-8")
    )
    sv_trans = json.loads(
        (COMPONENT_DIR / "translations" / "sv.json").read_text(encoding="utf-8")
    )

    strings_paths = _collect_json_key_paths(strings)
    assert strings_paths == _collect_json_key_paths(en_trans)
    assert strings_paths == _collect_json_key_paths(sv_trans)
    assert sv_trans["entity"]["switch"]["art_mode"]["name"] == "Konstläge"
    assert (
        sv_trans["entity"]["sensor"]["status"]["state_attributes"]["target_host"][
            "name"
        ]
        == "TV-adress"
    )
    assert strings == sv_trans
    assert en_trans == sv_trans


def test_bundled_ofl_fonts_load_with_swedish_glyphs() -> None:
    """Verifierar att alla paketerade OFL-typsnitt kan laddas av Pillow med åäöÅÄÖ."""
    fonts_dir = COMPONENT_DIR / "fonts"
    expected_fonts = [
        "InstrumentSerif-Regular.ttf",
        "InstrumentSerif-Italic.ttf",
        "PlusJakartaSans-Regular.ttf",
        "PlusJakartaSans-Medium.ttf",
        "PlusJakartaSans-SemiBold.ttf",
        "PlusJakartaSans-Bold.ttf",
    ]
    assert (fonts_dir / "OFL.txt").is_file()
    for font_name in expected_fonts:
        font_path = fonts_dir / font_name
        assert font_path.is_file(), f"Saknar typsnittsfil: {font_name}"
        font = ImageFont.truetype(str(font_path), 32)
        bbox = font.getbbox("Onsdag 9 december ÅÄÖ åäö")
        assert (bbox[2] - bbox[0]) > 100


def test_language_and_date_helpers() -> None:
    """Verifierar att all datum- och etikettformatering alltid är på svenska oavsett indataspråk."""
    sample = date(2026, 12, 9)  # Onsdag vecka 50
    jan_first = date(2027, 1, 1)

    assert normalize_language(None) == "sv"
    assert normalize_language("sv-SE") == "sv"
    assert normalize_language("en-GB") == "sv"
    assert normalize_language("en") == "sv"

    assert format_header_date(sample, "sv") == "Onsdag 9 december"
    assert format_header_date(sample, "en") == "Onsdag 9 december"

    assert format_column_day_label(0, sample, "sv") == "IDAG · ONSDAG"
    assert format_column_day_label(1, date(2026, 12, 10), "sv") == "IMORGON · TORSDAG"
    assert format_column_day_label(2, date(2026, 12, 11), "sv") == "FREDAG"
    assert format_column_day_label(0, sample, "en") == "IDAG · ONSDAG"
    assert format_column_day_label(1, date(2026, 12, 10), "en") == "IMORGON · TORSDAG"
    assert format_column_day_label(2, date(2026, 12, 11), "en") == "FREDAG"

    assert format_short_month(jan_first, "sv") == "jan"
    assert format_short_month(jan_first, "en") == "jan"

    assert format_week_badge(sample, "sv") == "VECKA 50"
    assert format_week_badge(sample, "en") == "VECKA 50"

    assert format_nameday_subtitle("Anna", "sv") == "Dagens namnsdag: Anna"
    assert format_nameday_subtitle("Anna", "en") == "Dagens namnsdag: Anna"

    assert format_more_events(1, "sv") == "+1 händelse till"
    assert format_more_events(3, "sv") == "+3 händelser till"
    assert format_more_events(1, "en") == "+1 händelse till"
    assert format_more_events(3, "en") == "+3 händelser till"

    ts = datetime(2026, 12, 9, 15, 20)
    assert format_updated_footer(ts, "sv") == "Uppdaterad 15:20"
    assert format_updated_footer(ts, "en") == "Uppdaterad 15:20"


def test_color_and_resolution_helpers() -> None:
    """Verifierar färgkonvertering, host-slug och upplösningsprofiler."""
    assert RESOLUTION_PROFILES[RESOLUTION_FHD] == (1920, 1080, 1.0)
    assert RESOLUTION_PROFILES[RESOLUTION_4K] == (3840, 2160, 2.0)
    assert len(SCANDINAVIAN_PALETTE) == 8

    assert hex_to_rgb("#C86D51") == (200, 109, 81)
    assert hex_to_rgb("#fff") == (255, 255, 255)
    assert hex_to_rgb("ogiltig") == (200, 109, 81)
    assert hex_to_rgb("#ZZZZZZ") == (200, 109, 81)

    assert rgb_to_hex([200, 109, 81]) == "#C86D51"
    assert rgb_to_hex([999, -5, 0]) == "#FF0000"
    assert rgb_to_hex([1, 2]) == SCANDINAVIAN_PALETTE[0]

    assert slugify_host("192.168.1.124") == "192_168_1_124"
    assert slugify_host("  ") == "tv"

    # Svensk bokstavssortering (A-Z följt av Å, Ä, Ö)
    family = ["Lina", "Alexander", "Elvira"]
    assert sorted(family, key=swedish_sort_key) == ["Alexander", "Elvira", "Lina"]
    nordic_names = ["Örjan", "Zara", "Åke", "Älva", "Alvin"]
    assert sorted(nordic_names, key=swedish_sort_key) == [
        "Alvin",
        "Zara",
        "Åke",
        "Älva",
        "Örjan",
    ]

    assert format_cell_overflow(2, "sv") == "+2 till"
    assert format_cell_overflow(2, "en") == "+2 till"
    assert format_week_event_count(1, "sv") == "1 händelse i veckan"
    assert format_week_event_count(4, "sv") == "4 händelser i veckan"
    assert format_week_event_count(1, "en") == "1 händelse i veckan"
    assert format_week_event_count(4, "en") == "4 händelser i veckan"

# Version: 2026-12-09 - Färgteman, pastelltoning, kontrastberäkning och elprisindikatorer
"""Färgteman och typografisk färgberäkning för Väggkalender ('Nordic Fine Art Print')."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from .const import (
    DEFAULT_FONT_SCALE,
    DEFAULT_THEME,
    FONT_SCALE_FACTORS,
    SCANDINAVIAN_PALETTE,
    THEME_CHARCOAL_CANVAS,
    THEME_GALLERY_WHITE,
    THEME_NORDIC_LINEN,
    THEME_WARM_SAND,
    hex_to_rgb,
)

type RGBColor = tuple[int, int, int]
type RGBAColor = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class ArtTheme:
    """Representerar ett komplett färg- och pappersschema för ett konsttema."""

    key: str
    is_dark: bool
    has_paper_grain: bool
    grain_opacity: float
    background: RGBColor
    today_card_bg: RGBColor
    today_card_border: RGBColor
    today_top_accent: RGBColor
    column_card_bg: RGBColor
    column_border: RGBColor
    hairline: RGBColor
    text_primary: RGBColor
    text_secondary: RGBColor
    text_muted: RGBColor
    holiday_accent: RGBColor
    pill_bg: RGBColor
    pill_border: RGBColor
    badge_bg: RGBColor
    badge_text: RGBColor
    event_tint_strength: float
    allday_tint_strength: float


@dataclass(frozen=True, slots=True)
class EventCardColors:
    """Beräknade bakgrunds-, kant-, linje- och textfärger för ett händelsekort."""

    card_bg: RGBColor
    border_color: RGBColor
    stripe_colors: tuple[RGBColor, ...]
    text_primary: RGBColor
    text_secondary: RGBColor


# Fyra kuraterade konstteman anpassade för Samsung The Frames matta panel och ljussensor
THEMES: Final[dict[str, ArtTheme]] = {
    THEME_NORDIC_LINEN: ArtTheme(
        key=THEME_NORDIC_LINEN,
        is_dark=False,
        has_paper_grain=True,
        grain_opacity=0.022,
        background=(246, 243, 236),  # #F6F3EC varmt linnepapper
        today_card_bg=(255, 255, 255),  # #FFFFFF upplyft idag-kort
        today_card_border=(221, 215, 203),
        today_top_accent=(200, 109, 81),  # #C86D51 terrakotta-toppmarkering
        column_card_bg=(250, 248, 243),
        column_border=(234, 229, 219),
        hairline=(226, 221, 211),
        text_primary=(31, 35, 40),  # #1F2328 högkontrasttext (WCAG AAA)
        text_secondary=(92, 90, 84),
        text_muted=(133, 129, 120),
        holiday_accent=(184, 74, 57),  # #B84A39 dämpad terrakottaröd
        pill_bg=(240, 236, 228),
        pill_border=(222, 216, 204),
        badge_bg=(232, 227, 216),
        badge_text=(66, 63, 57),
        event_tint_strength=0.13,
        allday_tint_strength=0.19,
    ),
    THEME_GALLERY_WHITE: ArtTheme(
        key=THEME_GALLERY_WHITE,
        is_dark=False,
        has_paper_grain=False,
        grain_opacity=0.0,
        background=(250, 250, 250),  # #FAFAFA krispigt gallerivitt
        today_card_bg=(255, 255, 255),
        today_card_border=(216, 220, 226),
        today_top_accent=(74, 116, 153),  # #4A7499 nordisk fjordblå
        column_card_bg=(244, 245, 247),
        column_border=(230, 232, 236),
        hairline=(225, 228, 232),
        text_primary=(24, 26, 31),
        text_secondary=(91, 97, 106),
        text_muted=(132, 138, 148),
        holiday_accent=(184, 74, 57),
        pill_bg=(241, 243, 245),
        pill_border=(223, 226, 230),
        badge_bg=(234, 236, 239),
        badge_text=(55, 60, 68),
        event_tint_strength=0.12,
        allday_tint_strength=0.18,
    ),
    THEME_WARM_SAND: ArtTheme(
        key=THEME_WARM_SAND,
        is_dark=False,
        has_paper_grain=True,
        grain_opacity=0.024,
        background=(239, 234, 225),  # #EFEAE1 varm sandton
        today_card_bg=(251, 248, 243),
        today_card_border=(216, 208, 194),
        today_top_accent=(200, 109, 81),
        column_card_bg=(245, 241, 233),
        column_border=(226, 219, 208),
        hairline=(221, 214, 201),
        text_primary=(34, 32, 29),
        text_secondary=(97, 91, 82),
        text_muted=(136, 129, 118),
        holiday_accent=(184, 74, 57),
        pill_bg=(232, 226, 215),
        pill_border=(213, 206, 193),
        badge_bg=(225, 218, 206),
        badge_text=(69, 64, 57),
        event_tint_strength=0.13,
        allday_tint_strength=0.19,
    ),
    THEME_CHARCOAL_CANVAS: ArtTheme(
        key=THEME_CHARCOAL_CANVAS,
        is_dark=True,
        has_paper_grain=False,
        grain_opacity=0.0,
        background=(28, 29, 33),  # #1C1D21 matt mörkt kolgrått (aldrig #000000)
        today_card_bg=(40, 42, 48),
        today_card_border=(64, 68, 78),
        today_top_accent=(212, 132, 106),
        column_card_bg=(33, 35, 40),
        column_border=(48, 51, 59),
        hairline=(50, 53, 61),
        text_primary=(243, 244, 246),  # #F3F4F6 högkontrast mot mörkt kort
        text_secondary=(170, 175, 186),
        text_muted=(124, 129, 140),
        holiday_accent=(224, 122, 104),
        pill_bg=(37, 39, 46),
        pill_border=(56, 60, 70),
        badge_bg=(45, 48, 56),
        badge_text=(214, 218, 226),
        event_tint_strength=0.20,
        allday_tint_strength=0.26,
    ),
}

# Statusfärger för elspotpris (salviagrön, varm ockra, terrakotta)
SPOT_COLOR_LOW: Final[RGBColor] = (95, 133, 117)  # #5F8575
SPOT_COLOR_MEDIUM: Final[RGBColor] = (201, 150, 59)  # #C9963B
SPOT_COLOR_HIGH: Final[RGBColor] = (200, 109, 81)  # #C86D51


def get_theme(theme_key: str | None) -> ArtTheme:
    """Returnerar valt konsttema eller standardtemat nordic_linen."""
    if not theme_key:
        return THEMES[DEFAULT_THEME]
    return THEMES.get(theme_key, THEMES[DEFAULT_THEME])


def get_font_scale_factor(font_scale: str | None) -> float:
    """Returnerar multiplikator för typografisk storleksskala."""
    if not font_scale:
        return FONT_SCALE_FACTORS[DEFAULT_FONT_SCALE]
    return FONT_SCALE_FACTORS.get(font_scale, FONT_SCALE_FACTORS[DEFAULT_FONT_SCALE])


def blend_rgb(base: RGBColor, accent: RGBColor, ratio: float) -> RGBColor:
    """Blandar två RGB-färger linjärt där ratio (0.0–1.0) anger andelen accentfärg."""
    clamped = max(0.0, min(1.0, ratio))
    inv = 1.0 - clamped
    return (
        round(base[0] * inv + accent[0] * clamped),
        round(base[1] * inv + accent[1] * clamped),
        round(base[2] * inv + accent[2] * clamped),
    )


def compute_event_card_colors(
    theme: ArtTheme,
    accent_hexes: Sequence[str],
    *,
    is_today: bool = False,
    is_all_day: bool = False,
) -> EventCardColors:
    """Beräknar pastelltonad kortbakgrund, accentlinjer och kontrasttext för ett kort.

    Om en händelse är sammanslagen från flera familjemedlemmar bevaras samtliga
    unika accentfärger för den segmenterade vänsterlinjen, medan kortbakgrunden
    tonas mjukt utifrån medelvärdet av berörda personers accentfärger.
    """
    unique_rgbs: list[RGBColor] = []
    for hex_code in accent_hexes:
        rgb = hex_to_rgb(hex_code)
        if rgb not in unique_rgbs:
            unique_rgbs.append(rgb)

    if not unique_rgbs:
        unique_rgbs.append(hex_to_rgb(SCANDINAVIAN_PALETTE[0]))

    # Beräkna genomsnittlig accentfärg för mjuk bakgrundstoning vid flera deltagare
    avg_accent: RGBColor = (
        round(sum(c[0] for c in unique_rgbs) / len(unique_rgbs)),
        round(sum(c[1] for c in unique_rgbs) / len(unique_rgbs)),
        round(sum(c[2] for c in unique_rgbs) / len(unique_rgbs)),
    )

    surface_bg = theme.today_card_bg if is_today else theme.column_card_bg
    tint = theme.allday_tint_strength if is_all_day else theme.event_tint_strength
    card_bg = blend_rgb(surface_bg, avg_accent, tint)
    border_color = blend_rgb(card_bg, avg_accent, 0.22)

    return EventCardColors(
        card_bg=card_bg,
        border_color=border_color,
        stripe_colors=tuple(unique_rgbs),
        text_primary=theme.text_primary,
        text_secondary=theme.text_secondary,
    )


def compute_spot_price_indicator_color(
    numeric_value: float | None,
    unit: str | None,
) -> RGBColor | None:
    """Beräknar diskret statuspricksfärg för elspotpris (låg/medel/hög nivå).

    Hanterar både öre/kWh (och c/kWh) samt kr/kWh (och SEK/kWh eller EUR/kWh)
    genom att normalisera kr-baserade enheter till öre (x100).
    """
    if numeric_value is None:
        return None

    normalized_ore = numeric_value
    if unit:
        lowered_unit = unit.strip().lower()
        if (
            "kr" in lowered_unit or "sek" in lowered_unit or "eur" in lowered_unit
        ) and ("öre" not in lowered_unit and "ore" not in lowered_unit):
            normalized_ore = numeric_value * 100.0

    if normalized_ore <= 80.0:
        return SPOT_COLOR_LOW
    if normalized_ore <= 160.0:
        return SPOT_COLOR_MEDIUM
    return SPOT_COLOR_HIGH

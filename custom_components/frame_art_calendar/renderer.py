# Version: 2026-12-11 - Valbar tidshorisont (5/7/14 dagar) och valfri radsortering i familjematrisen
"""Skalbar, 4x-supersamplad Pillow-renderingsmotor för Väggkalender i horisontell matris."""

from __future__ import annotations

import io
import math
import pathlib
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from typing import Final

from PIL import Image, ImageDraw, ImageFont

from .const import (
    CAL_MAX_EVENTS_MAX,
    CAL_MAX_EVENTS_MIN,
    DEFAULT_CAL_MAX_EVENTS,
    DEFAULT_FONT_SCALE,
    DEFAULT_RESOLUTION,
    DEFAULT_SHARED_LABEL,
    DEFAULT_SHARED_MAX_EVENTS,
    DEFAULT_SHOW_WEEK_NUMBERS,
    DEFAULT_SORT_CALENDARS_ALPHABETICALLY,
    DEFAULT_THEME,
    DEFAULT_WINDOW_DAYS,
    RESOLUTION_FHD,
    RESOLUTION_PROFILES,
    SCANDINAVIAN_PALETTE,
    SHARED_CAT_HOMEWORK,
    SHARED_CAT_OTHER,
    SHARED_CAT_PACK,
    SHARED_CAT_SCHEMA,
    SHARED_CATEGORY_ORDER,
    SHARED_CATEGORY_TITLES,
    format_cell_overflow,
    format_column_day_label,
    format_header_date,
    format_nameday_subtitle,
    format_short_month,
    format_updated_footer,
    format_week_badge,
    format_week_event_count,
    hex_to_rgb,
    normalize_language,
    normalize_window_days,
    swedish_sort_key,
)
from .themes import (
    ArtTheme,
    EventCardColors,
    RGBColor,
    blend_rgb,
    compute_event_card_colors,
    compute_spot_price_indicator_color,
    get_font_scale_factor,
    get_theme,
)

FONTS_DIR: Final[pathlib.Path] = pathlib.Path(__file__).resolve().parent / "fonts"
FONT_SERIF_REGULAR: Final[str] = "InstrumentSerif-Regular.ttf"
FONT_SERIF_ITALIC: Final[str] = "InstrumentSerif-Italic.ttf"
FONT_SANS_REGULAR: Final[str] = "PlusJakartaSans-Regular.ttf"
FONT_SANS_MEDIUM: Final[str] = "PlusJakartaSans-Medium.ttf"
FONT_SANS_SEMIBOLD: Final[str] = "PlusJakartaSans-SemiBold.ttf"
FONT_SANS_BOLD: Final[str] = "PlusJakartaSans-Bold.ttf"

# Supersamplingsfaktor för silkeslena vektorformer i Pillow
_SS: Final[int] = 4

# Nyckelord för automatisk identifiering av födelsedagar i heldagskapslar
_BIRTHDAY_KEYWORDS: Final[tuple[str, ...]] = (
    "födelsedag",
    "fyller",
    "birthday",
    "årsdag",
)


@dataclass(frozen=True, slots=True)
class LegendItem:
    """Representerar en person eller kalender i sidhuvudets familjeförklaring."""

    label: str
    color: str


@dataclass(frozen=True, slots=True)
class HeaderSensorPill:
    """Representerar ett informationskort (pill) uppe till höger i sidhuvudet."""

    kind: str  # "outdoor", "indoor", "house_power" eller "spot_price"
    label: str
    value_text: str
    numeric_value: float | None = None
    unit: str | None = None
    weather_state: str | None = None


@dataclass(frozen=True, slots=True)
class RenderEvent:
    """Normaliserad kalenderhändelse redo att ritas ut i en dagsruta."""

    summary: str
    start: datetime | date
    end: datetime | date
    all_day: bool
    accent_colors: tuple[str, ...]
    calendar_labels: tuple[str, ...] = ()
    location: str | None = None
    is_holiday: bool = False
    is_birthday: bool = False
    time_status: str | None = None  # "past", "active", "next" i IDAG-kolumnen


@dataclass(frozen=True, slots=True)
class DayWeatherForecast:
    """Kompakt daglig väderprognos för en dagskolumns sidhuvud."""

    condition: str | None = None
    temperature: float | None = None
    templow: float | None = None


@dataclass(frozen=True, slots=True)
class RenderDayColumn:
    """Innehåll och metadata för en av de rullande dagarna."""

    target_date: date
    is_holiday: bool = False
    holiday_label: str | None = None
    nameday: str | None = None
    weather: DayWeatherForecast | None = None
    all_day_events: tuple[RenderEvent, ...] = ()
    timed_events: tuple[RenderEvent, ...] = ()


@dataclass(frozen=True, slots=True)
class RenderSpanningBar:
    """Sammanhängande flerdagarsband (t.ex. lov, resa eller läger) över flera kolumner."""

    summary: str
    start_col: int
    end_col: int
    color: str
    continues_left: bool = False
    continues_right: bool = False
    is_birthday: bool = False


@dataclass(frozen=True, slots=True)
class RenderPersonRow:
    """En horisontell kalenderrad för en familjemedlem (visas i bokstavsordning A–Ö).

    ``max_events`` anger hur många händelser som högst visas per dagsruta i raden
    och styr även radens vikt vid den proportionella fördelningen av radhöjd.
    """

    label: str
    color: str
    day_cells: tuple[RenderDayColumn, ...] = ()
    max_events: int = DEFAULT_CAL_MAX_EVENTS
    spanning_bars: tuple[RenderSpanningBar, ...] = ()


@dataclass(frozen=True, slots=True)
class SharedDayEntry:
    """En kategoriserad och ev. sammanslagen post i raden 'Gemensam'."""

    category: str
    names: tuple[str, ...] = ()
    text: str = ""
    time_label: str | None = None


@dataclass(frozen=True, slots=True)
class SharedDayCell:
    """En dagscell i raden 'Gemensam' med kategoriserade poster."""

    target_date: date
    entries: tuple[SharedDayEntry, ...] = ()
    hidden_schema_for_holiday: bool = False


@dataclass(frozen=True, slots=True)
class RenderSharedRow:
    """Familjens neutrala, färglösa rad längst ner för schema, läxor, ta med & övrigt."""

    label: str = DEFAULT_SHARED_LABEL
    day_cells: tuple[SharedDayCell, ...] = ()
    max_events: int = DEFAULT_SHARED_MAX_EVENTS


@dataclass(frozen=True, slots=True)
class SpotPriceSeries:
    """Dagens elpriskurva (96 kvartar eller 24 timmar) för bottengrafen i kalendern."""

    values: tuple[float, ...]
    unit: str
    current_index: int
    is_quarterly: bool = True
    label: str = "Elpris"
    current_value: float | None = None


@dataclass(frozen=True, slots=True)
class CalendarRenderPayload:
    """Fullständig indata för rendering av en horisontell väggkalenderbild."""

    today: date
    rendered_at: datetime
    days: tuple[RenderDayColumn, ...]
    person_rows: tuple[RenderPersonRow, ...] = ()
    shared_row: RenderSharedRow | None = None
    spot_price_series: SpotPriceSeries | None = None
    resolution: str = DEFAULT_RESOLUTION
    theme: str = DEFAULT_THEME
    font_scale: str = DEFAULT_FONT_SCALE
    language: str = "sv"
    show_week_numbers: bool = DEFAULT_SHOW_WEEK_NUMBERS
    window_days: int = DEFAULT_WINDOW_DAYS
    sort_alphabetically: bool = DEFAULT_SORT_CALENDARS_ALPHABETICALLY
    show_seasonal_santa: bool = False
    nameday_today: str | None = None
    legend_items: tuple[LegendItem, ...] = ()
    sensor_pills: tuple[HeaderSensorPill, ...] = ()


@lru_cache(maxsize=64)
def _load_font(filename: str, size_px: int) -> ImageFont.FreeTypeFont:
    """Laddar och cachar ett medföljande TTF-typsnitt i angiven pixelstorlek."""
    safe_size = max(8, int(size_px))
    font_path = FONTS_DIR / filename
    return ImageFont.truetype(str(font_path), safe_size)


@lru_cache(maxsize=8)
def _build_paper_grain_tile(opacity: float) -> Image.Image:
    """Skapar en deterministisk 256x256 pappersbrusplatta för matt konstpapperskänsla."""
    tile_size = 256
    rng = random.Random(20261209)
    max_alpha = max(1, min(32, round(255 * opacity * 1.35)))
    raw = bytearray(tile_size * tile_size * 4)

    idx = 0
    for _ in range(tile_size * tile_size):
        tone = rng.randint(0, 1)
        alpha = rng.randint(0, max_alpha)
        if tone == 0:
            raw[idx] = 38
            raw[idx + 1] = 34
            raw[idx + 2] = 28
        else:
            raw[idx] = 255
            raw[idx + 1] = 253
            raw[idx + 2] = 248
        raw[idx + 3] = alpha
        idx += 4

    return Image.frombytes("RGBA", (tile_size, tile_size), bytes(raw))


def _apply_paper_grain(canvas: Image.Image, opacity: float) -> None:
    """Lägger ut pappersbrusplattan sömlöst över hela bakgrundsduken."""
    if opacity <= 0.0:
        return
    tile = _build_paper_grain_tile(round(opacity, 4))
    width, height = canvas.size
    tw, th = tile.size
    for y in range(0, height, th):
        for x in range(0, width, tw):
            crop_w = min(tw, width - x)
            crop_h = min(th, height - y)
            patch = (
                tile
                if (crop_w == tw and crop_h == th)
                else tile.crop((0, 0, crop_w, crop_h))
            )
            canvas.alpha_composite(patch, (x, y))


def _text_width(text: str, font: ImageFont.FreeTypeFont) -> float:
    """Beräknar exakt horisontell textbredd i pixlar."""
    if not text:
        return 0.0
    return float(font.getlength(text))


def _line_height(font: ImageFont.FreeTypeFont, multiplier: float = 1.24) -> int:
    """Beräknar konsekvent radhöjd utifrån typsnittets storlek."""
    return max(10, round(font.size * multiplier))


def _truncate_text(
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: float,
) -> str:
    """Trunkerar en textrad med ellips ('…') så att den aldrig överskrider max_width."""
    cleaned = " ".join(text.split())
    if not cleaned or max_width <= 4:
        return ""
    if _text_width(cleaned, font) <= max_width:
        return cleaned

    ellipsis = "…"
    if _text_width(ellipsis, font) > max_width:
        return ""

    low = 0
    high = len(cleaned)
    best = ellipsis
    while low <= high:
        mid = (low + high) // 2
        candidate = cleaned[:mid].rstrip(" ,.-–·") + ellipsis
        if _text_width(candidate, font) <= max_width:
            best = candidate
            low = mid + 1
        else:
            high = mid - 1
    return best


def _wrap_text_lines(
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: float,
    max_lines: int = 2,
) -> list[str]:
    """Radbryter en titel smart på ordgränser och trunkerar sista raden med '…'."""
    cleaned = " ".join(text.split())
    if not cleaned or max_width <= 4 or max_lines <= 0:
        return []

    words = cleaned.split(" ")
    lines: list[str] = []
    idx = 0

    while idx < len(words) and len(lines) < max_lines:
        is_last_line = len(lines) == max_lines - 1
        if is_last_line:
            remaining = " ".join(words[idx:])
            lines.append(_truncate_text(remaining, font, max_width))
            break

        current = words[idx]
        if _text_width(current, font) > max_width:
            lines.append(_truncate_text(current, font, max_width))
            idx += 1
            continue

        idx += 1
        while idx < len(words):
            candidate = f"{current} {words[idx]}"
            if _text_width(candidate, font) <= max_width:
                current = candidate
                idx += 1
            else:
                break
        lines.append(current)

    return [line for line in lines if line]


def _paste_rounded_box(
    canvas: Image.Image,
    x: int,
    y: int,
    width: int,
    height: int,
    radius: int,
    fill: RGBColor,
    *,
    outline: RGBColor | None = None,
    outline_width: int = 1,
    top_accent: RGBColor | None = None,
    top_accent_height: int = 0,
    left_accent: RGBColor | None = None,
    left_accent_width: int = 0,
) -> None:
    """Ritar en 4x-supersamplad rundad rektangel med valfri topp- eller vänsteraccent."""
    if width <= 0 or height <= 0:
        return

    hi_w = width * _SS
    hi_h = height * _SS
    hi_r = min(radius * _SS, hi_w // 2, hi_h // 2)

    mask = Image.new("L", (hi_w, hi_h), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle((0, 0, hi_w - 1, hi_h - 1), radius=hi_r, fill=255)

    patch = Image.new("RGBA", (hi_w, hi_h), (*fill, 255))
    patch_draw = ImageDraw.Draw(patch)

    if top_accent is not None and top_accent_height > 0:
        patch_draw.rectangle(
            (0, 0, hi_w, top_accent_height * _SS),
            fill=(*top_accent, 255),
        )
    if left_accent is not None and left_accent_width > 0:
        patch_draw.rectangle(
            (0, 0, left_accent_width * _SS, hi_h),
            fill=(*left_accent, 255),
        )

    patch.putalpha(mask)

    if outline is not None and outline_width > 0:
        border_layer = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
        border_draw = ImageDraw.Draw(border_layer)
        border_draw.rounded_rectangle(
            (0, 0, hi_w - 1, hi_h - 1),
            radius=hi_r,
            outline=(*outline, 255),
            width=max(1, outline_width * _SS),
        )
        patch = Image.alpha_composite(patch, border_layer)

    smooth = patch.resize((width, height), resample=Image.Resampling.LANCZOS)
    canvas.alpha_composite(smooth, (x, y))


def _paste_circle(
    canvas: Image.Image,
    center_x: float,
    center_y: float,
    diameter: int,
    fill: RGBColor,
) -> None:
    """Ritar en 4x-supersamplad kantutjämnad cirkel / färgprick."""
    if diameter <= 0:
        return
    pad = 2
    box_w = diameter + pad * 2
    hi_w = box_w * _SS
    patch = Image.new("RGBA", (hi_w, hi_w), (0, 0, 0, 0))
    draw = ImageDraw.Draw(patch)
    p = pad * _SS
    d = diameter * _SS
    draw.ellipse((p, p, p + d - 1, p + d - 1), fill=(*fill, 255))
    smooth = patch.resize((box_w, box_w), resample=Image.Resampling.LANCZOS)
    dest_x = round(center_x - diameter / 2) - pad
    dest_y = round(center_y - diameter / 2) - pad
    canvas.alpha_composite(smooth, (dest_x, dest_y))


def _paste_event_card(
    canvas: Image.Image,
    x: int,
    y: int,
    width: int,
    height: int,
    radius: int,
    colors: EventCardColors,
    stripe_width: int,
    scale: float,
) -> None:
    """Ritar ett 4x-supersamplat händelsekort med skarp vänster accentlinje."""
    if width <= 0 or height <= 0:
        return

    hi_w = width * _SS
    hi_h = height * _SS
    hi_r = min(radius * _SS, hi_w // 2, hi_h // 2)
    hi_sw = max(_SS, stripe_width * _SS)

    mask = Image.new("L", (hi_w, hi_h), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle((0, 0, hi_w - 1, hi_h - 1), radius=hi_r, fill=255)

    patch = Image.new("RGBA", (hi_w, hi_h), (*colors.card_bg, 255))
    draw = ImageDraw.Draw(patch)

    stripes = colors.stripe_colors
    num_stripes = len(stripes)
    if num_stripes == 1:
        draw.rectangle((0, 0, hi_sw, hi_h), fill=(*stripes[0], 255))
    else:
        gap = max(2, round(1.5 * scale * _SS))
        total_gaps = gap * (num_stripes - 1)
        seg_h = max(4, (hi_h - total_gaps) / num_stripes)
        for idx, rgb in enumerate(stripes):
            top = round(idx * (seg_h + gap))
            bottom = hi_h if idx == num_stripes - 1 else round(top + seg_h)
            draw.rectangle((0, top, hi_sw, bottom), fill=(*rgb, 255))

    patch.putalpha(mask)

    border = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
    border_draw = ImageDraw.Draw(border)
    border_draw.rounded_rectangle(
        (0, 0, hi_w - 1, hi_h - 1),
        radius=hi_r,
        outline=(*colors.border_color, 175),
        width=max(1, round(1 * scale * _SS)),
    )
    patch = Image.alpha_composite(patch, border)

    smooth = patch.resize((width, height), resample=Image.Resampling.LANCZOS)
    canvas.alpha_composite(smooth, (x, y))

    if num_stripes > 1:
        dot_d = max(5, round(6 * scale))
        dot_step = dot_d + max(3, round(3 * scale))
        right_start = x + width - round(10 * scale) - dot_d // 2
        dot_y = y + round(10 * scale)
        for idx, rgb in enumerate(reversed(stripes[:4])):
            _paste_circle(
                canvas,
                right_start - idx * dot_step,
                dot_y,
                dot_d,
                rgb,
            )


def _paste_vector_icon(
    canvas: Image.Image,
    kind: str,
    x: int,
    y: int,
    size: int,
    color: RGBColor,
) -> None:
    """Ritar en 4x-supersamplad minimalistisk vektorikon (inkl. house_power i kW)."""
    if size <= 2:
        return
    hi = size * _SS
    patch = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    draw = ImageDraw.Draw(patch)
    stroke = max(2, round(hi * 0.10))
    rgba = (*color, 255)

    if kind == "sparkle":
        cx = cy = hi / 2
        outer = hi * 0.44
        inner = hi * 0.14
        points: list[tuple[float, float]] = []
        for i in range(8):
            angle = i * (math.pi / 4) - math.pi / 2
            rad = outer if i % 2 == 0 else inner
            points.append((cx + math.cos(angle) * rad, cy + math.sin(angle) * rad))
        draw.polygon(points, fill=rgba)

    elif kind == "outdoor":
        cx = round(hi * 0.50)
        bulb_r = round(hi * 0.20)
        bulb_cy = round(hi * 0.74)
        tube_w = round(hi * 0.11)
        draw.rounded_rectangle(
            (cx - tube_w, round(hi * 0.12), cx + tube_w, bulb_cy),
            radius=tube_w,
            outline=rgba,
            width=stroke,
        )
        draw.ellipse(
            (cx - bulb_r, bulb_cy - bulb_r, cx + bulb_r, bulb_cy + bulb_r),
            outline=rgba,
            width=stroke,
        )
        inner_r = max(2, bulb_r // 2)
        draw.ellipse(
            (cx - inner_r, bulb_cy - inner_r, cx + inner_r, bulb_cy + inner_r),
            fill=rgba,
        )

    elif kind == "indoor":
        roof = [
            (hi * 0.12, hi * 0.48),
            (hi * 0.50, hi * 0.14),
            (hi * 0.88, hi * 0.48),
        ]
        draw.line(roof, fill=rgba, width=stroke, joint="curve")
        walls = [
            (hi * 0.24, hi * 0.42),
            (hi * 0.24, hi * 0.84),
            (hi * 0.76, hi * 0.84),
            (hi * 0.76, hi * 0.42),
        ]
        draw.line(walls, fill=rgba, width=stroke, joint="curve")

    elif kind == "house_power":
        # Minimalistisk effektmätare/puls (hus-kontur med liten energiblixt i mitten)
        roof = [
            (hi * 0.10, hi * 0.46),
            (hi * 0.50, hi * 0.12),
            (hi * 0.90, hi * 0.46),
        ]
        draw.line(roof, fill=rgba, width=stroke, joint="curve")
        walls = [
            (hi * 0.22, hi * 0.41),
            (hi * 0.22, hi * 0.86),
            (hi * 0.78, hi * 0.86),
            (hi * 0.78, hi * 0.41),
        ]
        draw.line(walls, fill=rgba, width=stroke, joint="curve")
        mini_bolt = [
            (hi * 0.53, hi * 0.36),
            (hi * 0.37, hi * 0.58),
            (hi * 0.50, hi * 0.58),
            (hi * 0.45, hi * 0.79),
            (hi * 0.64, hi * 0.54),
            (hi * 0.51, hi * 0.54),
        ]
        draw.polygon(mini_bolt, fill=rgba)

    elif kind == "spot_price":
        bolt = [
            (hi * 0.56, hi * 0.10),
            (hi * 0.24, hi * 0.54),
            (hi * 0.50, hi * 0.54),
            (hi * 0.42, hi * 0.90),
            (hi * 0.76, hi * 0.44),
            (hi * 0.50, hi * 0.44),
        ]
        draw.polygon(bolt, fill=rgba)

    elif kind == "energy_summary":
        # Minimalistisk elmätarring med centrerad energiblixt för elöversiktspanelen
        pad_ring = round(hi * 0.08)
        draw.ellipse(
            (pad_ring, pad_ring, hi - pad_ring - 1, hi - pad_ring - 1),
            outline=rgba,
            width=max(2, round(hi * 0.085)),
        )
        inner_bolt = [
            (hi * 0.55, hi * 0.23),
            (hi * 0.34, hi * 0.53),
            (hi * 0.50, hi * 0.53),
            (hi * 0.44, hi * 0.77),
            (hi * 0.66, hi * 0.47),
            (hi * 0.50, hi * 0.47),
        ]
        draw.polygon(inner_bolt, fill=rgba)

    elif kind == "pin":
        cx = hi * 0.50
        r = hi * 0.26
        cy = hi * 0.38
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=rgba, width=stroke)
        draw.line(
            (cx - r * 0.75, cy + r * 0.55, cx, hi * 0.88),
            fill=rgba,
            width=stroke,
        )
        draw.line(
            (cx + r * 0.75, cy + r * 0.55, cx, hi * 0.88),
            fill=rgba,
            width=stroke,
        )

    elif kind == "shared_home":
        # Stilrent skandinaviskt hus för raden Gemensam
        draw.line(
            [(hi * 0.14, hi * 0.50), (hi * 0.50, hi * 0.18), (hi * 0.86, hi * 0.50)],
            fill=rgba,
            width=stroke,
        )
        draw.line(
            [
                (hi * 0.24, hi * 0.44),
                (hi * 0.24, hi * 0.84),
                (hi * 0.76, hi * 0.84),
                (hi * 0.76, hi * 0.44),
            ],
            fill=rgba,
            width=stroke,
        )
        draw.rectangle(
            (hi * 0.43, hi * 0.58, hi * 0.57, hi * 0.84),
            outline=rgba,
            width=max(2, stroke - 1),
        )

    elif kind == "shared_school":
        # Skolhus för kategorin SCHEMA
        draw.line(
            [(hi * 0.14, hi * 0.46), (hi * 0.50, hi * 0.20), (hi * 0.86, hi * 0.46)],
            fill=rgba,
            width=stroke,
        )
        draw.rectangle(
            (hi * 0.22, hi * 0.46, hi * 0.78, hi * 0.84),
            outline=rgba,
            width=stroke,
        )
        draw.line((hi * 0.50, hi * 0.58, hi * 0.50, hi * 0.84), fill=rgba, width=stroke)

    elif kind == "shared_homework":
        # Penna för kategorin LÄXOR
        draw.line((hi * 0.22, hi * 0.78, hi * 0.74, hi * 0.26), fill=rgba, width=stroke)
        draw.line((hi * 0.64, hi * 0.18, hi * 0.82, hi * 0.36), fill=rgba, width=stroke)
        draw.line((hi * 0.16, hi * 0.84, hi * 0.32, hi * 0.76), fill=rgba, width=stroke)

    elif kind == "shared_pack":
        # Ryggsäck för kategorin TA MED
        draw.rounded_rectangle(
            (hi * 0.24, hi * 0.30, hi * 0.76, hi * 0.84),
            radius=round(hi * 0.12),
            outline=rgba,
            width=stroke,
        )
        draw.arc(
            (hi * 0.36, hi * 0.14, hi * 0.64, hi * 0.42),
            start=180,
            end=360,
            fill=rgba,
            width=stroke,
        )
        draw.line((hi * 0.28, hi * 0.56, hi * 0.72, hi * 0.56), fill=rgba, width=stroke)

    elif kind == "shared_other":
        # Liten ring för kategorin ÖVRIGT
        draw.ellipse(
            (hi * 0.28, hi * 0.28, hi * 0.72, hi * 0.72),
            outline=rgba,
            width=stroke,
        )

    elif kind.startswith("weather_"):
        state = kind.removeprefix("weather_").lower()
        if "sun" in state or "clear" in state:
            cx = cy = hi * 0.50
            r = hi * 0.22
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=rgba, width=stroke)
            for i in range(8):
                ang = i * (math.pi / 4)
                draw.line(
                    (
                        cx + math.cos(ang) * hi * 0.31,
                        cy + math.sin(ang) * hi * 0.31,
                        cx + math.cos(ang) * hi * 0.43,
                        cy + math.sin(ang) * hi * 0.43,
                    ),
                    fill=rgba,
                    width=stroke,
                )
        else:
            draw.arc(
                (hi * 0.22, hi * 0.20, hi * 0.68, hi * 0.66),
                start=180,
                end=360,
                fill=rgba,
                width=stroke,
            )
            draw.rounded_rectangle(
                (hi * 0.14, hi * 0.38, hi * 0.86, hi * 0.68),
                radius=round(hi * 0.15),
                outline=rgba,
                width=stroke,
            )
            if "rain" in state or "pour" in state or "snow" in state:
                for rx in (0.32, 0.50, 0.68):
                    draw.line(
                        (hi * rx, hi * 0.75, hi * (rx - 0.05), hi * 0.89),
                        fill=rgba,
                        width=stroke,
                    )

    smooth = patch.resize((size, size), resample=Image.Resampling.LANCZOS)
    canvas.alpha_composite(smooth, (x, y))


def _is_birthday_event(event: RenderEvent) -> bool:
    """Kontrollerar om en händelse ska visas med födelsedagsmarkering."""
    if event.is_birthday:
        return True
    lowered = event.summary.lower()
    return any(keyword in lowered for keyword in _BIRTHDAY_KEYWORDS)


def _format_event_time_range(event: RenderEvent) -> str:
    """Formaterar tidsintervallet för ett tidsatt kort (t.ex. '17:30 – 19:00')."""
    if isinstance(event.start, datetime) and isinstance(event.end, datetime):
        start_txt = event.start.strftime("%H:%M")
        end_txt = event.end.strftime("%H:%M")
        if start_txt == end_txt:
            return start_txt
        return f"{start_txt} – {end_txt}"
    if isinstance(event.start, datetime):
        return event.start.strftime("%H:%M")
    return ""


def _ensure_window_days(
    today: date,
    days: Sequence[RenderDayColumn],
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> tuple[RenderDayColumn, ...]:
    """Säkerställer att renderingsmotorn arbetar med exakt ``window_days`` rullande dagar."""
    num_days = normalize_window_days(window_days)
    by_date = {col.target_date: col for col in days}
    ordered: list[RenderDayColumn] = []
    for offset in range(num_days):
        target = date.fromordinal(today.toordinal() + offset)
        if target in by_date:
            ordered.append(by_date[target])
        else:
            ordered.append(RenderDayColumn(target_date=target))
    return tuple(ordered)


def _ensure_seven_days(
    today: date,
    days: Sequence[RenderDayColumn],
) -> tuple[RenderDayColumn, ...]:
    """Bakåtkompatibel hjälpare som säkerställer exakt 7 rullande dagar."""
    return _ensure_window_days(today, days, DEFAULT_WINDOW_DAYS)


def _normalize_and_sort_person_rows(
    today: date,
    person_rows: Sequence[RenderPersonRow],
    fallback_days: Sequence[RenderDayColumn],
    legend_items: Sequence[LegendItem],
    *,
    sort_alphabetically: bool = DEFAULT_SORT_CALENDARS_ALPHABETICALLY,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> tuple[RenderPersonRow, ...]:
    """Normaliserar personrader och sorterar dem i A–Ö eller behåller egen vald ordning.

    Om anroparen inte skickat in ``person_rows`` men skickat in ``legend_items`` eller
    händelser direkt på ``days`` härleds rader automatiskt för full bakåtkompatibilitet.
    """
    rows: list[RenderPersonRow] = list(person_rows)

    if not rows:
        has_legacy_events = any(
            col.all_day_events or col.timed_events for col in fallback_days
        )
        if legend_items:
            window_fallback = _ensure_window_days(today, fallback_days, window_days)
            for idx, item in enumerate(legend_items):
                # Filtrera ut händelser som matchar personens etikett eller färg
                person_cells: list[RenderDayColumn] = []
                for day_col in window_fallback:
                    matched_all_day = tuple(
                        ev
                        for ev in day_col.all_day_events
                        if item.label in ev.calendar_labels
                        or item.color in ev.accent_colors
                        or (idx == 0 and not ev.calendar_labels)
                    )
                    matched_timed = tuple(
                        ev
                        for ev in day_col.timed_events
                        if item.label in ev.calendar_labels
                        or item.color in ev.accent_colors
                        or (idx == 0 and not ev.calendar_labels)
                    )
                    person_cells.append(
                        RenderDayColumn(
                            target_date=day_col.target_date,
                            all_day_events=matched_all_day,
                            timed_events=matched_timed,
                        )
                    )
                rows.append(
                    RenderPersonRow(
                        label=item.label,
                        color=item.color,
                        day_cells=tuple(person_cells),
                    )
                )
        elif has_legacy_events:
            rows.append(
                RenderPersonRow(
                    label="Kalender",
                    color=SCANDINAVIAN_PALETTE[0],
                    day_cells=_ensure_window_days(today, fallback_days, window_days),
                )
            )

    num_days = normalize_window_days(window_days)
    normalized: list[RenderPersonRow] = [
        RenderPersonRow(
            label=row.label.strip() or "Kalender",
            color=row.color or SCANDINAVIAN_PALETTE[0],
            day_cells=_ensure_window_days(today, row.day_cells, num_days),
            # Begränsa radens max till tillåtet intervall (1–8)
            max_events=max(
                CAL_MAX_EVENTS_MIN, min(CAL_MAX_EVENTS_MAX, int(row.max_events))
            ),
            spanning_bars=tuple(
                RenderSpanningBar(
                    summary=b.summary,
                    start_col=max(0, min(num_days - 1, int(b.start_col))),
                    end_col=max(0, min(num_days - 1, int(b.end_col))),
                    color=b.color or row.color or SCANDINAVIAN_PALETTE[0],
                    continues_left=bool(b.continues_left),
                    continues_right=bool(b.continues_right),
                    is_birthday=bool(b.is_birthday),
                )
                for b in row.spanning_bars
                if int(b.end_col) > int(b.start_col)
                and int(b.start_col) < num_days
                and int(b.end_col) >= 0
            ),
        )
        for row in rows
    ]
    # Sortera i svensk bokstavsordning (A -> Z -> Å -> Ä -> Ö) om valt, annars behåll ordning
    if sort_alphabetically:
        normalized.sort(key=lambda item: swedish_sort_key(item.label))
    return tuple(normalized)


def _pack_spanning_bar_lanes(
    bars: Sequence[RenderSpanningBar],
    max_lanes: int = 2,
) -> list[tuple[int, RenderSpanningBar]]:
    """Fördelar sammanhängande flerdagarsband på icke-överlappande horisontella spår."""
    ordered = sorted(
        bars,
        key=lambda b: (b.start_col, -(b.end_col - b.start_col), b.summary.casefold()),
    )
    lane_ends: list[int] = []
    placed: list[tuple[int, RenderSpanningBar]] = []
    for bar in ordered:
        chosen_lane: int | None = None
        for lane_idx, last_end in enumerate(lane_ends):
            if bar.start_col > last_end:
                chosen_lane = lane_idx
                lane_ends[lane_idx] = bar.end_col
                break
        if chosen_lane is None:
            if len(lane_ends) >= max_lanes:
                continue
            chosen_lane = len(lane_ends)
            lane_ends.append(bar.end_col)
        placed.append((chosen_lane, bar))
    return placed


def _paste_spanning_bar_box(
    canvas: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    radius: int,
    colors: EventCardColors,
    stripe_w: int,
    *,
    round_left: bool,
    round_right: bool,
) -> None:
    """Ritar ett 4x-supersamplat flerdagarsband med valfria rundade eller raka ändar."""
    if w <= 0 or h <= 0:
        return
    ss = 4
    sw, sh = w * ss, h * ss
    sr = max(0, min(radius * ss, sw // 2, sh // 2))
    layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    d.rounded_rectangle(
        (0, 0, sw - 1, sh - 1),
        radius=sr,
        fill=(*colors.card_bg, 255),
        outline=(*colors.border_color, 255),
        width=ss,
    )
    if not round_left and sr > 0:
        d.rectangle((0, 0, sr, sh - 1), fill=(*colors.card_bg, 255))
        d.line((0, 0, sr, 0), fill=(*colors.border_color, 255), width=ss)
        d.line((0, sh - 1, sr, sh - 1), fill=(*colors.border_color, 255), width=ss)
    if not round_right and sr > 0:
        d.rectangle((sw - sr - 1, 0, sw - 1, sh - 1), fill=(*colors.card_bg, 255))
        d.line((sw - sr - 1, 0, sw - 1, 0), fill=(*colors.border_color, 255), width=ss)
        d.line(
            (sw - sr - 1, sh - 1, sw - 1, sh - 1),
            fill=(*colors.border_color, 255),
            width=ss,
        )

    if round_left and stripe_w > 0:
        st_w = min(sw, stripe_w * ss)
        accent = colors.stripe_colors[0]
        d.rounded_rectangle(
            (0, 0, st_w, sh - 1),
            radius=min(sr, st_w // 2),
            fill=(*accent, 255),
        )
        d.rectangle((st_w // 2, 0, st_w, sh - 1), fill=(*accent, 255))

    smooth = layer.resize((w, h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(smooth, (x, y))


def _render_person_spanning_bars(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    bars: Sequence[RenderSpanningBar],
    person_color: str,
    day_x_positions: Sequence[tuple[int, int]],
    row_y: int,
    row_h: int,
    theme: ArtTheme,
    scale: float,
    font_scale: float,
) -> int:
    """Ritar obrutna flerdagarsband över kolumngränserna och returnerar reserverad höjd."""
    if not bars or not day_x_positions:
        return 0
    placed = _pack_spanning_bar_lanes(bars, max_lanes=2)
    if not placed:
        return 0

    num_lanes = max(lane for lane, _ in placed) + 1
    bar_h = round(23 * scale)
    bar_gap = round(4 * scale)
    top_pad = round(5 * scale)
    total_zone_h = (
        top_pad + num_lanes * bar_h + (num_lanes - 1) * bar_gap + round(3 * scale)
    )
    if total_zone_h > row_h * 0.55:
        bar_h = max(round(18 * scale), round((row_h * 0.50 - top_pad) / num_lanes))
        total_zone_h = (
            top_pad + num_lanes * bar_h + (num_lanes - 1) * bar_gap + round(2 * scale)
        )

    bar_font = _load_font(
        FONT_SANS_SEMIBOLD,
        round(11.5 * scale * min(1.05, font_scale)),
    )
    pad_x = round(9 * scale)
    stripe_w = max(4, round(5 * scale))

    for lane_idx, bar in placed:
        start_dx, _ = day_x_positions[bar.start_col]
        end_dx, end_dw = day_x_positions[bar.end_col]
        bx = start_dx if bar.continues_left else start_dx + pad_x
        bx_end = (end_dx + end_dw) if bar.continues_right else (end_dx + end_dw - pad_x)
        bw = max(round(20 * scale), bx_end - bx)
        by = row_y + top_pad + lane_idx * (bar_h + bar_gap)

        ev_colors = compute_event_card_colors(
            theme,
            (bar.color or person_color,),
            is_today=(bar.start_col == 0),
            is_all_day=True,
        )
        _paste_spanning_bar_box(
            canvas,
            bx,
            by,
            bw,
            bar_h,
            round(8 * scale),
            ev_colors,
            stripe_w,
            round_left=not bar.continues_left,
            round_right=not bar.continues_right,
        )

        tx = bx + (
            round(7 * scale) if bar.continues_left else stripe_w + round(8 * scale)
        )
        prefix = "‹ " if bar.continues_left else ""
        suffix = " ›" if bar.continues_right else ""
        label_txt = f"{prefix}{bar.summary}{suffix}"
        avail_w = max(round(16 * scale), bx + bw - tx - round(8 * scale))
        rendered_txt = _truncate_text(label_txt, bar_font, avail_w)
        ty = by + (bar_h - bar_font.size) / 2 - round(1 * scale)
        draw.text((tx, ty), rendered_txt, fill=ev_colors.text_primary, font=bar_font)

    return total_zone_h


def _person_row_weight(row: RenderPersonRow) -> int:
    """Beräknar en personrads vikt för den proportionella radhöjdsfördelningen.

    Vikten växer automatiskt med det faktiska behovet (flest händelser någon
    enskild dag i fönstret + eventuella flerdagarsband) så att alla händelser
    får plats och aldrig göms bakom '+N till' i onödan när utrymme finns.

    Args:
        row: Den normaliserade personraden med sina dagsceller.

    Returns:
        Heltalsvikt ≥ 1.
    """
    span_lanes = (
        max(lane for lane, _ in _pack_spanning_bar_lanes(row.spanning_bars)) + 1
        if row.spanning_bars
        else 0
    )
    peak_events = max(
        (len(cell.all_day_events) + len(cell.timed_events) for cell in row.day_cells),
        default=0,
    )
    return max(1, peak_events + span_lanes)


def _compute_weighted_row_heights(
    weights: Sequence[int],
    available_h: int,
    min_row_h: int,
) -> list[int]:
    """Fördelar tillgänglig höjd mellan personrader proportionellt mot deras vikter.

    Algoritmen är en enkel "vattenfyllning": rader vars proportionella andel
    understiger ``min_row_h`` låses till minimihöjden och resterande höjd fördelas
    om mellan övriga rader. Slutligen avrundas till hela pixlar med
    största-rest-metoden så att summan exakt motsvarar ``available_h`` och aldrig
    överskrider den.

    Args:
        weights: Vikt per rad (värden < 1 behandlas som 1).
        available_h: Total höjd i pixlar för alla rader (exklusive mellanrum).
        min_row_h: Önskad minsta radhöjd; sänks automatiskt om den inte får plats.

    Returns:
        Lista med radhöjder i pixlar, i samma ordning som ``weights``.
    """
    count = len(weights)
    if count == 0:
        return []
    total_h = max(0, int(available_h))
    safe_weights = [max(1, int(w)) for w in weights]
    # Minsta höjd får aldrig göra att summan överskrider tillgänglig höjd
    floor_h = max(0, min(int(min_row_h), total_h // count))

    exact: list[float] = [0.0] * count
    free = set(range(count))
    remaining = float(total_h)
    while free:
        free_weight = sum(safe_weights[i] for i in free)
        shares = {i: remaining * safe_weights[i] / free_weight for i in free}
        too_small = [i for i in free if shares[i] < floor_h]
        if not too_small:
            for i, share in shares.items():
                exact[i] = share
            break
        # Lås rader som skulle bli för låga och fördela om resten
        for i in too_small:
            exact[i] = float(floor_h)
            remaining -= floor_h
            free.discard(i)

    # Avrunda nedåt och dela ut kvarvarande pixlar till störst decimalrest
    heights = [math.floor(value) for value in exact]
    leftover = total_h - sum(heights)
    by_remainder = sorted(
        range(count),
        key=lambda i: (exact[i] - heights[i], safe_weights[i]),
        reverse=True,
    )
    for i in by_remainder[: max(0, leftover)]:
        heights[i] += 1
    return heights


_ENERGY_SUMMARY_KINDS: Final[frozenset[str]] = frozenset(
    {"energy_today", "cost_today", "energy_month"}
)


def _render_primary_pill_row(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    pills: Sequence[HeaderSensorPill],
    theme: ArtTheme,
    right_x: int,
    top_y: int,
    scale: float,
    font_scale: float,
    *,
    compact: bool = False,
) -> int:
    """Ritar den övre raden med realtidskapslar (Ute, Inne, Effekt kW, Elpris)."""
    if not pills:
        return right_x

    clamped_fs = min(1.06 if compact else 1.08, font_scale)
    label_font = _load_font(
        FONT_SANS_SEMIBOLD,
        round((10.2 if compact else 11.0) * scale * clamped_fs),
    )
    value_font = _load_font(
        FONT_SANS_BOLD,
        round((16.2 if compact else 18.0) * scale * clamped_fs),
    )

    pill_h = round((48 if compact else 56) * scale)
    pill_r = round((14 if compact else 16) * scale)
    pill_gap = round((8 if compact else 10) * scale)
    pad_x = round((13 if compact else 15) * scale)
    icon_size = round((18 if compact else 20) * scale)

    measured: list[tuple[HeaderSensorPill, int, RGBColor | None]] = []
    for pill in pills:
        upper_label = pill.label.strip().upper()
        spot_dot = (
            compute_spot_price_indicator_color(pill.numeric_value, pill.unit)
            if pill.kind == "spot_price"
            else None
        )
        has_weather = pill.kind == "outdoor" and bool(pill.weather_state)
        text_w = max(
            _text_width(upper_label, label_font),
            _text_width(pill.value_text, value_font)
            + (round(14 * scale) if spot_dot else 0),
        )
        extra_weather_w = round((22 if compact else 24) * scale) if has_weather else 0
        total_w = round(
            pad_x * 2 + icon_size + round(9 * scale) + text_w + extra_weather_w
        )
        measured.append((pill, total_w, spot_dot))

    cursor_right = right_x
    for pill, pill_w, spot_dot in reversed(measured):
        pill_x = cursor_right - pill_w
        _paste_rounded_box(
            canvas,
            pill_x,
            top_y,
            pill_w,
            pill_h,
            pill_r,
            theme.pill_bg,
            outline=theme.pill_border,
            outline_width=max(1, round(1 * scale)),
        )

        icon_x = pill_x + pad_x
        icon_y = top_y + (pill_h - icon_size) // 2
        icon_kind = (
            pill.kind
            if pill.kind in ("outdoor", "indoor", "house_power", "spot_price")
            else "outdoor"
        )
        _paste_vector_icon(
            canvas,
            icon_kind,
            icon_x,
            icon_y,
            icon_size,
            theme.text_secondary,
        )

        text_x = icon_x + icon_size + round(9 * scale)
        label_y = top_y + round((7 if compact else 9) * scale)
        val_y = top_y + round((21 if compact else 25) * scale)

        draw.text(
            (text_x, label_y),
            pill.label.strip().upper(),
            fill=theme.text_muted,
            font=label_font,
        )
        draw.text(
            (text_x, val_y),
            pill.value_text,
            fill=theme.text_primary,
            font=value_font,
        )

        if spot_dot is not None:
            val_w = _text_width(pill.value_text, value_font)
            dot_d = max(6, round((7 if compact else 8) * scale))
            _paste_circle(
                canvas,
                text_x + val_w + round(8 * scale),
                val_y + value_font.size * 0.62,
                dot_d,
                spot_dot,
            )

        if pill.kind == "outdoor" and pill.weather_state:
            wx_size = round((16 if compact else 18) * scale)
            _paste_vector_icon(
                canvas,
                f"weather_{pill.weather_state}",
                pill_x + pill_w - pad_x - wx_size,
                top_y + (pill_h - wx_size) // 2,
                wx_size,
                theme.text_secondary,
            )

        cursor_right = pill_x - pill_gap

    return cursor_right + pill_gap


def _render_energy_summary_plaque(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    energy_pills: Sequence[HeaderSensorPill],
    theme: ArtTheme,
    right_x: int,
    top_y: int,
    scale: float,
    font_scale: float,
    *,
    compact: bool = True,
) -> int:
    """Ritar en sammanhållen arkitektonisk elöversiktspanel (Köpt el idag, Kostnad, Månad)."""
    if not energy_pills:
        return right_x

    clamped_fs = min(1.06, font_scale)
    label_font = _load_font(
        FONT_SANS_SEMIBOLD,
        round((10.0 if compact else 11.0) * scale * clamped_fs),
    )
    value_font = _load_font(
        FONT_SANS_BOLD,
        round((15.8 if compact else 17.5) * scale * clamped_fs),
    )

    plaque_h = round((48 if compact else 56) * scale)
    plaque_r = round((14 if compact else 16) * scale)
    outer_pad_x = round(14 * scale)
    emblem_d = round((28 if compact else 32) * scale)
    emblem_gap = round(13 * scale)
    col_gap_side = round(16 * scale)

    col_widths: list[tuple[HeaderSensorPill, int]] = []
    for pill in energy_pills:
        upper_lbl = pill.label.strip().upper()
        cw = max(
            _text_width(upper_lbl, label_font),
            _text_width(pill.value_text, value_font),
        )
        col_widths.append((pill, round(cw)))

    dividers_total_w = (len(col_widths) - 1) * (
        col_gap_side * 2 + max(1, round(1 * scale))
    )
    cols_total_w = sum(cw for _, cw in col_widths)
    plaque_w = round(
        outer_pad_x * 2 + emblem_d + emblem_gap + cols_total_w + dividers_total_w
    )
    plaque_x = right_x - plaque_w

    _paste_rounded_box(
        canvas,
        plaque_x,
        top_y,
        plaque_w,
        plaque_h,
        plaque_r,
        theme.pill_bg,
        outline=theme.pill_border,
        outline_width=max(1, round(1 * scale)),
    )

    # Diskret cirkulärt emblem till vänster i elpanelen
    emblem_cx = plaque_x + outer_pad_x + emblem_d / 2
    emblem_cy = top_y + plaque_h / 2
    emblem_tint = blend_rgb(
        theme.pill_bg,
        theme.today_top_accent,
        0.24 if theme.is_dark else 0.14,
    )
    _paste_circle(canvas, emblem_cx, emblem_cy, emblem_d, emblem_tint)

    icon_s = round((17 if compact else 19) * scale)
    _paste_vector_icon(
        canvas,
        "energy_summary",
        round(emblem_cx - icon_s / 2),
        round(emblem_cy - icon_s / 2),
        icon_s,
        theme.today_top_accent,
    )

    col_x = plaque_x + outer_pad_x + emblem_d + emblem_gap
    label_y = top_y + round((7 if compact else 9) * scale)
    val_y = top_y + round((21 if compact else 25) * scale)
    div_inset = round(10 * scale)
    div_w = max(1, round(1 * scale))

    for idx, (pill, col_w) in enumerate(col_widths):
        if idx > 0:
            div_x = col_x + col_gap_side
            draw.line(
                (div_x, top_y + div_inset, div_x, top_y + plaque_h - div_inset),
                fill=theme.hairline,
                width=div_w,
            )
            col_x = div_x + div_w + col_gap_side

        draw.text(
            (col_x, label_y),
            pill.label.strip().upper(),
            fill=theme.text_muted,
            font=label_font,
        )
        draw.text(
            (col_x, val_y),
            pill.value_text,
            fill=theme.text_primary,
            font=value_font,
        )
        col_x += col_w

    return plaque_x


def _render_header_right(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    pills: Sequence[HeaderSensorPill],
    theme: ArtTheme,
    right_x: int,
    header_top: int,
    scale: float,
    font_scale: float,
) -> tuple[int, int, bool]:
    """Komponerar sidhuvudets högra del (1 eller 2 rader beroende på aktiva el-/klimatkort)."""
    primary_pills = [p for p in pills if p.kind not in _ENERGY_SUMMARY_KINDS]
    energy_pills = [p for p in pills if p.kind in _ENERGY_SUMMARY_KINDS]

    if primary_pills and energy_pills:
        top_row_y = header_top - round(4 * scale)
        bottom_row_y = top_row_y + round(56 * scale)
        row1_left = _render_primary_pill_row(
            canvas,
            draw,
            primary_pills,
            theme,
            right_x,
            top_row_y,
            scale,
            font_scale,
            compact=True,
        )
        row2_left = _render_energy_summary_plaque(
            canvas,
            draw,
            energy_pills,
            theme,
            right_x,
            bottom_row_y,
            scale,
            font_scale,
            compact=True,
        )
        return row1_left, row2_left, True

    if primary_pills:
        single_left = _render_primary_pill_row(
            canvas,
            draw,
            primary_pills,
            theme,
            right_x,
            header_top + round(12 * scale),
            scale,
            font_scale,
            compact=False,
        )
        return single_left, right_x, False

    if energy_pills:
        single_left = _render_energy_summary_plaque(
            canvas,
            draw,
            energy_pills,
            theme,
            right_x,
            header_top + round(12 * scale),
            scale,
            font_scale,
            compact=False,
        )
        return single_left, right_x, False

    return right_x, right_x, False


def _render_header_left(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    payload: CalendarRenderPayload,
    theme: ArtTheme,
    left_x: int,
    top_y: int,
    date_max_width: int,
    nameday_max_width: int,
    scale: float,
    font_scale: float,
    lang: str,
) -> int:
    """Ritar huvuddatum, veckobricka och dagens namnsdag samt returnerar namnsdagsradens högerkant."""
    clamped_fs = min(1.08, font_scale)
    date_font = _load_font(FONT_SERIF_REGULAR, round(46 * scale * clamped_fs))
    week_font = _load_font(FONT_SANS_SEMIBOLD, round(13 * scale * clamped_fs))
    sub_font = _load_font(FONT_SANS_MEDIUM, round(15 * scale * clamped_fs))

    header_date_txt = format_header_date(payload.today, lang)
    week_txt = (
        format_week_badge(payload.today, lang) if payload.show_week_numbers else ""
    )

    week_badge_w = (
        round(_text_width(week_txt, week_font) + 24 * scale) if week_txt else 0
    )
    available_date_w = max(
        round(120 * scale),
        date_max_width - (week_badge_w + round(18 * scale) if week_txt else 0),
    )
    fitted_date = _truncate_text(header_date_txt, date_font, available_date_w)

    draw.text(
        (left_x, top_y - round(4 * scale)),
        fitted_date,
        fill=theme.text_primary,
        font=date_font,
    )

    if week_txt:
        badge_x = left_x + round(_text_width(fitted_date, date_font) + 18 * scale)
        badge_h = round(28 * scale)
        badge_y = top_y + round(11 * scale)
        if badge_x + week_badge_w <= left_x + date_max_width:
            _paste_rounded_box(
                canvas,
                badge_x,
                badge_y,
                week_badge_w,
                badge_h,
                round(14 * scale),
                theme.badge_bg,
            )
            tx = badge_x + (week_badge_w - _text_width(week_txt, week_font)) / 2
            ty = badge_y + (badge_h - week_font.size) / 2 - round(1 * scale)
            draw.text((tx, ty), week_txt, fill=theme.badge_text, font=week_font)

    nameday_right_x = left_x
    if payload.nameday_today:
        sub_y = top_y + round(62 * scale)
        star_size = round(15 * scale)
        _paste_vector_icon(
            canvas,
            "sparkle",
            left_x,
            sub_y + round(3 * scale),
            star_size,
            theme.today_top_accent,
        )
        nd_x = left_x + star_size + round(7 * scale)
        nd_raw = format_nameday_subtitle(payload.nameday_today, lang)
        nd_avail_w = max(round(120 * scale), nameday_max_width - (nd_x - left_x))
        nd_txt = _truncate_text(nd_raw, sub_font, nd_avail_w)
        draw.text((nd_x, sub_y), nd_txt, fill=theme.text_secondary, font=sub_font)
        nameday_right_x = round(nd_x + _text_width(nd_txt, sub_font))

    return nameday_right_x


def _compute_santa_day_progress(rendered_at: datetime) -> float:
    """Beräknar hustomtens vandringsposition (0.0 kl. 06:00 till 1.0 kl. 22:00)."""
    minutes = rendered_at.hour * 60 + rendered_at.minute
    start_min = 6 * 60
    end_min = 22 * 60
    if minutes <= start_min:
        return 0.0
    if minutes >= end_min:
        return 1.0
    return (minutes - start_min) / float(end_min - start_min)


def _render_nordic_santa_vignette(
    canvas: Image.Image,
    theme: ArtTheme,
    rendered_at: datetime,
    horizon_y: int,
    meadow_left: int,
    meadow_right: int,
    scale: float,
) -> None:
    """Ritar en 4x-supersamplad skandinavisk hustomte med varm lykta och liten träkälke.

    Vinjetten vandrar diskret längs sidhuvudets fria horisontlinje från morgon
    (vänster) till kväll (höger) helt utan att täcka text eller kräva extra TV-pushar.
    """
    box_w = round(98 * scale)
    box_h = round(46 * scale)
    available_span = meadow_right - meadow_left - box_w
    if available_span < round(40 * scale):
        return

    progress = _compute_santa_day_progress(rendered_at)
    dest_x = round(meadow_left + available_span * progress)
    # ground_y i vinjetten ligger vid 41.0 / 46.0 av höjden så medar och stövlar vilar exakt på linjen
    dest_y = round(horizon_y - (41.0 / 46.0) * box_h)

    hi_w = box_w * _SS
    hi_h = box_h * _SS
    u = hi_w / 98.0
    v = hi_h / 46.0

    patch = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(patch)

    # Skandinavisk konstpalett harmoniserad mot både ljusa konstpapper och mörk kolduk
    cap_red = (*theme.holiday_accent, 255)
    coat_rgb = (138, 134, 128) if theme.is_dark else (62, 66, 73)
    coat_col = (*coat_rgb, 255)
    boot_col = (44, 41, 39, 255) if not theme.is_dark else (54, 51, 48, 255)
    cream_wool = (248, 244, 236, 255)
    beard_outline = (214, 208, 198, 255) if not theme.is_dark else (180, 175, 166, 255)
    wood_col = (182, 138, 94, 255) if theme.is_dark else (142, 99, 61, 255)
    rope_col = (*theme.text_muted, 185)
    gift_sage = (95, 133, 117, 255)
    gift_ochre = (201, 150, 59, 255)
    iron_col = (84, 80, 76, 255) if not theme.is_dark else (196, 190, 182, 255)
    nose_col = (222, 148, 126, 255)

    ground_y = 41.0 * v
    stride_alt = (rendered_at.hour + (rendered_at.minute // 30)) % 2

    # 1. Diskreta fotspår som tonar ut bakom kälken längs horisontlinjen
    for idx, fx in enumerate((3.5, 8.0, 12.5, 17.0)):
        alpha = 26 + idx * 18
        fy = ground_y - (0.5 if idx % 2 == 0 else -0.4) * v
        pdraw.ellipse(
            (fx * u - 1.4 * u, fy - 0.65 * v, fx * u + 1.4 * u, fy + 0.65 * v),
            fill=(*theme.text_muted, alpha),
        )

    # 2. Liten klassisk svensk träkälke med två små julklappar (x = 20..47)
    runner_w = max(2, round(1.35 * u))
    pdraw.line(
        [(20.0 * u, 40.3 * v), (41.5 * u, 40.3 * v)],
        fill=wood_col,
        width=runner_w,
    )
    # Uppåtböjd klassisk kälkmede framtill
    pdraw.arc(
        (37.5 * u, 32.5 * v, 46.8 * u, 40.6 * v),
        start=275,
        end=90,
        fill=wood_col,
        width=runner_w,
    )
    # Två små stöttor och kälkflak
    strut_w = max(2, round(1.1 * u))
    pdraw.line(
        [(25.0 * u, 35.8 * v), (25.0 * u, 40.2 * v)], fill=wood_col, width=strut_w
    )
    pdraw.line(
        [(37.5 * u, 35.8 * v), (37.5 * u, 40.2 * v)], fill=wood_col, width=strut_w
    )
    pdraw.line(
        [(21.0 * u, 35.6 * v), (43.2 * u, 35.6 * v)], fill=wood_col, width=runner_w
    )

    # Julklapp 1 (salviagrön med varmt linneband)
    pdraw.rounded_rectangle(
        (22.2 * u, 27.2 * v, 31.8 * u, 35.1 * v),
        radius=round(1.1 * u),
        fill=gift_sage,
    )
    rib_w = max(1, round(0.95 * u))
    pdraw.line(
        [(27.0 * u, 27.2 * v), (27.0 * u, 35.1 * v)], fill=cream_wool, width=rib_w
    )
    pdraw.line(
        [(22.3 * u, 31.1 * v), (31.7 * u, 31.1 * v)], fill=cream_wool, width=rib_w
    )

    # Julklapp 2 (varm ockra med terrakottaband)
    pdraw.rounded_rectangle(
        (32.5 * u, 29.3 * v, 40.4 * u, 35.1 * v),
        radius=round(1.0 * u),
        fill=gift_ochre,
    )
    pdraw.line([(36.4 * u, 29.3 * v), (36.4 * u, 35.1 * v)], fill=cap_red, width=rib_w)

    # Tunn draglina från kälken upp till hustomtens bakre vante
    pdraw.line(
        [(46.0 * u, 34.8 * v), (51.5 * u, 33.4 * v), (57.2 * u, 30.2 * v)],
        fill=rope_col,
        width=max(1, round(0.85 * u)),
        joint="curve",
    )

    # 3. Skandinavisk hustomte i vadmalsrock och slokande röd tomteluva (x = 53..78)
    back_boot_x = (58.2 if stride_alt == 0 else 60.0) * u
    front_boot_x = (66.8 if stride_alt == 0 else 65.2) * u
    for bx in (back_boot_x, front_boot_x):
        pdraw.rounded_rectangle(
            (bx - 2.1 * u, 34.5 * v, bx + 2.8 * u, 40.8 * v),
            radius=round(1.6 * u),
            fill=boot_col,
        )
        pdraw.ellipse(
            (bx - 1.2 * u, 38.2 * v, bx + 4.1 * u, 40.9 * v),
            fill=boot_col,
        )

    # Knälång A-linjeformad vadmalsrock + kind under luvkanten (ingen glipa)
    coat_poly = [
        (59.8 * u, 16.2 * v),
        (68.6 * u, 16.2 * v),
        (71.8 * u, 35.6 * v),
        (55.4 * u, 35.6 * v),
    ]
    pdraw.polygon(coat_poly, fill=coat_col)
    pdraw.ellipse(
        (63.2 * u, 15.8 * v, 70.2 * u, 20.6 * v),
        fill=(235, 194, 170, 255),
    )

    # Bakre arm och liten röd vante som håller draglinan
    pdraw.line(
        [(61.2 * u, 23.0 * v), (57.4 * u, 29.8 * v)],
        fill=coat_col,
        width=max(2, round(2.9 * u)),
    )
    pdraw.ellipse(
        (55.8 * u, 28.6 * v, 58.9 * u, 31.6 * v),
        fill=cap_red,
    )

    # Läderbälte i midjan med litet mässingsspänne
    pdraw.line(
        [(57.3 * u, 29.2 * v), (70.1 * u, 29.2 * v)],
        fill=boot_col,
        width=max(2, round(1.5 * u)),
    )
    pdraw.rectangle(
        (66.2 * u, 28.2 * v, 68.4 * u, 30.2 * v),
        outline=gift_ochre,
        width=max(1, round(0.7 * u)),
    )

    # Fluffigt vitt tomteskägg i mjuka överlappande molnformer + rund liten näsa
    beard_blobs = (
        (64.2, 17.5, 72.2, 24.8),
        (65.5, 20.0, 73.6, 27.6),
        (63.4, 21.2, 70.6, 28.4),
    )
    for x0, y0, x1, y1 in beard_blobs:
        pdraw.ellipse(
            (
                (x0 - 0.35) * u,
                (y0 - 0.35) * v,
                (x1 + 0.35) * u,
                (y1 + 0.35) * v,
            ),
            fill=beard_outline,
        )
    for x0, y0, x1, y1 in beard_blobs:
        pdraw.ellipse((x0 * u, y0 * v, x1 * u, y1 * v), fill=cream_wool)

    # Liten varmrosa tomtenäsa precis under luvkanten
    pdraw.ellipse((69.3 * u, 16.5 * v, 72.3 * u, 19.2 * v), fill=nose_col)

    # Slokande skandinavisk tomteluva med mjuk ullkant och liten tofs
    luva_poly = [
        (59.4 * u, 16.6 * v),
        (70.5 * u, 16.4 * v),
        (67.2 * u, 8.6 * v),
        (60.5 * u, 6.2 * v),
        (53.2 * u, 12.6 * v),
        (56.4 * u, 13.8 * v),
        (60.8 * u, 10.6 * v),
    ]
    pdraw.polygon(luva_poly, fill=cap_red)
    # Tofs på luvspetsen
    pdraw.ellipse((50.8 * u, 11.2 * v, 55.0 * u, 15.2 * v), fill=cream_wool)
    # Stickad ullkant på luvan
    pdraw.rounded_rectangle(
        (58.8 * u, 15.0 * v, 71.2 * u, 17.6 * v),
        radius=round(1.2 * u),
        fill=cream_wool,
    )

    # Främre utsträckt arm och röd vante som bär lyktan
    pdraw.line(
        [(67.4 * u, 23.2 * v), (77.6 * u, 24.8 * v)],
        fill=coat_col,
        width=max(2, round(2.9 * u)),
    )
    pdraw.ellipse((76.4 * u, 23.3 * v, 79.6 * u, 26.3 * v), fill=cap_red)

    # 4. Varmt lysande smideslykta framför hustomten (äkta alpha_composite så skenet aldrig klipper armen)
    lx = 81.8 * u
    ly = 30.8 * v
    glow_layer = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)
    for rad_factor, alpha in ((10.5, 18), (7.4, 34), (4.8, 62), (2.9, 105)):
        rx = rad_factor * u
        ry = rad_factor * v
        gdraw.ellipse(
            (lx - rx, ly - ry, lx + rx, ly + ry),
            fill=(242, 182, 68, alpha),
        )
    patch = Image.alpha_composite(patch, glow_layer)
    pdraw = ImageDraw.Draw(patch)

    # Lyktans bygel, tak, glas och varma ljuskärna
    pdraw.arc(
        (78.4 * u, 24.4 * v, 84.0 * u, 29.0 * v),
        start=180,
        end=360,
        fill=iron_col,
        width=max(1, round(0.9 * u)),
    )
    pdraw.polygon(
        [(78.8 * u, 28.0 * v), (81.8 * u, 26.0 * v), (84.8 * u, 28.0 * v)],
        fill=iron_col,
    )
    pdraw.rounded_rectangle(
        (79.4 * u, 28.0 * v, 84.2 * u, 33.8 * v),
        radius=round(0.8 * u),
        fill=(255, 226, 142, 235),
        outline=iron_col,
        width=max(1, round(0.85 * u)),
    )
    pdraw.ellipse(
        (80.7 * u, 29.4 * v, 82.9 * u, 32.5 * v),
        fill=(255, 248, 214, 255),
    )

    # 5. Tre pyttesmå vinterstjärnor / snöflingor i luften runt ekipaget
    star_col = (218, 175, 92, 130) if theme.is_dark else (*theme.text_muted, 95)
    for sx, sy, sr in ((15.0, 21.0, 1.3), (49.5, 11.5, 1.5), (90.5, 15.0, 1.3)):
        cx = sx * u
        cy = sy * v
        r = sr * u
        sw = max(1, round(0.65 * u))
        pdraw.line([(cx - r, cy), (cx + r, cy)], fill=star_col, width=sw)
        pdraw.line([(cx, cy - r), (cx, cy + r)], fill=star_col, width=sw)

    smooth = patch.resize((box_w, box_h), resample=Image.Resampling.LANCZOS)
    canvas.alpha_composite(smooth, (dest_x, dest_y))


def _render_day_pillar_and_header(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    day: RenderDayColumn,
    day_index: int,
    prev_month: int,
    theme: ArtTheme,
    col_x: int,
    col_y: int,
    col_w: int,
    col_h: int,
    header_h: int,
    scale: float,
    lang: str,
    *,
    compact: bool = False,
) -> None:
    """Ritar en dagspelare med dagshuvud, röd helgdagsbricka och dagens namnsdag."""
    is_today = day_index == 0
    col_bg = theme.today_card_bg if is_today else theme.column_card_bg
    _paste_rounded_box(
        canvas,
        col_x,
        col_y,
        col_w,
        col_h,
        round((10 if compact else 14) * scale),
        col_bg,
        outline=theme.today_card_border if is_today else theme.column_border,
        outline_width=max(1, round(1 * scale)),
        top_accent=theme.today_top_accent if is_today else None,
        top_accent_height=round((4 if compact else 5) * scale) if is_today else 0,
    )

    pad_x = round((7 if compact else 12) * scale)
    inner_x = col_x + pad_x
    inner_w = col_w - pad_x * 2

    day_label_font = _load_font(
        FONT_SANS_BOLD if is_today else FONT_SANS_SEMIBOLD,
        round((9.5 if compact else 11) * scale),
    )
    day_num_font = _load_font(FONT_SANS_BOLD, round((19 if compact else 24) * scale))
    month_font = _load_font(FONT_SANS_MEDIUM, round((10.5 if compact else 13) * scale))
    hol_font = _load_font(FONT_SANS_SEMIBOLD, round((9.0 if compact else 10.5) * scale))
    nameday_font = _load_font(FONT_SERIF_ITALIC, round((12 if compact else 15) * scale))

    header_top = col_y + round(11 * scale)
    upper_label = format_column_day_label(
        day_index, day.target_date, lang, compact=compact
    )

    # Kompakt väderprognos (4x-supersamplad ikon + dagstemperatur) högerställd på övre raden
    weather_reserved_w = 0
    if day.weather is not None and (
        day.weather.condition is not None or day.weather.temperature is not None
    ):
        wx_font = _load_font(
            FONT_SANS_SEMIBOLD,
            round((9.5 if compact else 11.5) * scale),
        )
        temp_str = ""
        if day.weather.temperature is not None:
            hi = round(day.weather.temperature)
            if (
                not compact
                and day.weather.templow is not None
                and round(day.weather.templow) != hi
            ):
                temp_str = f"{hi}°/{round(day.weather.templow)}°"
            else:
                temp_str = f"{hi}°"
        icon_size = round((13 if compact else 15) * scale)
        has_icon = bool(day.weather.condition)
        temp_w = _text_width(temp_str, wx_font) if temp_str else 0
        gap_wx = round(3 * scale) if (has_icon and temp_str) else 0
        wx_total_w = (icon_size if has_icon else 0) + gap_wx + temp_w
        if wx_total_w > 0 and wx_total_w < inner_w * 0.62:
            wx_x = inner_x + inner_w - wx_total_w
            if has_icon and day.weather.condition:
                _paste_vector_icon(
                    canvas,
                    f"weather_{day.weather.condition}",
                    round(wx_x),
                    header_top - round(1 * scale),
                    icon_size,
                    theme.text_secondary,
                )
            if temp_str:
                draw.text(
                    (
                        wx_x + (icon_size + gap_wx if has_icon else 0),
                        header_top - round(0.5 * scale),
                    ),
                    temp_str,
                    fill=theme.text_secondary,
                    font=wx_font,
                )
            weather_reserved_w = round(wx_total_w + 6 * scale)

    label_avail_w = max(round(20 * scale), inner_w - weather_reserved_w)
    draw.text(
        (inner_x, header_top),
        _truncate_text(upper_label, day_label_font, label_avail_w),
        fill=theme.today_top_accent if is_today else theme.text_muted,
        font=day_label_font,
    )

    is_red_day = (
        day.is_holiday or bool(day.holiday_label) or day.target_date.weekday() == 6
    )
    num_color = theme.holiday_accent if is_red_day else theme.text_primary
    num_txt = str(day.target_date.day)
    num_y = header_top + round(15 * scale)
    draw.text((inner_x, num_y), num_txt, fill=num_color, font=day_num_font)
    cursor_x = inner_x + _text_width(num_txt, day_num_font)

    if (
        day_index > 0 and day.target_date.month != prev_month
    ) or day.target_date.day == 1:
        short_m = format_short_month(day.target_date, lang)
        draw.text(
            (cursor_x + round(5 * scale), num_y + round(9 * scale)),
            short_m,
            fill=theme.text_secondary,
            font=month_font,
        )
        cursor_x += round(7 * scale) + _text_width(short_m, month_font)

    # Helgdagsetikett i dagshuvudet (för helgdagskalendrar som ej tar egen personrad)
    if day.holiday_label:
        max_hol_w = min(
            round(96 * scale),
            inner_x + inner_w - cursor_x - round(12 * scale),
        )
        if max_hol_w > round(34 * scale):
            hol_txt = _truncate_text(
                day.holiday_label, hol_font, max_hol_w - round(14 * scale)
            )
            if hol_txt:
                pill_w = round(_text_width(hol_txt, hol_font) + 14 * scale)
                pill_h = round(19 * scale)
                pill_x = round(cursor_x + 7 * scale)
                pill_y = num_y + round(8 * scale)
                _paste_rounded_box(
                    canvas,
                    pill_x,
                    pill_y,
                    pill_w,
                    pill_h,
                    round(9 * scale),
                    blend_rgb(col_bg, theme.holiday_accent, 0.16),
                )
                draw.text(
                    (
                        pill_x + (pill_w - _text_width(hol_txt, hol_font)) / 2,
                        pill_y + (pill_h - hol_font.size) / 2 - round(1 * scale),
                    ),
                    hol_txt,
                    fill=theme.holiday_accent,
                    font=hol_font,
                )
                cursor_x = pill_x + pill_w

    # Varje dags namnsdagsbarn till höger i dagshuvudet (kursiv editorial serif)
    if day.nameday:
        avail_nd = inner_x + inner_w - (cursor_x + round(8 * scale))
        if avail_nd > round(32 * scale):
            nd_txt = _truncate_text(day.nameday, nameday_font, avail_nd)
            if nd_txt:
                nd_w = _text_width(nd_txt, nameday_font)
                draw.text(
                    (inner_x + inner_w - nd_w, num_y + round(8 * scale)),
                    nd_txt,
                    fill=theme.text_secondary,
                    font=nameday_font,
                )

    div_y = col_y + header_h
    draw.line(
        (col_x + round(10 * scale), div_y, col_x + col_w - round(10 * scale), div_y),
        fill=theme.hairline,
        width=max(1, round(1 * scale)),
    )


def _render_person_name_card(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    person: RenderPersonRow,
    theme: ArtTheme,
    x: int,
    y: int,
    width: int,
    height: int,
    num_people: int,
    scale: float,
    font_scale: float,
    lang: str,
) -> None:
    """Ritar personens namnkort i vänsterkolumnen med skandinavisk färgmarkering."""
    person_rgb = hex_to_rgb(person.color)
    card_bg = blend_rgb(
        theme.column_card_bg,
        person_rgb,
        theme.event_tint_strength * 0.85,
    )
    _paste_rounded_box(
        canvas,
        x,
        y,
        width,
        height,
        round(12 * scale),
        card_bg,
        outline=theme.column_border,
        outline_width=max(1, round(1 * scale)),
        left_accent=person_rgb,
        left_accent_width=max(5, round(7 * scale)),
    )

    is_compact = height < round(135 * scale)
    base_name_px = 23 if num_people <= 4 else (19 if num_people <= 6 else 16)
    name_font = _load_font(
        FONT_SANS_BOLD,
        round(base_name_px * scale * min(1.10, font_scale)),
    )
    count_font = _load_font(
        FONT_SANS_MEDIUM,
        round(12.5 * scale * min(1.08, font_scale)),
    )

    dot_d = max(8, round(11 * scale))
    dot_cx = x + round(25 * scale)
    text_x = x + round(40 * scale)
    max_text_w = width - round(50 * scale)

    fitted_name = _truncate_text(person.label, name_font, max_text_w)

    if is_compact:
        center_y = y + height / 2
        _paste_circle(canvas, dot_cx, center_y, dot_d, person_rgb)
        draw.text(
            (text_x, center_y - name_font.size * 0.58),
            fitted_name,
            fill=theme.text_primary,
            font=name_font,
        )
    else:
        week_total = sum(
            len(cell.all_day_events) + len(cell.timed_events)
            for cell in person.day_cells
        )
        count_txt = _truncate_text(
            format_week_event_count(week_total, lang),
            count_font,
            max_text_w,
        )
        block_h = name_font.size + round(6 * scale) + count_font.size
        top_text_y = y + (height - block_h) / 2 - round(2 * scale)
        _paste_circle(
            canvas,
            dot_cx,
            top_text_y + name_font.size * 0.60,
            dot_d,
            person_rgb,
        )
        draw.text(
            (text_x, top_text_y),
            fitted_name,
            fill=theme.text_primary,
            font=name_font,
        )
        draw.text(
            (text_x, top_text_y + name_font.size + round(6 * scale)),
            count_txt,
            fill=theme.text_secondary,
            font=count_font,
        )


_SHARED_CATEGORY_ICONS: Final[dict[str, str]] = {
    SHARED_CAT_SCHEMA: "shared_school",
    SHARED_CAT_HOMEWORK: "shared_homework",
    SHARED_CAT_PACK: "shared_pack",
    SHARED_CAT_OTHER: "shared_other",
}


def _normalize_shared_row(
    today: date,
    shared_row: RenderSharedRow | None,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> RenderSharedRow | None:
    """Normaliserar raden 'Gemensam' så att den alltid har exakt ``window_days`` dagsceller."""
    if shared_row is None:
        return None
    num_days = normalize_window_days(window_days)
    by_date = {cell.target_date: cell for cell in shared_row.day_cells}
    ordered_cells: list[SharedDayCell] = []
    for offset in range(num_days):
        target = date.fromordinal(today.toordinal() + offset)
        if target in by_date:
            ordered_cells.append(by_date[target])
        else:
            ordered_cells.append(SharedDayCell(target_date=target))
    return RenderSharedRow(
        label=shared_row.label.strip() or DEFAULT_SHARED_LABEL,
        day_cells=tuple(ordered_cells),
        max_events=max(
            CAL_MAX_EVENTS_MIN, min(CAL_MAX_EVENTS_MAX, int(shared_row.max_events))
        ),
    )


def _shared_row_weight(shared_row: RenderSharedRow) -> int:
    """Beräknar viktad höjdandel för den neutrala raden 'Gemensam'."""
    peak_entries = max((len(cell.entries) for cell in shared_row.day_cells), default=0)
    return max(1, min(int(shared_row.max_events), peak_entries))


def _render_shared_name_card(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    shared_row: RenderSharedRow,
    theme: ArtTheme,
    x: int,
    y: int,
    w: int,
    h: int,
    scale: float,
    font_scale: float,
) -> None:
    """Ritar vänsterkolumnens färglösa namnkort för raden 'Gemensam' med husikon."""
    neutral_bg = blend_rgb(theme.column_card_bg, theme.hairline, 0.28)
    _paste_rounded_box(
        canvas,
        x,
        y,
        w,
        h,
        round(12 * scale),
        neutral_bg,
        outline=theme.column_border,
        outline_width=max(1, round(1 * scale)),
    )
    icon_s = round(18 * scale)
    name_font = _load_font(
        FONT_SANS_SEMIBOLD,
        round(17 * scale * min(1.08, font_scale)),
    )
    pad_x = round(14 * scale)
    cy = y + h // 2
    _paste_vector_icon(
        canvas,
        "shared_home",
        x + pad_x,
        cy - icon_s // 2,
        icon_s,
        theme.text_secondary,
    )
    tx = x + pad_x + icon_s + round(9 * scale)
    avail_w = max(round(20 * scale), x + w - tx - round(10 * scale))
    label_txt = _truncate_text(shared_row.label, name_font, avail_w)
    draw.text(
        (tx, cy - name_font.size / 2 - round(1 * scale)),
        label_txt,
        fill=theme.text_primary,
        font=name_font,
    )


def _render_shared_day_cell(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    cell: SharedDayCell,
    is_today: bool,
    theme: ArtTheme,
    col_x: int,
    cell_y: int,
    col_w: int,
    cell_h: int,
    scale: float,
    font_scale: float,
    lang: str,
    max_events: int,
) -> None:
    """Ritar en dagruta för raden 'Gemensam' helt utan personfärger, grupperad i underrubriker."""
    pad_x = round(8 * scale)
    inner_x = col_x + pad_x
    inner_w = col_w - pad_x * 2
    cell_bg = blend_rgb(
        theme.today_card_bg if is_today else theme.column_card_bg,
        theme.hairline,
        0.20,
    )
    _paste_rounded_box(
        canvas,
        inner_x,
        cell_y + round(2 * scale),
        inner_w,
        max(round(16 * scale), cell_h - round(4 * scale)),
        round(9 * scale),
        cell_bg,
    )

    if not cell.entries:
        dash_font = _load_font(FONT_SANS_REGULAR, round(14 * scale))
        dash_w = _text_width("—", dash_font)
        draw.text(
            (
                col_x + (col_w - dash_w) / 2,
                cell_y + (cell_h - dash_font.size) / 2 - round(1 * scale),
            ),
            "—",
            fill=theme.hairline,
            font=dash_font,
        )
        return

    is_compact = cell_h < round(130 * scale)
    cat_font = _load_font(
        FONT_SANS_BOLD,
        round((9.5 if is_compact else 10.5) * scale * min(1.05, font_scale)),
    )
    name_font = _load_font(
        FONT_SANS_BOLD,
        round((11 if is_compact else 12) * scale * font_scale),
    )
    body_font = _load_font(
        FONT_SANS_REGULAR,
        round((11 if is_compact else 12) * scale * font_scale),
    )
    time_font = _load_font(
        FONT_SANS_MEDIUM,
        round((10.5 if is_compact else 11.5) * scale * font_scale),
    )
    overflow_font = _load_font(FONT_SANS_MEDIUM, round(11 * scale))

    grouped: dict[str, list[SharedDayEntry]] = {}
    for entry in cell.entries:
        grouped.setdefault(entry.category, []).append(entry)

    cursor_y = cell_y + round((6 if is_compact else 8) * scale)
    bottom_limit = cell_y + cell_h - round(5 * scale)
    overflow_h = round(16 * scale)
    cat_lh = _line_height(cat_font, 1.25)
    item_lh = _line_height(body_font, 1.26)
    icon_s = round((10 if is_compact else 11) * scale)
    text_left = inner_x + round(8 * scale)
    text_right = inner_x + inner_w - round(8 * scale)
    text_avail_w = max(round(20 * scale), text_right - text_left)

    total_entries = len(cell.entries)
    rendered = 0
    hidden = 0

    for cat in SHARED_CATEGORY_ORDER:
        cat_items = grouped.get(cat)
        if not cat_items:
            continue
        if rendered >= max_events or (cursor_y + cat_lh + item_lh > bottom_limit):
            hidden = total_entries - rendered
            break

        # Underrubrik med liten 4x-supersamplad ikon + versaler
        cat_icon = _SHARED_CATEGORY_ICONS.get(cat, "shared_other")
        _paste_vector_icon(
            canvas,
            cat_icon,
            text_left,
            cursor_y + round(1 * scale),
            icon_s,
            theme.text_muted,
        )
        draw.text(
            (text_left + icon_s + round(5 * scale), cursor_y),
            SHARED_CATEGORY_TITLES.get(cat, "ÖVRIGT"),
            fill=theme.text_muted,
            font=cat_font,
        )
        cursor_y += cat_lh + round(1 * scale)

        item_indent = text_left + round(4 * scale)
        item_w = max(round(16 * scale), text_right - item_indent)

        for entry in cat_items:
            remaining_after = total_entries - (rendered + 1)
            reserve = (overflow_h + round(2 * scale)) if remaining_after > 0 else 0
            if rendered >= max_events or (cursor_y + item_lh + reserve > bottom_limit):
                hidden = total_entries - rendered
                break

            x_cur = item_indent
            time_str = entry.time_label or ""
            time_w = _text_width(time_str, time_font) if time_str else 0
            # Högerställ kompakt tidsintervall när det finns plats
            if time_str and time_w < item_w * 0.65:
                draw.text(
                    (text_right - time_w, cursor_y),
                    time_str,
                    fill=theme.text_secondary,
                    font=time_font,
                )
                row_text_limit = text_right - time_w - round(6 * scale)
            else:
                row_text_limit = text_right

            if entry.names:
                names_upper = ", ".join(n.upper() for n in entry.names)
                names_txt = _truncate_text(
                    names_upper,
                    name_font,
                    max(round(12 * scale), row_text_limit - x_cur),
                )
                draw.text(
                    (x_cur, cursor_y),
                    names_txt,
                    fill=theme.text_primary,
                    font=name_font,
                )
                x_cur += round(_text_width(names_txt, name_font) + 6 * scale)

            # För SCHEMA där texten bara är "Skola" + namn + tid utelämnas redundant "Skola"
            show_body = entry.text
            if (
                cat == SHARED_CAT_SCHEMA
                and entry.names
                and time_str
                and entry.text.strip().lower() in ("skola", "fritids", "förskola")
            ):
                show_body = ""

            if show_body and x_cur < row_text_limit - round(10 * scale):
                body_txt = _truncate_text(
                    show_body,
                    body_font,
                    max(round(10 * scale), row_text_limit - x_cur),
                )
                draw.text(
                    (x_cur, cursor_y),
                    body_txt,
                    fill=theme.text_secondary if entry.names else theme.text_primary,
                    font=body_font,
                )
            elif not entry.names and not show_body and time_str:
                draw.text(
                    (item_indent, cursor_y),
                    _truncate_text(time_str, time_font, text_avail_w),
                    fill=theme.text_primary,
                    font=time_font,
                )

            cursor_y += item_lh
            rendered += 1

        cursor_y += round(3 * scale)
        if hidden > 0:
            break

    if hidden > 0:
        ov_txt = format_cell_overflow(hidden, lang)
        draw.text(
            (text_left, min(cursor_y, bottom_limit - overflow_font.size)),
            ov_txt,
            fill=theme.text_muted,
            font=overflow_font,
        )


def _render_person_day_cell(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    cell: RenderDayColumn,
    person_color: str,
    is_today: bool,
    theme: ArtTheme,
    col_x: int,
    cell_y: int,
    col_w: int,
    cell_h: int,
    scale: float,
    font_scale: float,
    lang: str,
    max_events: int,
) -> None:
    """Ritar en enskild ruta (Person x Dag) längs personens horisontella 7-dagarsrad.

    ``max_events`` är radens egen gräns för antal synliga händelser. Kompakt
    layout väljs utifrån cellens faktiska höjd (som varierar med radens vikt).
    """
    total_events = len(cell.all_day_events) + len(cell.timed_events)
    if total_events == 0:
        dash_font = _load_font(FONT_SANS_REGULAR, round(16 * scale))
        dash_w = _text_width("—", dash_font)
        draw.text(
            (
                col_x + (col_w - dash_w) / 2,
                cell_y + (cell_h - dash_font.size) / 2 - round(2 * scale),
            ),
            "—",
            fill=theme.hairline,
            font=dash_font,
        )
        return

    is_compact = cell_h < round(140 * scale)
    is_ultra_compact = cell_h < round(80 * scale)
    pad_x = round(9 * scale)
    inner_x = col_x + pad_x
    inner_w = col_w - pad_x * 2

    cursor_y = cell_y + round(
        (3 if is_ultra_compact else (5 if is_compact else 8)) * scale
    )
    bottom_limit = (
        cell_y
        + cell_h
        - round((2 if is_ultra_compact else (4 if is_compact else 6)) * scale)
    )
    overflow_h = round((14 if is_ultra_compact else 18) * scale)
    card_gap = round((3 if is_ultra_compact else (5 if is_compact else 7)) * scale)
    stripe_w = max(4, round(5 * scale))

    allday_font = _load_font(
        FONT_SANS_SEMIBOLD,
        round((11.5 if is_compact else 12.5) * scale * font_scale),
    )
    time_font = _load_font(
        FONT_SANS_SEMIBOLD,
        round((11 if is_compact else 11.5) * scale * font_scale),
    )
    title_font = _load_font(
        FONT_SANS_SEMIBOLD if is_today else FONT_SANS_MEDIUM,
        round((12.5 if is_compact else 13.5) * scale * font_scale),
    )
    loc_font = _load_font(FONT_SANS_REGULAR, round(11 * scale * font_scale))

    rendered_count = 0
    hidden_count = 0

    # 1. Heldagskapslar överst i rutan
    for ev in cell.all_day_events:
        remaining_after = total_events - (rendered_count + 1)
        reserve = (overflow_h + round(2 * scale)) if remaining_after > 0 else 0
        cap_h = max(
            round((24 if is_compact else 28) * scale),
            _line_height(allday_font, 1.48),
        )

        if cursor_y + cap_h + reserve > bottom_limit:
            hidden_count = total_events - rendered_count
            break

        accents = ev.accent_colors if ev.accent_colors else (person_color,)
        ev_colors = compute_event_card_colors(
            theme,
            accents,
            is_today=is_today,
            is_all_day=True,
        )
        _paste_event_card(
            canvas,
            inner_x,
            cursor_y,
            inner_w,
            cap_h,
            round(8 * scale),
            ev_colors,
            stripe_w,
            scale,
        )

        tx = inner_x + stripe_w + round(7 * scale)
        if _is_birthday_event(ev):
            bday_s = round(11 * scale)
            _paste_vector_icon(
                canvas,
                "sparkle",
                tx,
                cursor_y + (cap_h - bday_s) // 2,
                bday_s,
                ev_colors.stripe_colors[0],
            )
            tx += bday_s + round(5 * scale)

        avail_w = inner_x + inner_w - tx - round(6 * scale)
        summary_txt = _truncate_text(ev.summary, allday_font, avail_w)
        ty = cursor_y + (cap_h - allday_font.size) / 2 - round(1 * scale)
        draw.text((tx, ty), summary_txt, fill=ev_colors.text_primary, font=allday_font)

        cursor_y += cap_h + card_gap
        rendered_count += 1

    # 2. Tidsatta händelsekort i rutan
    if hidden_count == 0:
        max_title_lines = 1 if is_compact else 2
        for ev in cell.timed_events:
            remaining_after = total_events - (rendered_count + 1)
            reserve = (overflow_h + round(2 * scale)) if remaining_after > 0 else 0

            accents = ev.accent_colors if ev.accent_colors else (person_color,)
            ev_colors = compute_event_card_colors(
                theme,
                accents,
                is_today=is_today,
                is_all_day=False,
            )
            is_past_today = is_today and ev.time_status == "past"
            is_focus_today = is_today and ev.time_status in ("active", "next")
            if is_past_today:
                # Mjukt nedtonat utseende för redan passerade händelser i IDAG-kolumnen
                ev_colors = EventCardColors(
                    card_bg=blend_rgb(ev_colors.card_bg, theme.today_card_bg, 0.55),
                    border_color=blend_rgb(
                        ev_colors.border_color, theme.today_card_bg, 0.55
                    ),
                    stripe_colors=tuple(
                        blend_rgb(c, theme.today_card_bg, 0.52)
                        for c in ev_colors.stripe_colors
                    ),
                    text_primary=theme.text_muted,
                    text_secondary=blend_rgb(
                        theme.text_muted, theme.today_card_bg, 0.25
                    ),
                )

            text_pad_left = stripe_w + round(8 * scale)
            text_w = inner_w - text_pad_left - round(8 * scale)

            time_str = _format_event_time_range(ev)
            title_lines = _wrap_text_lines(
                ev.summary,
                title_font,
                text_w,
                max_lines=max_title_lines,
            )
            if not title_lines:
                title_lines = ["—"]

            title_lh = _line_height(title_font, 1.18)
            time_lh = _line_height(time_font, 1.15) if time_str else 0
            loc_lh = _line_height(loc_font, 1.15)

            pad_v = round(
                (6 if is_ultra_compact else (10 if is_compact else 13)) * scale
            )
            base_h = (
                pad_v
                + time_lh
                + (round(2 * scale) if time_str else 0)
                + len(title_lines) * title_lh
            )

            # I ultrakompakt rad (t.ex. max_events=1 med overflow) ritas första kortet enradigt
            single_line_timed = False
            if (
                is_ultra_compact
                and rendered_count == 0
                and (cursor_y + base_h + reserve > bottom_limit)
            ):
                single_h = max(round(24 * scale), pad_v + title_lh)
                if cursor_y + single_h + reserve <= bottom_limit:
                    single_line_timed = True
                    base_h = single_h

            show_loc = False
            loc_txt = ""
            if not is_compact and ev.location and ev.location.strip():
                with_loc_h = base_h + round(3 * scale) + loc_lh
                if cursor_y + with_loc_h + reserve <= bottom_limit:
                    show_loc = True
                    loc_txt = _truncate_text(
                        ev.location.strip(),
                        loc_font,
                        text_w - round(14 * scale),
                    )

            card_h = base_h + (round(3 * scale) + loc_lh if show_loc else 0)
            # Om 2 titelrader inte ryms men 1 titelrad ryms, krymp till 1 rad innan overflow
            if len(title_lines) > 1 and (cursor_y + card_h + reserve > bottom_limit):
                one_line = _wrap_text_lines(ev.summary, title_font, text_w, max_lines=1)
                one_h = (
                    pad_v + time_lh + (round(2 * scale) if time_str else 0) + title_lh
                )
                if cursor_y + one_h + reserve <= bottom_limit:
                    title_lines = one_line or ["—"]
                    card_h = one_h
                    show_loc = False

            if cursor_y + card_h + reserve > bottom_limit:
                hidden_count = total_events - rendered_count
                break

            _paste_event_card(
                canvas,
                inner_x,
                cursor_y,
                inner_w,
                card_h,
                round(9 * scale),
                ev_colors,
                stripe_w,
                scale,
            )

            tx = inner_x + text_pad_left
            ty = cursor_y + round(
                (3 if single_line_timed else (5 if is_compact else 6)) * scale
            )
            if single_line_timed:
                status_pad = (
                    round(14 * scale) if (is_past_today or is_focus_today) else 0
                )
                short_start = (
                    ev.start.strftime("%H:%M") if isinstance(ev.start, datetime) else ""
                )
                combined = f"{short_start} {ev.summary}".strip()
                draw.text(
                    (tx, cursor_y + (card_h - title_font.size) / 2 - round(1 * scale)),
                    _truncate_text(
                        combined,
                        title_font,
                        max(round(20 * scale), text_w - status_pad),
                    ),
                    fill=ev_colors.text_primary,
                    font=title_font,
                )
                if is_past_today:
                    chk_x = inner_x + inner_w - round(15 * scale)
                    chk_y = cursor_y + (card_h - round(8 * scale)) // 2
                    chk_s = round(8 * scale)
                    draw.line(
                        [
                            (chk_x, chk_y + round(chk_s * 0.55)),
                            (chk_x + round(chk_s * 0.38), chk_y + chk_s),
                            (chk_x + chk_s, chk_y + round(chk_s * 0.15)),
                        ],
                        fill=theme.text_muted,
                        width=max(1, round(1.5 * scale)),
                    )
                elif is_focus_today:
                    dot_d = max(
                        5, round((7 if ev.time_status == "active" else 6) * scale)
                    )
                    dot_color = (
                        theme.today_top_accent
                        if ev.time_status == "active"
                        else blend_rgb(
                            theme.today_top_accent, ev_colors.stripe_colors[0], 0.35
                        )
                    )
                    _paste_circle(
                        canvas,
                        inner_x + inner_w - round(10 * scale),
                        cursor_y + card_h / 2,
                        dot_d,
                        dot_color,
                    )
                cursor_y += card_h + card_gap
                rendered_count += 1
                continue

            if time_str:
                status_pad = (
                    round(14 * scale) if (is_past_today or is_focus_today) else 0
                )
                draw.text(
                    (tx, ty),
                    _truncate_text(
                        time_str, time_font, max(round(20 * scale), text_w - status_pad)
                    ),
                    fill=ev_colors.text_secondary,
                    font=time_font,
                )
                if is_past_today:
                    # Diskret liten bock för passerad händelse idag
                    chk_x = inner_x + inner_w - round(15 * scale)
                    chk_y = ty + round(2 * scale)
                    chk_s = round(8 * scale)
                    draw.line(
                        [
                            (chk_x, chk_y + round(chk_s * 0.55)),
                            (chk_x + round(chk_s * 0.38), chk_y + chk_s),
                            (chk_x + chk_s, chk_y + round(chk_s * 0.15)),
                        ],
                        fill=theme.text_muted,
                        width=max(1, round(1.5 * scale)),
                    )
                elif is_focus_today:
                    # Varm accentprick för pågående eller nästkommande händelse idag
                    dot_d = max(
                        5, round((7 if ev.time_status == "active" else 6) * scale)
                    )
                    dot_color = (
                        theme.today_top_accent
                        if ev.time_status == "active"
                        else blend_rgb(
                            theme.today_top_accent, ev_colors.stripe_colors[0], 0.35
                        )
                    )
                    _paste_circle(
                        canvas,
                        inner_x + inner_w - round(10 * scale),
                        ty + time_font.size * 0.58,
                        dot_d,
                        dot_color,
                    )
                ty += time_lh + round(2 * scale)

            for line in title_lines:
                draw.text((tx, ty), line, fill=ev_colors.text_primary, font=title_font)
                ty += title_lh

            if show_loc and loc_txt:
                ty += round(2 * scale)
                pin_s = round(11 * scale)
                _paste_vector_icon(
                    canvas,
                    "pin",
                    tx,
                    ty + round(2 * scale),
                    pin_s,
                    ev_colors.text_secondary,
                )
                draw.text(
                    (tx + pin_s + round(3 * scale), ty),
                    loc_txt,
                    fill=ev_colors.text_secondary,
                    font=loc_font,
                )

            cursor_y += card_h + card_gap
            rendered_count += 1

    # 3. Diskret overflow-markör i rutans nederkant (+X till)
    if hidden_count > 0:
        more_font = _load_font(FONT_SANS_SEMIBOLD, round(11 * scale))
        more_txt = format_cell_overflow(hidden_count, lang)
        mw = _text_width(more_txt, more_font)
        my = min(cursor_y, bottom_limit - more_font.size)
        draw.text(
            (col_x + (col_w - mw) / 2, my),
            more_txt,
            fill=theme.text_muted,
            font=more_font,
        )


def _format_spot_chart_value(value: float, unit: str) -> str:
    """Formaterar elprisvärde snyggt på svenska (heltal i öre, 2 decimaler i kr)."""
    lowered = unit.lower()
    if "öre" in lowered or "ore" in lowered:
        return f"{round(value)}"
    return f"{value:.2f}".replace(".", ",")


def _render_spot_price_chart(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    series: SpotPriceSeries,
    theme: ArtTheme,
    left_x: int,
    top_y: int,
    total_w: int,
    chart_h: int,
    name_col_w: int,
    col_gap: int,
    scale: float,
) -> None:
    """Ritar Zon 3: 4x-supersamplad elprisgraf över dagens kvartar/timmar längst ner."""
    values = series.values
    n = len(values)
    if n < 4 or chart_h <= 0:
        return

    # 1. Inramat konsttryckskort i full bredd
    _paste_rounded_box(
        canvas,
        left_x,
        top_y,
        total_w,
        chart_h,
        round(14 * scale),
        theme.column_card_bg,
        outline=theme.column_border,
        outline_width=max(1, round(1 * scale)),
    )

    min_v = min(values)
    max_v = max(values)
    avg_v = sum(values) / n
    cur_idx = max(0, min(n - 1, series.current_index))
    cur_v = (
        series.current_value if series.current_value is not None else values[cur_idx]
    )

    # 2. Vänster sammanfattningspanel (linjerar med namnkorts-kolumnen)
    pad_l = round(14 * scale)
    panel_x = left_x + pad_l
    panel_w = max(round(120 * scale), name_col_w - pad_l)

    title_font = _load_font(FONT_SANS_BOLD, round(10.5 * scale))
    cur_font = _load_font(FONT_SANS_BOLD, round(21 * scale))
    stat_font = _load_font(FONT_SANS_MEDIUM, round(10.5 * scale))
    axis_font = _load_font(FONT_SANS_MEDIUM, round(10 * scale))

    res_tag = "KVART" if series.is_quarterly else "TIMME"
    title_txt = _truncate_text(
        f"{series.label.upper()} IDAG · {res_tag}",
        title_font,
        panel_w,
    )
    draw.text(
        (panel_x, top_y + round(12 * scale)),
        title_txt,
        fill=theme.text_muted,
        font=title_font,
    )

    cur_color = (
        compute_spot_price_indicator_color(cur_v, series.unit) or theme.today_top_accent
    )
    cur_str = f"{_format_spot_chart_value(cur_v, series.unit)} {series.unit}".strip()
    cur_y = top_y + round(31 * scale)
    dot_d = max(7, round(9 * scale))
    _paste_circle(
        canvas,
        panel_x + dot_d / 2,
        cur_y + cur_font.size * 0.56,
        dot_d,
        cur_color,
    )
    draw.text(
        (panel_x + dot_d + round(8 * scale), cur_y),
        _truncate_text(
            cur_str,
            cur_font,
            max(round(40 * scale), panel_w - dot_d - round(8 * scale)),
        ),
        fill=theme.text_primary,
        font=cur_font,
    )

    stats_txt = (
        f"Lägst {_format_spot_chart_value(min_v, series.unit)} · "
        f"Snitt {_format_spot_chart_value(avg_v, series.unit)} · "
        f"Högst {_format_spot_chart_value(max_v, series.unit)}"
    )
    draw.text(
        (panel_x, top_y + chart_h - round(24 * scale)),
        _truncate_text(stats_txt, stat_font, panel_w + round(8 * scale)),
        fill=theme.text_secondary,
        font=stat_font,
    )

    # Vertikal hårlinje mellan vänsterpanel och grafyta
    sep_x = left_x + name_col_w + col_gap // 2
    draw.line(
        (sep_x, top_y + round(12 * scale), sep_x, top_y + chart_h - round(12 * scale)),
        fill=theme.hairline,
        width=max(1, round(1 * scale)),
    )

    # 3. Höger grafyta (4x supersamplad för silkeslen kurva och staplar) + diskret y-axel
    y_axis_w = round(34 * scale)
    y_axis_x = left_x + name_col_w + col_gap + round(6 * scale)
    plot_x = y_axis_x + y_axis_w + round(6 * scale)
    plot_r = left_x + total_w - round(16 * scale)
    plot_w = max(round(120 * scale), plot_r - plot_x)
    plot_top = top_y + round(16 * scale)
    axis_h = round(18 * scale)
    plot_bottom = top_y + chart_h - axis_h - round(6 * scale)
    plot_h = max(round(28 * scale), plot_bottom - plot_top)

    span = max_v - min_v
    y_min = min(0.0, min_v) if min_v < 0 else max(0.0, min_v - span * 0.12)
    y_max = max_v + max(span * 0.14, 1.0 if "öre" in series.unit.lower() else 0.05)
    y_range = max(y_max - y_min, 1e-6)

    # Diskret skandinavisk y-axel med 3 referensvärden (topp, snitt och bas)
    y_tick_font = _load_font(FONT_SANS_MEDIUM, round(9.5 * scale))
    y_ticks: list[tuple[float, str]] = [
        (max_v, _format_spot_chart_value(max_v, series.unit)),
        (avg_v, _format_spot_chart_value(avg_v, series.unit)),
        (y_min, _format_spot_chart_value(y_min, series.unit)),
    ]
    placed_y_centers: list[float] = []
    for tick_val, tick_lbl in y_ticks:
        norm_y = (tick_val - y_min) / y_range
        ty_center = plot_bottom - norm_y * plot_h
        # Undvik överlappande etiketter om snitt ligger mycket nära topp eller bas
        if any(abs(ty_center - prev) < round(13 * scale) for prev in placed_y_centers):
            continue
        placed_y_centers.append(ty_center)
        tw = _text_width(tick_lbl, y_tick_font)
        draw.text(
            (
                y_axis_x + y_axis_w - tw,
                max(
                    plot_top - round(4 * scale),
                    min(
                        plot_bottom - y_tick_font.size, ty_center - y_tick_font.size / 2
                    ),
                ),
            ),
            tick_lbl,
            fill=theme.text_muted,
            font=y_tick_font,
        )

    ss = 4
    sw, sh = plot_w * ss, plot_h * ss
    layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)

    def _val_to_sy(val: float) -> float:
        """Mappar ett elprisvärde till supersamplad Y-koordinat i grafytan."""
        norm = (val - y_min) / y_range
        return sh - 1 - norm * (sh - 2 * ss) - ss

    # Diskreta horisontella stödlinjer vid toppnivå och baslinje
    max_sy = _val_to_sy(max_v)
    ld.line((0, max_sy, sw - 1, max_sy), fill=(*theme.hairline, 120), width=max(1, ss))
    ld.line(
        (0, sh - ss, sw - 1, sh - ss), fill=(*theme.hairline, 180), width=max(1, ss)
    )

    # Horisontell snittlinje (diskret streckad linje)
    avg_sy = _val_to_sy(avg_v)
    dash_len = 6 * ss
    gap_len = 5 * ss
    hx = 0
    while hx < sw:
        ld.line(
            (hx, avg_sy, min(sw - 1, hx + dash_len), avg_sy),
            fill=(*theme.hairline, 210),
            width=max(1, ss),
        )
        hx += dash_len + gap_len

    # Vertikala tidsstödlinjer vid 06, 12, 18
    for frac in (0.25, 0.50, 0.75):
        vx = round(frac * (sw - 1))
        ld.line((vx, 0, vx, sh - 1), fill=(*theme.hairline, 130), width=max(1, ss))

    # Rita subtila prisstaplar per kvart/timme + skarp topplinje
    step_w = sw / n
    bar_gap_px = max(ss, round(step_w * 0.16))
    points: list[tuple[float, float]] = []

    for i, val in enumerate(values):
        x0 = i * step_w + bar_gap_px * 0.5
        x1 = (i + 1) * step_w - bar_gap_px * 0.5
        if x1 <= x0:
            x1 = x0 + ss
        sy = _val_to_sy(val)
        cx = (x0 + x1) * 0.5
        points.append((cx, sy))

        slot_rgb = (
            compute_spot_price_indicator_color(val, series.unit)
            or theme.today_top_accent
        )
        # Passerade kvartar ritas mjukare; aktuell och kommande i full klarhet
        if i < cur_idx:
            bar_alpha = 72
        elif i == cur_idx:
            bar_alpha = 215
        else:
            bar_alpha = 135

        bar_r = max(ss, min(round(3 * ss), round((x1 - x0) * 0.35)))
        ld.rounded_rectangle(
            (x0, sy, x1, sh - 1),
            radius=bar_r,
            fill=(*slot_rgb, bar_alpha),
        )

    # Mjuk skarp konturlinje ovanpå staplarna
    if len(points) >= 2:
        line_col = blend_rgb(theme.text_primary, theme.text_secondary, 0.35)
        ld.line(points, fill=(*line_col, 210), width=max(2, round(1.6 * ss)))

    # Markörlinje och tydlig prick för aktuell kvart/timme
    cur_cx, cur_sy = points[cur_idx]
    ld.line(
        (cur_cx, 0, cur_cx, sh - 1),
        fill=(*cur_color, 185),
        width=max(2, round(1.5 * ss)),
    )
    mr = round(4.5 * ss)
    ld.ellipse(
        (cur_cx - mr - ss, cur_sy - mr - ss, cur_cx + mr + ss, cur_sy + mr + ss),
        fill=(*theme.column_card_bg, 255),
    )
    ld.ellipse(
        (cur_cx - mr, cur_sy - mr, cur_cx + mr, cur_sy + mr),
        fill=(*cur_color, 255),
    )

    smooth = layer.resize((plot_w, plot_h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(smooth, (plot_x, plot_top))

    # 4. Tidsaxel under grafen (00:00, 06:00, 12:00, 18:00, 24:00)
    axis_y = plot_bottom + round(4 * scale)
    for lbl, frac in (
        ("00:00", 0.0),
        ("06:00", 0.25),
        ("12:00", 0.50),
        ("18:00", 0.75),
        ("24:00", 1.0),
    ):
        lw = _text_width(lbl, axis_font)
        if frac == 0.0:
            lx = float(plot_x)
        elif frac == 1.0:
            lx = float(plot_x + plot_w - lw)
        else:
            lx = plot_x + frac * plot_w - lw / 2
        draw.text((lx, axis_y), lbl, fill=theme.text_muted, font=axis_font)


def render_calendar_image(payload: CalendarRenderPayload) -> bytes:
    """Renderar hela den horisontella A–Ö-väggkalendern till en 4:4:4 JPEG-bild.

    Funktionen är synkron och CPU-bunden och SKA i Home Assistant alltid
    anropas via ``await hass.async_add_executor_job(render_calendar_image, payload)``.
    """
    width, height, scale = RESOLUTION_PROFILES.get(
        payload.resolution,
        RESOLUTION_PROFILES[RESOLUTION_FHD],
    )
    theme = get_theme(payload.theme)
    font_scale = get_font_scale_factor(payload.font_scale)
    lang = normalize_language(payload.language)

    canvas = Image.new("RGBA", (width, height), (*theme.background, 255))
    if theme.has_paper_grain:
        _apply_paper_grain(canvas, theme.grain_opacity)

    draw = ImageDraw.Draw(canvas)

    margin = round(44 * scale)
    content_left = margin
    content_right = width - margin
    content_width = content_right - content_left

    # --- Zon 1: Sidhuvud ---
    header_top = margin
    row1_left, row2_left, is_two_row_header = _render_header_right(
        canvas,
        draw,
        payload.sensor_pills,
        theme,
        content_right,
        header_top,
        scale,
        font_scale,
    )
    date_max_width = max(
        round(280 * scale),
        row1_left
        - content_left
        - (round(20 * scale) if row1_left < content_right else 0),
    )
    nameday_max_width = max(
        round(280 * scale),
        row2_left
        - content_left
        - (round(20 * scale) if row2_left < content_right else 0),
    )
    nameday_right_x = _render_header_left(
        canvas,
        draw,
        payload,
        theme,
        content_left,
        header_top,
        date_max_width,
        nameday_max_width,
        scale,
        font_scale,
        lang,
    )

    header_divider_y = round((154 if is_two_row_header else 150) * scale)
    draw.line(
        (content_left, header_divider_y, content_right, header_divider_y),
        fill=theme.hairline,
        width=max(1, round(1 * scale)),
    )

    if payload.show_seasonal_santa:
        meadow_left = max(
            content_left + round(210 * scale),
            nameday_right_x + round(24 * scale),
        )
        right_obstacle = row2_left if is_two_row_header else row1_left
        meadow_right = (
            right_obstacle - round(22 * scale)
            if right_obstacle < content_right
            else content_right - round(16 * scale)
        )
        _render_nordic_santa_vignette(
            canvas,
            theme,
            payload.rendered_at,
            header_divider_y,
            meadow_left,
            meadow_right,
            scale,
        )

    # --- Zon 2: Horisontell familjematris (Namn till vänster, 5/7/14 dagar utåt höger) ---
    num_days = normalize_window_days(payload.window_days)
    is_compact_horizon = num_days == 14
    cell_font_scale = (
        font_scale * 1.06
        if num_days == 5
        else (font_scale * 0.80 if is_compact_horizon else font_scale)
    )

    has_spot_chart = (
        payload.spot_price_series is not None
        and len(payload.spot_price_series.values) >= 4
    )
    chart_height = round(112 * scale) if has_spot_chart else 0
    chart_gap = round(10 * scale) if has_spot_chart else 0

    grid_top = round((169 if is_two_row_header else 166) * scale)
    footer_height = round(24 * scale)
    grid_bottom = height - margin - footer_height - chart_height - chart_gap
    grid_height = grid_bottom - grid_top
    header_row_h = round(66 * scale)

    name_col_w = round(
        (206 if num_days == 5 else (154 if is_compact_horizon else 198)) * scale
    )
    col_gap = round(
        (12 if num_days == 5 else (5 if is_compact_horizon else 10)) * scale
    )
    days_start_x = content_left + name_col_w + col_gap
    days_total_w = content_width - name_col_w - col_gap
    total_day_gaps = col_gap * (num_days - 1)
    base_day_w = (days_total_w - total_day_gaps) // num_days
    extra_px = (days_total_w - total_day_gaps) - (base_day_w * num_days)

    window_day_cols = _ensure_window_days(payload.today, payload.days, num_days)
    sorted_people = _normalize_and_sort_person_rows(
        payload.today,
        payload.person_rows,
        window_day_cols,
        payload.legend_items,
        sort_alphabetically=payload.sort_alphabetically,
        window_days=num_days,
    )
    normalized_shared = _normalize_shared_row(
        payload.today,
        payload.shared_row,
        num_days,
    )

    # 1. Rita de N dagskolumnerna med dagshuvud, helgdagsbrickor och namnsdagar
    day_x_positions: list[tuple[int, int]] = []
    col_cursor = days_start_x
    prev_month = window_day_cols[0].target_date.month
    for d_idx, day_col in enumerate(window_day_cols):
        this_w = base_day_w + (1 if d_idx < extra_px else 0)
        _render_day_pillar_and_header(
            canvas,
            draw,
            day_col,
            d_idx,
            prev_month,
            theme,
            col_cursor,
            grid_top,
            this_w,
            grid_height,
            header_row_h,
            scale,
            lang,
            compact=is_compact_horizon,
        )
        day_x_positions.append((col_cursor, this_w))
        prev_month = day_col.target_date.month
        col_cursor += this_w + col_gap

    # 2. Rita varje personrad i svensk bokstavsordning + dess 7 horisontella dagsrutor
    rows_top = grid_top + header_row_h + round(8 * scale)
    rows_avail_h = grid_bottom - rows_top - round(4 * scale)

    if not sorted_people and normalized_shared is None:
        empty_font = _load_font(FONT_SERIF_ITALIC, round(24 * scale))
        empty_msg = (
            "Lägg till familjens kalendrar under Konfigurera → Kalendrar & färgsättning"
        )
        ew = _text_width(empty_msg, empty_font)
        draw.text(
            (
                days_start_x + (days_total_w - ew) / 2,
                rows_top + rows_avail_h / 2 - empty_font.size / 2,
            ),
            empty_msg,
            fill=theme.text_muted,
            font=empty_font,
        )
    else:
        num_people = len(sorted_people)
        has_shared = normalized_shared is not None
        total_rows = num_people + (1 if has_shared else 0)
        row_gap = round(10 * scale)
        shared_extra_gap = round(6 * scale) if (has_shared and num_people > 0) else 0
        all_weights = [_person_row_weight(person) for person in sorted_people]
        if normalized_shared is not None:
            all_weights.append(_shared_row_weight(normalized_shared))

        # Viktad radhöjd: rader med högre max (och faktiskt behov) får mer höjd
        row_heights = _compute_weighted_row_heights(
            all_weights,
            rows_avail_h - row_gap * (total_rows - 1) - shared_extra_gap,
            round(56 * scale),
        )

        ry = rows_top
        for r_idx, person in enumerate(sorted_people):
            row_h = row_heights[r_idx]
            if r_idx > 0:
                ry += row_heights[r_idx - 1] + row_gap

            _render_person_name_card(
                canvas,
                draw,
                person,
                theme,
                content_left,
                ry,
                name_col_w,
                row_h,
                num_people,
                scale,
                font_scale,
                lang,
            )

            # Horisontell radavdelare tvärs över alla dagar mellan personerna
            if r_idx > 0:
                sep_y = ry - row_gap // 2
                for dx, dw in day_x_positions:
                    draw.line(
                        (
                            dx + round(10 * scale),
                            sep_y,
                            dx + dw - round(10 * scale),
                            sep_y,
                        ),
                        fill=theme.hairline,
                        width=max(1, round(1 * scale)),
                    )

            span_zone_h = _render_person_spanning_bars(
                canvas,
                draw,
                person.spanning_bars,
                person.color,
                day_x_positions,
                ry,
                row_h,
                theme,
                scale,
                cell_font_scale,
            )
            cell_top_y = ry + span_zone_h
            cell_avail_h = max(round(28 * scale), row_h - span_zone_h)

            for d_idx, (dx, dw) in enumerate(day_x_positions):
                _render_person_day_cell(
                    canvas,
                    draw,
                    person.day_cells[d_idx],
                    person.color,
                    d_idx == 0,
                    theme,
                    dx,
                    cell_top_y,
                    dw,
                    cell_avail_h,
                    scale,
                    cell_font_scale,
                    lang,
                    person.max_events,
                )

        # Rita den färglösa raden "Gemensam" allra längst ner (alltid sist, med dubbel hårlinje)
        if normalized_shared is not None:
            shared_h = row_heights[-1]
            if num_people > 0:
                ry += row_heights[num_people - 1] + row_gap + shared_extra_gap
                # Dubbel tunn hårlinje ovanför raden Gemensam
                double_sep_y = ry - (row_gap + shared_extra_gap) // 2
                line_w = max(1, round(1 * scale))
                line_offset = max(2, round(3 * scale))
                draw.line(
                    (
                        content_left,
                        double_sep_y - line_offset // 2,
                        content_left + content_width,
                        double_sep_y - line_offset // 2,
                    ),
                    fill=theme.hairline,
                    width=line_w,
                )
                draw.line(
                    (
                        content_left,
                        double_sep_y + line_offset // 2,
                        content_left + content_width,
                        double_sep_y + line_offset // 2,
                    ),
                    fill=theme.hairline,
                    width=line_w,
                )

            _render_shared_name_card(
                canvas,
                draw,
                normalized_shared,
                theme,
                content_left,
                ry,
                name_col_w,
                shared_h,
                scale,
                font_scale,
            )
            for d_idx, (dx, dw) in enumerate(day_x_positions):
                _render_shared_day_cell(
                    canvas,
                    draw,
                    normalized_shared.day_cells[d_idx],
                    d_idx == 0,
                    theme,
                    dx,
                    ry,
                    dw,
                    shared_h,
                    scale,
                    cell_font_scale,
                    lang,
                    normalized_shared.max_events,
                )

    # --- Zon 3: Elprisgraf över dagens kvartar/timmar (längst ner ovanför sidfoten) ---
    if has_spot_chart and payload.spot_price_series is not None:
        chart_top = grid_bottom + chart_gap
        _render_spot_price_chart(
            canvas,
            draw,
            payload.spot_price_series,
            theme,
            content_left,
            chart_top,
            content_width,
            chart_height,
            name_col_w,
            col_gap,
            scale,
        )

    # --- Zon 4: Diskret Sidfot ---
    footer_font = _load_font(FONT_SANS_REGULAR, round(12 * scale))
    footer_txt = format_updated_footer(payload.rendered_at, lang)
    fw = _text_width(footer_txt, footer_font)
    fy = height - margin - footer_font.size + round(2 * scale)
    draw.text(
        (content_right - fw, fy),
        footer_txt,
        fill=theme.text_muted,
        font=footer_font,
    )

    rgb_image = canvas.convert("RGB")
    buffer = io.BytesIO()
    rgb_image.save(
        buffer,
        format="JPEG",
        quality=95,
        subsampling=0,
        optimize=True,
    )
    return buffer.getvalue()

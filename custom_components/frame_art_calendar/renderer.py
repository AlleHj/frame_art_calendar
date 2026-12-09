# Version: 2026-12-09 - Horisontell A-Ö-familjematris i 4x-supersamplad Pillow-designmotor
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
    DEFAULT_FONT_SCALE,
    DEFAULT_MAX_EVENTS_PER_DAY,
    DEFAULT_RESOLUTION,
    DEFAULT_SHOW_WEEK_NUMBERS,
    DEFAULT_THEME,
    RESOLUTION_FHD,
    RESOLUTION_PROFILES,
    SCANDINAVIAN_PALETTE,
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


@dataclass(frozen=True, slots=True)
class RenderDayColumn:
    """Innehåll och metadata för en av de sju rullande dagarna."""

    target_date: date
    is_holiday: bool = False
    holiday_label: str | None = None
    nameday: str | None = None
    all_day_events: tuple[RenderEvent, ...] = ()
    timed_events: tuple[RenderEvent, ...] = ()


@dataclass(frozen=True, slots=True)
class RenderPersonRow:
    """En horisontell kalenderrad för en familjemedlem (visas i bokstavsordning A–Ö)."""

    label: str
    color: str
    day_cells: tuple[RenderDayColumn, ...] = ()


@dataclass(frozen=True, slots=True)
class CalendarRenderPayload:
    """Fullständig indata för rendering av en horisontell väggkalenderbild."""

    today: date
    rendered_at: datetime
    days: tuple[RenderDayColumn, ...]
    person_rows: tuple[RenderPersonRow, ...] = ()
    resolution: str = DEFAULT_RESOLUTION
    theme: str = DEFAULT_THEME
    font_scale: str = DEFAULT_FONT_SCALE
    language: str = "sv"
    show_week_numbers: bool = DEFAULT_SHOW_WEEK_NUMBERS
    max_events_per_day: int = DEFAULT_MAX_EVENTS_PER_DAY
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


def _ensure_seven_days(
    today: date,
    days: Sequence[RenderDayColumn],
) -> tuple[RenderDayColumn, ...]:
    """Säkerställer att renderingsmotorn alltid arbetar med exakt 7 rullande dagar."""
    by_date = {col.target_date: col for col in days}
    ordered: list[RenderDayColumn] = []
    for offset in range(7):
        target = date.fromordinal(today.toordinal() + offset)
        if target in by_date:
            ordered.append(by_date[target])
        else:
            ordered.append(RenderDayColumn(target_date=target))
    return tuple(ordered)


def _normalize_and_sort_person_rows(
    today: date,
    person_rows: Sequence[RenderPersonRow],
    fallback_days: Sequence[RenderDayColumn],
    legend_items: Sequence[LegendItem],
) -> tuple[RenderPersonRow, ...]:
    """Sorterar personrader i svensk bokstavsordning (A–Ö) och normaliserar 7 dagsceller.

    Om anroparen inte skickat in ``person_rows`` men skickat in ``legend_items`` eller
    händelser direkt på ``days`` härleds rader automatiskt för full bakåtkompatibilitet.
    """
    rows: list[RenderPersonRow] = list(person_rows)

    if not rows:
        has_legacy_events = any(
            col.all_day_events or col.timed_events for col in fallback_days
        )
        if legend_items:
            seven_fallback = _ensure_seven_days(today, fallback_days)
            for idx, item in enumerate(legend_items):
                # Filtrera ut händelser som matchar personens etikett eller färg
                person_cells: list[RenderDayColumn] = []
                for day_col in seven_fallback:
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
                    day_cells=_ensure_seven_days(today, fallback_days),
                )
            )

    normalized: list[RenderPersonRow] = [
        RenderPersonRow(
            label=row.label.strip() or "Kalender",
            color=row.color or SCANDINAVIAN_PALETTE[0],
            day_cells=_ensure_seven_days(today, row.day_cells),
        )
        for row in rows
    ]
    # Strikt svensk bokstavssortering (A -> Z -> Å -> Ä -> Ö)
    normalized.sort(key=lambda item: swedish_sort_key(item.label))
    return tuple(normalized)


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
) -> None:
    """Ritar en av de 7 dagspelarna med dagshuvud, röd helgdagsbricka och dagens namnsdag."""
    is_today = day_index == 0
    col_bg = theme.today_card_bg if is_today else theme.column_card_bg
    _paste_rounded_box(
        canvas,
        col_x,
        col_y,
        col_w,
        col_h,
        round(14 * scale),
        col_bg,
        outline=theme.today_card_border if is_today else theme.column_border,
        outline_width=max(1, round(1 * scale)),
        top_accent=theme.today_top_accent if is_today else None,
        top_accent_height=round(5 * scale) if is_today else 0,
    )

    pad_x = round(12 * scale)
    inner_x = col_x + pad_x
    inner_w = col_w - pad_x * 2

    day_label_font = _load_font(
        FONT_SANS_BOLD if is_today else FONT_SANS_SEMIBOLD,
        round(11 * scale),
    )
    day_num_font = _load_font(FONT_SANS_BOLD, round(24 * scale))
    month_font = _load_font(FONT_SANS_MEDIUM, round(13 * scale))
    hol_font = _load_font(FONT_SANS_SEMIBOLD, round(10.5 * scale))
    nameday_font = _load_font(FONT_SERIF_ITALIC, round(15 * scale))

    header_top = col_y + round(11 * scale)
    upper_label = format_column_day_label(day_index, day.target_date, lang)
    draw.text(
        (inner_x, header_top),
        _truncate_text(upper_label, day_label_font, inner_w),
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

    is_compact = num_people >= 5 or height < round(135 * scale)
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
    num_people: int,
    scale: float,
    font_scale: float,
    lang: str,
    max_events: int,
) -> None:
    """Ritar en enskild ruta (Person x Dag) längs personens horisontella 7-dagarsrad."""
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

    is_compact = num_people >= 5 or cell_h < round(140 * scale)
    pad_x = round(9 * scale)
    inner_x = col_x + pad_x
    inner_w = col_w - pad_x * 2

    cursor_y = cell_y + round((5 if is_compact else 8) * scale)
    bottom_limit = cell_y + cell_h - round((4 if is_compact else 6) * scale)
    overflow_h = round(18 * scale)
    card_gap = round((5 if is_compact else 7) * scale)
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

        if rendered_count >= max_events or (cursor_y + cap_h + reserve > bottom_limit):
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

            pad_v = round((10 if is_compact else 13) * scale)
            base_h = (
                pad_v
                + time_lh
                + (round(2 * scale) if time_str else 0)
                + len(title_lines) * title_lh
            )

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

            if rendered_count >= max_events or (
                cursor_y + card_h + reserve > bottom_limit
            ):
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
            ty = cursor_y + round((5 if is_compact else 6) * scale)
            if time_str:
                draw.text(
                    (tx, ty),
                    _truncate_text(time_str, time_font, text_w),
                    fill=ev_colors.text_secondary,
                    font=time_font,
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
    max_events = max(1, int(payload.max_events_per_day))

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

    # --- Zon 2: Horisontell A–Ö-familjematris (Namn till vänster, 7 dagar utåt höger) ---
    grid_top = round((169 if is_two_row_header else 166) * scale)
    footer_height = round(24 * scale)
    grid_bottom = height - margin - footer_height
    grid_height = grid_bottom - grid_top
    header_row_h = round(66 * scale)

    name_col_w = round(198 * scale)
    col_gap = round(10 * scale)
    days_start_x = content_left + name_col_w + col_gap
    days_total_w = content_width - name_col_w - col_gap
    total_day_gaps = col_gap * 6
    base_day_w = (days_total_w - total_day_gaps) // 7
    extra_px = (days_total_w - total_day_gaps) - (base_day_w * 7)

    seven_days = _ensure_seven_days(payload.today, payload.days)
    sorted_people = _normalize_and_sort_person_rows(
        payload.today,
        payload.person_rows,
        seven_days,
        payload.legend_items,
    )

    # 1. Rita de 7 dagskolumnerna med dagshuvud, helgdagsbrickor och namnsdagar
    day_x_positions: list[tuple[int, int]] = []
    col_cursor = days_start_x
    prev_month = seven_days[0].target_date.month
    for d_idx, day_col in enumerate(seven_days):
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
        )
        day_x_positions.append((col_cursor, this_w))
        prev_month = day_col.target_date.month
        col_cursor += this_w + col_gap

    # 2. Rubrik ovanför vänstra namnkolumnen
    corner_font = _load_font(FONT_SANS_BOLD, round(11 * scale))
    corner_txt = "KALENDRAR (A–Ö)"
    draw.text(
        (content_left + round(14 * scale), grid_top + round(36 * scale)),
        corner_txt,
        fill=theme.text_muted,
        font=corner_font,
    )
    draw.line(
        (
            content_left + round(8 * scale),
            grid_top + header_row_h,
            content_left + name_col_w - round(8 * scale),
            grid_top + header_row_h,
        ),
        fill=theme.hairline,
        width=max(1, round(1 * scale)),
    )

    # 3. Rita varje personrad i svensk bokstavsordning + dess 7 horisontella dagsrutor
    rows_top = grid_top + header_row_h + round(8 * scale)
    rows_avail_h = grid_bottom - rows_top - round(4 * scale)

    if not sorted_people:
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
        row_gap = round(10 * scale)
        row_h = max(
            round(56 * scale),
            (rows_avail_h - row_gap * (num_people - 1)) // num_people,
        )

        for r_idx, person in enumerate(sorted_people):
            ry = rows_top + r_idx * (row_h + row_gap)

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

            # Horisontell radavdelare tvärs över alla 7 dagar mellan personerna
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

            for d_idx, (dx, dw) in enumerate(day_x_positions):
                _render_person_day_cell(
                    canvas,
                    draw,
                    person.day_cells[d_idx],
                    person.color,
                    d_idx == 0,
                    theme,
                    dx,
                    ry,
                    dw,
                    row_h,
                    num_people,
                    scale,
                    font_scale,
                    lang,
                    max_events,
                )

    # --- Zon 3: Diskret Sidfot ---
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

# Version: 2026-12-11 - Omedelbar uppstartssynk via async_at_started, snabbval av befintlig bild och debounce-vakt före HA-start
"""DataUpdateCoordinator för Väggkalender med SHA-256-hash, midnattsväxling och debounce."""

from __future__ import annotations

import hashlib
import json
import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_OFF,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    CoreState,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import (
    async_call_later,
    async_track_point_in_time,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .config_flow import get_effective_option
from .const import (
    CONF_CAL_COLOR,
    CONF_CAL_LABEL,
    CONF_CAL_MAX_EVENTS,
    CONF_CAL_SHOW_IN_LEGEND,
    CONF_CALENDAR_CONFIGS,
    CONF_CALENDARS,
    CONF_COST_TODAY_ENTITY,
    CONF_COST_TODAY_LABEL,
    CONF_ENERGY_MONTH_ENTITY,
    CONF_ENERGY_MONTH_LABEL,
    CONF_ENERGY_TODAY_ENTITY,
    CONF_ENERGY_TODAY_LABEL,
    CONF_FONT_SCALE,
    CONF_GUEST_MODE_CONTENT_ID,
    CONF_HOST,
    CONF_HOUSE_POWER_ENTITY,
    CONF_HOUSE_POWER_LABEL,
    CONF_INDOOR_TEMP_ENTITY,
    CONF_INDOOR_TEMP_LABEL,
    CONF_MATTE,
    CONF_NAMEDAY_ENTITY,
    CONF_OUTDOOR_TEMP_ENTITY,
    CONF_OUTDOOR_TEMP_LABEL,
    CONF_PORT,
    CONF_REFRESH_INTERVAL,
    CONF_RESOLUTION,
    CONF_SEASONAL_SANTA,
    CONF_SHARED_CALENDAR,
    CONF_SHARED_HIDE_ON_HOLIDAYS,
    CONF_SHARED_LABEL,
    CONF_SHARED_MAX_EVENTS,
    CONF_SHOW_WEEK_NUMBERS,
    CONF_SORT_CALENDARS_ALPHABETICALLY,
    CONF_SPOT_PRICE_CHART_ENTITY,
    CONF_SPOT_PRICE_ENTITY,
    CONF_SPOT_PRICE_LABEL,
    CONF_THEME,
    CONF_TV_MEDIA_PLAYER,
    CONF_WEATHER_ENTITY,
    CONF_WINDOW_DAYS,
    DEFAULT_CAL_MAX_EVENTS,
    DEFAULT_COST_TODAY_LABEL,
    DEFAULT_ENERGY_MONTH_LABEL,
    DEFAULT_ENERGY_TODAY_LABEL,
    DEFAULT_FONT_SCALE,
    DEFAULT_HOUSE_POWER_LABEL,
    DEFAULT_INDOOR_LABEL,
    DEFAULT_MATTE,
    DEFAULT_OUTDOOR_LABEL,
    DEFAULT_PORT,
    DEFAULT_REFRESH_INTERVAL,
    DEFAULT_RESOLUTION,
    DEFAULT_SEASONAL_SANTA,
    DEFAULT_SHARED_HIDE_ON_HOLIDAYS,
    DEFAULT_SHARED_LABEL,
    DEFAULT_SHARED_MAX_EVENTS,
    DEFAULT_SHOW_WEEK_NUMBERS,
    DEFAULT_SORT_CALENDARS_ALPHABETICALLY,
    DEFAULT_SPOT_PRICE_LABEL,
    DEFAULT_THEME,
    DEFAULT_WINDOW_DAYS,
    DOMAIN,
    INTEGRATION_VERSION,
    SANTA_MODE_ALWAYS,
    SANTA_MODE_DECEMBER,
    SCANDINAVIAN_PALETTE,
    SHARED_CAT_HOMEWORK,
    SHARED_CAT_OTHER,
    SHARED_CAT_PACK,
    SHARED_CAT_SCHEMA,
    SHARED_CATEGORY_ORDER,
    SHARED_HOLIDAY_LEAVE_KEYWORDS,
    SHARED_KEYWORDS_HOMEWORK,
    SHARED_KEYWORDS_PACK,
    SHARED_KEYWORDS_SCHEMA,
    STATE_CHANGE_DEBOUNCE_SECONDS,
    STATUS_GUEST_MODE,
    STATUS_PAUSED,
    STATUS_SYNCED,
    normalize_language,
    normalize_max_events,
    normalize_window_days,
    swedish_sort_key,
)
from .renderer import (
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
from .tv_client import FrameArtTVClient

_LOGGER = logging.getLogger(__name__)

_EMPTY_NAMEDAY_VALUES: Final[frozenset[str]] = frozenset(
    {
        "",
        "-",
        "—",
        "none",
        "null",
        "ingen",
        "ingen namnsdag",
        "(ingen namnsdag)",
        "no name day",
        "(no name day)",
        STATE_UNKNOWN,
        STATE_UNAVAILABLE,
    }
)

_NAMEDAY_PREFIXES: Final[tuple[str, ...]] = (
    "dagens namnsdag:",
    "dagens namnsdagar:",
    "namnsdagar:",
    "namnsdag:",
    "namnsdagar -",
    "namnsdag -",
    "namnsdagar –",
    "namnsdag –",
    "name day:",
    "nameday:",
)

_TV_WAKE_SYNC_DELAY_SECONDS: Final[float] = 3.0


@dataclass(frozen=True, slots=True)
class FrameArtSnapshot:
    """Ögonblicksbild av senast renderade väggkalender och TV-synkroniseringsstatus."""

    image_bytes: bytes
    rendered_at: datetime
    content_hash: str
    status: str
    target_host: str
    resolution: str
    theme: str
    matte: str
    nameday_today: str | None
    last_pushed_at: datetime | None
    active_content_id: str | None
    event_count: int
    pending_push: bool
    art_mode_active: bool | None
    last_error: str | None


@dataclass(slots=True)
class _RawDayEvent:
    """Internt mellansteg för en kalenderhändelse före sortering och deduplicering."""

    summary: str
    start: datetime | date
    end: datetime | date
    all_day: bool
    color: str
    label: str
    location: str | None
    is_holiday: bool


def _clean_nameday_string(raw: str) -> str | None:
    """Tvättar en namnsdagstitel från kalendern (t.ex. 'Namnsdag: Malin, Malena' -> 'Malin, Malena')."""
    cleaned = " ".join(raw.strip().split())
    lowered = cleaned.lower()
    for prefix in _NAMEDAY_PREFIXES:
        if lowered.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
            lowered = cleaned.lower()
            break

    if lowered in _EMPTY_NAMEDAY_VALUES:
        return None
    if lowered.startswith("och ") and len(cleaned) > 4:
        cleaned = cleaned[4:].strip()
    parts = [
        part.strip()
        for part in cleaned.split(",")
        if part.strip() and part.strip().lower() not in _EMPTY_NAMEDAY_VALUES
    ]
    if not parts:
        return None
    joined = ", ".join(parts)
    if joined.lower() in _EMPTY_NAMEDAY_VALUES:
        return None
    return joined


def _format_decimal(value: float, decimals: int, lang: str = "sv") -> str:
    """Formaterar ett decimaltal med svenskt decimalkomma (t.ex. '4,2' eller '2,43')."""
    del lang
    formatted = f"{value:.{decimals}f}"
    return formatted.replace(".", ",")


def _format_grouped_int(value: int) -> str:
    """Formaterar ett heltal med svenskt tusentalsmellanslag (t.ex. '1 248')."""
    return f"{value:,}".replace(",", " ")


def _read_temperature_pill(
    hass: HomeAssistant,
    entity_id: str | None,
    label: str,
    kind: str,
    lang: str,
    *,
    weather_entity_id: str | None = None,
) -> tuple[HeaderSensorPill | None, dict[str, Any] | None]:
    """Läser en temperatursensor defensivt och returnerar både visnings-pill och hashdata."""
    if not entity_id:
        return None, None

    weather_state: str | None = None
    if weather_entity_id:
        wx = hass.states.get(weather_entity_id)
        if wx is not None and wx.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
            weather_state = wx.state

    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        pill = HeaderSensorPill(
            kind=kind,
            label=label,
            value_text="—",
            weather_state=weather_state,
        )
        return pill, {"kind": kind, "label": label, "val": None, "wx": weather_state}

    unit = str(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "°C").strip()
    try:
        numeric = float(state.state.replace(",", "."))
    except ValueError:
        pill = HeaderSensorPill(
            kind=kind,
            label=label,
            value_text="—",
            weather_state=weather_state,
        )
        return pill, {"kind": kind, "label": label, "val": None, "wx": weather_state}

    rounded = round(numeric, 1)
    value_text = f"{_format_decimal(rounded, 1, lang)} {unit}".strip()
    pill = HeaderSensorPill(
        kind=kind,
        label=label,
        value_text=value_text,
        numeric_value=rounded,
        unit=unit,
        weather_state=weather_state,
    )
    return pill, {
        "kind": kind,
        "label": label,
        "val": rounded,
        "unit": unit,
        "wx": weather_state,
    }


def _read_house_power_pill(
    hass: HomeAssistant,
    entity_id: str | None,
    label: str,
    lang: str,
) -> tuple[HeaderSensorPill | None, dict[str, Any] | None]:
    """Läser husets effektförbrukning nu (W/kW/MW) och normaliserar alltid visningen till kW."""
    if not entity_id:
        return None, None

    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        pill = HeaderSensorPill(kind="house_power", label=label, value_text="—")
        return pill, {"kind": "house_power", "label": label, "kw": None}

    raw_unit = str(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "kW").strip()
    try:
        numeric = float(state.state.replace(",", "."))
    except ValueError:
        pill = HeaderSensorPill(kind="house_power", label=label, value_text="—")
        return pill, {"kind": "house_power", "label": label, "kw": None}

    lowered_unit = raw_unit.lower()
    if lowered_unit in ("w", "watt", "va"):
        kw_value = numeric / 1000.0
    elif lowered_unit in ("mw", "megawatt"):
        kw_value = numeric * 1000.0
    else:
        kw_value = numeric

    decimals = 2 if (0.0 < abs(kw_value) < 1.0) else 1
    display_kw = _format_decimal(round(kw_value, decimals), decimals, lang)
    hashed_kw = round(kw_value, 1)

    pill = HeaderSensorPill(
        kind="house_power",
        label=label,
        value_text=f"{display_kw} kW",
        numeric_value=hashed_kw,
        unit="kW",
    )
    return pill, {
        "kind": "house_power",
        "label": label,
        "kw": hashed_kw,
    }


_SPOT_SERIES_ATTR_KEYS: Final[tuple[str, ...]] = (
    "raw_today",
    "today",
    "quarter_prices",
    "quarters_today",
    "prices_today",
    "today_prices",
    "hourly_prices",
    "prices",
    "forecast",
    "elpris_kvart",
    "kvart_idag",
    "priser_idag",
    "priser",
    "intervals",
    "values",
    "data",
)
_SPOT_ITEM_VALUE_KEYS: Final[tuple[str, ...]] = (
    "value",
    "price",
    "total",
    "sek_per_kwh",
    "ore_per_kwh",
    "spot",
    "amount",
    "cost",
    "pris",
)


def _extract_numeric_spot_values(raw_seq: Any) -> list[float]:
    """Extraherar en numerisk prislista ur lista eller tidsordbok i sensorattribut."""
    if isinstance(raw_seq, Mapping):
        # Stöd för ordbok {klockslag: pris} eller nestad {"today": [...]}
        for nested_key in ("today", "raw_today", "prices", "values", "data"):
            if nested_key in raw_seq:
                nested = _extract_numeric_spot_values(raw_seq[nested_key])
                if len(nested) >= 4:
                    return nested
        if len(raw_seq) < 4:
            return []
        seq_items: list[Any] = [val for _, val in sorted(raw_seq.items())]
    elif isinstance(raw_seq, (list, tuple)):
        if len(raw_seq) < 4:
            return []
        seq_items = list(raw_seq)
    else:
        return []

    out: list[float] = []
    for entry in seq_items:
        raw_val: Any = None
        if isinstance(entry, (int, float)) and not isinstance(entry, bool):
            raw_val = entry
        elif isinstance(entry, str):
            raw_val = entry.replace(",", ".").strip()
        elif isinstance(entry, Mapping):
            # Skiftlägesokänslig nyckelmatchning (stödjer t.ex. elpris_kvarts 'ore_per_kWh' & 'SEK_per_kWh')
            lowered_map = {str(k).lower(): v for k, v in entry.items()}
            for vkey in _SPOT_ITEM_VALUE_KEYS:
                if vkey in lowered_map and lowered_map[vkey] is not None:
                    raw_val = lowered_map[vkey]
                    break
        if raw_val is None or isinstance(raw_val, bool):
            continue
        try:
            num = float(raw_val)
        except (TypeError, ValueError):
            continue
        if math.isfinite(num):
            out.append(num)
    return out


def _read_spot_price_series(
    hass: HomeAssistant,
    entity_id: str | None,
    label: str,
    now_local: datetime,
) -> tuple[SpotPriceSeries | None, dict[str, Any] | None]:
    """Läser dagens kvarts- eller timpriskurva ur elprissensorns attribut för bottengrafen."""
    if not entity_id:
        return None, None
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None, None

    unit = str(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "öre/kWh").strip()
    values: list[float] = []
    for attr_key in _SPOT_SERIES_ATTR_KEYS:
        if attr_key in state.attributes:
            parsed = _extract_numeric_spot_values(state.attributes.get(attr_key))
            if len(parsed) >= 4:
                values = parsed
                break

    # Generisk fallback: hitta valfritt attribut som innehåller 20–104 numeriska prisvärden
    if len(values) < 4:
        for attr_key, attr_val in state.attributes.items():
            if attr_key in _SPOT_SERIES_ATTR_KEYS:
                continue
            if (
                "tomorrow" in str(attr_key).lower()
                or "imorgon" in str(attr_key).lower()
            ):
                continue
            parsed = _extract_numeric_spot_values(attr_val)
            if 20 <= len(parsed) <= 104:
                values = parsed
                break

    if len(values) < 4:
        return None, None

    n = len(values)
    is_quarterly = n >= 48
    if 80 <= n <= 104:
        cur_idx = min(n - 1, now_local.hour * 4 + now_local.minute // 15)
    elif 20 <= n <= 26:
        cur_idx = min(n - 1, now_local.hour)
    else:
        minutes = now_local.hour * 60 + now_local.minute
        cur_idx = min(n - 1, int(minutes / 1440 * n))

    cur_val: float | None = None
    try:
        cur_val = float(state.state.replace(",", "."))
    except ValueError:
        cur_val = values[cur_idx]

    is_ore = "öre" in unit.lower() or "ore" in unit.lower()
    round_digits = 0 if is_ore else 2
    rounded_vals = tuple(round(v, round_digits) for v in values)
    rounded_cur = round(cur_val, round_digits)

    series = SpotPriceSeries(
        values=rounded_vals,
        unit=unit,
        current_index=cur_idx,
        is_quarterly=is_quarterly,
        label=label,
        current_value=rounded_cur,
    )
    fp = {
        "u": unit,
        "q": is_quarterly,
        "ci": cur_idx,
        "cv": rounded_cur,
        "v": list(rounded_vals),
    }
    return series, fp


def _read_spot_price_pill(
    hass: HomeAssistant,
    entity_id: str | None,
    label: str,
    lang: str,
) -> tuple[HeaderSensorPill | None, dict[str, Any] | None]:
    """Läser elspotprissensorn defensivt med enhetsmedveten avrundning för hashstabilitet."""
    if not entity_id:
        return None, None

    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        pill = HeaderSensorPill(kind="spot_price", label=label, value_text="—")
        return pill, {"kind": "spot_price", "label": label, "ore": None}

    unit = str(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "öre/kWh").strip()
    try:
        numeric = float(state.state.replace(",", "."))
    except ValueError:
        pill = HeaderSensorPill(kind="spot_price", label=label, value_text="—")
        return pill, {"kind": "spot_price", "label": label, "ore": None}

    lowered_unit = unit.lower()
    is_kr_unit = (
        "kr" in lowered_unit or "sek" in lowered_unit or "eur" in lowered_unit
    ) and ("öre" not in lowered_unit and "ore" not in lowered_unit)

    if is_kr_unit:
        rounded_ore = round(numeric * 100.0)
        display_val = _format_decimal(round(numeric, 2), 2, lang)
    else:
        rounded_ore = round(numeric)
        display_val = str(rounded_ore)

    display_unit = unit
    if lowered_unit == "sek/kwh":
        display_unit = "kr/kWh"
    elif lowered_unit == "sek":
        display_unit = "kr"

    pill = HeaderSensorPill(
        kind="spot_price",
        label=label,
        value_text=f"{display_val} {display_unit}".strip(),
        numeric_value=numeric,
        unit=unit,
    )
    return pill, {
        "kind": "spot_price",
        "label": label,
        "ore": rounded_ore,
        "unit": unit,
    }


def _read_energy_kwh_pill(
    hass: HomeAssistant,
    entity_id: str | None,
    label: str,
    kind: str,
) -> tuple[HeaderSensorPill | None, dict[str, Any] | None]:
    """Läser ackumulerad elenergi (Wh/kWh/MWh) och formaterar alltid snyggt i kWh."""
    if not entity_id:
        return None, None

    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        pill = HeaderSensorPill(kind=kind, label=label, value_text="—")
        return pill, {"kind": kind, "label": label, "kwh": None}

    raw_unit = str(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "kWh").strip()
    try:
        numeric = float(state.state.replace(",", "."))
    except ValueError:
        pill = HeaderSensorPill(kind=kind, label=label, value_text="—")
        return pill, {"kind": kind, "label": label, "kwh": None}

    lowered_unit = raw_unit.lower()
    if lowered_unit in ("wh", "wattimme", "watthour"):
        kwh_value = numeric / 1000.0
    elif lowered_unit in ("mwh", "megawattimme"):
        kwh_value = numeric * 1000.0
    else:
        kwh_value = numeric

    if 0.0 < abs(kwh_value) < 1.0:
        hashed_kwh = round(kwh_value, 2)
        display_kwh = _format_decimal(hashed_kwh, 2)
    elif abs(kwh_value) < 1000.0:
        hashed_kwh = round(kwh_value, 1)
        display_kwh = _format_decimal(hashed_kwh, 1)
    else:
        int_kwh = round(kwh_value)
        hashed_kwh = float(int_kwh)
        display_kwh = _format_grouped_int(int_kwh)

    pill = HeaderSensorPill(
        kind=kind,
        label=label,
        value_text=f"{display_kwh} kWh",
        numeric_value=hashed_kwh,
        unit="kWh",
    )
    return pill, {
        "kind": kind,
        "label": label,
        "kwh": hashed_kwh,
    }


def _read_cost_kr_pill(
    hass: HomeAssistant,
    entity_id: str | None,
    label: str,
) -> tuple[HeaderSensorPill | None, dict[str, Any] | None]:
    """Läser dagens elkostnad (kr/SEK/öre) och formaterar alltid i svensk valuta (kr)."""
    if not entity_id:
        return None, None

    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        pill = HeaderSensorPill(kind="cost_today", label=label, value_text="—")
        return pill, {"kind": "cost_today", "label": label, "kr": None}

    raw_unit = str(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "kr").strip()
    try:
        numeric = float(state.state.replace(",", "."))
    except ValueError:
        pill = HeaderSensorPill(kind="cost_today", label=label, value_text="—")
        return pill, {"kind": "cost_today", "label": label, "kr": None}

    lowered_unit = raw_unit.lower()
    if lowered_unit in ("öre", "ore"):
        kr_value = numeric / 100.0
    else:
        kr_value = numeric

    if abs(kr_value) < 100.0:
        rounded_disp = round(kr_value, 2)
        if abs(rounded_disp - round(rounded_disp)) < 0.005:
            display_kr = str(round(rounded_disp))
        else:
            display_kr = _format_decimal(rounded_disp, 2)
        hashed_kr = round(kr_value, 1)
    else:
        int_kr = round(kr_value)
        display_kr = _format_grouped_int(int_kr)
        hashed_kr = float(int_kr)

    pill = HeaderSensorPill(
        kind="cost_today",
        label=label,
        value_text=f"{display_kr} kr",
        numeric_value=hashed_kr,
        unit="kr",
    )
    return pill, {
        "kind": "cost_today",
        "label": label,
        "kr": hashed_kr,
    }


def _parse_calendar_item_for_window(
    raw_event: Mapping[str, Any],
    window_dates: tuple[date, ...],
) -> list[tuple[date, str, datetime | date, datetime | date, bool, str | None]]:
    """Tolkar en kalenderhändelse och mappar den till berörda datum i 7-dagarsfönstret."""
    summary = str(raw_event.get("summary") or "").strip()
    if not summary:
        return []

    raw_start = str(raw_event.get("start") or "").strip()
    raw_end = str(raw_event.get("end") or "").strip()
    if not raw_start:
        return []

    raw_loc = raw_event.get("location")
    location = (
        str(raw_loc).strip() if isinstance(raw_loc, str) and raw_loc.strip() else None
    )

    results: list[
        tuple[date, str, datetime | date, datetime | date, bool, str | None]
    ] = []

    if "T" not in raw_start and len(raw_start) == 10:
        start_d = dt_util.parse_date(raw_start)
        if start_d is None:
            return []
        end_d = dt_util.parse_date(raw_end) if raw_end else None
        if end_d is None or end_d <= start_d:
            end_d = start_d + timedelta(days=1)

        for target_d in window_dates:
            if start_d <= target_d < end_d:
                results.append((target_d, summary, start_d, end_d, True, location))
        return results

    parsed_start = dt_util.parse_datetime(raw_start)
    if parsed_start is None:
        return []
    local_start = dt_util.as_local(parsed_start)

    parsed_end = dt_util.parse_datetime(raw_end) if raw_end else None
    local_end = dt_util.as_local(parsed_end) if parsed_end is not None else local_start

    start_day = local_start.date()
    if start_day in window_dates:
        results.append((start_day, summary, local_start, local_end, False, location))
    return results


def _merge_day_events(
    raw_events: list[_RawDayEvent],
) -> tuple[tuple[RenderEvent, ...], tuple[RenderEvent, ...]]:
    """Slår ihop dubbletthändelser och sorterar tidsatta kort kronologiskt."""
    grouped: dict[tuple[bool, str, str, str], list[_RawDayEvent]] = {}
    for ev in raw_events:
        norm_summary = " ".join(ev.summary.split()).casefold()
        start_key = ev.start.isoformat()
        end_key = ev.end.isoformat()
        key = (ev.all_day, norm_summary, start_key, end_key)
        grouped.setdefault(key, []).append(ev)

    all_day_out: list[RenderEvent] = []
    timed_out: list[RenderEvent] = []

    for group in grouped.values():
        first = group[0]
        colors: list[str] = []
        labels: list[str] = []
        chosen_loc: str | None = None
        any_holiday = False

        for item in group:
            if item.color not in colors:
                colors.append(item.color)
            if item.label and item.label not in labels:
                labels.append(item.label)
            if chosen_loc is None and item.location:
                chosen_loc = item.location
            if item.is_holiday:
                any_holiday = True

        merged_ev = RenderEvent(
            summary=first.summary,
            start=first.start,
            end=first.end,
            all_day=first.all_day,
            accent_colors=tuple(colors),
            calendar_labels=tuple(labels),
            location=chosen_loc,
            is_holiday=any_holiday,
        )
        if first.all_day:
            all_day_out.append(merged_ev)
        else:
            timed_out.append(merged_ev)

    timed_out.sort(
        key=lambda item: (
            item.start.timestamp() if isinstance(item.start, datetime) else 0.0,
            item.summary.casefold(),
        )
    )
    return tuple(all_day_out), tuple(timed_out)


def _parse_shared_name_and_text(summary: str) -> tuple[str | None, str]:
    """Delar upp 'Namn: text' i (namn, text) för raden Gemensam."""
    cleaned = " ".join(summary.strip().split())
    if ":" in cleaned:
        prefix, rest = cleaned.split(":", 1)
        cand_name = prefix.strip()
        cand_body = rest.strip()
        # Godkänn kort namnprefix utan siffror (undviker t.ex. '08:15 möte')
        if (
            cand_name
            and cand_body
            and len(cand_name) <= 24
            and not any(ch.isdigit() for ch in cand_name)
        ):
            return cand_name, cand_body
    return None, cleaned


def _classify_shared_category(text: str) -> str:
    """Klassificerar en post i raden Gemensam till SCHEMA, LÄXOR, TA MED eller ÖVRIGT."""
    lowered = text.lower()
    if any(kw in lowered for kw in SHARED_KEYWORDS_SCHEMA):
        return SHARED_CAT_SCHEMA
    if any(kw in lowered for kw in SHARED_KEYWORDS_HOMEWORK):
        return SHARED_CAT_HOMEWORK
    if any(kw in lowered for kw in SHARED_KEYWORDS_PACK):
        return SHARED_CAT_PACK
    return SHARED_CAT_OTHER


def _format_shared_time_label(
    ev_start: datetime | date,
    ev_end: datetime | date,
    all_day: bool,
) -> str | None:
    """Formaterar kompakt tidsintervall ('08:10–14:30') för tidsatta poster i Gemensam."""
    if all_day or not isinstance(ev_start, datetime):
        return None
    start_str = ev_start.strftime("%H:%M")
    if isinstance(ev_end, datetime) and ev_end > ev_start:
        return f"{start_str}–{ev_end.strftime('%H:%M')}"
    return start_str


def _build_shared_day_entries(
    raw_items: list[tuple[str, datetime | date, datetime | date, bool]],
    *,
    is_holiday_or_leave: bool,
    hide_schema_on_holidays: bool,
) -> tuple[tuple[SharedDayEntry, ...], bool]:
    """Kategoriserar, lovfiltrerar och slår ihop lika aktiviteter för flera namn."""
    hidden_schema = False
    merged_named: dict[tuple[str, str, str | None], tuple[list[str], str]] = {}
    unnamed_entries: list[SharedDayEntry] = []

    for summary, ev_start, ev_end, all_day in raw_items:
        name, body = _parse_shared_name_and_text(summary)
        cat = _classify_shared_category(f"{summary} {body}")
        if hide_schema_on_holidays and is_holiday_or_leave and cat == SHARED_CAT_SCHEMA:
            hidden_schema = True
            continue
        time_label = _format_shared_time_label(ev_start, ev_end, all_day)
        if name is not None:
            key = (cat, body.casefold(), time_label)
            if key not in merged_named:
                merged_named[key] = ([name], body)
            elif name not in merged_named[key][0]:
                merged_named[key][0].append(name)
        else:
            unnamed_entries.append(
                SharedDayEntry(
                    category=cat,
                    names=(),
                    text=body,
                    time_label=time_label,
                )
            )

    out: list[SharedDayEntry] = [
        SharedDayEntry(
            category=cat,
            names=tuple(names_list),
            text=body_txt,
            time_label=t_lbl,
        )
        for (cat, _norm_body, t_lbl), (names_list, body_txt) in merged_named.items()
    ]
    out.extend(unnamed_entries)

    cat_rank = {c: i for i, c in enumerate(SHARED_CATEGORY_ORDER)}
    out.sort(
        key=lambda e: (
            cat_rank.get(e.category, 99),
            e.time_label or "99:99",
            ",".join(e.names).casefold(),
            e.text.casefold(),
        )
    )
    return tuple(out), hidden_schema


def _annotate_today_time_status(
    timed_events: tuple[RenderEvent, ...],
    now_local: datetime,
) -> tuple[tuple[RenderEvent, ...], datetime | None]:
    """Märker dagens tidsatta händelser med past/active/next och hittar nästa övergångstid."""
    if not timed_events:
        return timed_events, None

    earliest_transition: datetime | None = None
    has_active = False

    def _as_local_dt(val: datetime | date) -> datetime | None:
        """Konverterar en datum-/tidsstämpel till lokal tidszon för jämförelse med now_local."""
        if not isinstance(val, datetime):
            return None
        if val.tzinfo is None and now_local.tzinfo is not None:
            return val.replace(tzinfo=now_local.tzinfo)
        return dt_util.as_local(val) if val.tzinfo is not None else val

    # Första passet: identifiera pågående händelser och samla nästa övergångstidpunkt
    statuses: list[str | None] = []
    for ev in timed_events:
        start_dt = _as_local_dt(ev.start)
        end_dt = _as_local_dt(ev.end)
        if start_dt is None or end_dt is None:
            statuses.append(None)
            continue
        if end_dt <= now_local:
            statuses.append("past")
        elif start_dt <= now_local < end_dt:
            statuses.append("active")
            has_active = True
            if earliest_transition is None or end_dt < earliest_transition:
                earliest_transition = end_dt
        else:
            statuses.append("upcoming")
            if earliest_transition is None or start_dt < earliest_transition:
                earliest_transition = start_dt

    # Markera endast första kommande händelse som "next" om ingen händelse pågår just nu
    assigned_next = False
    annotated: list[RenderEvent] = []
    for ev, raw_status in zip(timed_events, statuses, strict=True):
        final_status: str | None = raw_status
        if raw_status == "upcoming":
            if not has_active and not assigned_next:
                final_status = "next"
                assigned_next = True
            else:
                final_status = None
        annotated.append(
            RenderEvent(
                summary=ev.summary,
                start=ev.start,
                end=ev.end,
                all_day=ev.all_day,
                accent_colors=ev.accent_colors,
                calendar_labels=ev.calendar_labels,
                location=ev.location,
                is_holiday=ev.is_holiday,
                is_birthday=ev.is_birthday,
                time_status=final_status,
            )
        )
    return tuple(annotated), earliest_transition


def compute_content_hash(fingerprint_data: Mapping[str, Any]) -> str:
    """Beräknar ett deterministiskt SHA-256-avtryck för visuellt kalenderinnehåll."""
    serialized = json.dumps(
        fingerprint_data,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def build_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Bygger enhetlig DeviceInfo för alla entiteter i en Väggkalender-instans."""
    host = str(get_effective_option(entry, CONF_HOST, ""))
    port = int(get_effective_option(entry, CONF_PORT, DEFAULT_PORT))
    resolution = str(get_effective_option(entry, CONF_RESOLUTION, DEFAULT_RESOLUTION))
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Samsung / Väggkalender",
        model=f"Samsung The Frame ({resolution})",
        sw_version=INTEGRATION_VERSION,
        configuration_url=f"https://{host}:{port}" if host else None,
    )


class FrameArtCalendarCoordinator(DataUpdateCoordinator[FrameArtSnapshot]):
    """Koordinerar datainsamling, SHA-256-hashning, Pillow-rendering och Art Mode-push."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        tv_client: FrameArtTVClient,
    ) -> None:
        """Initierar koordinatorn med konfigurerat uppdateringsintervall."""
        self.entry = entry
        self.tv_client = tv_client
        interval_min = int(
            get_effective_option(
                entry,
                CONF_REFRESH_INTERVAL,
                DEFAULT_REFRESH_INTERVAL,
            )
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(minutes=max(1, interval_min)),
        )

        self._auto_sync_enabled: bool = True
        self._guest_mode_enabled: bool = False
        self._pending_push: bool = False
        self._last_pushed_at: datetime | None = None
        self._art_mode_active: bool | None = None
        self._last_error: str | None = None
        self._last_rendered_hash: str | None = None
        self._cached_image_bytes: bytes | None = None
        self._cached_rendered_at: datetime | None = None

        self._next_force_upload: bool = False
        self._next_force_art_mode: bool = False
        self._next_manual_trigger: bool = False
        self._next_startup_sync: bool = False
        # Spårar om Home Assistant har avslutat sin uppstart så debounce inte triggas i förtid
        self._ha_started: bool = hass.state is CoreState.running

        self._unsub_listeners: list[CALLBACK_TYPE] = []
        self._cancel_debounce: CALLBACK_TYPE | None = None
        self._cancel_wake_sync: CALLBACK_TYPE | None = None
        self._cancel_event_transition: CALLBACK_TYPE | None = None

    @property
    def auto_sync_enabled(self) -> bool:
        """Returnerar True om automatiska bakgrundsuppdateringar till TV:n är påslagna."""
        return self._auto_sync_enabled

    @property
    def guest_mode_enabled(self) -> bool:
        """Returnerar True när Gäst- / Konstrepris-läge är aktivt."""
        return self._guest_mode_enabled

    def set_initial_guest_mode(self, enabled: bool) -> None:
        """Återställer sparat Gästläge efter HA-omstart utan att trigga nätverksanrop."""
        self._guest_mode_enabled = bool(enabled)

    async def async_set_guest_mode(self, enabled: bool) -> None:
        """Aktiverar eller avaktiverar Gästläge (pausar kalendern och visar konstverk på TV:n)."""
        self._guest_mode_enabled = bool(enabled)
        if enabled:
            pref_id = get_effective_option(self.entry, CONF_GUEST_MODE_CONTENT_ID)
            tv_mp = get_effective_option(self.entry, CONF_TV_MEDIA_PLAYER)
            guest_res = await self.tv_client.async_select_guest_artwork(
                preferred_content_id=str(pref_id) if pref_id else None,
                tv_media_player_entity=str(tv_mp) if tv_mp else None,
            )
            self._art_mode_active = guest_res.art_mode_active
            if self.data is not None:
                self.async_set_updated_data(
                    FrameArtSnapshot(
                        image_bytes=self.data.image_bytes,
                        rendered_at=self.data.rendered_at,
                        content_hash=self.data.content_hash,
                        status=STATUS_GUEST_MODE,
                        target_host=self.data.target_host,
                        resolution=self.data.resolution,
                        theme=self.data.theme,
                        matte=self.data.matte,
                        nameday_today=self.data.nameday_today,
                        last_pushed_at=self.data.last_pushed_at,
                        active_content_id=guest_res.content_id,
                        event_count=self.data.event_count,
                        pending_push=False,
                        art_mode_active=self._art_mode_active,
                        last_error=None,
                    )
                )
        else:
            # Återta väggkalendern direkt när gästläget stängs av
            await self.async_request_manual_refresh(
                force=True,
                force_art_mode=False,
            )

    @property
    def art_mode_active(self) -> bool | None:
        """Returnerar senast kända Art Mode-status för mål-TV:n."""
        return self._art_mode_active

    def set_initial_auto_sync(self, enabled: bool) -> None:
        """Återställer sparat läge för autosynk vid uppstart utan att trigga nätverkspush."""
        self._auto_sync_enabled = bool(enabled)

    async def async_set_auto_sync(self, enabled: bool) -> None:
        """Slår på eller pausar automatisk TV-synkronisering och uppdaterar status direkt."""
        self._auto_sync_enabled = bool(enabled)
        if enabled:
            await self.async_request_refresh()
        elif self.data is not None:
            self.async_set_updated_data(
                FrameArtSnapshot(
                    image_bytes=self.data.image_bytes,
                    rendered_at=self.data.rendered_at,
                    content_hash=self.data.content_hash,
                    status=STATUS_PAUSED,
                    target_host=self.data.target_host,
                    resolution=self.data.resolution,
                    theme=self.data.theme,
                    matte=self.data.matte,
                    nameday_today=self.data.nameday_today,
                    last_pushed_at=self.data.last_pushed_at,
                    active_content_id=self.data.active_content_id,
                    event_count=self.data.event_count,
                    pending_push=self.data.pending_push,
                    art_mode_active=self.data.art_mode_active,
                    last_error=self.data.last_error,
                )
            )

    async def async_set_tv_art_mode(self, enabled: bool) -> None:
        """Slår på eller av Art Mode på TV:n och synkar kalendern direkt vid påslag."""
        if enabled:
            await self.async_request_manual_refresh(
                force=False,
                force_art_mode=True,
            )
            return

        ok = await self.tv_client.async_set_art_mode(False)
        if ok:
            self._art_mode_active = False
            if self.data is not None:
                self.async_set_updated_data(
                    FrameArtSnapshot(
                        image_bytes=self.data.image_bytes,
                        rendered_at=self.data.rendered_at,
                        content_hash=self.data.content_hash,
                        status=self.data.status,
                        target_host=self.data.target_host,
                        resolution=self.data.resolution,
                        theme=self.data.theme,
                        matte=self.data.matte,
                        nameday_today=self.data.nameday_today,
                        last_pushed_at=self.data.last_pushed_at,
                        active_content_id=self.data.active_content_id,
                        event_count=self.data.event_count,
                        pending_push=self.data.pending_push,
                        art_mode_active=False,
                        last_error=self.data.last_error,
                    )
                )

    async def async_request_manual_refresh(
        self,
        *,
        force: bool = True,
        force_art_mode: bool = False,
    ) -> None:
        """Begär en omedelbar manuell omrendering och TV-synkronisering."""
        self._next_force_upload = force
        self._next_force_art_mode = force_art_mode
        self._next_manual_trigger = True
        await self.async_refresh()

    async def async_handle_options_updated(self) -> None:
        """Tillämpar sparade inställningar direkt och tvingar omedelbar omrendering samt TV-push."""
        interval_min = int(
            get_effective_option(
                self.entry,
                CONF_REFRESH_INTERVAL,
                DEFAULT_REFRESH_INTERVAL,
            )
        )
        self.update_interval = timedelta(minutes=max(1, interval_min))

        host = str(get_effective_option(self.entry, CONF_HOST, "")).strip()
        port = int(get_effective_option(self.entry, CONF_PORT, DEFAULT_PORT))
        resolution = str(
            get_effective_option(self.entry, CONF_RESOLUTION, DEFAULT_RESOLUTION)
        )
        self.tv_client.update_target(host, port)

        dev_reg = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(dev_reg, self.entry.entry_id):
            dev_reg.async_update_device(
                device.id,
                model=f"Samsung The Frame ({resolution})",
                configuration_url=f"https://{host}:{port}" if host else None,
            )

        self.async_setup_listeners()
        await self.async_request_manual_refresh(force=True, force_art_mode=False)

    async def _async_fetch_single_calendar(
        self,
        entity_id: str,
        start_iso: str,
        end_iso: str,
    ) -> list[Mapping[str, Any]]:
        """Hämtar kalenderhändelser för en enskild kalender med isolerad felhantering."""
        if not self.hass.services.has_service("calendar", "get_events"):
            return []

        state = self.hass.states.get(entity_id)
        if state is not None and state.state == STATE_UNAVAILABLE:
            _LOGGER.warning(
                "Kalender %s är tillfälligt unavailable; fortsätter med övriga kalendrar",
                entity_id,
            )
            return []

        try:
            response = await self.hass.services.async_call(
                "calendar",
                "get_events",
                {
                    "entity_id": [entity_id],
                    "start_date_time": start_iso,
                    "end_date_time": end_iso,
                },
                blocking=True,
                return_response=True,
            )
        except (HomeAssistantError, ValueError, KeyError, RuntimeError) as err:
            _LOGGER.warning(
                "Kunde inte läsa händelser från %s (%s); fortsätter med övriga kalendrar",
                entity_id,
                err,
            )
            return []

        if not isinstance(response, Mapping):
            return []
        cal_block = response.get(entity_id)
        if not isinstance(cal_block, Mapping):
            return []
        raw_events = cal_block.get("events")
        if not isinstance(raw_events, list):
            return []
        return [item for item in raw_events if isinstance(item, Mapping)]

    async def _async_resolve_seven_day_namedays(
        self,
        nameday_entity: Any,
        window_dates: tuple[date, ...],
        start_iso: str,
        end_iso: str,
    ) -> tuple[str | None, dict[date, str]]:
        """Hämtar namnsdagsbarn för samtliga 7 dagar från vald namnsdagskalender (calendar.*)."""
        today = window_dates[0]
        if not isinstance(nameday_entity, str) or not nameday_entity.strip():
            return None, {}

        nd_id = nameday_entity.strip()
        if not nd_id.startswith("calendar."):
            return None, {}

        nd_events = await self._async_fetch_single_calendar(
            nd_id,
            start_iso,
            end_iso,
        )
        collected: dict[date, list[str]] = {d: [] for d in window_dates}
        for raw_nd in nd_events:
            for target_d, summary, *_ in _parse_calendar_item_for_window(
                raw_nd,
                window_dates,
            ):
                cleaned_nd = _clean_nameday_string(summary)
                if cleaned_nd and cleaned_nd not in collected[target_d]:
                    collected[target_d].append(cleaned_nd)

        per_day_namedays: dict[date, str] = {
            target_d: ", ".join(names) for target_d, names in collected.items() if names
        }
        return per_day_namedays.get(today), per_day_namedays

    async def _async_fetch_daily_weather_forecasts(
        self,
        weather_entity_id: str | None,
        window_dates: tuple[date, ...],
    ) -> dict[date, DayWeatherForecast]:
        """Hämtar daglig väderprognos via weather.get_forecasts för fönstrets datum."""
        if not weather_entity_id or not self.hass.services.has_service(
            "weather", "get_forecasts"
        ):
            return {}

        state = self.hass.states.get(weather_entity_id)
        if state is not None and state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return {}

        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {
                    "entity_id": weather_entity_id,
                    "type": "daily",
                },
                blocking=True,
                return_response=True,
            )
        except (HomeAssistantError, ValueError, KeyError, RuntimeError) as err:
            _LOGGER.debug(
                "Kunde inte hämta daglig väderprognos från %s (%s)",
                weather_entity_id,
                err,
            )
            return {}

        if not isinstance(response, Mapping):
            return {}
        entity_payload = response.get(weather_entity_id)
        if not isinstance(entity_payload, Mapping):
            return {}
        raw_list = entity_payload.get("forecast")
        if not isinstance(raw_list, list):
            return {}

        window_set = set(window_dates)
        forecasts: dict[date, DayWeatherForecast] = {}
        for item in raw_list:
            if not isinstance(item, Mapping):
                continue
            raw_dt = item.get("datetime")
            parsed_date: date | None = None
            if isinstance(raw_dt, datetime):
                parsed_date = dt_util.as_local(raw_dt).date()
            elif isinstance(raw_dt, date):
                parsed_date = raw_dt
            elif isinstance(raw_dt, str) and raw_dt.strip():
                dt_obj = dt_util.parse_datetime(raw_dt.strip())
                if dt_obj is not None:
                    parsed_date = dt_util.as_local(dt_obj).date()
                else:
                    parsed_date = dt_util.parse_date(raw_dt.strip()[:10])
            if parsed_date is None or parsed_date not in window_set:
                continue

            raw_cond = item.get("condition")
            condition = (
                str(raw_cond).strip().lower()
                if isinstance(raw_cond, str) and raw_cond.strip()
                else None
            )
            temp_hi: float | None = None
            raw_temp = item.get("temperature")
            if isinstance(raw_temp, (int, float, str)) and not isinstance(
                raw_temp, bool
            ):
                try:
                    temp_hi = float(round(float(raw_temp)))
                except (TypeError, ValueError):
                    temp_hi = None

            temp_lo: float | None = None
            raw_low = item.get("templow")
            if isinstance(raw_low, (int, float, str)) and not isinstance(raw_low, bool):
                try:
                    temp_lo = float(round(float(raw_low)))
                except (TypeError, ValueError):
                    temp_lo = None

            if condition is None and temp_hi is None:
                continue
            forecasts[parsed_date] = DayWeatherForecast(
                condition=condition,
                temperature=temp_hi,
                templow=temp_lo,
            )

        return forecasts

    async def _async_update_data(self) -> FrameArtSnapshot:
        """Samlar in all data, bygger horisontell A–Ö-matris, renderar JPEG och synkar till TV:n."""
        force_upload = self._next_force_upload
        force_art_mode = self._next_force_art_mode
        manual_trigger = self._next_manual_trigger
        startup_sync = self._next_startup_sync
        self._next_force_upload = False
        self._next_force_art_mode = False
        self._next_manual_trigger = False
        self._next_startup_sync = False

        window_days = normalize_window_days(
            get_effective_option(self.entry, CONF_WINDOW_DAYS, DEFAULT_WINDOW_DAYS)
        )
        now_local = dt_util.now()
        start_local = dt_util.start_of_local_day(now_local)
        end_local = start_local + timedelta(days=window_days)
        today = start_local.date()
        window_dates = tuple(
            today + timedelta(days=offset) for offset in range(window_days)
        )

        host = str(get_effective_option(self.entry, CONF_HOST, "")).strip()
        port = int(get_effective_option(self.entry, CONF_PORT, DEFAULT_PORT))
        self.tv_client.update_target(host, port)

        resolution = str(
            get_effective_option(self.entry, CONF_RESOLUTION, DEFAULT_RESOLUTION)
        )
        matte = str(get_effective_option(self.entry, CONF_MATTE, DEFAULT_MATTE))
        theme = str(get_effective_option(self.entry, CONF_THEME, DEFAULT_THEME))
        font_scale = str(
            get_effective_option(self.entry, CONF_FONT_SCALE, DEFAULT_FONT_SCALE)
        )
        show_weeks = bool(
            get_effective_option(
                self.entry,
                CONF_SHOW_WEEK_NUMBERS,
                DEFAULT_SHOW_WEEK_NUMBERS,
            )
        )
        seasonal_santa = str(
            get_effective_option(
                self.entry,
                CONF_SEASONAL_SANTA,
                DEFAULT_SEASONAL_SANTA,
            )
        )
        show_santa = seasonal_santa == SANTA_MODE_ALWAYS or (
            seasonal_santa == SANTA_MODE_DECEMBER and today.month == 12
        )
        santa_slot: str | None = None
        if show_santa:
            santa_slot = (
                f"day_{now_local.hour}" if 6 <= now_local.hour < 22 else "night"
            )
        tv_media_player = get_effective_option(self.entry, CONF_TV_MEDIA_PLAYER)
        lang = normalize_language(self.hass.config.language)

        start_iso = start_local.isoformat()
        end_iso = end_local.isoformat()

        # 1. Hämta familjens kalendrar: bygg en horisontell rad per person + helgdagar i dagshuvudet
        raw_nameday_opt = get_effective_option(self.entry, CONF_NAMEDAY_ENTITY)
        nameday_cal_id = (
            raw_nameday_opt.strip()
            if isinstance(raw_nameday_opt, str)
            and raw_nameday_opt.strip().startswith("calendar.")
            else None
        )
        raw_shared_cal = get_effective_option(self.entry, CONF_SHARED_CALENDAR)
        shared_cal_id = (
            raw_shared_cal.strip()
            if isinstance(raw_shared_cal, str)
            and raw_shared_cal.strip().startswith("calendar.")
            else None
        )
        calendars: list[str] = list(
            get_effective_option(self.entry, CONF_CALENDARS, []) or []
        )
        cal_configs: Mapping[str, Any] = (
            get_effective_option(self.entry, CONF_CALENDAR_CONFIGS, {}) or {}
        )

        legend_items: list[LegendItem] = []
        person_rows_unsorted: list[RenderPersonRow] = []
        holiday_dates: set[date] = set()
        holiday_titles_by_date: dict[date, list[str]] = {d: [] for d in window_dates}
        total_event_count = 0
        earliest_today_transition: datetime | None = None

        for idx, cal_id in enumerate(calendars):
            if nameday_cal_id and cal_id == nameday_cal_id:
                continue
            if shared_cal_id and cal_id == shared_cal_id:
                continue
            cfg: Mapping[str, Any] = cal_configs.get(cal_id) or {}
            label = str(cfg.get(CONF_CAL_LABEL) or cal_id.split(".", 1)[-1].title())
            color = str(
                cfg.get(CONF_CAL_COLOR)
                or SCANDINAVIAN_PALETTE[idx % len(SCANDINAVIAN_PALETTE)]
            )
            show_as_row = bool(cfg.get(CONF_CAL_SHOW_IN_LEGEND, True))
            # Max antal synliga händelser per dag för just denna kalender (1–8, standard 2)
            row_max_events = normalize_max_events(
                cfg.get(CONF_CAL_MAX_EVENTS),
                DEFAULT_CAL_MAX_EVENTS,
            )
            is_holiday_cal = any(
                kw in f"{cal_id} {label}".lower()
                for kw in ("helgdag", "holiday", "röda dagar")
            )

            events_list = await self._async_fetch_single_calendar(
                cal_id,
                start_iso,
                end_iso,
            )
            per_cal_day_raw: dict[date, list[_RawDayEvent]] = {
                d: [] for d in window_dates
            }
            per_cal_spanning_bars: list[RenderSpanningBar] = []
            seen_span_keys: set[tuple[str, int, int]] = set()
            date_to_col_idx = {d: col_i for col_i, d in enumerate(window_dates)}
            first_win_date = window_dates[0]
            last_win_date = window_dates[-1]

            for raw_ev in events_list:
                mapped = _parse_calendar_item_for_window(raw_ev, window_dates)
                # Om händelsen spänner över >= 2 sammanhängande dagar på en personrad -> flerdagarsband
                if show_as_row and len(mapped) >= 2:
                    cols = sorted(
                        date_to_col_idx[item[0]]
                        for item in mapped
                        if item[0] in date_to_col_idx
                    )
                    if cols and cols[-1] - cols[0] + 1 == len(cols):
                        first_item = mapped[0]
                        summary_txt = first_item[1]
                        ev_start_val = first_item[2]
                        ev_end_val = first_item[3]
                        is_all_day_ev = first_item[4]
                        start_d = (
                            ev_start_val.date()
                            if isinstance(ev_start_val, datetime)
                            else ev_start_val
                        )
                        if is_all_day_ev and isinstance(ev_end_val, date):
                            end_d_incl = ev_end_val - timedelta(days=1)
                        elif isinstance(ev_end_val, datetime):
                            end_d_incl = (ev_end_val - timedelta(seconds=1)).date()
                        else:
                            end_d_incl = ev_end_val

                        span_key = (
                            " ".join(summary_txt.split()).casefold(),
                            cols[0],
                            cols[-1],
                        )
                        if span_key not in seen_span_keys:
                            seen_span_keys.add(span_key)
                            per_cal_spanning_bars.append(
                                RenderSpanningBar(
                                    summary=summary_txt,
                                    start_col=cols[0],
                                    end_col=cols[-1],
                                    color=color,
                                    continues_left=start_d < first_win_date,
                                    continues_right=end_d_incl > last_win_date,
                                )
                            )
                            total_event_count += 1
                        continue

                for target_d, summary, ev_start, ev_end, all_day, loc in mapped:
                    if (is_holiday_cal or not show_as_row) and all_day:
                        holiday_dates.add(target_d)
                    if not show_as_row:
                        if summary not in holiday_titles_by_date[target_d]:
                            holiday_titles_by_date[target_d].append(summary)
                        total_event_count += 1
                        continue

                    per_cal_day_raw[target_d].append(
                        _RawDayEvent(
                            summary=summary,
                            start=ev_start,
                            end=ev_end,
                            all_day=all_day,
                            color=color,
                            label=label,
                            location=loc,
                            is_holiday=is_holiday_cal,
                        )
                    )

            if show_as_row:
                legend_items.append(LegendItem(label=label, color=color))
                person_cells: list[RenderDayColumn] = []
                for target_d in window_dates:
                    all_day_evs, timed_evs = _merge_day_events(
                        per_cal_day_raw[target_d]
                    )
                    if target_d == today and timed_evs:
                        timed_evs, next_trans = _annotate_today_time_status(
                            timed_evs, now_local
                        )
                        if next_trans is not None and (
                            earliest_today_transition is None
                            or next_trans < earliest_today_transition
                        ):
                            earliest_today_transition = next_trans
                    total_event_count += len(all_day_evs) + len(timed_evs)
                    person_cells.append(
                        RenderDayColumn(
                            target_date=target_d,
                            all_day_events=all_day_evs,
                            timed_events=timed_evs,
                        )
                    )
                person_rows_unsorted.append(
                    RenderPersonRow(
                        label=label,
                        color=color,
                        day_cells=tuple(person_cells),
                        max_events=row_max_events,
                        spanning_bars=tuple(per_cal_spanning_bars),
                    )
                )

        # Sortera personraderna i svensk bokstavsordning (A–Ö) eller behåll vald ordning
        sort_alphabetically = bool(
            get_effective_option(
                self.entry,
                CONF_SORT_CALENDARS_ALPHABETICALLY,
                DEFAULT_SORT_CALENDARS_ALPHABETICALLY,
            )
        )
        if sort_alphabetically:
            person_rows_unsorted.sort(key=lambda row: swedish_sort_key(row.label))
            legend_items.sort(key=lambda item: swedish_sort_key(item.label))
        sorted_person_rows = tuple(person_rows_unsorted)

        # 1b. Hämta och bearbeta den neutrala raden "Gemensam" (om kalender är konfigurerad)
        shared_row: RenderSharedRow | None = None
        shared_fp: dict[str, Any] | None = None
        if shared_cal_id:
            shared_label = (
                str(
                    get_effective_option(
                        self.entry,
                        CONF_SHARED_LABEL,
                        DEFAULT_SHARED_LABEL,
                    )
                    or DEFAULT_SHARED_LABEL
                ).strip()
                or DEFAULT_SHARED_LABEL
            )
            shared_max = normalize_max_events(
                get_effective_option(
                    self.entry,
                    CONF_SHARED_MAX_EVENTS,
                    DEFAULT_SHARED_MAX_EVENTS,
                ),
                DEFAULT_SHARED_MAX_EVENTS,
            )
            shared_hide_holidays = bool(
                get_effective_option(
                    self.entry,
                    CONF_SHARED_HIDE_ON_HOLIDAYS,
                    DEFAULT_SHARED_HIDE_ON_HOLIDAYS,
                )
            )
            shared_raw_events = await self._async_fetch_single_calendar(
                shared_cal_id,
                start_iso,
                end_iso,
            )
            shared_by_date: dict[
                date, list[tuple[str, datetime | date, datetime | date, bool]]
            ] = {d: [] for d in window_dates}
            leave_dates: set[date] = set()

            for raw_ev in shared_raw_events:
                mapped = _parse_calendar_item_for_window(raw_ev, window_dates)
                for target_d, summary, ev_start, ev_end, all_day, _loc in mapped:
                    shared_by_date[target_d].append(
                        (summary, ev_start, ev_end, all_day)
                    )
                    if all_day and any(
                        kw in summary.lower() for kw in SHARED_HOLIDAY_LEAVE_KEYWORDS
                    ):
                        leave_dates.add(target_d)

            # Kontrollera även lovord i helgdagskalendern
            for target_d, hol_titles in holiday_titles_by_date.items():
                if any(
                    kw in title.lower()
                    for title in hol_titles
                    for kw in SHARED_HOLIDAY_LEAVE_KEYWORDS
                ):
                    leave_dates.add(target_d)

            shared_cells: list[SharedDayCell] = []
            shared_cells_fp: list[dict[str, Any]] = []
            for target_d in window_dates:
                is_hol_or_leave = (
                    target_d in holiday_dates
                    or target_d in leave_dates
                    or target_d.weekday() == 6
                )
                entries, hidden_schema = _build_shared_day_entries(
                    shared_by_date[target_d],
                    is_holiday_or_leave=is_hol_or_leave,
                    hide_schema_on_holidays=shared_hide_holidays,
                )
                total_event_count += len(entries)
                shared_cells.append(
                    SharedDayCell(
                        target_date=target_d,
                        entries=entries,
                        hidden_schema_for_holiday=hidden_schema,
                    )
                )
                shared_cells_fp.append(
                    {
                        "d": target_d.isoformat(),
                        "hs": hidden_schema,
                        "e": [
                            {
                                "c": e.category,
                                "n": list(e.names),
                                "t": e.text,
                                "tm": e.time_label,
                            }
                            for e in entries
                        ],
                    }
                )

            shared_row = RenderSharedRow(
                label=shared_label,
                day_cells=tuple(shared_cells),
                max_events=shared_max,
            )
            shared_fp = {
                "label": shared_label,
                "max": shared_max,
                "hide_hol": shared_hide_holidays,
                "cells": shared_cells_fp,
            }

        # Schemalägg exakt timer till nästa start-/sluttid för dagens händelser
        self._schedule_event_transition(earliest_today_transition)

        # 2. Tolka Namnsdagsbarn för samtliga dagar från vald namnsdagskalender
        nameday_today, per_day_namedays = await self._async_resolve_seven_day_namedays(
            nameday_cal_id,
            window_dates,
            start_iso,
            end_iso,
        )

        # 2b. Hämta daglig väderprognos för varje dag i fönstret (om weather_entity valts)
        weather_ent_opt = get_effective_option(self.entry, CONF_WEATHER_ENTITY)
        weather_entity_id = (
            str(weather_ent_opt).strip()
            if isinstance(weather_ent_opt, str) and weather_ent_opt.strip()
            else None
        )
        daily_forecasts = await self._async_fetch_daily_weather_forecasts(
            weather_entity_id,
            window_dates,
        )

        # 3. Bygg dagshuvudkolumnerna + fingeravtryck
        day_columns: list[RenderDayColumn] = []
        fingerprint_days: list[dict[str, Any]] = []
        for target_d in window_dates:
            is_hol = target_d in holiday_dates
            hol_lbl = (
                ", ".join(holiday_titles_by_date[target_d])
                if holiday_titles_by_date[target_d]
                else None
            )
            col_nd = per_day_namedays.get(target_d)
            day_wx = daily_forecasts.get(target_d)
            day_columns.append(
                RenderDayColumn(
                    target_date=target_d,
                    is_holiday=is_hol,
                    holiday_label=hol_lbl,
                    nameday=col_nd,
                    weather=day_wx,
                )
            )
            fingerprint_days.append(
                {
                    "date": target_d.isoformat(),
                    "holiday": is_hol,
                    "holiday_label": hol_lbl,
                    "nameday": col_nd,
                    "wx": (
                        {
                            "c": day_wx.condition,
                            "hi": day_wx.temperature,
                            "lo": day_wx.templow,
                        }
                        if day_wx is not None
                        else None
                    ),
                }
            )

        fingerprint_rows: list[dict[str, Any]] = [
            {
                "label": row.label,
                "color": row.color,
                "max_events": row.max_events,
                "spans": [
                    {
                        "s": b.summary,
                        "sc": b.start_col,
                        "ec": b.end_col,
                        "cl": b.continues_left,
                        "cr": b.continues_right,
                    }
                    for b in row.spanning_bars
                ],
                "cells": [
                    {
                        "d": cell.target_date.isoformat(),
                        "all_day": [ev.summary for ev in cell.all_day_events],
                        "timed": [
                            {
                                "s": ev.summary,
                                "st": ev.start.isoformat(),
                                "en": ev.end.isoformat(),
                                "loc": ev.location,
                                "ts": ev.time_status,
                            }
                            for ev in cell.timed_events
                        ],
                    }
                    for cell in row.day_cells
                ],
            }
            for row in sorted_person_rows
        ]

        # 4. Läs sidhuvudsensorer (utetemp + väder, innetemp, husets effekt i kW, elspotpris)
        pills: list[HeaderSensorPill] = []
        sensor_fps: list[dict[str, Any]] = []

        out_pill, out_fp = _read_temperature_pill(
            self.hass,
            get_effective_option(self.entry, CONF_OUTDOOR_TEMP_ENTITY),
            str(
                get_effective_option(
                    self.entry,
                    CONF_OUTDOOR_TEMP_LABEL,
                    DEFAULT_OUTDOOR_LABEL,
                )
            ),
            "outdoor",
            lang,
            weather_entity_id=get_effective_option(self.entry, CONF_WEATHER_ENTITY),
        )
        if out_pill is not None and out_fp is not None:
            pills.append(out_pill)
            sensor_fps.append(out_fp)

        in_pill, in_fp = _read_temperature_pill(
            self.hass,
            get_effective_option(self.entry, CONF_INDOOR_TEMP_ENTITY),
            str(
                get_effective_option(
                    self.entry,
                    CONF_INDOOR_TEMP_LABEL,
                    DEFAULT_INDOOR_LABEL,
                )
            ),
            "indoor",
            lang,
        )
        if in_pill is not None and in_fp is not None:
            pills.append(in_pill)
            sensor_fps.append(in_fp)

        pwr_pill, pwr_fp = _read_house_power_pill(
            self.hass,
            get_effective_option(self.entry, CONF_HOUSE_POWER_ENTITY),
            str(
                get_effective_option(
                    self.entry,
                    CONF_HOUSE_POWER_LABEL,
                    DEFAULT_HOUSE_POWER_LABEL,
                )
            ),
            lang,
        )
        if pwr_pill is not None and pwr_fp is not None:
            pills.append(pwr_pill)
            sensor_fps.append(pwr_fp)

        spot_entity_opt = get_effective_option(self.entry, CONF_SPOT_PRICE_ENTITY)
        spot_label_opt = str(
            get_effective_option(
                self.entry,
                CONF_SPOT_PRICE_LABEL,
                DEFAULT_SPOT_PRICE_LABEL,
            )
        )
        spot_pill, spot_fp = _read_spot_price_pill(
            self.hass,
            spot_entity_opt,
            spot_label_opt,
            lang,
        )
        if spot_pill is not None and spot_fp is not None:
            pills.append(spot_pill)
            sensor_fps.append(spot_fp)

        spot_chart_entity_opt = (
            get_effective_option(self.entry, CONF_SPOT_PRICE_CHART_ENTITY)
            or spot_entity_opt
        )
        spot_series, spot_series_fp = _read_spot_price_series(
            self.hass,
            str(spot_chart_entity_opt) if spot_chart_entity_opt else None,
            spot_label_opt,
            now_local,
        )

        en_day_pill, en_day_fp = _read_energy_kwh_pill(
            self.hass,
            get_effective_option(self.entry, CONF_ENERGY_TODAY_ENTITY),
            str(
                get_effective_option(
                    self.entry,
                    CONF_ENERGY_TODAY_LABEL,
                    DEFAULT_ENERGY_TODAY_LABEL,
                )
            ),
            "energy_today",
        )
        if en_day_pill is not None and en_day_fp is not None:
            pills.append(en_day_pill)
            sensor_fps.append(en_day_fp)

        cost_day_pill, cost_day_fp = _read_cost_kr_pill(
            self.hass,
            get_effective_option(self.entry, CONF_COST_TODAY_ENTITY),
            str(
                get_effective_option(
                    self.entry,
                    CONF_COST_TODAY_LABEL,
                    DEFAULT_COST_TODAY_LABEL,
                )
            ),
        )
        if cost_day_pill is not None and cost_day_fp is not None:
            pills.append(cost_day_pill)
            sensor_fps.append(cost_day_fp)

        en_month_pill, en_month_fp = _read_energy_kwh_pill(
            self.hass,
            get_effective_option(self.entry, CONF_ENERGY_MONTH_ENTITY),
            str(
                get_effective_option(
                    self.entry,
                    CONF_ENERGY_MONTH_LABEL,
                    DEFAULT_ENERGY_MONTH_LABEL,
                )
            ),
            "energy_month",
        )
        if en_month_pill is not None and en_month_fp is not None:
            pills.append(en_month_pill)
            sensor_fps.append(en_month_fp)

        # 5. Beräkna SHA-256-innehållshash (exkluderar sidfotens Uppdaterad HH:MM!)
        content_hash = compute_content_hash(
            {
                "today": today.isoformat(),
                "lang": lang,
                "host": host,
                "resolution": resolution,
                "matte": matte,
                "theme": theme,
                "font_scale": font_scale,
                "show_weeks": show_weeks,
                "window_days": window_days,
                "sort_alphabetically": sort_alphabetically,
                "santa_slot": santa_slot,
                "nameday_today": nameday_today,
                "sensors": sensor_fps,
                "days": fingerprint_days,
                "rows": fingerprint_rows,
                "shared": shared_fp,
                "spot_series": spot_series_fp,
            }
        )

        # 6. Rendera i trådpool vid ändrat innehåll, första start eller force-uppdatering
        needs_render = (
            force_upload
            or self._cached_image_bytes is None
            or content_hash != self._last_rendered_hash
        )
        if needs_render:
            payload = CalendarRenderPayload(
                today=today,
                rendered_at=now_local,
                days=tuple(day_columns),
                person_rows=sorted_person_rows,
                shared_row=shared_row,
                spot_price_series=spot_series,
                resolution=resolution,
                theme=theme,
                font_scale=font_scale,
                language=lang,
                show_week_numbers=show_weeks,
                window_days=window_days,
                sort_alphabetically=sort_alphabetically,
                show_seasonal_santa=show_santa,
                nameday_today=nameday_today,
                legend_items=tuple(legend_items),
                sensor_pills=tuple(pills),
            )
            image_bytes = await self.hass.async_add_executor_job(
                render_calendar_image,
                payload,
            )
            self._cached_image_bytes = image_bytes
            self._cached_rendered_at = now_local
            self._last_rendered_hash = content_hash
        else:
            assert self._cached_image_bytes is not None
            image_bytes = self._cached_image_bytes

        rendered_at = self._cached_rendered_at or now_local

        # 7. Besluta om WebSocket-uppladdning till mål-TV:n ska göras
        if self._guest_mode_enabled and not manual_trigger:
            if content_hash != self.tv_client.last_pushed_hash:
                self._pending_push = True
            return FrameArtSnapshot(
                image_bytes=image_bytes,
                rendered_at=rendered_at,
                content_hash=content_hash,
                status=STATUS_GUEST_MODE,
                target_host=host,
                resolution=resolution,
                theme=theme,
                matte=matte,
                nameday_today=nameday_today,
                last_pushed_at=self._last_pushed_at,
                active_content_id=self.tv_client.active_content_id,
                event_count=total_event_count,
                pending_push=self._pending_push,
                art_mode_active=self._art_mode_active,
                last_error=None,
            )

        if not self._auto_sync_enabled and not manual_trigger:
            if content_hash != self.tv_client.last_pushed_hash:
                self._pending_push = True
            return FrameArtSnapshot(
                image_bytes=image_bytes,
                rendered_at=rendered_at,
                content_hash=content_hash,
                status=STATUS_PAUSED,
                target_host=host,
                resolution=resolution,
                theme=theme,
                matte=matte,
                nameday_today=nameday_today,
                last_pushed_at=self._last_pushed_at,
                active_content_id=self.tv_client.active_content_id,
                event_count=total_event_count,
                pending_push=self._pending_push,
                art_mode_active=self._art_mode_active,
                last_error=self._last_error,
            )

        if (
            not force_upload
            and not force_art_mode
            and not self._pending_push
            and content_hash == self.tv_client.last_pushed_hash
        ):
            if startup_sync and self.tv_client.active_content_id:
                select_result = await self.tv_client.async_select_existing_image(
                    tv_media_player_entity=(
                        str(tv_media_player) if tv_media_player else None
                    ),
                    force_art_mode=False,
                )
                self._pending_push = select_result.pending_push
                self._art_mode_active = select_result.art_mode_active
                self._last_error = select_result.error_reason
                if select_result.status == STATUS_SYNCED:
                    self._last_pushed_at = now_local
                return FrameArtSnapshot(
                    image_bytes=image_bytes,
                    rendered_at=rendered_at,
                    content_hash=content_hash,
                    status=select_result.status,
                    target_host=host,
                    resolution=resolution,
                    theme=theme,
                    matte=matte,
                    nameday_today=nameday_today,
                    last_pushed_at=self._last_pushed_at,
                    active_content_id=select_result.content_id,
                    event_count=total_event_count,
                    pending_push=self._pending_push,
                    art_mode_active=self._art_mode_active,
                    last_error=self._last_error,
                )
            return FrameArtSnapshot(
                image_bytes=image_bytes,
                rendered_at=rendered_at,
                content_hash=content_hash,
                status=STATUS_SYNCED,
                target_host=host,
                resolution=resolution,
                theme=theme,
                matte=matte,
                nameday_today=nameday_today,
                last_pushed_at=self._last_pushed_at,
                active_content_id=self.tv_client.active_content_id,
                event_count=total_event_count,
                pending_push=False,
                art_mode_active=self._art_mode_active,
                last_error=None,
            )

        push_result = await self.tv_client.async_push_image(
            image_bytes,
            content_hash,
            matte=matte,
            tv_media_player_entity=str(tv_media_player) if tv_media_player else None,
            force_art_mode=force_art_mode,
        )
        self._pending_push = push_result.pending_push
        self._art_mode_active = push_result.art_mode_active
        self._last_error = push_result.error_reason
        if push_result.status == STATUS_SYNCED:
            self._last_pushed_at = now_local

        return FrameArtSnapshot(
            image_bytes=image_bytes,
            rendered_at=rendered_at,
            content_hash=content_hash,
            status=push_result.status,
            target_host=host,
            resolution=resolution,
            theme=theme,
            matte=matte,
            nameday_today=nameday_today,
            last_pushed_at=self._last_pushed_at,
            active_content_id=push_result.content_id,
            event_count=total_event_count,
            pending_push=self._pending_push,
            art_mode_active=self._art_mode_active,
            last_error=self._last_error,
        )

    @callback
    def async_setup_listeners(self) -> None:
        """Registrerar midnattsuppdatering (00:00:05) samt debouncade tillståndslyssnare."""
        self.async_shutdown_listeners()

        if not self._ha_started:
            self._unsub_listeners.append(
                async_at_started(self.hass, self._handle_ha_started)
            )

        self._unsub_listeners.append(
            async_track_time_change(
                self.hass,
                self._handle_midnight_tick,
                hour=0,
                minute=0,
                second=5,
            )
        )
        # Automatisk återgång från Gästläge kl. 06:00 på morgonen
        self._unsub_listeners.append(
            async_track_time_change(
                self.hass,
                self._handle_guest_mode_morning_reset,
                hour=6,
                minute=0,
                second=0,
            )
        )

        watched_entities: list[str] = []
        for cal_id in get_effective_option(self.entry, CONF_CALENDARS, []) or []:
            if isinstance(cal_id, str) and cal_id not in watched_entities:
                watched_entities.append(cal_id)

        shared_opt = get_effective_option(self.entry, CONF_SHARED_CALENDAR)
        if (
            isinstance(shared_opt, str)
            and shared_opt.strip().startswith("calendar.")
            and shared_opt.strip() not in watched_entities
        ):
            watched_entities.append(shared_opt.strip())

        nd_opt = get_effective_option(self.entry, CONF_NAMEDAY_ENTITY)
        if (
            isinstance(nd_opt, str)
            and nd_opt.strip().startswith("calendar.")
            and nd_opt.strip() not in watched_entities
        ):
            watched_entities.append(nd_opt.strip())

        for opt_key in (
            CONF_OUTDOOR_TEMP_ENTITY,
            CONF_INDOOR_TEMP_ENTITY,
            CONF_HOUSE_POWER_ENTITY,
            CONF_SPOT_PRICE_ENTITY,
            CONF_SPOT_PRICE_CHART_ENTITY,
            CONF_ENERGY_TODAY_ENTITY,
            CONF_COST_TODAY_ENTITY,
            CONF_ENERGY_MONTH_ENTITY,
            CONF_WEATHER_ENTITY,
        ):
            ent_id = get_effective_option(self.entry, opt_key)
            if isinstance(ent_id, str) and ent_id and ent_id not in watched_entities:
                watched_entities.append(ent_id)

        if watched_entities:
            self._unsub_listeners.append(
                async_track_state_change_event(
                    self.hass,
                    watched_entities,
                    self._handle_watched_state_change,
                )
            )

        mp_entity = get_effective_option(self.entry, CONF_TV_MEDIA_PLAYER)
        if isinstance(mp_entity, str) and mp_entity.strip():
            self._unsub_listeners.append(
                async_track_state_change_event(
                    self.hass,
                    [mp_entity.strip()],
                    self._handle_tv_media_player_change,
                )
            )

    @callback
    def _handle_ha_started(self, _hass: HomeAssistant) -> None:
        """Kör omedelbar uppstartssynk när Home Assistant är helt startat."""
        self._ha_started = True
        if self._cancel_debounce is not None:
            self._cancel_debounce()
            self._cancel_debounce = None
        self._next_startup_sync = True
        self.hass.async_create_task(self.async_refresh())

    @callback
    def _schedule_event_transition(self, next_transition: datetime | None) -> None:
        """Schemalägger exakt uppdatering när en tidsatt händelse idag börjar eller slutar."""
        if self._cancel_event_transition is not None:
            self._cancel_event_transition()
            self._cancel_event_transition = None
        if next_transition is None:
            return
        trigger_at = next_transition + timedelta(seconds=2)
        self._cancel_event_transition = async_track_point_in_time(
            self.hass,
            self._handle_event_transition_tick,
            trigger_at,
        )

    @callback
    def _handle_event_transition_tick(self, _now: datetime) -> None:
        """Triggar uppdatering när en händelse i IDAG-kolumnen växlar tidsstatus."""
        self._cancel_event_transition = None
        self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _handle_guest_mode_morning_reset(self, _now: datetime) -> None:
        """Stänger automatiskt av Gästläge kl. 06:00 så morgonens kalender visas igen."""
        if self._guest_mode_enabled:
            self.hass.async_create_task(self.async_set_guest_mode(False))

    @callback
    def _handle_midnight_tick(self, _now: datetime) -> None:
        """Triggar omedelbar kalenderuppdatering vid dygnsskifte kl. 00:00:05."""
        self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _handle_watched_state_change(
        self,
        _event: Event[EventStateChangedData],
    ) -> None:
        """Debouncar tillståndsändringar i sensorer och kalendrar med 45 sekunder."""
        # Ignorera tillståndsändringar under uppstart innan HA är helt startat
        if not self._ha_started:
            return
        if self._cancel_debounce is not None:
            self._cancel_debounce()
            self._cancel_debounce = None

        @callback
        def _fire_debounced(_now: datetime) -> None:
            """Kör den uppskjutna uppdateringen när 45 sekunder passerat utan nya ändringar."""
            self._cancel_debounce = None
            self.hass.async_create_task(self.async_request_refresh())

        self._cancel_debounce = async_call_later(
            self.hass,
            STATE_CHANGE_DEBOUNCE_SECONDS,
            _fire_debounced,
        )

    @callback
    def _handle_tv_media_player_change(
        self,
        event: Event[EventStateChangedData],
    ) -> None:
        """Synkar väntande bild automatiskt när TV:n vaknar från avstängt läge."""
        if not self._pending_push or not self._auto_sync_enabled:
            return
        old_state = event.data.get("old_state")
        new_state = event.data.get("new_state")
        if new_state is None or new_state.state in (
            STATE_OFF,
            STATE_UNAVAILABLE,
            STATE_UNKNOWN,
        ):
            return
        if old_state is not None and old_state.state not in (
            STATE_OFF,
            STATE_UNAVAILABLE,
            STATE_UNKNOWN,
        ):
            return

        if self._cancel_wake_sync is not None:
            self._cancel_wake_sync()
            self._cancel_wake_sync = None
        if self._cancel_event_transition is not None:
            self._cancel_event_transition()
            self._cancel_event_transition = None

        @callback
        def _fire_wake_sync(_now: datetime) -> None:
            """Skickar väntande bild efter en kort uppvakningsfördröjning."""
            self._cancel_wake_sync = None
            self.hass.async_create_task(self.async_request_refresh())

        self._cancel_wake_sync = async_call_later(
            self.hass,
            _TV_WAKE_SYNC_DELAY_SECONDS,
            _fire_wake_sync,
        )

    @callback
    def async_shutdown_listeners(self) -> None:
        """Avregistrerar alla händelselyssnare och avbryter väntande timers utan läckor."""
        while self._unsub_listeners:
            unsub = self._unsub_listeners.pop()
            unsub()
        if self._cancel_debounce is not None:
            self._cancel_debounce()
            self._cancel_debounce = None
        if self._cancel_wake_sync is not None:
            self._cancel_wake_sync()
            self._cancel_wake_sync = None
        if self._cancel_event_transition is not None:
            self._cancel_event_transition()
            self._cancel_event_transition = None

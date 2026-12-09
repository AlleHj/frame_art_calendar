# Version: 2026-12-09 - Grundkonstanter, upplösningsprofiler, skandinavisk färgpalett och 100 % svenska språktabeller
"""Konstanter, konfigurationsnycklar och trådsäkra språkhjälpare för Väggkalender."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final[str] = "frame_art_calendar"
INTEGRATION_TITLE: Final[str] = "Väggkalender"
INTEGRATION_VERSION: Final[str] = "0.1.0"

PLATFORMS: Final[tuple[Platform, ...]] = (
    Platform.BUTTON,
    Platform.IMAGE,
    Platform.SENSOR,
    Platform.SWITCH,
)

# Lagringskonstanter för .storage/
STORAGE_VERSION: Final[int] = 1
STORAGE_KEY_PREFIX: Final[str] = "frame_art_calendar"

# Tjänstenamn och fält
SERVICE_REFRESH: Final[str] = "refresh"
ATTR_ENTRY_ID: Final[str] = "entry_id"
ATTR_FORCE: Final[str] = "force"
ATTR_FORCE_ART_MODE: Final[str] = "force_art_mode"

# Konfigurationsnycklar (ConfigFlow & OptionsFlow)
CONF_NAME: Final[str] = "name"
CONF_HOST: Final[str] = "host"
CONF_PORT: Final[str] = "port"
CONF_RESOLUTION: Final[str] = "resolution"
CONF_MAC_ADDRESS: Final[str] = "mac_address"
CONF_TV_MEDIA_PLAYER: Final[str] = "tv_media_player_entity"
CONF_MATTE: Final[str] = "matte"

CONF_CALENDARS: Final[str] = "calendars"
CONF_CALENDAR_CONFIGS: Final[str] = "calendar_configs"
CONF_CAL_LABEL: Final[str] = "label"
CONF_CAL_COLOR: Final[str] = "color"
CONF_CAL_SHOW_IN_LEGEND: Final[str] = "show_in_legend"

CONF_NAMEDAY_ENTITY: Final[str] = "nameday_entity"
CONF_OUTDOOR_TEMP_ENTITY: Final[str] = "outdoor_temp_entity"
CONF_OUTDOOR_TEMP_LABEL: Final[str] = "outdoor_temp_label"
CONF_INDOOR_TEMP_ENTITY: Final[str] = "indoor_temp_entity"
CONF_INDOOR_TEMP_LABEL: Final[str] = "indoor_temp_label"
CONF_HOUSE_POWER_ENTITY: Final[str] = "house_power_entity"
CONF_HOUSE_POWER_LABEL: Final[str] = "house_power_label"
CONF_SPOT_PRICE_ENTITY: Final[str] = "spot_price_entity"
CONF_SPOT_PRICE_LABEL: Final[str] = "spot_price_label"
CONF_ENERGY_TODAY_ENTITY: Final[str] = "energy_today_entity"
CONF_ENERGY_TODAY_LABEL: Final[str] = "energy_today_label"
CONF_COST_TODAY_ENTITY: Final[str] = "cost_today_entity"
CONF_COST_TODAY_LABEL: Final[str] = "cost_today_label"
CONF_ENERGY_MONTH_ENTITY: Final[str] = "energy_month_entity"
CONF_ENERGY_MONTH_LABEL: Final[str] = "energy_month_label"
CONF_WEATHER_ENTITY: Final[str] = "weather_entity"

CONF_THEME: Final[str] = "theme"
CONF_FONT_SCALE: Final[str] = "font_scale"
CONF_REFRESH_INTERVAL: Final[str] = "refresh_interval_minutes"
CONF_SHOW_WEEK_NUMBERS: Final[str] = "show_week_numbers"
CONF_MAX_EVENTS_PER_DAY: Final[str] = "max_events_per_day"
CONF_SEASONAL_SANTA: Final[str] = "seasonal_santa"

# Säsongslägen för smygande skandinavisk hustomte
SANTA_MODE_DECEMBER: Final[str] = "december"
SANTA_MODE_ALWAYS: Final[str] = "always"
SANTA_MODE_OFF: Final[str] = "off"

SANTA_MODE_OPTIONS: Final[tuple[str, ...]] = (
    SANTA_MODE_DECEMBER,
    SANTA_MODE_ALWAYS,
    SANTA_MODE_OFF,
)

# Standardvärden
DEFAULT_PORT: Final[int] = 8002
DEFAULT_RESOLUTION: Final[str] = "1920x1080"
DEFAULT_MATTE: Final[str] = "none"
DEFAULT_THEME: Final[str] = "nordic_linen"
DEFAULT_FONT_SCALE: Final[str] = "normal"
DEFAULT_REFRESH_INTERVAL: Final[int] = 15
DEFAULT_SHOW_WEEK_NUMBERS: Final[bool] = True
DEFAULT_MAX_EVENTS_PER_DAY: Final[int] = 8
DEFAULT_SEASONAL_SANTA: Final[str] = SANTA_MODE_DECEMBER
DEFAULT_OUTDOOR_LABEL: Final[str] = "Ute"
DEFAULT_INDOOR_LABEL: Final[str] = "Inne"
DEFAULT_HOUSE_POWER_LABEL: Final[str] = "Effekt"
DEFAULT_SPOT_PRICE_LABEL: Final[str] = "Elpris"
DEFAULT_ENERGY_TODAY_LABEL: Final[str] = "Köpt el idag"
DEFAULT_COST_TODAY_LABEL: Final[str] = "Kostnad idag"
DEFAULT_ENERGY_MONTH_LABEL: Final[str] = "Köpt denna månad"

# Tidsgränser för nätverk, parning och debounce
TV_NETWORK_TIMEOUT_SECONDS: Final[int] = 20
TV_ART_OPEN_TIMEOUT_SECONDS: Final[int] = 7
TV_PAIRING_TIMEOUT_SECONDS: Final[int] = 60
STATE_CHANGE_DEBOUNCE_SECONDS: Final[int] = 45

# Upplösningsprofiler (baslayout 1920x1080 skalas med scale_factor)
RESOLUTION_FHD: Final[str] = "1920x1080"
RESOLUTION_4K: Final[str] = "3840x2160"

RESOLUTION_PROFILES: Final[dict[str, tuple[int, int, float]]] = {
    RESOLUTION_FHD: (1920, 1080, 1.0),
    RESOLUTION_4K: (3840, 2160, 2.0),
}

# Valbara digitala passepartouter på Samsung The Frame
MATTE_OPTIONS: Final[tuple[str, ...]] = (
    "none",
    "modern_warm",
    "modern_apricot",
    "modern_polar",
    "flexible_warm",
    "flexible_polar",
    "shadowbox_warm",
    "shadowbox_polar",
)

# Färgteman
THEME_NORDIC_LINEN: Final[str] = "nordic_linen"
THEME_GALLERY_WHITE: Final[str] = "gallery_white"
THEME_WARM_SAND: Final[str] = "warm_sand"
THEME_CHARCOAL_CANVAS: Final[str] = "charcoal_canvas"

THEME_OPTIONS: Final[tuple[str, ...]] = (
    THEME_NORDIC_LINEN,
    THEME_GALLERY_WHITE,
    THEME_WARM_SAND,
    THEME_CHARCOAL_CANVAS,
)

# Typografiska skalor
FONT_SCALE_COMPACT: Final[str] = "compact"
FONT_SCALE_NORMAL: Final[str] = "normal"
FONT_SCALE_LARGE: Final[str] = "large"

FONT_SCALE_FACTORS: Final[dict[str, float]] = {
    FONT_SCALE_COMPACT: 0.9,
    FONT_SCALE_NORMAL: 1.0,
    FONT_SCALE_LARGE: 1.15,
}

# Kuraterad skandinavisk konstpalett för familjekalendrar
SCANDINAVIAN_PALETTE: Final[tuple[str, ...]] = (
    "#C86D51",  # Terrakotta / Rost
    "#5F8575",  # Salviagrön
    "#4A7499",  # Dimblå / Fjord
    "#C9963B",  # Ockra / Varm Senap
    "#8C5E7A",  # Plommon / Malva
    "#3D635B",  # Skiffer / Tall
    "#C97A7E",  # Korall / Puderrosa
    "#B84A39",  # Helgdagar / Röda dagar
)

# Diagnostikstatusvärden för statussensorn
STATUS_SYNCED: Final[str] = "synced"
STATUS_TV_WATCHING_SKIPPED: Final[str] = "tv_watching_skipped"
STATUS_TV_OFFLINE: Final[str] = "tv_offline"
STATUS_PAUSED: Final[str] = "paused"
STATUS_ERROR: Final[str] = "error"

STATUS_OPTIONS: Final[list[str]] = [
    STATUS_SYNCED,
    STATUS_TV_WATCHING_SKIPPED,
    STATUS_TV_OFFLINE,
    STATUS_PAUSED,
    STATUS_ERROR,
]

# Trådsäkra svenska datum- och språktabeller (ersätter OS-nivåns locale.setlocale)
WEEKDAYS_SV: Final[tuple[str, ...]] = (
    "Måndag",
    "Tisdag",
    "Onsdag",
    "Torsdag",
    "Fredag",
    "Lördag",
    "Söndag",
)

MONTHS_SV: Final[tuple[str, ...]] = (
    "januari",
    "februari",
    "mars",
    "april",
    "maj",
    "juni",
    "juli",
    "augusti",
    "september",
    "oktober",
    "november",
    "december",
)

MONTHS_SHORT_SV: Final[tuple[str, ...]] = (
    "jan",
    "feb",
    "mar",
    "apr",
    "maj",
    "jun",
    "jul",
    "aug",
    "sep",
    "okt",
    "nov",
    "dec",
)


def normalize_language(language: str | None = None) -> str:
    """Returnerar alltid 'sv' så att väggkalendern alltid visas på svenska oavsett serverspråk."""
    del language
    return "sv"


def format_header_date(target_date: date, language: str = "sv") -> str:
    """Formaterar huvudrubrikens datum på svenska (t.ex. 'Onsdag 9 december')."""
    del language
    weekday_idx = target_date.weekday()
    month_idx = target_date.month - 1
    return f"{WEEKDAYS_SV[weekday_idx]} {target_date.day} {MONTHS_SV[month_idx]}"


def format_column_day_label(
    day_offset: int, target_date: date, language: str = "sv"
) -> str:
    """Formaterar kolumnhuvudets övre versalrad på svenska (t.ex. 'IDAG · ONSDAG')."""
    del language
    weekday = WEEKDAYS_SV[target_date.weekday()].upper()
    if day_offset == 0:
        return f"IDAG · {weekday}"
    if day_offset == 1:
        return f"IMORGON · {weekday}"
    return weekday


def format_short_month(target_date: date, language: str = "sv") -> str:
    """Returnerar kort svenskt månadsnamn för månadsskiften i kolumnhuvud (t.ex. 'jan')."""
    del language
    return MONTHS_SHORT_SV[target_date.month - 1]


def format_week_badge(target_date: date, language: str = "sv") -> str:
    """Returnerar svensk ISO-veckotext i versaler (t.ex. 'VECKA 50')."""
    del language
    week_num = target_date.isocalendar().week
    return f"VECKA {week_num}"


def format_nameday_subtitle(names: str, language: str = "sv") -> str:
    """Formaterar sidhuvudets svenska namnsdagsrad."""
    del language
    return f"Dagens namnsdag: {names}"


def format_more_events(hidden_count: int, language: str = "sv") -> str:
    """Formaterar svensk overflow-indikator i botten av en dagskolumn."""
    del language
    noun = "händelse" if hidden_count == 1 else "händelser"
    return f"+{hidden_count} {noun} till"


def format_updated_footer(rendered_at: datetime, language: str = "sv") -> str:
    """Formaterar den diskreta svenska tidsstämpeln i sidfoten (t.ex. 'Uppdaterad 15:20')."""
    del language
    return f"Uppdaterad {rendered_at.strftime('%H:%M')}"


_SWEDISH_ALPHABET_ORDER: Final[dict[str, int]] = {
    ch: idx for idx, ch in enumerate("0123456789abcdefghijklmnopqrstuvwxyzåäö")
}


def swedish_sort_key(text: str) -> tuple[int, ...]:
    """Genererar en trådsäker sorteringsnyckel för svensk bokstavsordning (A–Z, Å, Ä, Ö)."""
    lowered = text.strip().lower()
    return tuple(_SWEDISH_ALPHABET_ORDER.get(ch, 100 + ord(ch)) for ch in lowered)


def format_cell_overflow(hidden_count: int, language: str = "sv") -> str:
    """Formaterar kompakt svensk overflow-text i en personruta (t.ex. '+2 till')."""
    del language
    return f"+{hidden_count} till"


def format_week_event_count(count: int, language: str = "sv") -> str:
    """Formaterar antal veckoaktiviteter på svenska på personens namnkort till vänster."""
    del language
    noun = "händelse" if count == 1 else "händelser"
    return f"{count} {noun} i veckan"


def slugify_host(host: str) -> str:
    """Konverterar en IP-adress eller ett värdnamn till ett filnamnssäkert slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", host.strip().lower()).strip("_")
    return cleaned or "tv"


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Konverterar en hex-färgkod ('#C86D51') till en (R, G, B)-tupel."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6:
        return (200, 109, 81)
    try:
        return (
            int(cleaned[0:2], 16),
            int(cleaned[2:4], 16),
            int(cleaned[4:6], 16),
        )
    except ValueError:
        return (200, 109, 81)


def rgb_to_hex(rgb: tuple[int, int, int] | list[int]) -> str:
    """Konverterar en [R, G, B]-sekvens till versal hex-sträng ('#RRGGBB')."""
    if len(rgb) != 3:
        return SCANDINAVIAN_PALETTE[0]
    r, g, b = (max(0, min(255, int(channel))) for channel in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"

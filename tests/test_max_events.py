# Version: 2026-12-11 - Enhetstester för max antal händelser per dag per kalender och viktad radhöjd
"""Enhetstester för punkt 18: max händelser per kalender, viktad radhöjd och hash."""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CAL_MAX_EVENTS_MAX,
    CAL_MAX_EVENTS_MIN,
    CONF_CAL_COLOR,
    CONF_CAL_LABEL,
    CONF_CAL_MAX_EVENTS,
    CONF_CAL_SHOW_IN_LEGEND,
    CONF_CALENDAR_CONFIGS,
    CONF_CALENDARS,
    CONF_HOST,
    CONF_MAX_EVENTS_PER_DAY,
    CONF_NAME,
    CONF_PORT,
    CONF_RESOLUTION,
    DEFAULT_CAL_MAX_EVENTS,
    DEFAULT_SHARED_MAX_EVENTS,
    DOMAIN,
    RESOLUTION_FHD,
    SCANDINAVIAN_PALETTE,
    normalize_max_events,
)
from custom_components.frame_art_calendar.renderer import (
    CalendarRenderPayload,
    RenderDayColumn,
    RenderEvent,
    RenderPersonRow,
    _compute_weighted_row_heights,
    _normalize_and_sort_person_rows,
    _person_row_weight,
    render_calendar_image,
)
from tests.test_coordinator import _register_mock_calendar_service
from tests.test_tv_client import FakeArtClient

# ---------------------------------------------------------------------------
# normalize_max_events
# ---------------------------------------------------------------------------


def test_max_events_constants() -> None:
    """Verifierar standardvärden och tillåtet intervall enligt punkt 18."""
    assert DEFAULT_CAL_MAX_EVENTS == 2
    assert DEFAULT_SHARED_MAX_EVENTS == 4
    assert CAL_MAX_EVENTS_MIN == 1
    assert CAL_MAX_EVENTS_MAX == 8


@pytest.mark.parametrize(
    ("value", "default", "expected"),
    [
        (None, 2, 2),
        (None, 4, 4),
        (True, 3, 3),  # bool ska aldrig tolkas som 1/0
        (False, 3, 3),
        (5, 2, 5),
        (5.9, 2, 5),  # flyttal avrundas nedåt (NumberSelector ger float)
        ("6", 2, 6),
        (" 7.0 ", 2, 7),
        ("abc", 2, 2),
        ("", 3, 3),
        (float("nan"), 2, 2),
        (float("inf"), 2, 2),
        ([1, 2], 2, 2),
        (0, 2, 1),  # klampas uppåt till minimum
        (-4, 2, 1),
        (9, 2, 8),  # klampas nedåt till maximum
        (1000, 2, 8),
        ("99", 2, 8),
    ],
)
def test_normalize_max_events(value: object, default: int, expected: int) -> None:
    """Verifierar defensiv tolkning och klampning av max antal händelser per dag."""
    assert normalize_max_events(value, default) == expected


def test_normalize_max_events_clamps_default() -> None:
    """Verifierar att även ett ogiltigt standardvärde klampas till intervallet 1–8."""
    assert normalize_max_events(None, 50) == CAL_MAX_EVENTS_MAX
    assert normalize_max_events("x", 0) == CAL_MAX_EVENTS_MIN
    # Standardargumentet ska vara personkalendrarnas standard (2)
    assert normalize_max_events(None) == DEFAULT_CAL_MAX_EVENTS


# ---------------------------------------------------------------------------
# _compute_weighted_row_heights
# ---------------------------------------------------------------------------


def test_weighted_heights_proportional() -> None:
    """Verifierar att höjden fördelas exakt proportionellt mot vikterna."""
    assert _compute_weighted_row_heights([1, 2, 4], 700, 0) == [100, 200, 400]
    assert _compute_weighted_row_heights([2, 2], 301, 0) in ([151, 150], [150, 151])


def test_weighted_heights_minimum_height_locks_small_rows() -> None:
    """Verifierar att rader under minimihöjden låses och resten fördelas om."""
    heights = _compute_weighted_row_heights([1, 8], 900, 200)
    assert heights == [200, 700]

    heights = _compute_weighted_row_heights([1, 1, 8, 8], 1000, 150)
    assert heights[0] == heights[1] == 150
    assert heights[2] + heights[3] == 700
    assert abs(heights[2] - heights[3]) <= 1


def test_weighted_heights_min_lowered_when_not_fitting() -> None:
    """Verifierar att minimihöjden sänks automatiskt när den inte får plats."""
    heights = _compute_weighted_row_heights([1, 1, 1], 100, 56)
    assert sum(heights) == 100
    assert min(heights) >= 33


def test_weighted_heights_edge_cases() -> None:
    """Verifierar kantfall: tom lista, en rad, negativ höjd och ogiltiga vikter."""
    assert _compute_weighted_row_heights([], 500, 56) == []
    assert _compute_weighted_row_heights([5], 300, 56) == [300]
    assert _compute_weighted_row_heights([1, 3], -40, 56) == [0, 0]
    assert _compute_weighted_row_heights([1, 3], 0, 56) == [0, 0]
    # Vikter < 1 behandlas som 1
    assert _compute_weighted_row_heights([0, -3], 100, 0) == [50, 50]


@pytest.mark.parametrize("available_h", [0, 1, 7, 99, 517, 803, 1999])
@pytest.mark.parametrize("min_row_h", [0, 10, 56, 224, 1000])
@pytest.mark.parametrize(
    "weights",
    [[1], [1, 2], [1, 3, 3, 2, 1], [8, 8, 8, 8, 8, 8], [1, 1, 1, 1, 1, 1, 8], [2, 7]],
)
def test_weighted_heights_never_exceed_available(
    weights: list[int], available_h: int, min_row_h: int
) -> None:
    """Verifierar att summan exakt matchar och aldrig överskrider tillgänglig höjd."""
    heights = _compute_weighted_row_heights(weights, available_h, min_row_h)
    assert len(heights) == len(weights)
    assert sum(heights) == available_h
    assert all(h >= 0 for h in heights)
    # Varje rad får minst den (eventuellt sänkta) minimihöjden
    floor_h = min(min_row_h, available_h // len(weights))
    assert all(h >= floor_h for h in heights)
    # Rad med högre vikt får aldrig mindre höjd än en rad med lägre vikt (±1 px avrundning)
    for i, wi in enumerate(weights):
        for j, wj in enumerate(weights):
            if wi > wj:
                assert heights[i] >= heights[j] - 1


# ---------------------------------------------------------------------------
# _person_row_weight och normalisering av personrader
# ---------------------------------------------------------------------------

_TODAY = date(2026, 12, 14)


def _event(summary: str, hour: int, color: str) -> RenderEvent:
    """Skapar en tidsatt testhändelse en viss timme idag."""
    start = datetime(2026, 12, 14, hour, 0)
    return RenderEvent(
        summary=summary,
        start=start,
        end=start + timedelta(hours=1),
        all_day=False,
        accent_colors=(color,),
        calendar_labels=(summary,),
    )


def _row(label: str, max_events: int, events_today: int, color: str) -> RenderPersonRow:
    """Skapar en personrad med ett visst antal händelser den första dagen."""
    events = tuple(_event(f"{label} {i}", 8 + i, color) for i in range(events_today))
    cells = tuple(
        RenderDayColumn(
            target_date=_TODAY + timedelta(days=offset),
            timed_events=events if offset == 0 else (),
        )
        for offset in range(7)
    )
    return RenderPersonRow(
        label=label, color=color, day_cells=cells, max_events=max_events
    )


def test_person_row_weight() -> None:
    """Verifierar att vikten växer automatiskt med faktiskt behov och aldrig är under 1."""
    color = SCANDINAVIAN_PALETTE[0]
    assert _person_row_weight(_row("Tom", 4, 0, color)) == 1
    assert _person_row_weight(_row("Två", 3, 2, color)) == 2
    assert _person_row_weight(_row("Många", 2, 6, color)) == 6
    assert _person_row_weight(_row("Full", 8, 8, color)) == 8
    assert _person_row_weight(RenderPersonRow(label="X", color=color)) == 1
    # Heldagshändelser räknas också in i behovet
    all_day = RenderEvent(
        summary="Heldag",
        start=_TODAY,
        end=_TODAY + timedelta(days=1),
        all_day=True,
        accent_colors=(color,),
    )
    mixed = RenderPersonRow(
        label="Mix",
        color=color,
        max_events=5,
        day_cells=(
            RenderDayColumn(
                target_date=_TODAY,
                all_day_events=(all_day,),
                timed_events=(_event("a", 9, color),),
            ),
        ),
    )
    assert _person_row_weight(mixed) == 2


def test_default_row_max_events_and_normalization_clamps() -> None:
    """Verifierar standardvärde 2 i RenderPersonRow och klampning vid normalisering."""
    color = SCANDINAVIAN_PALETTE[1]
    assert RenderPersonRow(label="A", color=color).max_events == DEFAULT_CAL_MAX_EVENTS
    rows = _normalize_and_sort_person_rows(
        _TODAY,
        [
            RenderPersonRow(label="Bertil", color=color, max_events=99),
            RenderPersonRow(label="Anna", color=color, max_events=0),
            RenderPersonRow(label="Cecilia", color=color, max_events=5),
        ],
        (),
        (),
    )
    assert [(r.label, r.max_events) for r in rows] == [
        ("Anna", 1),
        ("Bertil", 8),
        ("Cecilia", 5),
    ]
    assert all(len(r.day_cells) == 7 for r in rows)


def test_render_with_mixed_max_events_per_row() -> None:
    """Verifierar rendering med olika max per rad, overflow och många rader."""
    rows = (
        _row("Vincent", 1, 6, SCANDINAVIAN_PALETTE[0]),
        _row("Lina", 3, 3, SCANDINAVIAN_PALETTE[1]),
        _row("Alexander", 8, 8, SCANDINAVIAN_PALETTE[2]),
        _row("Vera", 2, 0, SCANDINAVIAN_PALETTE[3]),
        _row("Allea", 1, 1, SCANDINAVIAN_PALETTE[4]),
        _row("Elvira", 4, 5, SCANDINAVIAN_PALETTE[5]),
    )
    payload = CalendarRenderPayload(
        today=_TODAY,
        rendered_at=datetime(2026, 12, 14, 7, 30),
        days=tuple(
            RenderDayColumn(target_date=_TODAY + timedelta(days=i)) for i in range(7)
        ),
        person_rows=rows,
        resolution=RESOLUTION_FHD,
    )
    image_bytes = render_calendar_image(payload)
    with Image.open(io.BytesIO(image_bytes)) as img:
        assert img.format == "JPEG"
        assert img.size == (1920, 1080)


# ---------------------------------------------------------------------------
# Koordinator: max_events per kalender ingår i innehållshashen
# ---------------------------------------------------------------------------


async def test_coordinator_hash_changes_with_calendar_max_events(
    hass: HomeAssistant,
) -> None:
    """Verifierar att hashen ändras när en kalenders max ändras men inte av legacy-nyckeln."""
    now = dt_util.now()
    start = dt_util.start_of_local_day(now) + timedelta(hours=17)
    hass.states.async_set("calendar.alexander", STATE_OFF)
    _register_mock_calendar_service(
        hass,
        {
            "calendar.alexander": [
                {
                    "summary": f"Aktivitet {i}",
                    "start": (start + timedelta(minutes=10 * i)).isoformat(),
                    "end": (start + timedelta(minutes=10 * i + 5)).isoformat(),
                }
                for i in range(4)
            ]
        },
    )

    def _cal_configs(max_events: Any) -> dict[str, Any]:
        """Bygger calendar_configs för Alexander med angivet max-värde."""
        cfg: dict[str, Any] = {
            CONF_CAL_LABEL: "Alexander",
            CONF_CAL_COLOR: "#C86D51",
            CONF_CAL_SHOW_IN_LEGEND: True,
        }
        if max_events is not None:
            cfg[CONF_CAL_MAX_EVENTS] = max_events
        return {"calendar.alexander": cfg}

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="192_168_1_124",
        title="Väggkalender Köket",
        data={
            CONF_NAME: "Väggkalender Köket",
            CONF_HOST: "192.168.1.124",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={
            CONF_CALENDARS: ["calendar.alexander"],
            CONF_CALENDAR_CONFIGS: _cal_configs(None),
        },
    )
    entry.add_to_hass(hass)

    seq = 0

    def fake_factory(host: str, port: int, token: str | None) -> FakeArtClient:
        nonlocal seq
        seq += 1
        return FakeArtClient(host, port, token, upload_ids=[f"MY_MAX{seq:02d}"])

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=fake_factory,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = entry.runtime_data.coordinator
        hash_default = coordinator.data.content_hash

        # Explicit standardvärde 2 ger samma hash som saknat värde
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_CALENDARS: ["calendar.alexander"],
                CONF_CALENDAR_CONFIGS: _cal_configs(2),
            },
        )
        await hass.async_block_till_done()
        assert coordinator.data.content_hash == hash_default

        # Ändrat max för kalendern ändrar hashen
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_CALENDARS: ["calendar.alexander"],
                CONF_CALENDAR_CONFIGS: _cal_configs(4),
            },
        )
        await hass.async_block_till_done()
        hash_four = coordinator.data.content_hash
        assert hash_four != hash_default

        # Sträng "4" normaliseras till samma värde, och legacy-nyckeln ignoreras helt
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_CALENDARS: ["calendar.alexander"],
                CONF_CALENDAR_CONFIGS: _cal_configs("4"),
                CONF_MAX_EVENTS_PER_DAY: 15,
            },
        )
        await hass.async_block_till_done()
        assert coordinator.data.content_hash == hash_four

        assert await hass.config_entries.async_unload(entry.entry_id)

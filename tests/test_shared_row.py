# Version: 2026-12-11 - Enhetstester för punkt 17: Neutrala raden "Gemensam"
"""Enhetstester för OptionsFlow-steget shared, kategorisering, sammanslagning, lovfilter och rendering."""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_RESOLUTION,
    CONF_SHARED_CALENDAR,
    CONF_SHARED_HIDE_ON_HOLIDAYS,
    CONF_SHARED_LABEL,
    CONF_SHARED_MAX_EVENTS,
    DOMAIN,
    RESOLUTION_FHD,
    SHARED_CAT_HOMEWORK,
    SHARED_CAT_OTHER,
    SHARED_CAT_PACK,
    SHARED_CAT_SCHEMA,
)
from custom_components.frame_art_calendar.coordinator import (
    _build_shared_day_entries,
    _classify_shared_category,
    _parse_shared_name_and_text,
)
from custom_components.frame_art_calendar.renderer import (
    CalendarRenderPayload,
    RenderPersonRow,
    RenderSharedRow,
    SharedDayCell,
    SharedDayEntry,
    render_calendar_image,
)
from tests.test_tv_client import FakeArtClient


def test_parse_shared_name_category_merge_and_holiday_filter() -> None:
    """Verifierar Namn:-parsning, kategorisering, smart ihopslagning och lovfilter."""
    assert _parse_shared_name_and_text("Vera: Skola") == ("Vera", "Skola")
    assert _parse_shared_name_and_text("Matsäck till utflykten") == (
        None,
        "Matsäck till utflykten",
    )
    assert _classify_shared_category("Skola") == SHARED_CAT_SCHEMA
    assert _classify_shared_category("Glosor kap. 3") == SHARED_CAT_HOMEWORK
    assert _classify_shared_category("Matsäck till utflykten") == SHARED_CAT_PACK
    assert _classify_shared_category("Städa garaget") == SHARED_CAT_OTHER

    raw = [
        (
            "Vera: Skola",
            datetime(2026, 12, 11, 8, 10),
            datetime(2026, 12, 11, 14, 30),
            False,
        ),
        (
            "Olle: Skola",
            datetime(2026, 12, 11, 8, 10),
            datetime(2026, 12, 11, 14, 30),
            False,
        ),
        ("Vera: Glosor kap. 3", date(2026, 12, 11), date(2026, 12, 12), True),
        ("Matsäck till utflykten", date(2026, 12, 11), date(2026, 12, 12), True),
    ]

    entries, hidden = _build_shared_day_entries(
        raw, is_holiday_or_leave=False, hide_schema_on_holidays=True
    )
    assert hidden is False
    assert len(entries) == 3
    assert entries[0].category == SHARED_CAT_SCHEMA
    assert entries[0].names == ("Vera", "Olle")
    assert entries[0].time_label == "08:10–14:30"
    assert entries[1].category == SHARED_CAT_HOMEWORK
    assert entries[2].category == SHARED_CAT_PACK

    # På lovdag döljs SCHEMA men LÄXOR och TA MED behålls
    entries_hol, hidden_hol = _build_shared_day_entries(
        raw, is_holiday_or_leave=True, hide_schema_on_holidays=True
    )
    assert hidden_hol is True
    assert all(e.category != SHARED_CAT_SCHEMA for e in entries_hol)
    assert len(entries_hol) == 2


def test_renderer_draws_shared_row_at_bottom_with_double_hairline() -> None:
    """Verifierar att raden Gemensam renderas med underrubriker utan fel."""
    today = date(2026, 12, 11)
    shared = RenderSharedRow(
        label="Gemensam",
        max_events=4,
        day_cells=(
            SharedDayCell(
                target_date=today,
                entries=(
                    SharedDayEntry(
                        category=SHARED_CAT_SCHEMA,
                        names=("Vera", "Olle"),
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
                        text="Matsäck till utflykten",
                    ),
                    SharedDayEntry(
                        category=SHARED_CAT_OTHER,
                        names=(),
                        text="Biblioteksböcker",
                    ),
                ),
            ),
        ),
    )

    img_with = render_calendar_image(
        CalendarRenderPayload(
            today=today,
            rendered_at=datetime(2026, 12, 11, 8, 0),
            days=(),
            person_rows=(RenderPersonRow(label="Anna", color="#C86D51"),),
            shared_row=shared,
        )
    )
    img_without = render_calendar_image(
        CalendarRenderPayload(
            today=today,
            rendered_at=datetime(2026, 12, 11, 8, 0),
            days=(),
            person_rows=(RenderPersonRow(label="Anna", color="#C86D51"),),
            shared_row=None,
        )
    )
    assert img_with != img_without
    with Image.open(io.BytesIO(img_with)) as img:
        assert img.size == (1920, 1080)


async def test_options_flow_shared_and_coordinator_hash(hass: HomeAssistant) -> None:
    """Verifierar OptionsFlow-steget shared samt koordinatorhämtning och hash."""
    today = dt_util.start_of_local_day(dt_util.now()).date()
    hass.states.async_set("calendar.gemensam", STATE_OFF)

    events_data: list[dict[str, Any]] = [
        {
            "summary": "Vera: Skola",
            "start": datetime.combine(today, datetime.min.time())
            .replace(hour=8, minute=10)
            .isoformat(),
            "end": datetime.combine(today, datetime.min.time())
            .replace(hour=14, minute=30)
            .isoformat(),
        },
        {
            "summary": "Olle: Skola",
            "start": datetime.combine(today, datetime.min.time())
            .replace(hour=8, minute=10)
            .isoformat(),
            "end": datetime.combine(today, datetime.min.time())
            .replace(hour=14, minute=30)
            .isoformat(),
        },
    ]

    async def _handle_get_events(call: ServiceCall) -> dict[str, Any]:
        requested = call.data.get("entity_id", [])
        if isinstance(requested, str):
            requested = [requested]
        return {ent: {"events": list(events_data)} for ent in requested}

    hass.services.async_register(
        "calendar",
        "get_events",
        _handle_get_events,
        supports_response=SupportsResponse.ONLY,
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.117",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
    )
    entry.add_to_hass(hass)

    res = await hass.config_entries.options.async_init(entry.entry_id)
    assert res["type"] is FlowResultType.MENU
    res = await hass.config_entries.options.async_configure(
        res["flow_id"],
        {"next_step_id": "shared"},
    )
    assert res["type"] is FlowResultType.FORM
    assert res["step_id"] == "shared"

    res = await hass.config_entries.options.async_configure(
        res["flow_id"],
        {
            CONF_SHARED_CALENDAR: "calendar.gemensam",
            CONF_SHARED_LABEL: "Familjeschema",
            CONF_SHARED_MAX_EVENTS: 5,
            CONF_SHARED_HIDE_ON_HOLIDAYS: True,
        },
    )
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["data"][CONF_SHARED_CALENDAR] == "calendar.gemensam"
    assert res["data"][CONF_SHARED_LABEL] == "Familjeschema"
    assert res["data"][CONF_SHARED_MAX_EVENTS] == 5

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=lambda h, p, t: FakeArtClient(h, p, t, upload_ids=["MY_SH1"]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coord = entry.runtime_data.coordinator
        hash_normal = coord.data.content_hash

        # Lägg till en lovdag -> SCHEMA döljs på dagen och hashen ändras
        events_data.append(
            {
                "summary": "Studiedag",
                "start": today.isoformat(),
                "end": (today + timedelta(days=1)).isoformat(),
            }
        )
        await coord.async_refresh()
        assert coord.data.content_hash != hash_normal

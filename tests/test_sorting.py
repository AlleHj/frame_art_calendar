# Version: 2026-12-11 - Enhetstester för punkt 16: Valfri sorteringsordning för familjeraderna
"""Enhetstester för valfri sortering (A–Ö eller egen ordning) i OptionsFlow, koordinator och renderer."""

from __future__ import annotations

from datetime import date, datetime
from unittest.mock import patch

from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_CAL_COLOR,
    CONF_CAL_LABEL,
    CONF_CAL_MAX_EVENTS,
    CONF_CAL_SHOW_IN_LEGEND,
    CONF_CALENDARS,
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_RESOLUTION,
    CONF_SORT_CALENDARS_ALPHABETICALLY,
    DOMAIN,
    RESOLUTION_FHD,
)
from custom_components.frame_art_calendar.renderer import (
    CalendarRenderPayload,
    RenderPersonRow,
    _normalize_and_sort_person_rows,
    render_calendar_image,
)
from tests.test_tv_client import FakeArtClient


def test_normalize_person_rows_respects_sort_flag() -> None:
    """Verifierar att _normalize_and_sort_person_rows sorterar A–Ö eller behåller egen ordning."""
    today = date(2026, 12, 11)
    rows = [
        RenderPersonRow(label="Örjan", color="#C86D51"),
        RenderPersonRow(label="Anna", color="#5F8575"),
        RenderPersonRow(label="Åsa", color="#4A7499"),
        RenderPersonRow(label="Bertil", color="#C9963B"),
    ]

    sorted_rows = _normalize_and_sort_person_rows(
        today, rows, (), (), sort_alphabetically=True
    )
    assert [r.label for r in sorted_rows] == ["Anna", "Bertil", "Åsa", "Örjan"]

    custom_rows = _normalize_and_sort_person_rows(
        today, rows, (), (), sort_alphabetically=False
    )
    assert [r.label for r in custom_rows] == ["Örjan", "Anna", "Åsa", "Bertil"]

    # Renderar utan fel med sort_alphabetically=False
    payload = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 11, 10, 0),
        days=(),
        person_rows=tuple(rows),
        sort_alphabetically=False,
    )
    jpeg_bytes = render_calendar_image(payload)
    assert jpeg_bytes.startswith(b"\xff\xd8\xff")


async def test_options_flow_saves_sort_calendars_alphabetically(
    hass: HomeAssistant,
) -> None:
    """Verifierar att OptionsFlow sparar sort_calendars_alphabetically korrekt."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.160",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "calendars"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "calendars"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_CALENDARS: ["calendar.zoe", "calendar.anna"],
            CONF_SORT_CALENDARS_ALPHABETICALLY: False,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "calendar_detail"

    # Steg 1: Zoe
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_CAL_LABEL: "Zoe",
            CONF_CAL_COLOR: [200, 109, 81],
            CONF_CAL_SHOW_IN_LEGEND: True,
            CONF_CAL_MAX_EVENTS: 2,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "calendar_detail"

    # Steg 2: Anna
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_CAL_LABEL: "Anna",
            CONF_CAL_COLOR: [95, 133, 117],
            CONF_CAL_SHOW_IN_LEGEND: True,
            CONF_CAL_MAX_EVENTS: 2,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_SORT_CALENDARS_ALPHABETICALLY] is False
    assert result["data"][CONF_CALENDARS] == ["calendar.zoe", "calendar.anna"]


async def test_coordinator_hash_changes_when_sort_order_changes(
    hass: HomeAssistant,
) -> None:
    """Verifierar att koordinatorns innehållshash och radordning ändras när sortering växlas."""
    hass.states.async_set("calendar.zoe", STATE_OFF)
    hass.states.async_set("calendar.anna", STATE_OFF)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.161",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={
            CONF_CALENDARS: ["calendar.zoe", "calendar.anna"],
            CONF_SORT_CALENDARS_ALPHABETICALLY: True,
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=lambda h, p, t: FakeArtClient(h, p, t, upload_ids=["MY_F1"]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = entry.runtime_data.coordinator
        hash_alpha = coordinator.data.content_hash

        hass.config_entries.async_update_entry(
            entry,
            options={
                **entry.options,
                CONF_SORT_CALENDARS_ALPHABETICALLY: False,
            },
        )
        await hass.async_block_till_done()
        hash_custom = coordinator.data.content_hash
        assert hash_alpha != hash_custom

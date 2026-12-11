# Version: 2026-12-11 - Enhetstester för punkt 15: Valbar tidshorisont (5, 7 eller 14 dagar)
"""Enhetstester för normalize_window_days, OptionsFlow, koordinator-hash och rendering för 5/7/14 dagar."""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_RESOLUTION,
    CONF_WINDOW_DAYS,
    DEFAULT_WINDOW_DAYS,
    DOMAIN,
    RESOLUTION_4K,
    RESOLUTION_FHD,
    normalize_window_days,
)
from custom_components.frame_art_calendar.renderer import (
    CalendarRenderPayload,
    RenderDayColumn,
    RenderEvent,
    RenderPersonRow,
    render_calendar_image,
)
from tests.test_tv_client import FakeArtClient


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (5, 5),
        ("5", 5),
        (7, 7),
        ("7", 7),
        (14, 14),
        ("14", 14),
        (None, DEFAULT_WINDOW_DAYS),
        (True, DEFAULT_WINDOW_DAYS),
        (10, DEFAULT_WINDOW_DAYS),
        ("invalid", DEFAULT_WINDOW_DAYS),
    ],
)
def test_normalize_window_days(raw: object, expected: int) -> None:
    """Verifierar defensiv normalisering av tidshorisont (5, 7, 14)."""
    assert normalize_window_days(raw) == expected


@pytest.mark.parametrize(
    ("window_days", "resolution", "expected_size"),
    [
        (5, RESOLUTION_FHD, (1920, 1080)),
        (7, RESOLUTION_FHD, (1920, 1080)),
        (14, RESOLUTION_FHD, (1920, 1080)),
        (14, RESOLUTION_4K, (3840, 2160)),
    ],
)
def test_renderer_supports_5_7_and_14_day_horizons(
    window_days: int,
    resolution: str,
    expected_size: tuple[int, int],
) -> None:
    """Verifierar att renderingsmotorn producerar giltig JPEG för 5, 7 och 14 dagar."""
    today = date(2026, 12, 11)
    cells = tuple(
        RenderDayColumn(
            target_date=today + timedelta(days=i),
            timed_events=(
                RenderEvent(
                    summary=f"Aktivitet dag {i + 1}",
                    start=datetime(2026, 12, 11, 9, 0) + timedelta(days=i),
                    end=datetime(2026, 12, 11, 10, 0) + timedelta(days=i),
                    all_day=False,
                    accent_colors=("#C86D51",),
                ),
            ),
        )
        for i in range(window_days)
    )
    payload = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 11, 8, 30),
        days=tuple(
            RenderDayColumn(target_date=today + timedelta(days=i))
            for i in range(window_days)
        ),
        person_rows=(RenderPersonRow(label="Anna", color="#C86D51", day_cells=cells),),
        resolution=resolution,
        window_days=window_days,
    )
    jpeg_bytes = render_calendar_image(payload)
    with Image.open(io.BytesIO(jpeg_bytes)) as img:
        assert img.size == expected_size


async def test_options_flow_and_coordinator_window_days(
    hass: HomeAssistant,
) -> None:
    """Verifierar att OptionsFlow sparar window_days och att koordinatorns hash ändras."""
    hass.states.async_set("calendar.anna", STATE_OFF)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.150",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={CONF_WINDOW_DAYS: 7},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "appearance"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "appearance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_WINDOW_DAYS: "14"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_WINDOW_DAYS] == 14

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=lambda h, p, t: FakeArtClient(h, p, t, upload_ids=["MY_F15"]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        hash_14 = entry.runtime_data.coordinator.data.content_hash

        hass.config_entries.async_update_entry(
            entry,
            options={**entry.options, CONF_WINDOW_DAYS: 5},
        )
        await hass.async_block_till_done()
        hash_5 = entry.runtime_data.coordinator.data.content_hash
        assert hash_14 != hash_5

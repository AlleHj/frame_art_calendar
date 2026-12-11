# Version: 2026-12-11 - Enhetstester för punkt 9: Sammanhängande flerdagarsband ("Spanning bars")
"""Enhetstester för spårpackning, rendering över kolumngränser och koordinatorns flerdagarsdetektering."""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_CALENDARS,
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_RESOLUTION,
    DOMAIN,
    RESOLUTION_FHD,
)
from custom_components.frame_art_calendar.renderer import (
    CalendarRenderPayload,
    RenderPersonRow,
    RenderSpanningBar,
    _pack_spanning_bar_lanes,
    render_calendar_image,
)
from tests.test_tv_client import FakeArtClient


def test_pack_spanning_bar_lanes_packs_non_overlapping_and_stacks_overlapping() -> None:
    """Verifierar att icke-överlappande band delar spår och överlappande staplas."""
    bars = [
        RenderSpanningBar("Sportlov", 0, 2, "#C86D51"),
        RenderSpanningBar("Läger", 4, 6, "#C86D51"),
        RenderSpanningBar("Konferens", 1, 3, "#C86D51"),
    ]
    placed = _pack_spanning_bar_lanes(bars, max_lanes=2)
    by_name = {bar.summary: lane for lane, bar in placed}
    assert by_name["Sportlov"] == 0
    assert by_name["Läger"] == 0
    assert by_name["Konferens"] == 1


def test_renderer_draws_spanning_bars_with_rounded_and_clipped_ends() -> None:
    """Verifierar att flerdagarsband ritas ut över kolumngränserna utan fel."""
    today = date(2026, 12, 11)
    row_with = RenderPersonRow(
        label="Alexander",
        color="#C86D51",
        spanning_bars=(
            RenderSpanningBar(
                summary="Sportlov i fjällen",
                start_col=0,
                end_col=3,
                color="#C86D51",
                continues_left=True,
                continues_right=False,
            ),
            RenderSpanningBar(
                summary="Fotbollsläger",
                start_col=5,
                end_col=6,
                color="#C86D51",
                continues_left=False,
                continues_right=True,
            ),
        ),
    )
    row_without = RenderPersonRow(label="Alexander", color="#C86D51")

    img_with = render_calendar_image(
        CalendarRenderPayload(
            today=today,
            rendered_at=datetime(2026, 12, 11, 9, 0),
            days=(),
            person_rows=(row_with,),
        )
    )
    img_without = render_calendar_image(
        CalendarRenderPayload(
            today=today,
            rendered_at=datetime(2026, 12, 11, 9, 0),
            days=(),
            person_rows=(row_without,),
        )
    )
    assert img_with != img_without
    with Image.open(io.BytesIO(img_with)) as img:
        assert img.size == (1920, 1080)


async def test_coordinator_groups_multiday_event_into_spanning_bar(
    hass: HomeAssistant,
) -> None:
    """Verifierar att en flerdagarshändelse skapar spanning_bar och påverkar innehållshashen."""
    today = dt_util.start_of_local_day(dt_util.now()).date()
    hass.states.async_set("calendar.alexander", STATE_OFF)

    events_data: list[dict[str, Any]] = [
        {
            "summary": "Konferens i Göteborg",
            "start": (today + timedelta(days=1)).isoformat(),
            "end": (today + timedelta(days=4)).isoformat(),
        }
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
            CONF_HOST: "192.168.1.109",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={CONF_CALENDARS: ["calendar.alexander"]},
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=lambda h, p, t: FakeArtClient(h, p, t, upload_ids=["MY_SP1"]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coord = entry.runtime_data.coordinator
        assert coord.data.event_count == 1
        hash_with_span = coord.data.content_hash

        events_data.clear()
        await coord.async_refresh()
        assert coord.data.event_count == 0
        assert coord.data.content_hash != hash_with_span

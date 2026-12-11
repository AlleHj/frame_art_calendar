# Version: 2026-12-11 - Enhetstester för punkt 1: Daglig väderprognos direkt i varje dagkolumn
"""Enhetstester för hämtning av weather.get_forecasts, SHA-256-hash och rendering i dagshuvudet."""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_RESOLUTION,
    CONF_WEATHER_ENTITY,
    DOMAIN,
    RESOLUTION_FHD,
)
from custom_components.frame_art_calendar.renderer import (
    CalendarRenderPayload,
    DayWeatherForecast,
    RenderDayColumn,
    render_calendar_image,
)
from tests.test_tv_client import FakeArtClient


def test_renderer_draws_weather_forecast_in_day_headers() -> None:
    """Verifierar att väderikon och temperatur renderas i dagshuvuden utan fel."""
    today = date(2026, 12, 11)
    conditions = [
        ("sunny", 5.0, -1.0),
        ("partlycloudy", 3.0, -2.0),
        ("cloudy", 1.0, None),
        ("rainy", 4.0, 2.0),
        ("snowy", -3.0, -7.0),
        ("fog", 0.0, 0.0),
        ("lightning-rainy", 6.0, 3.0),
    ]
    days = tuple(
        RenderDayColumn(
            target_date=today + timedelta(days=i),
            nameday="Anna" if i == 0 else None,
            weather=DayWeatherForecast(
                condition=cond,
                temperature=hi,
                templow=lo,
            ),
        )
        for i, (cond, hi, lo) in enumerate(conditions)
    )
    payload_with = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 11, 9, 0),
        days=days,
    )
    payload_without = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 11, 9, 0),
        days=tuple(
            RenderDayColumn(
                target_date=today + timedelta(days=i),
                nameday="Anna" if i == 0 else None,
            )
            for i in range(7)
        ),
    )

    jpeg_with = render_calendar_image(payload_with)
    jpeg_without = render_calendar_image(payload_without)
    assert jpeg_with != jpeg_without
    with Image.open(io.BytesIO(jpeg_with)) as img:
        assert img.size == (1920, 1080)


async def test_coordinator_fetches_daily_forecast_and_updates_hash(
    hass: HomeAssistant,
) -> None:
    """Verifierar att weather.get_forecasts hämtas och påverkar innehållshashen."""
    today = dt_util.start_of_local_day(dt_util.now()).date()
    hass.states.async_set("weather.hemma", "cloudy")

    current_forecasts: list[dict[str, Any]] = [
        {
            "datetime": (today + timedelta(days=0)).isoformat(),
            "condition": "sunny",
            "temperature": 4.2,
            "templow": -1.4,
        },
        {
            "datetime": (today + timedelta(days=1)).isoformat(),
            "condition": "snowy",
            "temperature": -2.1,
            "templow": -6.8,
        },
    ]

    async def _handle_get_forecasts(call: ServiceCall) -> dict[str, Any]:
        ent = str(call.data["entity_id"])
        return {ent: {"forecast": list(current_forecasts)}}

    hass.services.async_register(
        "weather",
        "get_forecasts",
        _handle_get_forecasts,
        supports_response=SupportsResponse.ONLY,
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.101",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={CONF_WEATHER_ENTITY: "weather.hemma"},
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=lambda h, p, t: FakeArtClient(h, p, t, upload_ids=["MY_WX1"]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = entry.runtime_data.coordinator
        hash_first = coordinator.data.content_hash

        # Små decimaländringar som avrundas till samma heltal ska ge samma hash
        current_forecasts[0]["temperature"] = 4.4
        await coordinator.async_refresh()
        assert coordinator.data.content_hash == hash_first

        # Ändrat vädertillstånd ska ändra hashen
        current_forecasts[0]["condition"] = "rainy"
        await coordinator.async_refresh()
        assert coordinator.data.content_hash != hash_first

# Version: 2026-12-11 - Enhetstester för punkt 2: Elpris-kvartsgraf längst ner i kalendern
"""Enhetstester för parsning av kvarts-/timpriskurvor, SHA-256-hash och rendering längst ner."""

from __future__ import annotations

import io
from datetime import date, datetime
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_RESOLUTION,
    CONF_SPOT_PRICE_ENTITY,
    DOMAIN,
    RESOLUTION_4K,
    RESOLUTION_FHD,
)
from custom_components.frame_art_calendar.coordinator import _read_spot_price_series
from custom_components.frame_art_calendar.renderer import (
    CalendarRenderPayload,
    RenderPersonRow,
    SpotPriceSeries,
    render_calendar_image,
)
from tests.test_tv_client import FakeArtClient


def test_read_spot_price_series_supports_96_quarters_and_24_hours(
    hass: HomeAssistant,
) -> None:
    """Verifierar parsning av både 96 kvartar (raw_today dicts) och 24 timmar (today floats)."""
    quarter_items = [{"value": 40.0 + (i % 24) * 5.0} for i in range(96)]
    hass.states.async_set(
        "sensor.elpris_kvart",
        "95.4",
        {
            "unit_of_measurement": "öre/kWh",
            "raw_today": quarter_items,
        },
    )
    now_dt = datetime(2026, 12, 11, 14, 32)
    series, fp = _read_spot_price_series(hass, "sensor.elpris_kvart", "Elpris", now_dt)
    assert series is not None
    assert fp is not None
    assert series.is_quarterly is True
    assert len(series.values) == 96
    assert series.current_index == 14 * 4 + 2  # 58
    assert series.current_value == 95.0

    # 24 timpriser i kr/kWh
    hass.states.async_set(
        "sensor.nordpool_se3",
        "1.23",
        {
            "unit_of_measurement": "kr/kWh",
            "today": [0.45 + i * 0.05 for i in range(24)],
        },
    )
    h_series, h_fp = _read_spot_price_series(
        hass, "sensor.nordpool_se3", "Elpris", now_dt
    )
    assert h_series is not None
    assert h_fp is not None
    assert h_series.is_quarterly is False
    assert len(h_series.values) == 24
    assert h_series.current_index == 14


def test_renderer_compresses_grid_and_draws_bottom_spot_chart() -> None:
    """Verifierar att elprisgrafen renderas längst ner i både 1080p och 4K utan fel."""
    today = date(2026, 12, 11)
    vals = tuple(35.0 + 95.0 * abs((i - 48) / 48.0) for i in range(96))
    series = SpotPriceSeries(
        values=vals,
        unit="öre/kWh",
        current_index=54,
        is_quarterly=True,
        label="Elpris",
        current_value=82.0,
    )

    payload_with = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 11, 13, 30),
        days=(),
        person_rows=(
            RenderPersonRow(label="Alexander", color="#C86D51"),
            RenderPersonRow(label="Lina", color="#5F8575"),
        ),
        spot_price_series=series,
        resolution=RESOLUTION_FHD,
    )
    payload_without = CalendarRenderPayload(
        today=today,
        rendered_at=datetime(2026, 12, 11, 13, 30),
        days=(),
        person_rows=(
            RenderPersonRow(label="Alexander", color="#C86D51"),
            RenderPersonRow(label="Lina", color="#5F8575"),
        ),
        spot_price_series=None,
        resolution=RESOLUTION_FHD,
    )

    jpeg_with = render_calendar_image(payload_with)
    jpeg_without = render_calendar_image(payload_without)
    assert jpeg_with != jpeg_without
    with Image.open(io.BytesIO(jpeg_with)) as img:
        assert img.size == (1920, 1080)

    # 4K-rendering med elprisgraf
    jpeg_4k = render_calendar_image(
        CalendarRenderPayload(
            today=today,
            rendered_at=datetime(2026, 12, 11, 13, 30),
            days=(),
            person_rows=(RenderPersonRow(label="Anna", color="#C86D51"),),
            spot_price_series=series,
            resolution=RESOLUTION_4K,
        )
    )
    with Image.open(io.BytesIO(jpeg_4k)) as img_4k:
        assert img_4k.size == (3840, 2160)


async def test_coordinator_includes_spot_series_in_hash(hass: HomeAssistant) -> None:
    """Verifierar att ändrad elpriskurva i sensorattribut ändrar innehållshashen."""
    prices_a = [40.0 + i for i in range(96)]
    prices_b = [120.0 + i for i in range(96)]
    hass.states.async_set(
        "sensor.elpris_kvart",
        "75",
        {"unit_of_measurement": "öre/kWh", "today": prices_a},
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.102",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={CONF_SPOT_PRICE_ENTITY: "sensor.elpris_kvart"},
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=lambda h, p, t: FakeArtClient(h, p, t, upload_ids=["MY_SP2"]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coord = entry.runtime_data.coordinator
        hash_a = coord.data.content_hash

        hass.states.async_set(
            "sensor.elpris_kvart",
            "75",
            {"unit_of_measurement": "öre/kWh", "today": prices_b},
        )
        await coord.async_refresh()
        assert coord.data.content_hash != hash_a

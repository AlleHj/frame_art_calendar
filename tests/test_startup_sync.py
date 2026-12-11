# Version: 2026-12-11 - Enhetstester för punkt 19: Omedelbar bild till TV:n efter HA-omstart
"""Enhetstester för snabbval av befintlig bild och async_at_started-uppstartssynk."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, STATE_OFF, STATE_ON
from homeassistant.core import CoreState, HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_OUTDOOR_TEMP_ENTITY,
    CONF_PORT,
    CONF_RESOLUTION,
    CONF_TV_MEDIA_PLAYER,
    DOMAIN,
    RESOLUTION_FHD,
    STATUS_ERROR,
    STATUS_SYNCED,
    STATUS_TV_OFFLINE,
    STATUS_TV_WATCHING_SKIPPED,
)
from custom_components.frame_art_calendar.tv_client import FrameArtTVClient
from tests.test_tv_client import FakeArtClient


async def test_select_existing_image_success_without_upload(
    hass: HomeAssistant,
) -> None:
    """Verifierar att async_select_existing_image väljer sparad bild utan ny upload."""
    created: list[FakeArtClient] = []

    def _factory(host: str, port: int, token: str | None) -> FakeArtClient:
        client = FakeArtClient(host, port, token, upload_ids=["MY_F1234"])
        created.append(client)
        return client

    tv_client = FrameArtTVClient(
        hass,
        "entry_startup_1",
        "192.168.1.50",
        8002,
        client_factory=_factory,
    )
    # Ladda upp en gång så active_content_id sparas
    push_res = await tv_client.async_push_image(b"jpeg-data", "hash-1")
    assert push_res.status == STATUS_SYNCED
    assert tv_client.active_content_id == "MY_F1234"

    # Välj befintlig bild – ska inte göra någon ny upload
    sel_res = await tv_client.async_select_existing_image()
    assert sel_res.status == STATUS_SYNCED
    assert sel_res.content_id == "MY_F1234"
    assert sel_res.pending_push is False
    assert sel_res.art_mode_active is True
    assert created[-1].uploaded_payloads == []
    assert created[-1].selected_ids == [("MY_F1234", True)]


async def test_select_existing_image_missing_id_and_guards(
    hass: HomeAssistant,
) -> None:
    """Verifierar felhantering och Art Mode-vakt i async_select_existing_image."""
    tv_client = FrameArtTVClient(
        hass,
        "entry_startup_2",
        "192.168.1.51",
        8002,
        client_factory=lambda h, p, t: FakeArtClient(h, p, t, art_mode="off"),
    )

    # Inget sparat content_id ännu
    empty_res = await tv_client.async_select_existing_image()
    assert empty_res.status == STATUS_ERROR
    assert empty_res.pending_push is True

    # Simulera sparat content_id
    tv_client._content_ids_by_host["192.168.1.51"] = "MY_F9999"
    tv_client._loaded = True

    # Media player avstängd -> TV_OFFLINE
    hass.states.async_set("media_player.frame_tv", STATE_OFF)
    off_res = await tv_client.async_select_existing_image(
        tv_media_player_entity="media_player.frame_tv"
    )
    assert off_res.status == STATUS_TV_OFFLINE
    assert off_res.pending_push is True

    # Media player på, men TV i vanligt TV-läge (art_mode="off") -> TV_WATCHING_SKIPPED
    hass.states.async_set("media_player.frame_tv", STATE_ON)
    watch_res = await tv_client.async_select_existing_image(
        tv_media_player_entity="media_player.frame_tv"
    )
    assert watch_res.status == STATUS_TV_WATCHING_SKIPPED
    assert watch_res.pending_push is True


async def test_startup_blocks_debounce_and_syncs_immediately_on_started(
    hass: HomeAssistant,
) -> None:
    """Verifierar att debounce blockeras före HA-start och att async_at_started synkar direkt."""
    hass.states.async_set("sensor.outdoor_temp", "5.0", {"unit_of_measurement": "°C"})
    hass.states.async_set("media_player.frame_tv", STATE_ON)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.60",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={
            CONF_OUTDOOR_TEMP_ENTITY: "sensor.outdoor_temp",
            CONF_TV_MEDIA_PLAYER: "media_player.frame_tv",
        },
    )
    entry.add_to_hass(hass)

    created_clients: list[FakeArtClient] = []

    def _factory(host: str, port: int, token: str | None) -> FakeArtClient:
        client = FakeArtClient(host, port, token, upload_ids=["MY_F7777"])
        created_clients.append(client)
        return client

    original_state = hass.state
    hass.state = CoreState.starting
    try:
        with patch(
            "custom_components.frame_art_calendar.tv_client._create_art_client",
            side_effect=_factory,
        ):
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()

            coordinator = entry.runtime_data.coordinator
            # Innan HA startat: tillståndsändringar ska INTE starta debounce-timern
            hass.states.async_set(
                "sensor.outdoor_temp", "6.5", {"unit_of_measurement": "°C"}
            )
            await hass.async_block_till_done()
            assert coordinator._cancel_debounce is None

            # När HA startar klart: direkt synk utan 45s väntan
            uploads_before = sum(len(c.uploaded_payloads) for c in created_clients)
            selects_before = sum(len(c.selected_ids) for c in created_clients)

            hass.state = CoreState.running
            hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
            await hass.async_block_till_done()

            uploads_after = sum(len(c.uploaded_payloads) for c in created_clients)
            selects_after = sum(len(c.selected_ids) for c in created_clients)
            # Temperaturen ändrades (5.0 -> 6.5), så ny bild laddas upp direkt
            assert uploads_after == uploads_before + 1
            assert selects_after == selects_before + 1
            assert coordinator.data.status == STATUS_SYNCED

            # Testa även oförändrad hash vid startup_sync -> snabb select_image utan upload
            uploads_before_same = sum(len(c.uploaded_payloads) for c in created_clients)
            selects_before_same = sum(len(c.selected_ids) for c in created_clients)
            coordinator._next_startup_sync = True
            await coordinator.async_refresh()
            await hass.async_block_till_done()

            assert (
                sum(len(c.uploaded_payloads) for c in created_clients)
                == uploads_before_same
            )
            assert (
                sum(len(c.selected_ids) for c in created_clients)
                == selects_before_same + 1
            )
            assert coordinator.data.status == STATUS_SYNCED
    finally:
        hass.state = original_state

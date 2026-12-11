# Version: 2026-12-09 - Enhetstester för button, switch (RestoreEntity), sensor och image
"""Enhetstester för Task 6: alla fem exponerade entiteter och enhetsregistrering."""

from __future__ import annotations

import io
from datetime import timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.components.button import (
    DOMAIN as BUTTON_DOMAIN,
)
from homeassistant.components.button import (
    SERVICE_PRESS,
)
from homeassistant.components.image import ImageEntity
from homeassistant.components.switch import (
    DOMAIN as SWITCH_DOMAIN,
)
from homeassistant.components.switch import (
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
)
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import restore_state as rs
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_NAMEDAY_ENTITY,
    CONF_PORT,
    CONF_RESOLUTION,
    CONF_THEME,
    DOMAIN,
    RESOLUTION_FHD,
    SERVICE_REFRESH,
    STATUS_PAUSED,
    STATUS_SYNCED,
    THEME_NORDIC_LINEN,
    THEME_WARM_SAND,
)
from tests.test_tv_client import FakeArtClient


async def test_all_five_entities_and_device_registration(
    hass: HomeAssistant,
) -> None:
    """Verifierar att button, 2x switch, sensor och image skapas och fungerar korrekt."""
    today = dt_util.start_of_local_day(dt_util.now()).date()

    async def handle_get_events(call: ServiceCall) -> dict[str, Any]:
        """Returnerar dagens namnsdag från namnsdagskalendern."""
        return {
            ent_id: {
                "events": [
                    {
                        "start": today.isoformat(),
                        "end": (today + timedelta(days=1)).isoformat(),
                        "summary": "Namnsdag: Anna",
                    }
                ]
            }
            for ent_id in call.data["entity_id"]
        }

    hass.services.async_register(
        "calendar",
        "get_events",
        handle_get_events,
        supports_response=SupportsResponse.ONLY,
    )
    hass.states.async_set("calendar.namnsdagar", "on")

    clients: list[FakeArtClient] = []
    seq = 0

    def fake_factory(host: str, port: int, token: str | None) -> FakeArtClient:
        nonlocal seq
        seq += 1
        inst = FakeArtClient(host, port, token, upload_ids=[f"MY_FE{seq:02d}"])
        clients.append(inst)
        return inst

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
            CONF_NAMEDAY_ENTITY: "calendar.namnsdagar",
            CONF_THEME: THEME_NORDIC_LINEN,
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=fake_factory,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        ent_reg = er.async_get(hass)
        dev_reg = dr.async_get(hass)

        devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
        assert len(devices) == 1
        assert devices[0].name == "Väggkalender Köket"

        entries_for_cfg = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
        assert len(entries_for_cfg) == 6

        by_unique = {item.unique_id: item.entity_id for item in entries_for_cfg}
        btn_id = by_unique[f"{entry.entry_id}_refresh"]
        auto_sw_id = by_unique[f"{entry.entry_id}_auto_sync"]
        art_sw_id = by_unique[f"{entry.entry_id}_art_mode"]
        assert f"{entry.entry_id}_guest_mode" in by_unique
        status_id = by_unique[f"{entry.entry_id}_status"]
        img_id = by_unique[f"{entry.entry_id}_preview"]

        # 1. Verifiera statussensor och alla dess diagnostikattribut
        status_state = hass.states.get(status_id)
        assert status_state is not None
        assert status_state.state == STATUS_SYNCED
        assert status_state.attributes["target_host"] == "192.168.1.124"
        assert status_state.attributes["resolution"] == RESOLUTION_FHD
        assert status_state.attributes["theme"] == THEME_NORDIC_LINEN
        assert status_state.attributes["nameday_today"] == "Anna"
        assert status_state.attributes["active_content_id"] == "MY_FE01"
        assert status_state.attributes["pending_push"] is False

        # 2. Verifiera ImageEntity-förhandsgranskning (giltig 1920x1080 JPEG i minnet)
        img_comp = hass.data["image"]
        image_entity = img_comp.get_entity(img_id)
        assert isinstance(image_entity, ImageEntity)
        jpeg_data = await image_entity.async_image()
        assert jpeg_data is not None
        assert image_entity.image() == jpeg_data
        with Image.open(io.BytesIO(jpeg_data)) as pil_img:
            assert pil_img.size == (1920, 1080)

        # 3. Tryck på uppdateringsknappen -> tvingar ny push
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: btn_id},
            blocking=True,
        )
        assert hass.states.get(status_id).attributes["active_content_id"] == "MY_FE02"

        # 4. Styr Autosynk-switchen (av -> paused, på -> synced)
        assert hass.states.get(auto_sw_id).state == STATE_ON
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: auto_sw_id},
            blocking=True,
        )
        assert hass.states.get(auto_sw_id).state == STATE_OFF
        assert hass.states.get(status_id).state == STATUS_PAUSED

        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: auto_sw_id},
            blocking=True,
        )
        assert hass.states.get(auto_sw_id).state == STATE_ON
        assert hass.states.get(status_id).state == STATUS_SYNCED

        # 5. Styr Art Mode-switchen (av & på)
        assert hass.states.get(art_sw_id).state == STATE_ON
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: art_sw_id},
            blocking=True,
        )
        assert hass.states.get(art_sw_id).state == STATE_OFF

        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: art_sw_id},
            blocking=True,
        )
        assert hass.states.get(art_sw_id).state == STATE_ON

        # 6. Anropa frame_art_calendar.refresh med entity_id som target
        await hass.services.async_call(
            DOMAIN,
            SERVICE_REFRESH,
            {ATTR_ENTITY_ID: status_id},
            blocking=True,
        )
        assert len(clients) >= 4

        # 7. Uppdatera options -> triggar automatisk reload via add_update_listener
        hass.config_entries.async_update_entry(
            entry,
            options={**entry.options, CONF_THEME: THEME_WARM_SAND},
        )
        await hass.async_block_till_done()
        assert hass.states.get(status_id).attributes["theme"] == THEME_WARM_SAND

        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_auto_sync_switch_restores_paused_state_on_restart(
    hass: HomeAssistant,
) -> None:
    """Verifierar att RestoreEntity sparar och återställer pausat läge över omstart."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="entry_restore_test",
        unique_id="192_168_1_199",
        title="Väggkalender Hall",
        data={
            CONF_NAME: "Väggkalender Hall",
            CONF_HOST: "192.168.1.199",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=lambda h, p, t: FakeArtClient(h, p, t),
    ):
        # 1. Starta integrationen och slå av Autosynk-switchen (pausa synk)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        ent_reg = er.async_get(hass)
        auto_sw_id = ent_reg.async_get_entity_id(
            SWITCH_DOMAIN,
            DOMAIN,
            "entry_restore_test_auto_sync",
        )
        assert auto_sw_id is not None
        assert hass.states.get(auto_sw_id).state == STATE_ON

        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: auto_sw_id},
            blocking=True,
        )
        assert hass.states.get(auto_sw_id).state == STATE_OFF
        assert entry.runtime_data.coordinator.auto_sync_enabled is False

        # 2. Simulera nedstängning av Home Assistant: spara RestoreState till storage,
        #    ladda ur integrationen och läs in RestoreStateData på nytt från storage.
        restore_data = rs.async_get(hass)
        await restore_data.async_dump_states()
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        await restore_data.async_load()

        # 3. Starta integrationen igen (ny koordinator har default auto_sync=True innan restore)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        sw_state = hass.states.get(auto_sw_id)
        assert sw_state is not None
        assert sw_state.state == STATE_OFF
        assert entry.runtime_data.coordinator.auto_sync_enabled is False
        assert entry.runtime_data.coordinator.data.status == STATUS_PAUSED

        assert await hass.config_entries.async_unload(entry.entry_id)

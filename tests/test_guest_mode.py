# Version: 2026-12-11 - Enhetstester för punkt 13: "Gäst- / Konstrepris-läge" med switch
"""Enhetstester för Gästläge-switchen, val av befintligt konstverk och återgång till kalender."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_GUEST_MODE_CONTENT_ID,
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_RESOLUTION,
    DOMAIN,
    RESOLUTION_FHD,
    STATUS_GUEST_MODE,
    STATUS_SYNCED,
)
from tests.test_tv_client import FakeArtClient


class _GuestFakeArtClient(FakeArtClient):
    """Utökad testdubbel med available()-stöd för befintliga konstverk på TV:n."""

    def __init__(
        self,
        host: str,
        port: int,
        token: str | None,
        *,
        available_artworks: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> None:
        """Initierar testdubbeln med konfigurerbara tillgängliga konstverk."""
        super().__init__(host, port, token, **kwargs)
        self._available = (
            available_artworks
            if available_artworks is not None
            else [
                {"content_id": "MY_F0001"},
                {"content_id": "SAM-F0206"},
            ]
        )

    async def available(self, category: str | None = None) -> list[dict[str, Any]]:
        """Returnerar tillgängliga konstverk på TV:n."""
        del category
        return list(self._available)


async def test_guest_mode_switch_pauses_calendar_selects_artwork_and_restores(
    hass: HomeAssistant,
) -> None:
    """Verifierar att Gästläge väljer ett annat konstverk utan radering och återtar kalendern."""
    created: list[_GuestFakeArtClient] = []

    def _factory(host: str, port: int, token: str | None) -> _GuestFakeArtClient:
        c = _GuestFakeArtClient(host, port, token, upload_ids=["MY_F0001", "MY_F0002"])
        created.append(c)
        return c

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.113",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=_factory,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        guest_entity = "switch.vaggkalender_gastlage"
        state = hass.states.get(guest_entity)
        assert state is not None
        assert state.state == STATE_OFF

        # Slå på Gästläge -> väljer befintligt konstverk "SAM-F0206" utan delete eller upload
        await hass.services.async_call(
            "switch",
            "turn_on",
            {ATTR_ENTITY_ID: guest_entity},
            blocking=True,
        )
        await hass.async_block_till_done()

        on_state = hass.states.get(guest_entity)
        assert on_state is not None
        assert on_state.state == STATE_ON
        assert entry.runtime_data.coordinator.data.status == STATUS_GUEST_MODE
        assert created[-1].selected_ids == [("SAM-F0206", True)]
        assert created[-1].deleted_batches == []
        assert created[-1].uploaded_payloads == []

        # Bakgrundsrefresh under Gästläge ska inte ladda upp ny kalenderbild
        uploads_before = sum(len(c.uploaded_payloads) for c in created)
        await entry.runtime_data.coordinator.async_refresh()
        assert sum(len(c.uploaded_payloads) for c in created) == uploads_before
        assert entry.runtime_data.coordinator.data.status == STATUS_GUEST_MODE

        # Slå av Gästläge -> återtar väggkalendern direkt
        await hass.services.async_call(
            "switch",
            "turn_off",
            {ATTR_ENTITY_ID: guest_entity},
            blocking=True,
        )
        await hass.async_block_till_done()

        off_state = hass.states.get(guest_entity)
        assert off_state is not None
        assert off_state.state == STATE_OFF
        assert entry.runtime_data.coordinator.data.status == STATUS_SYNCED
        assert sum(len(c.uploaded_payloads) for c in created) == uploads_before + 1


async def test_guest_mode_uses_configured_preferred_content_id(
    hass: HomeAssistant,
) -> None:
    """Verifierar att explicit konfigurerat guest_mode_content_id prioriteras."""
    created: list[_GuestFakeArtClient] = []

    def _factory(host: str, port: int, token: str | None) -> _GuestFakeArtClient:
        c = _GuestFakeArtClient(host, port, token, upload_ids=["MY_F0010"])
        created.append(c)
        return c

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Väggkalender",
        data={
            CONF_NAME: "Väggkalender",
            CONF_HOST: "192.168.1.114",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={CONF_GUEST_MODE_CONTENT_ID: "SAM-FAVORITE-99"},
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=_factory,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        await entry.runtime_data.coordinator.async_set_guest_mode(True)
        assert created[-1].selected_ids == [("SAM-FAVORITE-99", True)]
        assert entry.runtime_data.coordinator.data.status == STATUS_GUEST_MODE

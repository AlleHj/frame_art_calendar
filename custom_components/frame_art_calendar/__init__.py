# Version: 2026-12-09 - Livscykelhantering, runtime_data och tjänsten frame_art_calendar.refresh
"""Initieringsmodul för Home Assistant-integrationen Väggkalender."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import probatio as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_extract_config_entry_ids

from .config_flow import get_effective_option
from .const import (
    ATTR_ENTRY_ID,
    ATTR_FORCE,
    ATTR_FORCE_ART_MODE,
    CONF_HOST,
    CONF_PORT,
    DEFAULT_PORT,
    DOMAIN,
    PLATFORMS,
    SERVICE_REFRESH,
)
from .coordinator import FrameArtCalendarCoordinator
from .tv_client import FrameArtTVClient

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class FrameArtRuntimeData:
    """Typad runtime-data som sparas på varje laddad ConfigEntry."""

    coordinator: FrameArtCalendarCoordinator
    tv_client: FrameArtTVClient


type FrameArtCalendarConfigEntry = ConfigEntry[FrameArtRuntimeData]

_REFRESH_SERVICE_SCHEMA = vol.Schema(
    {
        **cv.ENTITY_SERVICE_FIELDS,
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Optional(ATTR_FORCE, default=True): cv.boolean,
        vol.Optional(ATTR_FORCE_ART_MODE, default=False): cv.boolean,
    }
)


async def _async_options_updated(
    hass: HomeAssistant,
    entry: FrameArtCalendarConfigEntry,
) -> None:
    """Tillämpar nya inställningar direkt och tvingar omedelbar omrendering samt TV-uppdatering."""
    del hass
    await entry.runtime_data.coordinator.async_handle_options_updated()


def _register_services_if_needed(hass: HomeAssistant) -> None:
    """Registrerar tjänsten frame_art_calendar.refresh en gång på domännivå."""
    if hass.services.has_service(DOMAIN, SERVICE_REFRESH):
        return

    async def _async_handle_refresh(service_call: ServiceCall) -> None:
        """Hanterar anrop till frame_art_calendar.refresh för valda eller alla TV-instanser."""
        force = bool(service_call.data.get(ATTR_FORCE, True))
        force_art_mode = bool(service_call.data.get(ATTR_FORCE_ART_MODE, False))
        explicit_entry_id = service_call.data.get(ATTR_ENTRY_ID)

        target_entry_ids = set(await async_extract_config_entry_ids(service_call))
        if isinstance(explicit_entry_id, str) and explicit_entry_id.strip():
            target_entry_ids.add(explicit_entry_id.strip())

        loaded_entries: list[FrameArtCalendarConfigEntry] = [
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
        ]

        selected_entries = (
            [entry for entry in loaded_entries if entry.entry_id in target_entry_ids]
            if target_entry_ids
            else loaded_entries
        )

        for entry in selected_entries:
            await entry.runtime_data.coordinator.async_request_manual_refresh(
                force=force,
                force_art_mode=force_art_mode,
            )

    hass.services.async_register(
        DOMAIN,
        SERVICE_REFRESH,
        _async_handle_refresh,
        schema=_REFRESH_SERVICE_SCHEMA,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FrameArtCalendarConfigEntry,
) -> bool:
    """Konfigurerar en Väggkalender-instans med koordinator, entiteter och lyssnare."""
    host = str(get_effective_option(entry, CONF_HOST, "")).strip()
    port = int(get_effective_option(entry, CONF_PORT, DEFAULT_PORT))

    tv_client = FrameArtTVClient(hass, entry.entry_id, host, port)
    await tv_client.async_load()

    coordinator = FrameArtCalendarCoordinator(hass, entry, tv_client)
    entry.runtime_data = FrameArtRuntimeData(
        coordinator=coordinator,
        tv_client=tv_client,
    )

    await coordinator.async_config_entry_first_refresh()
    coordinator.async_setup_listeners()
    entry.async_on_unload(coordinator.async_shutdown_listeners)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _register_services_if_needed(hass)
    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: FrameArtCalendarConfigEntry,
) -> bool:
    """Avlastar entitetsplattformar och avregistrerar tjänsten om sista instansen tas bort."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        remaining_loaded = [
            other
            for other in hass.config_entries.async_entries(DOMAIN)
            if other.entry_id != entry.entry_id
            and other.state is ConfigEntryState.LOADED
        ]
        if not remaining_loaded and hass.services.has_service(DOMAIN, SERVICE_REFRESH):
            hass.services.async_remove(DOMAIN, SERVICE_REFRESH)
    return unload_ok


async def async_remove_entry(
    hass: HomeAssistant,
    entry: FrameArtCalendarConfigEntry,
) -> None:
    """Städar bort instansens .storage-filer och parningstokens vid borttagning."""
    host = str(get_effective_option(entry, CONF_HOST, "")).strip()
    port = int(get_effective_option(entry, CONF_PORT, DEFAULT_PORT))
    cleanup_client = FrameArtTVClient(hass, entry.entry_id, host, port)
    await cleanup_client.async_remove_storage()

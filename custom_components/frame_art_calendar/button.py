# Version: 2026-12-09 - Knappentitet för manuell omrendering och TV-uppdatering
"""Knappentitet (Force Refresh) för Väggkalender."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FrameArtCalendarConfigEntry
from .coordinator import FrameArtCalendarCoordinator, build_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FrameArtCalendarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Konfigurerar uppdateringsknappen för en Väggkalender-instans."""
    del hass
    async_add_entities([FrameArtRefreshButton(entry, entry.runtime_data.coordinator)])


class FrameArtRefreshButton(
    CoordinatorEntity[FrameArtCalendarCoordinator],
    ButtonEntity,
):
    """Knapp som omedelbart renderar om väggkalendern och synkar mot mål-TV:n."""

    _attr_has_entity_name = True
    _attr_translation_key = "refresh"
    _attr_icon = "mdi:calendar-refresh"

    def __init__(
        self,
        entry: FrameArtCalendarConfigEntry,
        coordinator: FrameArtCalendarCoordinator,
    ) -> None:
        """Initierar knappen med unik identifierare och gemensam enhetsinfo."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_refresh"
        self._attr_device_info = build_device_info(entry)

    async def async_press(self) -> None:
        """Kör manuell omrendering som kringgår SHA-256-hashen men behåller Art Mode-vakten."""
        await self.coordinator.async_request_manual_refresh(
            force=True,
            force_art_mode=False,
        )

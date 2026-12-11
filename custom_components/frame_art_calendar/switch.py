# Version: 2026-12-11 - Switchentiteter för Autosynk, Art Mode och Gästläge (med RestoreEntity)
"""Switchentiteter för automatisk synkronisering och Art Mode-styrning."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FrameArtCalendarConfigEntry
from .coordinator import FrameArtCalendarCoordinator, build_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FrameArtCalendarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Konfigurerar switchentiteterna Autosynk och Art Mode för en Väggkalender-instans."""
    del hass
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            FrameArtAutoSyncSwitch(entry, coordinator),
            FrameArtModeSwitch(entry, coordinator),
            FrameArtGuestModeSwitch(entry, coordinator),
        ]
    )


class FrameArtAutoSyncSwitch(
    CoordinatorEntity[FrameArtCalendarCoordinator],
    SwitchEntity,
    RestoreEntity,
):
    """Switch som slår på eller pausar automatisk bakgrundssynkronisering till TV:n."""

    _attr_has_entity_name = True
    _attr_translation_key = "auto_sync"
    _attr_icon = "mdi:sync"

    def __init__(
        self,
        entry: FrameArtCalendarConfigEntry,
        coordinator: FrameArtCalendarCoordinator,
    ) -> None:
        """Initierar autosynk-switchen med unik identifierare och enhetskoppling."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_auto_sync"
        self._attr_device_info = build_device_info(entry)

    async def async_added_to_hass(self) -> None:
        """Återställer sparat på/av-läge efter omstart av Home Assistant."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state in (STATE_ON, STATE_OFF):
            is_enabled = last_state.state == STATE_ON
            self.coordinator.set_initial_auto_sync(is_enabled)
            if not is_enabled:
                await self.coordinator.async_set_auto_sync(False)

    @property
    def is_on(self) -> bool:
        """Returnerar True när automatisk bakgrundssynk är aktiv."""
        return self.coordinator.auto_sync_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Aktiverar automatisk bakgrundssynk och triggar direkt uppdatering."""
        del kwargs
        await self.coordinator.async_set_auto_sync(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Pausar automatiska bilduppladdningar till mål-TV:n."""
        del kwargs
        await self.coordinator.async_set_auto_sync(False)


class FrameArtModeSwitch(
    CoordinatorEntity[FrameArtCalendarCoordinator],
    SwitchEntity,
):
    """Switch som speglar och styr Samsung The Frames Art Mode-läge."""

    _attr_has_entity_name = True
    _attr_translation_key = "art_mode"
    _attr_icon = "mdi:image-frame"

    def __init__(
        self,
        entry: FrameArtCalendarConfigEntry,
        coordinator: FrameArtCalendarCoordinator,
    ) -> None:
        """Initierar Art Mode-switchen med unik identifierare och enhetskoppling."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_art_mode"
        self._attr_device_info = build_device_info(entry)

    @property
    def is_on(self) -> bool | None:
        """Returnerar True om TV:n senast rapporterade att Art Mode är aktivt."""
        return self.coordinator.art_mode_active

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Växlar mål-TV:n till Art Mode och skickar väntande kalenderbild direkt."""
        del kwargs
        await self.coordinator.async_set_tv_art_mode(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stänger av Art Mode på mål-TV:n."""
        del kwargs
        await self.coordinator.async_set_tv_art_mode(False)


class FrameArtGuestModeSwitch(
    CoordinatorEntity[FrameArtCalendarCoordinator],
    SwitchEntity,
    RestoreEntity,
):
    """Switch för Gäst- / Konstrepris-läge som pausar kalendern och visar konstverk på TV:n."""

    _attr_has_entity_name = True
    _attr_translation_key = "guest_mode"
    _attr_icon = "mdi:palette"

    def __init__(
        self,
        entry: FrameArtCalendarConfigEntry,
        coordinator: FrameArtCalendarCoordinator,
    ) -> None:
        """Initierar Gästläge-switchen med unik identifierare och enhetskoppling."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_guest_mode"
        self._attr_device_info = build_device_info(entry)

    async def async_added_to_hass(self) -> None:
        """Återställer sparat Gästläge efter omstart av Home Assistant."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state in (STATE_ON, STATE_OFF):
            self.coordinator.set_initial_guest_mode(last_state.state == STATE_ON)

    @property
    def is_on(self) -> bool:
        """Returnerar True när Gästläge är aktiverat."""
        return self.coordinator.guest_mode_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Aktiverar Gästläge, pausar kalendern och visar ett konstverk på The Frame."""
        del kwargs
        await self.coordinator.async_set_guest_mode(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Avslutar Gästläge och återtar skärmen med aktuell väggkalender."""
        del kwargs
        await self.coordinator.async_set_guest_mode(False)

# Version: 2026-12-09 - Diagnostiksensor (ENUM) för synkstatus och TV-metadata
"""Diagnostiksensor för Väggkalender."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FrameArtCalendarConfigEntry
from .const import STATUS_OPTIONS
from .coordinator import FrameArtCalendarCoordinator, build_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FrameArtCalendarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Konfigurerar diagnostiksensorn Status för en Väggkalender-instans."""
    del hass
    async_add_entities([FrameArtStatusSensor(entry, entry.runtime_data.coordinator)])


class FrameArtStatusSensor(
    CoordinatorEntity[FrameArtCalendarCoordinator],
    SensorEntity,
):
    """ENUM-diagnostiksensor som visar aktuell synkroniseringsstatus och metadata."""

    _attr_has_entity_name = True
    _attr_translation_key = "status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = STATUS_OPTIONS
    _attr_icon = "mdi:television-ambient-light"

    def __init__(
        self,
        entry: FrameArtCalendarConfigEntry,
        coordinator: FrameArtCalendarCoordinator,
    ) -> None:
        """Initierar statussensorn med unik identifierare och enhetskoppling."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_status"
        self._attr_device_info = build_device_info(entry)

    @property
    def native_value(self) -> str | None:
        """Returnerar aktuellt statusvärde (t.ex. 'synced' eller 'tv_watching_skipped')."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Returnerar detaljerade diagnostikattribut för mål-TV, tema, namnsdag och innehåll."""
        snap = self.coordinator.data
        if snap is None:
            return {}
        return {
            "target_host": snap.target_host,
            "resolution": snap.resolution,
            "theme": snap.theme,
            "matte": snap.matte,
            "nameday_today": snap.nameday_today,
            "last_pushed_at": (
                snap.last_pushed_at.isoformat() if snap.last_pushed_at else None
            ),
            "active_content_id": snap.active_content_id,
            "event_count": snap.event_count,
            "pending_push": snap.pending_push,
            "last_error": snap.last_error,
        }

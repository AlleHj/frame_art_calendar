# Version: 2026-12-09 - ImageEntity för direkt förhandsgranskning av renderad väggkalender
"""Förhandsgranskningsentitet (ImageEntity) för Väggkalender i Lovelace."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FrameArtCalendarConfigEntry
from .coordinator import FrameArtCalendarCoordinator, build_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FrameArtCalendarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Konfigurerar förhandsgranskningsbilden för en Väggkalender-instans."""
    async_add_entities(
        [FrameArtPreviewImage(hass, entry, entry.runtime_data.coordinator)]
    )


class FrameArtPreviewImage(
    CoordinatorEntity[FrameArtCalendarCoordinator],
    ImageEntity,
):
    """Exponerar den senast renderade JPEG-väggkalendern direkt i Home Assistant."""

    _attr_has_entity_name = True
    _attr_translation_key = "preview"
    _attr_content_type = "image/jpeg"
    _attr_icon = "mdi:panorama-variant-outline"

    def __init__(
        self,
        hass: HomeAssistant,
        entry: FrameArtCalendarConfigEntry,
        coordinator: FrameArtCalendarCoordinator,
    ) -> None:
        """Initierar både CoordinatorEntity och ImageEntity med enhetskoppling."""
        CoordinatorEntity.__init__(self, coordinator)
        ImageEntity.__init__(self, hass)
        self._attr_unique_id = f"{entry.entry_id}_preview"
        self._attr_device_info = build_device_info(entry)
        if coordinator.data is not None:
            self._attr_image_last_updated = coordinator.data.rendered_at

    @callback
    def _handle_coordinator_update(self) -> None:
        """Uppdaterar bildens tidsstämpel när en ny kalenderbild har renderats."""
        if self.coordinator.data is not None:
            self._attr_image_last_updated = self.coordinator.data.rendered_at
            self.__dict__.pop("image_last_updated", None)
        super()._handle_coordinator_update()

    def image(self) -> bytes | None:
        """Returnerar senast renderade JPEG-bytes synkront ur minnet."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.image_bytes

    async def async_image(self) -> bytes | None:
        """Returnerar senast renderade JPEG-bytes direkt ur minnet utan disk-I/O."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.image_bytes

"""Parking position as a device tracker."""

from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import PART_PARKING
from .coordinator import SkodaConfigEntry, dig
from .entity import SkodaEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: SkodaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if coordinator.part_known(PART_PARKING):
        async_add_entities([SkodaTracker(coordinator, "position", PART_PARKING)])


class SkodaTracker(SkodaEntity, TrackerEntity):
    """Last known parking position (no coordinates while the car is moving)."""

    _attr_translation_key = "position"
    _attr_name = None  # use the device name

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    @property
    def latitude(self) -> float | None:
        return dig(self.coordinator.vehicle, PART_PARKING, "gpsCoordinates", "latitude")

    @property
    def longitude(self) -> float | None:
        return dig(self.coordinator.vehicle, PART_PARKING, "gpsCoordinates", "longitude")

    @property
    def location_accuracy(self) -> int:
        return 0

    @property
    def entity_picture(self) -> str | None:
        return self.coordinator.vehicle.get("renderUrl")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        park = self.coordinator.vehicle.get(PART_PARKING) or {}
        return {"parking_state": park.get("state"), "address": park.get("formattedAddress")}

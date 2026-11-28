"""Base entity for the MyŠkoda Public API integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import SkodaVehicleCoordinator


class SkodaEntity(CoordinatorEntity[SkodaVehicleCoordinator]):
    """Entity bound to one vehicle (device = VIN)."""

    _attr_has_entity_name = True
    _part: str | None = None

    def __init__(self, coordinator: SkodaVehicleCoordinator, key: str, part: str | None) -> None:
        super().__init__(coordinator)
        self._part = part
        vin = coordinator.vin
        self._attr_unique_id = f"{vin}_{key}"
        vehicle = coordinator.vehicle
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, vin)},
            manufacturer=MANUFACTURER,
            name=vehicle.get("name") or f"Škoda {vin[-6:]}",
            serial_number=vin,
        )

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        if self._part is None:
            return True
        return self.coordinator.vehicle.get(self._part) is not None

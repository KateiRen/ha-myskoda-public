"""Number entities: charging limit and climatisation target temperature."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    OP_SET_CHARGING_LIMIT,
    OP_START_AC,
    OP_START_AUX,
    PART_AC,
    PART_AUX,
    PART_CHARGING,
)
from .coordinator import SkodaConfigEntry, dig
from .entity import SkodaEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: SkodaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list = []
    if coordinator.supports(OP_SET_CHARGING_LIMIT, PART_CHARGING):
        entities.append(SkodaChargeLimit(coordinator, "charge_limit", PART_CHARGING))
    if coordinator.supports(OP_START_AC, PART_AC) or coordinator.supports(OP_START_AUX, PART_AUX):
        entities.append(SkodaClimateTemperature(coordinator, "climate_temperature_setpoint", None))
    async_add_entities(entities)


class SkodaChargeLimit(SkodaEntity, NumberEntity):
    """Target state of charge (vehicles accept 50-100 in steps of 10)."""

    _attr_translation_key = "charge_limit"
    _attr_native_min_value = 50
    _attr_native_max_value = 100
    _attr_native_step = 10
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_device_class = NumberDeviceClass.BATTERY
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:battery-charging-high"

    @property
    def native_value(self) -> float | None:
        return dig(self.coordinator.vehicle, PART_CHARGING, "settings", "targetStateOfChargeInPercent")

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_command(self.coordinator.api.set_charging_limit, int(value))


class SkodaClimateTemperature(SkodaEntity, RestoreNumber):
    """Target temperature used for the next climatisation / auxiliary heating start."""

    _attr_translation_key = "climate_temperature_setpoint"
    _attr_native_min_value = 16
    _attr_native_max_value = 29.5
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) and last.native_value is not None:
            self.coordinator.ac_target_temperature = float(last.native_value)

    @property
    def native_value(self) -> float:
        return self.coordinator.default_ac_temperature()

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.ac_target_temperature = float(value)
        self.async_write_ha_state()

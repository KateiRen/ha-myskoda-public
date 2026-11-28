"""Sensors for the MyŠkoda Public API integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfLength,
    UnitOfPower,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import parse_timestamp
from .const import (
    PART_AC,
    PART_AUX,
    PART_CHARGING,
    PART_FUEL,
    PART_ODOMETER,
    PART_PARKING,
    PART_PROFILES,
    PART_VENT,
)
from .coordinator import SkodaConfigEntry, SkodaVehicleCoordinator, dig
from .entity import SkodaEntity

PARALLEL_UPDATES = 0


def _lower(value: Any) -> str | None:
    return value.lower() if isinstance(value, str) else None


def _temperature(target: Any) -> float | None:
    if not isinstance(target, dict) or target.get("value") is None:
        return None
    value = float(target["value"])
    if target.get("unit") == "FAHRENHEIT":
        value = round((value - 32) * 5 / 9, 1)
    return value


def _engine(vehicle: dict[str, Any], electric: bool) -> dict[str, Any] | None:
    """Return the primary/secondary engine range of the requested kind."""
    fuel = vehicle.get(PART_FUEL) or {}
    for key in ("primaryEngineRange", "secondaryEngineRange"):
        engine = fuel.get(key)
        if isinstance(engine, dict) and (engine.get("engineType") == "ELECTRIC") == electric:
            return engine
    return None


def _latest_capture(vehicle: dict[str, Any]) -> datetime | None:
    stamps = [
        parse_timestamp(part.get("carCapturedTimestamp"))
        for part in vehicle.values()
        if isinstance(part, dict)
    ]
    stamps = [s for s in stamps if s is not None]
    return max(stamps) if stamps else None


@dataclass(frozen=True, kw_only=True)
class SkodaSensorDescription(SensorEntityDescription):
    """Describes a sensor; value_fn receives the coordinator."""

    part: str | None
    value_fn: Callable[[SkodaVehicleCoordinator], Any]
    # Skip the entity when its part is present but the field is not
    # (fields that depend on the drivetrain, e.g. AdBlue).
    require_value: bool = False


def _v(*path: str) -> Callable[[SkodaVehicleCoordinator], Any]:
    return lambda c: dig(c.vehicle, *path)


def _ts(*path: str) -> Callable[[SkodaVehicleCoordinator], Any]:
    return lambda c: parse_timestamp(dig(c.vehicle, *path))


def _s(*path: str) -> Callable[[SkodaVehicleCoordinator], Any]:
    return lambda c: _lower(dig(c.vehicle, *path))


SENSORS: tuple[SkodaSensorDescription, ...] = (
    # ---------------------------------------------------------- charging
    SkodaSensorDescription(
        key="battery_level",
        translation_key="battery_level",
        part=PART_CHARGING,
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_v(PART_CHARGING, "status", "battery", "stateOfChargeInPercent"),
    ),
    SkodaSensorDescription(
        key="electric_range",
        translation_key="electric_range",
        part=PART_CHARGING,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_v(PART_CHARGING, "status", "battery", "remainingCruisingRangeInMeters"),
    ),
    SkodaSensorDescription(
        key="charging_state",
        translation_key="charging_state",
        part=PART_CHARGING,
        value_fn=_s(PART_CHARGING, "status", "state"),
    ),
    SkodaSensorDescription(
        key="charge_type",
        translation_key="charge_type",
        part=PART_CHARGING,
        value_fn=_s(PART_CHARGING, "status", "chargeType"),
    ),
    SkodaSensorDescription(
        key="charging_power",
        translation_key="charging_power",
        part=PART_CHARGING,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_v(PART_CHARGING, "status", "chargePowerInKw"),
    ),
    SkodaSensorDescription(
        key="charging_rate",
        translation_key="charging_rate",
        part=PART_CHARGING,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        device_class=SensorDeviceClass.SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_v(PART_CHARGING, "status", "chargingRateInKilometersPerHour"),
    ),
    SkodaSensorDescription(
        key="remaining_charging_time",
        translation_key="remaining_charging_time",
        part=PART_CHARGING,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        value_fn=_v(PART_CHARGING, "status", "remainingTimeToFullyChargedInMinutes"),
    ),
    SkodaSensorDescription(
        key="fully_charged_at",
        translation_key="fully_charged_at",
        part=PART_CHARGING,
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_ts(PART_CHARGING, "status", "fullyChargedAt"),
    ),
    SkodaSensorDescription(
        key="target_battery_level",
        translation_key="target_battery_level",
        part=PART_CHARGING,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=_v(PART_CHARGING, "settings", "targetStateOfChargeInPercent"),
    ),
    SkodaSensorDescription(
        key="charge_mode",
        translation_key="charge_mode",
        part=PART_CHARGING,
        value_fn=_s(PART_CHARGING, "settings", "preferredChargeMode"),
    ),
    SkodaSensorDescription(
        key="max_charge_current",
        translation_key="max_charge_current",
        part=PART_CHARGING,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_v(PART_CHARGING, "settings", "maxChargeCurrentAcAmpere"),
    ),
    SkodaSensorDescription(
        key="charging_care_mode",
        translation_key="charging_care_mode",
        part=PART_CHARGING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_s(PART_CHARGING, "settings", "chargingCareMode"),
    ),
    SkodaSensorDescription(
        key="charging_location",
        translation_key="charging_location",
        part=PART_PROFILES,
        value_fn=_v(PART_PROFILES, "currentVehiclePositionProfile", "name"),
    ),
    # -------------------------------------------------------------- fuel
    SkodaSensorDescription(
        key="fuel_level",
        translation_key="fuel_level",
        part=PART_FUEL,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gas-station",
        require_value=True,
        value_fn=lambda c: (_engine(c.vehicle, False) or {}).get("currentFuelLevelInPercent"),
    ),
    SkodaSensorDescription(
        key="combustion_range",
        translation_key="combustion_range",
        part=PART_FUEL,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        require_value=True,
        value_fn=lambda c: (_engine(c.vehicle, False) or {}).get("remainingRangeInKm"),
    ),
    SkodaSensorDescription(
        key="total_range",
        translation_key="total_range",
        part=PART_FUEL,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_v(PART_FUEL, "totalRangeInKm"),
    ),
    SkodaSensorDescription(
        key="adblue_range",
        translation_key="adblue_range",
        part=PART_FUEL,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        require_value=True,
        value_fn=_v(PART_FUEL, "adBlueRange"),
    ),
    # ---------------------------------------------------------- odometer
    SkodaSensorDescription(
        key="odometer",
        translation_key="odometer",
        part=PART_ODOMETER,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=_v(PART_ODOMETER, "mileageInKm"),
    ),
    # ----------------------------------------------------------- climate
    SkodaSensorDescription(
        key="climate_state",
        translation_key="climate_state",
        part=PART_AC,
        value_fn=_s(PART_AC, "state"),
    ),
    SkodaSensorDescription(
        key="climate_target_temperature",
        translation_key="climate_target_temperature",
        part=PART_AC,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        value_fn=lambda c: _temperature(dig(c.vehicle, PART_AC, "targetTemperature")),
    ),
    SkodaSensorDescription(
        key="climate_target_reached_at",
        translation_key="climate_target_reached_at",
        part=PART_AC,
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_ts(PART_AC, "estimatedReachOfTargetTemperatureAt"),
    ),
    SkodaSensorDescription(
        key="auxiliary_heating_state",
        translation_key="auxiliary_heating_state",
        part=PART_AUX,
        value_fn=_s(PART_AUX, "state"),
    ),
    SkodaSensorDescription(
        key="active_ventilation_state",
        translation_key="active_ventilation_state",
        part=PART_VENT,
        value_fn=_s(PART_VENT, "state"),
    ),
    # ----------------------------------------------------------- parking
    SkodaSensorDescription(
        key="parking_address",
        translation_key="parking_address",
        part=PART_PARKING,
        icon="mdi:map-marker",
        value_fn=_v(PART_PARKING, "formattedAddress"),
    ),
    # ------------------------------------------------------- diagnostics
    SkodaSensorDescription(
        key="last_vehicle_update",
        translation_key="last_vehicle_update",
        part=None,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: _latest_capture(c.vehicle),
    ),
    SkodaSensorDescription(
        key="api_key_expires_at",
        translation_key="api_key_expires_at",
        part=None,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.meta.api_key_expires_at,
    ),
    SkodaSensorDescription(
        key="rate_limit_remaining",
        translation_key="rate_limit_remaining",
        part=None,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:speedometer-slow",
        value_fn=lambda c: c.meta.rate_limit_remaining,
    ),
    SkodaSensorDescription(
        key="data_errors",
        translation_key="data_errors",
        part=None,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:alert-circle-outline",
        value_fn=lambda c: len(c.errors),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SkodaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities = []
    for desc in SENSORS:
        if desc.part is not None and not coordinator.part_known(desc.part):
            continue
        if (
            desc.require_value
            and coordinator.vehicle.get(desc.part) is not None
            and desc.value_fn(coordinator) is None
        ):
            continue
        entities.append(SkodaSensor(coordinator, desc))
    async_add_entities(entities)


class SkodaSensor(SkodaEntity, SensorEntity):
    entity_description: SkodaSensorDescription

    def __init__(self, coordinator: SkodaVehicleCoordinator, desc: SkodaSensorDescription) -> None:
        super().__init__(coordinator, desc.key, desc.part)
        self.entity_description = desc

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key == "data_errors":
            return {"errors": [e.get("type") for e in self.coordinator.errors]}
        if self.entity_description.key == "rate_limit_remaining":
            meta = self.coordinator.meta
            return {"limit": meta.rate_limit_limit, "reset_in_seconds": meta.rate_limit_reset}
        return None

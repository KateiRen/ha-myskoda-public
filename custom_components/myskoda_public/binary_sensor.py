"""Binary sensors for the MyŠkoda Public API integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import PART_AC, PART_CHARGING, PART_PARKING, PART_STATUS
from .coordinator import SkodaConfigEntry, SkodaVehicleCoordinator, dig
from .entity import SkodaEntity

PARALLEL_UPDATES = 0


def _map(on: set[str], off: set[str], *path: str) -> Callable[[SkodaVehicleCoordinator], Any]:
    """Map an API string to True/False; anything else (UNKNOWN, missing) -> None."""

    def fn(c: SkodaVehicleCoordinator) -> bool | None:
        value = dig(c.vehicle, *path)
        if value in on:
            return True
        if value in off:
            return False
        return None

    return fn


@dataclass(frozen=True, kw_only=True)
class SkodaBinarySensorDescription(BinarySensorEntityDescription):
    part: str
    value_fn: Callable[[SkodaVehicleCoordinator], bool | None]
    # Skip creation when the vehicle reports the field as UNSUPPORTED / absent.
    skip_if: Callable[[SkodaVehicleCoordinator], bool] | None = None


def _unsupported(*path: str) -> Callable[[SkodaVehicleCoordinator], bool]:
    return lambda c: c.vehicle.get(path[0]) is not None and dig(c.vehicle, *path) in (
        None,
        "UNSUPPORTED",
    )


BINARY_SENSORS: tuple[SkodaBinarySensorDescription, ...] = (
    # LOCK device class: on = unlocked
    SkodaBinarySensorDescription(
        key="doors_locked",
        translation_key="doors_locked",
        part=PART_STATUS,
        device_class=BinarySensorDeviceClass.LOCK,
        value_fn=_map({"NO"}, {"YES"}, PART_STATUS, "overall", "locked"),
    ),
    SkodaBinarySensorDescription(
        key="doors",
        translation_key="doors",
        part=PART_STATUS,
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=_map({"OPEN"}, {"CLOSED"}, PART_STATUS, "overall", "doors"),
    ),
    SkodaBinarySensorDescription(
        key="windows",
        translation_key="windows",
        part=PART_STATUS,
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=_map({"OPEN"}, {"CLOSED"}, PART_STATUS, "overall", "windows"),
        skip_if=_unsupported(PART_STATUS, "overall", "windows"),
    ),
    SkodaBinarySensorDescription(
        key="lights",
        translation_key="lights",
        part=PART_STATUS,
        device_class=BinarySensorDeviceClass.LIGHT,
        value_fn=_map({"ON"}, {"OFF"}, PART_STATUS, "overall", "lights"),
    ),
    SkodaBinarySensorDescription(
        key="trunk",
        translation_key="trunk",
        part=PART_STATUS,
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=_map({"OPEN"}, {"CLOSED"}, PART_STATUS, "detail", "trunk"),
    ),
    SkodaBinarySensorDescription(
        key="bonnet",
        translation_key="bonnet",
        part=PART_STATUS,
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=_map({"OPEN"}, {"CLOSED"}, PART_STATUS, "detail", "bonnet"),
    ),
    SkodaBinarySensorDescription(
        key="sunroof",
        translation_key="sunroof",
        part=PART_STATUS,
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=_map({"OPEN"}, {"CLOSED"}, PART_STATUS, "detail", "sunroof"),
        skip_if=_unsupported(PART_STATUS, "detail", "sunroof"),
    ),
    SkodaBinarySensorDescription(
        key="charging",
        translation_key="charging",
        part=PART_CHARGING,
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        value_fn=lambda c: (
            None
            if dig(c.vehicle, PART_CHARGING, "status", "state") is None
            else dig(c.vehicle, PART_CHARGING, "status", "state") == "CHARGING"
        ),
    ),
    SkodaBinarySensorDescription(
        key="plug_connected",
        translation_key="plug_connected",
        part=PART_CHARGING,
        device_class=BinarySensorDeviceClass.PLUG,
        value_fn=_map(
            {"CONNECTED"}, {"DISCONNECTED"}, PART_CHARGING, "status", "plugConnectionState"
        ),
    ),
    # LOCK device class: on = unlocked
    SkodaBinarySensorDescription(
        key="plug_locked",
        translation_key="plug_locked",
        part=PART_CHARGING,
        device_class=BinarySensorDeviceClass.LOCK,
        value_fn=_map({"UNLOCKED"}, {"LOCKED"}, PART_CHARGING, "status", "plugLockState"),
    ),
    SkodaBinarySensorDescription(
        key="in_saved_location",
        translation_key="in_saved_location",
        part=PART_CHARGING,
        device_class=BinarySensorDeviceClass.PRESENCE,
        value_fn=lambda c: dig(c.vehicle, PART_CHARGING, "isVehicleInSavedLocation"),
    ),
    SkodaBinarySensorDescription(
        key="moving",
        translation_key="moving",
        part=PART_PARKING,
        device_class=BinarySensorDeviceClass.MOVING,
        value_fn=_map({"IN_MOTION"}, {"PARKED"}, PART_PARKING, "state"),
    ),
    SkodaBinarySensorDescription(
        key="window_heating_front",
        translation_key="window_heating_front",
        part=PART_AC,
        device_class=BinarySensorDeviceClass.HEAT,
        value_fn=_map({"ON"}, {"OFF"}, PART_AC, "windowHeating", "front"),
        skip_if=_unsupported(PART_AC, "windowHeating", "front"),
    ),
    SkodaBinarySensorDescription(
        key="window_heating_rear",
        translation_key="window_heating_rear",
        part=PART_AC,
        device_class=BinarySensorDeviceClass.HEAT,
        value_fn=_map({"ON"}, {"OFF"}, PART_AC, "windowHeating", "rear"),
        skip_if=_unsupported(PART_AC, "windowHeating", "rear"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: SkodaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        SkodaBinarySensor(coordinator, desc)
        for desc in BINARY_SENSORS
        if coordinator.part_known(desc.part)
        and not (desc.skip_if and desc.skip_if(coordinator))
    )


class SkodaBinarySensor(SkodaEntity, BinarySensorEntity):
    entity_description: SkodaBinarySensorDescription

    def __init__(
        self, coordinator: SkodaVehicleCoordinator, desc: SkodaBinarySensorDescription
    ) -> None:
        super().__init__(coordinator, desc.key, desc.part)
        self.entity_description = desc

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.coordinator)

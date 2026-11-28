"""Switches for remote commands (charging, climatisation, heating, ventilation)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import time
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_SPIN,
    DOMAIN,
    OP_START_AC,
    OP_START_AUX,
    OP_START_CHARGING,
    OP_START_VENT,
    OPTIMISTIC_HOLD,
    PART_AC,
    PART_AUX,
    PART_CHARGING,
    PART_VENT,
)
from .coordinator import SkodaConfigEntry, SkodaVehicleCoordinator, dig
from .entity import SkodaEntity

PARALLEL_UPDATES = 1

AC_ACTIVE = {"COOLING", "HEATING", "HEATING_AUXILIARY", "VENTILATION"}
AUX_ACTIVE = {"PREHEATING", "HEATING_AUXILIARY", "VENTILATION"}
VENT_ACTIVE = {"PREHEATING", "VENTILATION"}


def _state_in(active: set[str], *path: str):
    """True if the reported state is active, None if unknown, else False."""

    def fn(c: SkodaVehicleCoordinator) -> bool | None:
        value = dig(c.vehicle, *path)
        if value in active:
            return True
        if value is None or value in ("UNKNOWN", "UNSUPPORTED"):
            return None
        return False

    return fn


async def _start_charging(c: SkodaVehicleCoordinator) -> None:
    await c.async_command(c.api.start_charging)


async def _stop_charging(c: SkodaVehicleCoordinator) -> None:
    await c.async_command(c.api.stop_charging)


async def _start_ac(c: SkodaVehicleCoordinator) -> None:
    await c.async_command(c.api.start_air_conditioning, c.default_ac_temperature(), "CELSIUS")


async def _stop_ac(c: SkodaVehicleCoordinator) -> None:
    await c.async_command(c.api.stop_air_conditioning)


async def _start_aux(c: SkodaVehicleCoordinator) -> None:
    spin = c.config_entry.options.get(CONF_SPIN)
    if not spin:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="spin_missing")
    await c.async_command(
        c.api.start_auxiliary_heating, spin, c.default_ac_temperature(), "CELSIUS"
    )


async def _stop_aux(c: SkodaVehicleCoordinator) -> None:
    await c.async_command(c.api.stop_auxiliary_heating)


async def _start_vent(c: SkodaVehicleCoordinator) -> None:
    await c.async_command(c.api.start_active_ventilation)


async def _stop_vent(c: SkodaVehicleCoordinator) -> None:
    await c.async_command(c.api.stop_active_ventilation)


@dataclass(frozen=True, kw_only=True)
class SkodaSwitchDescription(SwitchEntityDescription):
    part: str
    operation: str
    is_on_fn: Callable[[SkodaVehicleCoordinator], bool | None]
    on_fn: Callable[[SkodaVehicleCoordinator], Awaitable[None]]
    off_fn: Callable[[SkodaVehicleCoordinator], Awaitable[None]]


SWITCHES: tuple[SkodaSwitchDescription, ...] = (
    SkodaSwitchDescription(
        key="charging_switch",
        translation_key="charging_switch",
        part=PART_CHARGING,
        operation=OP_START_CHARGING,
        is_on_fn=lambda c: (
            None
            if dig(c.vehicle, PART_CHARGING, "status", "state") is None
            else dig(c.vehicle, PART_CHARGING, "status", "state") == "CHARGING"
        ),
        on_fn=_start_charging,
        off_fn=_stop_charging,
    ),
    SkodaSwitchDescription(
        key="air_conditioning",
        translation_key="air_conditioning",
        part=PART_AC,
        operation=OP_START_AC,
        is_on_fn=_state_in(AC_ACTIVE, PART_AC, "state"),
        on_fn=_start_ac,
        off_fn=_stop_ac,
    ),
    SkodaSwitchDescription(
        key="auxiliary_heating",
        translation_key="auxiliary_heating",
        part=PART_AUX,
        operation=OP_START_AUX,
        is_on_fn=_state_in(AUX_ACTIVE, PART_AUX, "state"),
        on_fn=_start_aux,
        off_fn=_stop_aux,
    ),
    SkodaSwitchDescription(
        key="active_ventilation",
        translation_key="active_ventilation",
        part=PART_VENT,
        operation=OP_START_VENT,
        is_on_fn=_state_in(VENT_ACTIVE, PART_VENT, "state"),
        on_fn=_start_vent,
        off_fn=_stop_vent,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: SkodaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        SkodaSwitch(coordinator, desc)
        for desc in SWITCHES
        if coordinator.supports(desc.operation, desc.part)
    )


class SkodaSwitch(SkodaEntity, SwitchEntity):
    """Switch that sends start/stop and shows the target state until the car reports back."""

    entity_description: SkodaSwitchDescription

    def __init__(self, coordinator: SkodaVehicleCoordinator, desc: SkodaSwitchDescription) -> None:
        super().__init__(coordinator, desc.key, None)
        self.entity_description = desc
        self._optimistic: bool | None = None
        self._optimistic_until = 0.0

    @property
    def is_on(self) -> bool | None:
        if self._optimistic is not None and time.monotonic() < self._optimistic_until:
            return self._optimistic
        return self.entity_description.is_on_fn(self.coordinator)

    @callback
    def _handle_coordinator_update(self) -> None:
        reported = self.entity_description.is_on_fn(self.coordinator)
        if reported == self._optimistic or time.monotonic() >= self._optimistic_until:
            self._optimistic = None
        super()._handle_coordinator_update()

    async def _run(self, target: bool, fn: Callable[[SkodaVehicleCoordinator], Awaitable[None]]) -> None:
        await fn(self.coordinator)
        self._optimistic = target
        self._optimistic_until = time.monotonic() + OPTIMISTIC_HOLD
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._run(True, self.entity_description.on_fn)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._run(False, self.entity_description.off_fn)

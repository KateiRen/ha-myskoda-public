"""Charge mode select."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import OP_SET_CHARGE_MODE, PART_CHARGING
from .coordinator import SkodaConfigEntry, dig
from .entity import SkodaEntity

PARALLEL_UPDATES = 1

KNOWN_MODES = [
    "manual",
    "timer",
    "timer_charging_with_climatisation",
    "preferred_charging_times",
    "only_own_current",
    "immediate_discharging",
    "home_storage_charging",
]


async def async_setup_entry(
    hass: HomeAssistant, entry: SkodaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if coordinator.supports(OP_SET_CHARGE_MODE, PART_CHARGING):
        async_add_entities([SkodaChargeMode(coordinator, "charge_mode_select", PART_CHARGING)])


class SkodaChargeMode(SkodaEntity, SelectEntity):
    _attr_translation_key = "charge_mode_select"
    _attr_icon = "mdi:ev-station"

    @property
    def options(self) -> list[str]:
        settings = dig(self.coordinator.vehicle, PART_CHARGING, "settings") or {}
        modes = [m.lower() for m in settings.get("availableChargeModes") or [] if isinstance(m, str)]
        current = settings.get("preferredChargeMode")
        if isinstance(current, str) and current.lower() not in modes:
            modes.append(current.lower())
        return modes or KNOWN_MODES

    @property
    def current_option(self) -> str | None:
        current = dig(self.coordinator.vehicle, PART_CHARGING, "settings", "preferredChargeMode")
        return current.lower() if isinstance(current, str) else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_command(self.coordinator.api.set_charge_mode, option.upper())

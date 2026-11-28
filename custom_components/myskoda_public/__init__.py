"""MyŠkoda Public API integration for Home Assistant.

Reads vehicle data and runs remote commands through the official
MyŠkoda Public API (https://public.api.connect.skoda-auto.cz).
"""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.const import CONF_API_KEY, CONF_SCAN_INTERVAL, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import SkodaPublicApi
from .const import CONF_SPIN, CONF_VIN, DEFAULT_SCAN_INTERVAL, DOMAIN
from .coordinator import SkodaConfigEntry, SkodaVehicleCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.DEVICE_TRACKER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ATTR_DEVICE_ID = "device_id"
ATTR_TEMPERATURE = "temperature"
ATTR_WITHOUT_EXTERNAL_POWER = "without_external_power"
ATTR_DURATION = "duration"
ATTR_START_MODE = "start_mode"
ATTR_SPIN = "spin"
ATTR_PROFILE_ID = "profile_id"
ATTR_TARGET_SOC = "target_soc"
ATTR_MIN_SOC = "min_soc"
ATTR_MIN_SOC_ENABLED = "min_soc_enabled"
ATTR_MAX_CURRENT = "max_charging_current"
ATTR_AUTO_UNLOCK = "auto_unlock_plug"

SERVICE_START_AC = "start_air_conditioning"
SERVICE_START_AUX = "start_auxiliary_heating"
SERVICE_UPDATE_PROFILE = "update_charging_profile"

SCHEMA_START_AC = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(ATTR_TEMPERATURE): vol.All(vol.Coerce(float), vol.Range(min=10, max=35)),
        vol.Optional(ATTR_WITHOUT_EXTERNAL_POWER): cv.boolean,
    }
)
SCHEMA_START_AUX = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(ATTR_TEMPERATURE): vol.All(vol.Coerce(float), vol.Range(min=10, max=35)),
        vol.Optional(ATTR_DURATION): vol.All(vol.Coerce(int), vol.Range(min=1, max=120)),
        vol.Optional(ATTR_START_MODE): vol.In(["HEATING", "VENTILATION"]),
        vol.Optional(ATTR_SPIN): cv.string,
    }
)
SCHEMA_UPDATE_PROFILE = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(ATTR_PROFILE_ID): vol.Coerce(int),
        vol.Optional(ATTR_TARGET_SOC): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
        vol.Optional(ATTR_MIN_SOC_ENABLED): cv.boolean,
        vol.Optional(ATTR_MIN_SOC): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
        vol.Optional(ATTR_MAX_CURRENT): vol.In(["REDUCED", "MAXIMUM"]),
        vol.Optional(ATTR_AUTO_UNLOCK): vol.In(["PERMANENT", "OFF"]),
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register integration-wide services."""

    def _coordinator(call: ServiceCall) -> SkodaVehicleCoordinator:
        device = dr.async_get(hass).async_get(call.data[ATTR_DEVICE_ID])
        if device:
            for entry_id in device.config_entries:
                entry = hass.config_entries.async_get_entry(entry_id)
                if entry and entry.domain == DOMAIN and hasattr(entry, "runtime_data"):
                    return entry.runtime_data
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="unknown_device"
        )

    async def start_ac(call: ServiceCall) -> None:
        coord = _coordinator(call)
        temp = call.data.get(ATTR_TEMPERATURE, coord.default_ac_temperature())
        await coord.async_command(
            coord.api.start_air_conditioning,
            temp,
            "CELSIUS",
            call.data.get(ATTR_WITHOUT_EXTERNAL_POWER),
        )

    async def start_aux(call: ServiceCall) -> None:
        coord = _coordinator(call)
        spin = call.data.get(ATTR_SPIN) or coord.config_entry.options.get(CONF_SPIN)
        if not spin:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="spin_missing")
        duration = call.data.get(ATTR_DURATION)
        await coord.async_command(
            coord.api.start_auxiliary_heating,
            spin,
            call.data.get(ATTR_TEMPERATURE),
            "CELSIUS",
            duration * 60 if duration else None,
            call.data.get(ATTR_START_MODE),
        )

    async def update_profile(call: ServiceCall) -> None:
        coord = _coordinator(call)
        profiles = (coord.vehicle.get("chargingProfiles") or {}).get("profiles") or []
        wanted = call.data.get(ATTR_PROFILE_ID)
        if wanted is None:
            wanted = ((coord.vehicle.get("chargingProfiles") or {}).get(
                "currentVehiclePositionProfile") or {}).get("id")
        profile = next((p for p in profiles if p.get("id") == wanted), None)
        if profile is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="profile_not_found"
            )
        # The vehicle applies the profile as a whole - send the complete object.
        new = {k: v for k, v in profile.items() if k in (
            "id", "name", "settings", "preferredChargingTimes", "timers")}
        settings = dict(new.get("settings") or {})
        if ATTR_TARGET_SOC in call.data:
            settings["targetStateOfChargeInPercent"] = call.data[ATTR_TARGET_SOC]
        if ATTR_MAX_CURRENT in call.data:
            settings["maxChargingCurrent"] = call.data[ATTR_MAX_CURRENT]
        if ATTR_AUTO_UNLOCK in call.data:
            settings["autoUnlockPlugWhenCharged"] = call.data[ATTR_AUTO_UNLOCK]
        if ATTR_MIN_SOC in call.data or ATTR_MIN_SOC_ENABLED in call.data:
            min_soc = dict(settings.get("minBatteryStateOfCharge") or {})
            if ATTR_MIN_SOC_ENABLED in call.data:
                min_soc["enabled"] = call.data[ATTR_MIN_SOC_ENABLED]
            if ATTR_MIN_SOC in call.data:
                min_soc["minimumBatteryStateOfChargeInPercent"] = call.data[ATTR_MIN_SOC]
            settings["minBatteryStateOfCharge"] = min_soc
        new["settings"] = settings
        new.setdefault("preferredChargingTimes", [])
        new.setdefault("timers", [])
        await coord.async_command(coord.api.update_charging_profile, new)

    hass.services.async_register(DOMAIN, SERVICE_START_AC, start_ac, schema=SCHEMA_START_AC)
    hass.services.async_register(DOMAIN, SERVICE_START_AUX, start_aux, schema=SCHEMA_START_AUX)
    hass.services.async_register(
        DOMAIN, SERVICE_UPDATE_PROFILE, update_profile, schema=SCHEMA_UPDATE_PROFILE
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SkodaConfigEntry) -> bool:
    """Set up one vehicle from a config entry."""
    api = SkodaPublicApi(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    coordinator = SkodaVehicleCoordinator(
        hass,
        entry,
        api,
        entry.data[CONF_VIN],
        entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: SkodaConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SkodaConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

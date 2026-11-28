"""Constants for the MyŠkoda Public API integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "myskoda_public"
MANUFACTURER: Final = "Škoda"

API_BASE_URL: Final = "https://public.api.connect.skoda-auto.cz"
PROBLEM_BASE: Final = "https://public.api.connect.skoda-auto.cz/problems/"

CONF_VIN: Final = "vin"
CONF_SPIN: Final = "spin"
CONF_REFRESH_AFTER_COMMAND: Final = "refresh_after_command"

# The public API allows 20 requests per hour per VIN (documented as "not final").
# Polling every 10 minutes uses 6 requests/hour and leaves room for commands.
DEFAULT_SCAN_INTERVAL: Final = 600
MIN_SCAN_INTERVAL: Final = 300
MAX_SCAN_INTERVAL: Final = 3600

# Delay before re-reading the vehicle after a remote command (seconds).
COMMAND_REFRESH_DELAY: Final = 90
# How long an optimistic switch state is kept after a command (seconds).
OPTIMISTIC_HOLD: Final = 180

DEFAULT_AC_TEMPERATURE: Final = 21.0

# Remote operation names as listed in vehicle.operations[].name
OP_START_CHARGING: Final = "startCharging"
OP_STOP_CHARGING: Final = "stopCharging"
OP_SET_CHARGING_LIMIT: Final = "setChargingLimit"
OP_SET_CHARGE_MODE: Final = "setChargeMode"
OP_UPDATE_CHARGING_PROFILE: Final = "updateChargingProfile"
OP_START_AC: Final = "startAirConditioning"
OP_STOP_AC: Final = "stopAirConditioning"
OP_START_AUX: Final = "startAuxiliaryHeating"
OP_STOP_AUX: Final = "stopAuxiliaryHeating"
OP_START_VENT: Final = "startActiveVentilation"
OP_STOP_VENT: Final = "stopActiveVentilation"

# Parts of the vehicle response (also the values of the `include` parameter)
PART_INFO: Final = "info"
PART_STATUS: Final = "status"
PART_FUEL: Final = "fuelStatus"
PART_ODOMETER: Final = "odometer"
PART_PARKING: Final = "parkingPosition"
PART_AC: Final = "airConditioning"
PART_AUX: Final = "auxiliaryHeating"
PART_VENT: Final = "activeVentilation"
PART_CHARGING: Final = "charging"
PART_PROFILES: Final = "chargingProfiles"
PART_OPERATIONS: Final = "operations"

# Prefix used in VehicleError.type for each part
PART_ERROR_PREFIX: Final = {
    PART_STATUS: "VEHICLE_STATUS",
    PART_FUEL: "FUEL_STATUS",
    PART_ODOMETER: "ODOMETER",
    PART_PARKING: "PARKING_POSITION",
    PART_AC: "AIR_CONDITIONING",
    PART_AUX: "AUXILIARY_HEATING",
    PART_VENT: "ACTIVE_VENTILATION",
    PART_CHARGING: "CHARGING",
    PART_PROFILES: "CHARGING_PROFILES",
    PART_OPERATIONS: "OPERATIONS",
}

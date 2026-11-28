"""Data update coordinator for one Škoda vehicle."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    ResponseMeta,
    SkodaApiError,
    SkodaAuthError,
    SkodaConnectionError,
    SkodaNotFoundError,
    SkodaOperationError,
    SkodaPublicApi,
    SkodaRateLimitError,
)
from .const import (
    COMMAND_REFRESH_DELAY,
    CONF_REFRESH_AFTER_COMMAND,
    DEFAULT_AC_TEMPERATURE,
    DOMAIN,
    PART_ERROR_PREFIX,
)

_LOGGER = logging.getLogger(__name__)

type SkodaConfigEntry = ConfigEntry[SkodaVehicleCoordinator]


def dig(data: Any, *path: str) -> Any:
    """Safely read a nested value."""
    for key in path:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


class SkodaVehicleCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls GET /api/v1/vehicles/{vin} and executes remote commands."""

    config_entry: SkodaConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SkodaConfigEntry,
        api: SkodaPublicApi,
        vin: str,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {vin[-6:]}",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.api = api
        self.vin = vin
        self._refresh_unsub: CALLBACK_TYPE | None = None
        # Target temperature used when starting climatisation (number entity).
        self.ac_target_temperature: float | None = None

    # ----------------------------------------------------------------- data
    @property
    def vehicle(self) -> dict[str, Any]:
        return (self.data or {}).get("vehicle") or {}

    @property
    def errors(self) -> list[dict[str, Any]]:
        return (self.data or {}).get("errors") or []

    @property
    def meta(self) -> ResponseMeta:
        return self.api.meta.get(self.vin, ResponseMeta())

    @property
    def operations(self) -> set[str] | None:
        """Supported remote operations, or None if they could not be determined."""
        ops = self.vehicle.get("operations")
        if ops is None:
            return None
        return {op.get("name") for op in ops if isinstance(op, dict)}

    def supports(self, operation: str, fallback_part: str | None = None) -> bool:
        """Whether the vehicle supports a remote operation."""
        ops = self.operations
        if ops is not None:
            return operation in ops
        # Operations unknown: assume supported when the related data part exists.
        return fallback_part is not None and self.part_known(fallback_part)

    def part_known(self, part: str) -> bool:
        """True if the part is present, or temporarily missing (error not *_UNSUPPORTED)."""
        if self.vehicle.get(part) is not None:
            return True
        prefix = PART_ERROR_PREFIX.get(part)
        if prefix is None:
            return False
        return any(
            str(err.get("type", "")).startswith(prefix + "_")
            and not str(err.get("type", "")).endswith("_UNSUPPORTED")
            for err in self.errors
        )

    def default_ac_temperature(self) -> float:
        if self.ac_target_temperature is not None:
            return self.ac_target_temperature
        target = dig(self.vehicle, "airConditioning", "targetTemperature")
        if isinstance(target, dict) and target.get("value") is not None:
            value = float(target["value"])
            if target.get("unit") == "FAHRENHEIT":
                value = round((value - 32) * 5 / 9, 1)
            return value
        return DEFAULT_AC_TEMPERATURE

    # --------------------------------------------------------------- update
    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self.api.get_vehicle(self.vin)
        except SkodaAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SkodaRateLimitError as err:
            wait = f" Retry in {err.retry_after}s." if err.retry_after else ""
            raise UpdateFailed(f"Rate limit reached ({err.problem}).{wait}") from err
        except SkodaNotFoundError as err:
            raise UpdateFailed(f"Vehicle {self.vin} not found") from err
        except SkodaConnectionError as err:
            raise UpdateFailed(f"Connection error: {err.detail}") from err
        except SkodaApiError as err:
            raise UpdateFailed(str(err)) from err
        for err in data.get("errors", []):
            _LOGGER.debug("%s: partial data - %s", self.vin, err)
        return data

    # ------------------------------------------------------------- commands
    async def async_command(
        self, func: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any
    ) -> None:
        """Run a remote command, translate errors and schedule a refresh."""
        try:
            await func(self.vin, *args, **kwargs)
        except SkodaAuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except SkodaRateLimitError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                translation_placeholders={"retry": str(err.retry_after or "?")},
            ) from err
        except SkodaOperationError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="operation_failed",
                translation_placeholders={"detail": err.detail or err.problem or str(err.status)},
            ) from err
        except SkodaApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"detail": str(err)},
            ) from err
        self._schedule_refresh_after_command()

    @callback
    def _schedule_refresh_after_command(self) -> None:
        if not self.config_entry.options.get(CONF_REFRESH_AFTER_COMMAND, True):
            return
        if self._refresh_unsub:
            self._refresh_unsub()

        @callback
        def _refresh(_now: Any) -> None:
            self._refresh_unsub = None
            self.hass.async_create_task(self.async_request_refresh())

        self._refresh_unsub = async_call_later(self.hass, COMMAND_REFRESH_DELAY, _refresh)

    async def async_shutdown(self) -> None:
        if self._refresh_unsub:
            self._refresh_unsub()
            self._refresh_unsub = None
        await super().async_shutdown()

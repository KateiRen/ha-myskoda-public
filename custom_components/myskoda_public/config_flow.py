"""Config flow for the MyŠkoda Public API integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_API_KEY, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    SkodaApiError,
    SkodaAuthError,
    SkodaConnectionError,
    SkodaNotFoundError,
    SkodaPublicApi,
    SkodaRateLimitError,
)
from .const import (
    CONF_REFRESH_AFTER_COMMAND,
    CONF_SPIN,
    CONF_VIN,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    PART_INFO,
)

_LOGGER = logging.getLogger(__name__)

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _normalise_vin(vin: str) -> str:
    return "".join(vin.split()).upper()


class SkodaPublicConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow: one entry per vehicle (VIN)."""

    VERSION = 1

    async def _validate(self, api_key: str, vin: str) -> tuple[str | None, dict[str, Any]]:
        api = SkodaPublicApi(async_get_clientsession(self.hass), api_key)
        try:
            data = await api.get_vehicle(vin, include=[PART_INFO])
        except SkodaAuthError as err:
            return ("vin_not_authorized" if err.status == 403 else "invalid_auth"), {}
        except SkodaNotFoundError:
            return "vin_not_found", {}
        except SkodaRateLimitError:
            return "rate_limited", {}
        except SkodaConnectionError:
            return "cannot_connect", {}
        except SkodaApiError:
            _LOGGER.exception("Unexpected API error during setup")
            return "unknown", {}
        return None, data["vehicle"]

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            vin = _normalise_vin(user_input[CONF_VIN])
            api_key = user_input[CONF_API_KEY].strip()
            if len(vin) != 17:
                errors[CONF_VIN] = "invalid_vin"
            else:
                await self.async_set_unique_id(vin)
                self._abort_if_unique_id_configured()
                error, vehicle = await self._validate(api_key, vin)
                if error:
                    errors["base"] = error
                else:
                    return self.async_create_entry(
                        title=vehicle.get("name") or f"Škoda {vin}",
                        data={CONF_API_KEY: api_key, CONF_VIN: vin},
                        options={CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL},
                    )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): PASSWORD,
                    vol.Required(CONF_VIN): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            error, _ = await self._validate(api_key, entry.data[CONF_VIN])
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: api_key}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): PASSWORD}),
            description_placeholders={"vin": entry.data[CONF_VIN]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return SkodaPublicOptionsFlow()


class SkodaPublicOptionsFlow(OptionsFlow):
    """Polling interval, S-PIN and refresh behaviour."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            data = dict(user_input)
            data[CONF_SCAN_INTERVAL] = int(data[CONF_SCAN_INTERVAL])
            if not data.get(CONF_SPIN):
                data.pop(CONF_SPIN, None)
            return self.async_create_entry(data=data)

        opts = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=60,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                    vol.Required(
                        CONF_REFRESH_AFTER_COMMAND,
                        default=opts.get(CONF_REFRESH_AFTER_COMMAND, True),
                    ): BooleanSelector(),
                    vol.Optional(
                        CONF_SPIN,
                        description={"suggested_value": opts.get(CONF_SPIN)},
                    ): PASSWORD,
                }
            ),
        )

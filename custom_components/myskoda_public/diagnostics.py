"""Diagnostics with personal data redacted."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from .const import CONF_SPIN, CONF_VIN
from .coordinator import SkodaConfigEntry

TO_REDACT = {
    CONF_API_KEY,
    CONF_SPIN,
    CONF_VIN,
    "licensePlate",
    "latitude",
    "longitude",
    "formattedAddress",
    "renderUrl",
    "name",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SkodaConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    meta = asdict(coordinator.meta)
    if meta.get("api_key_expires_at"):
        meta["api_key_expires_at"] = meta["api_key_expires_at"].isoformat()
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "response_meta": meta,
        "data": async_redact_data(coordinator.data or {}, TO_REDACT),
    }

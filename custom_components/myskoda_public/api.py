"""Async client for the MyŠkoda Public API.

API reference: https://public.api.connect.skoda-auto.cz/docs/swagger-ui/index.html
Authentication: API key (created in the MyŠkoda app) in the ``X-API-Key`` header.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import Any

import aiohttp

from .const import API_BASE_URL, PROBLEM_BASE

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = 60  # remote commands can take a while (API may answer 504)


class SkodaApiError(Exception):
    """Generic API error (RFC 9457 problem detail)."""

    def __init__(
        self,
        status: int,
        problem_type: str | None = None,
        title: str | None = None,
        detail: str | None = None,
        retry_after: int | None = None,
    ) -> None:
        self.status = status
        self.problem_type = problem_type
        self.problem = (problem_type or "").removeprefix(PROBLEM_BASE)
        self.title = title
        self.detail = detail
        self.retry_after = retry_after
        super().__init__(
            f"HTTP {status}: {title or ''} {detail or ''} ({self.problem or 'about:blank'})".strip()
        )


class SkodaConnectionError(SkodaApiError):
    """Network problem or timeout."""

    def __init__(self, message: str) -> None:
        super().__init__(0, None, "Connection error", message)


class SkodaAuthError(SkodaApiError):
    """API key invalid, expired (401) or not authorised for the VIN (403)."""


class SkodaRateLimitError(SkodaApiError):
    """429 - quota exhausted or vehicle not accepting requests."""


class SkodaOperationError(SkodaApiError):
    """422 / 403 operation-not-authorized - the vehicle cannot run the command."""


class SkodaNotFoundError(SkodaApiError):
    """404 - unknown VIN (or charging profile)."""


@dataclass
class ResponseMeta:
    """Metadata from response headers."""

    api_key_expires_at: datetime | None = None
    rate_limit_limit: int | None = None
    rate_limit_remaining: int | None = None
    rate_limit_reset: int | None = None
    extra: dict[str, str] = field(default_factory=dict)


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def parse_timestamp(value: Any) -> datetime | None:
    """Parse ISO 8601 timestamps such as ``2021-06-01T12:00Z``."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


class SkodaPublicApi:
    """Thin async wrapper around the public REST endpoints."""

    def __init__(
        self, session: aiohttp.ClientSession, api_key: str, base_url: str = API_BASE_URL
    ) -> None:
        self._session = session
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self.meta: dict[str, ResponseMeta] = {}

    # ------------------------------------------------------------------ core
    async def _request(
        self,
        method: str,
        vin: str,
        path: str = "",
        *,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        url = f"{self._base_url}/api/v1/vehicles/{vin}{path}"
        headers = {
            "X-API-Key": self._api_key,
            "Accept": "application/json, application/problem+json",
        }
        try:
            async with self._session.request(
                method,
                url,
                headers=headers,
                params=params,
                json=json,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                self._store_meta(vin, resp.headers)
                body: Any = None
                if resp.content_length != 0:
                    try:
                        body = await resp.json(content_type=None)
                    except (ValueError, aiohttp.ContentTypeError):
                        body = None
                if resp.status < 400:
                    return body if isinstance(body, dict) else None
                raise self._error(resp.status, body, resp.headers)
        except asyncio.TimeoutError as err:
            raise SkodaConnectionError(f"Timeout calling {method} {path or '/'}") from err
        except aiohttp.ClientError as err:
            raise SkodaConnectionError(str(err)) from err

    def _store_meta(self, vin: str, headers: Any) -> None:
        meta = self.meta.setdefault(vin, ResponseMeta())
        if (exp := parse_timestamp(headers.get("X-API-Key-Expires-At"))) is not None:
            meta.api_key_expires_at = exp
        if (val := _int(headers.get("RateLimit-Limit"))) is not None:
            meta.rate_limit_limit = val
        if (val := _int(headers.get("RateLimit-Remaining"))) is not None:
            meta.rate_limit_remaining = val
        if (val := _int(headers.get("RateLimit-Reset"))) is not None:
            meta.rate_limit_reset = val

    @staticmethod
    def _error(status: int, body: Any, headers: Any) -> SkodaApiError:
        body = body if isinstance(body, dict) else {}
        args = (
            status,
            body.get("type"),
            body.get("title"),
            body.get("detail"),
            _int(headers.get("Retry-After")),
        )
        ptype = (body.get("type") or "").removeprefix(PROBLEM_BASE)
        if status == 401 or (status == 403 and ptype == "api-key-not-authorized"):
            return SkodaAuthError(*args)
        if status == 403 or status == 422:
            return SkodaOperationError(*args)
        if status == 429:
            return SkodaRateLimitError(*args)
        if status == 404:
            return SkodaNotFoundError(*args)
        return SkodaApiError(*args)

    # ------------------------------------------------------------------ read
    async def get_vehicle(self, vin: str, include: list[str] | None = None) -> dict[str, Any]:
        """GET /api/v1/vehicles/{vin} - vehicle and its current state."""
        params = {"include": ",".join(include)} if include else None
        data = await self._request("GET", vin, params=params)
        if not data or "vehicle" not in data:
            raise SkodaApiError(200, None, "Unexpected response", "No vehicle in response")
        data.setdefault("errors", [])
        return data

    # -------------------------------------------------------------- charging
    async def start_charging(self, vin: str) -> None:
        await self._request("POST", vin, "/charging/start")

    async def stop_charging(self, vin: str) -> None:
        await self._request("POST", vin, "/charging/stop")

    async def set_charging_limit(self, vin: str, percent: int) -> None:
        await self._request(
            "PUT", vin, "/charging/limit", json={"targetStateOfChargeInPercent": int(percent)}
        )

    async def set_charge_mode(self, vin: str, mode: str) -> None:
        await self._request("PUT", vin, "/charging/mode", json={"chargeMode": mode})

    async def update_charging_profile(self, vin: str, profile: dict[str, Any]) -> None:
        """PUT the complete profile (as returned in chargingProfiles.profiles[])."""
        await self._request("PUT", vin, f"/charging-profiles/{int(profile['id'])}", json=profile)

    # ------------------------------------------------------ air conditioning
    async def start_air_conditioning(
        self,
        vin: str,
        temperature: float | None = None,
        unit: str = "CELSIUS",
        without_external_power: bool | None = None,
    ) -> None:
        body: dict[str, Any] = {}
        if temperature is not None:
            body["targetTemperature"] = {"value": float(temperature), "unit": unit}
        if without_external_power is not None:
            body["airConditioningWithoutExternalPower"] = bool(without_external_power)
        await self._request("POST", vin, "/air-conditioning/start", json=body)

    async def stop_air_conditioning(self, vin: str) -> None:
        await self._request("POST", vin, "/air-conditioning/stop")

    async def start_auxiliary_heating(
        self,
        vin: str,
        spin: str,
        temperature: float | None = None,
        unit: str = "CELSIUS",
        duration_seconds: int | None = None,
        start_mode: str | None = None,
    ) -> None:
        body: dict[str, Any] = {"spin": str(spin)}
        if temperature is not None:
            body["targetTemperature"] = {"value": float(temperature), "unit": unit}
        if duration_seconds is not None:
            body["durationInSeconds"] = int(duration_seconds)
        if start_mode:
            body["startMode"] = start_mode
        await self._request("POST", vin, "/auxiliary-heating/start", json=body)

    async def stop_auxiliary_heating(self, vin: str) -> None:
        await self._request("POST", vin, "/auxiliary-heating/stop")

    async def start_active_ventilation(self, vin: str) -> None:
        await self._request("POST", vin, "/active-ventilation/start")

    async def stop_active_ventilation(self, vin: str) -> None:
        await self._request("POST", vin, "/active-ventilation/stop")

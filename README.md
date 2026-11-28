# MyŠkoda Public API – Home Assistant custom integration

Custom integration for the **official MyŠkoda Public API**
(`https://public.api.connect.skoda-auto.cz`, API v1 – see the
[Swagger reference](https://public.api.connect.skoda-auto.cz/docs/swagger-ui/index.html)).

It reads the vehicle state from `GET /api/v1/vehicles/{vin}` and exposes the remote
commands of the API (charging, climatisation, auxiliary heating, active ventilation,
charging limit, charge mode, charging profiles).

> Škoda provides the Public API for **personal, non-commercial use only**.

## Requirements

* Home Assistant 2024.12 or newer
* MyŠkoda app (v8.16+) with an **API key** (app → API key management). The key is bound
  to the vehicles you select and **expires** – the integration shows the expiry date and
  starts a re-authentication flow when the key is rejected.
* The **VIN** of each vehicle (the API has no "list vehicles" endpoint).

## Installation

**HACS (custom repository):** put this folder in a Git repository, add it in HACS →
*Custom repositories* (type *Integration*), install, restart Home Assistant.

**Manual:** copy `custom_components/myskoda_public` into
`<config>/custom_components/`, restart Home Assistant.

Then: *Settings → Devices & services → Add integration → “MyŠkoda Public API”*,
enter the API key and the VIN. Add the integration once per vehicle.

## Rate limit – please read

The API allows **20 requests per hour per vehicle** (documented as not final). Every
poll, the *Refresh data* button, every command and the automatic refresh after a
command count against it. Defaults:

| Setting | Default | Notes |
|---|---|---|
| Polling interval | 600 s (6 req/h) | minimum 300 s |
| Refresh after command | on | one extra read 90 s after a command |

The *Remaining API requests* sensor shows the `RateLimit-Remaining` header.

## Entities

Entities are only created for data parts and remote operations your vehicle supports
(the API reports them in `vehicle.operations` / omits unsupported parts).

| Platform | Entities |
|---|---|
| Sensor | Battery level, electric range, charging state, charge type, charging power, charging rate, remaining charging time, fully charged at, target battery level, charge mode, max AC current, battery care mode, charging location, fuel level, combustion range, total range, AdBlue range, odometer, climatisation state / target temperature / target reached at, auxiliary heating state, active ventilation state, parking address, last vehicle update, API key expiry, remaining API requests, data errors |
| Binary sensor | Doors locked, doors, windows, lights, trunk, bonnet, sunroof, charging, charging cable, charging plug lock, at saved charging location, moving, front/rear window heating |
| Device tracker | Parking position (no coordinates while driving) |
| Switch | Charging, air conditioning, auxiliary heating (needs S-PIN), active ventilation |
| Number | Charging limit (50–100 % in 10 % steps), climatisation temperature (used for the next start) |
| Select | Charge mode (values offered by the vehicle) |
| Button | Refresh data |

Switches show the requested state for up to 3 minutes until the car confirms it.

## Actions (services)

* `myskoda_public.start_air_conditioning` – `device_id`, optional `temperature` (°C),
  `without_external_power`
* `myskoda_public.start_auxiliary_heating` – `device_id`, optional `temperature`,
  `duration` (minutes), `start_mode` (`HEATING`/`VENTILATION`), `spin`
  (defaults to the S-PIN stored in the options)
* `myskoda_public.update_charging_profile` – `device_id`, optional `profile_id`
  (default: profile of the current location), `target_soc`, `min_soc_enabled`,
  `min_soc`, `max_charging_current`, `auto_unlock_plug`. The full profile is read from
  the last vehicle data, changed and sent back as a whole, as the API requires.

Example:

```yaml
action: myskoda_public.start_air_conditioning
data:
  device_id: 0123456789abcdef0123456789abcdef
  temperature: 21.5
```

## Options

*Polling interval*, *Refresh after command* and *S-PIN*. The S-PIN is only needed for
auxiliary heating and is stored in Home Assistant's config entry storage like the API key.

## Error handling

| API answer | Behaviour |
|---|---|
| 401 `api-key-expired` / 403 `api-key-not-authorized` | entities unavailable, re-authentication flow started |
| 422 `operation-not-supported` / `operation-disabled` | command fails with the API's explanation |
| 429 `rate-limit-exceeded` / `vehicle-not-accepting-requests` | poll / command fails, retried at the next interval |
| 200 with `errors[]` | partial data; affected entities become unavailable, the *Data errors* sensor lists the codes |

Diagnostics (device page → *Download diagnostics*) redact the API key, S-PIN, VIN,
licence plate, GPS position and address.

## Not available in the public API

Lock/unlock, honk & flash, wake-up, service/inspection data and push events are not part
of the public API and therefore not supported.

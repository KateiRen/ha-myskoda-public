# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-11-28

### Added
- First release for the MyŠkoda Public API v1 (API key in `X-API-Key`).
- Config flow per vehicle (API key + VIN), re-authentication when the key expires,
  options for polling interval, refresh after command and S-PIN.
- Sensors, binary sensors, device tracker, switches (charging, air conditioning,
  auxiliary heating, active ventilation), charging limit, climatisation temperature,
  charge mode select, refresh button.
- Actions `start_air_conditioning`, `start_auxiliary_heating`, `update_charging_profile`.
- Diagnostics with personal data redacted; English and German translations.

[Unreleased]: https://github.com/kateiren/ha-myskoda-public/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/kateiren/ha-myskoda-public/releases/tag/v0.1.0

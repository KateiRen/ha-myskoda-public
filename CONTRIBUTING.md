# Contributing / maintaining

## Local development

1. Run a test Home Assistant (e.g. the devcontainer of
   [integration_blueprint](https://github.com/ludeeus/integration_blueprint) or a
   `homeassistant/home-assistant` Docker container) and mount
   `custom_components/myskoda_public` into its `config/custom_components/`.
2. Enable debug logging:

   ```yaml
   logger:
     logs:
       custom_components.myskoda_public: debug
   ```
3. Mind the API quota (20 requests/hour per vehicle) while testing.
4. Before pushing: `ruff check custom_components` (the Lint check runs the same).

## Releasing a new version

1. Update `version` in `custom_components/myskoda_public/manifest.json`.
2. Move the `[Unreleased]` notes in `CHANGELOG.md` under the new version.
3. Commit, push, wait for the **Validate** and **Lint** checks to pass.
4. On GitHub: *Releases → Draft a new release*, tag `vX.Y.Z` (same as the manifest),
   paste the changelog section, *Publish*. The **Release** workflow checks the version and
   attaches `myskoda_public.zip`. HACS users then get an update notification.

Versioning: patch (0.1.1) for fixes, minor (0.2.0) for new features, major (1.0.0) when
config or entity IDs change in a breaking way.

## Following API changes

Škoda lists API changes in its changelog: https://public.api.connect.skoda-auto.cz/docs/changelog.
The API reference is https://public.api.connect.skoda-auto.cz/docs/swagger-ui/index.html.

## Rules

- Never commit an API key, S-PIN, VIN, licence plate or location.
- Do not use Škoda or Home Assistant logos in `brand/`.

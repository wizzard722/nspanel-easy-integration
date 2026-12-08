# 0002. Use the NSPanel Easy firmware and API contract unchanged

- Status: Accepted, amended by [ADR 0023](0023-driver-for-the-custom-firmware.md)
- Date: 2026-12-06

## Context

The firmware and the blueprint share a contract: events (`esphome.nspanel_easy` with a `type`), actions
(`esphome.<prefix>_component_text_list`, `_api_subscribe`, ...) and an API version. In November 2026 that version
went from 1 to 4. Firmware of our own would cut us off from the upstream improvements.

## Decision

We use the upstream firmware unchanged. The integration reports itself as blueprint version
`COMPAT_BLUEPRINT_VERSION` and speaks `API_VERSION`, both pinned in `const.py`. On a mismatch the integration stops
for that panel and creates a Repairs issue, like the blueprint.

## Consequences

- Upstream firmware updates work right away, as long as the API major version stays the same.
- For a new API major version the integration has to be updated first; until then, don't update the firmware.

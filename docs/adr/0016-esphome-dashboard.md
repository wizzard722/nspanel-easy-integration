# 0016. The panel's ESPHome configuration through the ESPHome dashboard

- Status: Accepted
- Date: 2026-12-07

## Context

The firmware of a panel is built from a YAML file in the ESPHome add-on (now *ESPHome Device Builder*). Which
NSPanel Easy add-ons a panel has (climate, cover, Bluetooth proxy, ...) and which ESPHome version runs on it
are only visible there. Users want to see that per panel on the NSPanels page, switch add-ons on and off, and
build and install the firmware with a progress bar.

Home Assistant's ESPHome integration already keeps a connection to the add-on's dashboard (it uses it for
firmware updates). The current Device Builder offers a websocket API (`/ws`) with commands such as
`devices/get_config`, `devices/update_config`, `firmware/install` and job progress (0-100, parsed from
ninja/PlatformIO/esptool output). It still serves the legacy endpoints Home Assistant uses (`/devices`,
`/json-config`, `/compile`, `/upload`).

## Decision

- The integration uses the dashboard Home Assistant's ESPHome integration knows
  (`homeassistant.components.esphome.dashboard.async_get_dashboard`); no own address, port or password.
- The panel's configuration is found by its ESPHome node name (from the ESPHome config entry, else the action
  prefix).
- The raw YAML is read with `devices/get_config` (falling back to the old dashboard's `/edit`) and parsed on the
  server. Only the add-on list, a fixed list of harmless substitutions, the package source and ref, and the
  framework (from `/json-config`) are sent to the browser. Passwords, keys and Wi-Fi names never leave Home
  Assistant.
- Reading is admins-only (`nspanel_easy/panel/esphome`).
- Switching add-ons (v0.19) writes through `devices/update_config` with `expected` (the text that was read), so
  a change made elsewhere in the meantime is never overwritten; the last five versions are kept in Home
  Assistant's storage.
- Building and installing (v0.21) uses `firmware/install` (a compile job and an upload job that waits for it)
  and follows both on one websocket connection with `firmware/follow_jobs`; the Device Builder's own progress
  percentage per job is shown, compiling counting for 90% of the bar. The state lives in memory per panel, so
  the page can be closed and opened again.

## Consequences

- Works without setup when the ESPHome add-on runs; without a dashboard the tab says so.
- The Device Builder's `/ws` API is young and may change; the integration falls back where it can and shows
  *unreachable* instead of failing.
- `homeassistant.components.esphome.dashboard` is internal to Home Assistant; a change there needs a new
  release.

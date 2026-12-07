# 0022. Write a missing ESPHome configuration

- Status: Accepted
- Date: 2026-12-07

## Context

A panel can run NSPanel Easy and be known to Home Assistant while the ESPHome dashboard has no YAML file for
it (flashed from another machine, a lost file, a new dashboard). Without that file the ESPHome tab (ADR 0016)
can show nothing and the panel cannot be built or updated from the NSPanels page. The upstream install guide
tells users to create a device in the dashboard, copy its key into `secrets.yaml` and paste a fixed YAML.

The Device Builder's websocket API has `devices/create` (with `file_content`, refuses an existing file),
`config/get_secrets` (names only) and `config/set_secret` (one key, optionally only when absent).

## Decision

When the dashboard has no configuration for a panel, the ESPHome tab offers to write one:

- The file is the upstream install guide's YAML: `device_name` is the node name from Home Assistant's ESPHome
  config entry (so the panel keeps its host name), the friendly name is the device name, the language follows
  Home Assistant's language (changeable), the remote package `edwardtfn/NSPanel-Easy` at `ref: latest`, and the
  add-ons and climate relays chosen in the same form as for an existing file (the same validation).
- No secret is ever written into the YAML. Wi-Fi is `!secret wifi_ssid` / `!secret wifi_password`; the form
  refuses when those are missing in `secrets.yaml`. The API key is `!secret api_encryption_key_<node>`: an
  existing secret is kept; otherwise the key Home Assistant already uses for the panel is stored (so nothing
  changes on the next install), else a new random key (Home Assistant's ESPHome integration fetches it from the
  dashboard when the panel asks for it).
- OTA encryption and an OTA password are left at the upstream defaults; changing them needs the migration steps
  of the upstream docs.
- Only the Device Builder can do this; with an older dashboard the form is not offered.

## Consequences

- Panels without a file can be built and updated from the NSPanels page after one click.
- The integration writes to `secrets.yaml`, but only a new key under its own name and never overwriting.
- Secret values never reach the browser: the page only sees secret names and which key source is used.

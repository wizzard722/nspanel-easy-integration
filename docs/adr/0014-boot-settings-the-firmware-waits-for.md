# 0014. Always send the boot settings the firmware waits for

- Status: Accepted
- Date: 2026-12-07

## Context

The NSPanel Easy firmware only calls itself ready (`is_blueprint_fully_ready`) after the blueprint sent its
version, the home page settings (`custom_buttons_font`) and the hardware button settings (`buttons_bars_pages`).
Until then it shows an orange Home Assistant icon next to the clock instead of the Wi-Fi icon. Up to v0.6 the
integration did not send the last two, so panels on the integration were never "ready", even though everything
else worked.

## Decision

`hardware.boot_calls` sends, at every boot and resync, the same values the blueprint sends in its hardware and
home sections: home buttons font and confirm mask, relay icons and colours, `relay_settings` (local control and
fallback), bar colours, which buttons have a bar, the bar and label pages, the button states, label colours and
labels. When a profile sets nothing, the blueprint's defaults are sent, so the firmware is always ready. The
coordinator follows the entities of the hardware buttons and sends `hw_bt_left` / `hw_bt_right` when they change,
as the blueprint does. A click on a hardware button whose entity is the panel's own relay is left to the panel
(it switches the relay locally).

## Consequences

- Panels show the Wi-Fi icon and hardware button bars/labels without the blueprint.
- When upstream adds a new readiness flag, the panel goes back to "not ready": a port of a new upstream release
  must look at `is_blueprint_fully_ready` in each new release.

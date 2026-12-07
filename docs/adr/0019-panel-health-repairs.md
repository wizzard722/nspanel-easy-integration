# 0019. Panel health in Repairs

- Status: Accepted
- Date: 2026-12-07

## Context

With 12 panels a dead or outdated panel is easy to miss. Paul asked (v0.24) for a Home Assistant notice when a
panel goes offline or runs older firmware. Repairs already report an incompatible firmware/API (`version_*`).

## Decision

- `health.py` keeps two warnings per panel in the issue registry, not fixable, that clear themselves:
  - `offline_<device>`: the panel's ESPHome entities have been unavailable for 15 minutes (`OFFLINE_AFTER`).
    A shorter outage, such as a restart or a firmware install, raises nothing.
  - `update_<device>`: the firmware is older than the newest release from ADR 0018, with a link to the release
    and to the NSPanels page. It is checked again when the release check finishes and when the device's
    registry entry changes (a new `sw_version` after an install).
- Removing a panel's entry removes its issues; unloading only stops the timer.

## Consequences

- Problems show up in Settings → Repairs, where HA users already look, and on the mobile app.
- No own notifications or settings to maintain; the cost is no per-panel opt-out for now.

# 0015. Details pages from entity snapshots, and which panel actions are carried out

- Status: Accepted
- Date: 2026-12-07

## Context

Since upstream issue #636 the NSPanel Easy firmware draws the entity details pages (light, cover, fan, media,
climate, ...) itself, from a snapshot of the entity that the blueprint sends (`entity_snapshot`: state, name and
a fixed list of attributes per domain). What the user does on such a page comes back as an `action_call` event
with an action, the entity and optionally a key and value; the blueprint calls that action with few checks.
The blueprint polls with wait templates to find out when to send a new snapshot.

## Decision

- `details.py` holds the per-domain attribute lists and pages, copied from the blueprint, and builds the
  snapshot. The coordinator sends it when the panel reports the page change (with the entity), and again when
  the entity changes, after one second without changes (the blueprint's debounce). The fan page gets one more,
  "settled" snapshot after that. A fallback refresh runs every 60 seconds; a media player is polled every 5
  seconds and only sent when the poll changed it.
- An `action_call` is carried out only when the action's domain is the entity's own domain, and never for
  `alarm_control_panel` (the alarm page has its own event with the code). Values arrive as text and are turned
  back into numbers and booleans, except for keys that hold names (option, preset mode, ...).
- Event-driven instead of polling: no wait templates, no automation runs that stay open.

## Consequences

- A panel can only change the entity whose page it shows, in that entity's own domain.
- The attribute lists must follow upstream; a port of a new upstream release must check `snapshot_attributes`.

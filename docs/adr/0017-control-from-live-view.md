# 0017. Controlling the panel from the live view

- Status: Accepted
- Date: 2026-12-07

## Context

The *Now on panel* view (v0.12) redraws what a panel shows. Paul asked (v0.20) to tap a button or chip there and
have the configured entity react as on the real panel, and to swipe between pages like on the panel itself.
A real screenshot of the TFT is not available; the view is a drawing from the settings and HA states.

## Decision

- A tap in the view is mapped to the panel component it covers (`preview.remote_component`) and handled by the
  same code as a `button_click` event from the panel (`coordinator.async_remote_tap`), with `remote=True`.
- What differs from the panel: a hold or a details page opens Home Assistant's *more info* dialog in the
  browser instead of a details page on the panel, and the panel's own relays are switched through HA.
- Swiping only changes the page *shown in the browser*; the real panel stays where it is. *Follow panel*
  goes back to the page the panel shows.
- Anyone who may read the page may tap (`panel/tap`), because the same user can switch the entity in HA anyway.

## Consequences

- One implementation of what a tap does, so the view and the panel can't drift apart.
- The view is still a drawing: what it shows can differ from the panel when the panel missed settings.
- New tap behaviour in the coordinator must state what it does for `remote=True`.

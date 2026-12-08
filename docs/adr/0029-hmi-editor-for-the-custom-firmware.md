# 0029. An HMI editor for the custom firmware, with the firmware's own rules

- Status: Accepted
- Date: 2026-12-08

## Context

Phase 4b of the custom firmware's plan: change the screens without editing the generator. Firmware ADR 0038 made the
layout data: CI publishes `layout/layout.json` (every page and component with position, size, font and whether it
is a touch area), and the generator applies `layout/overrides.json` with checks. A component may change only its
`x`, `y`, `w`, `h` and `font`; names, types and events stay as they are, so the API and the driver keep working.

## Decision

- `custom_layout.py` fetches `layout.json` of the pinned release (`CUSTOM_REF`, ADR 0028) once per Home Assistant
  start and keeps the editor's changes in a `Store`. `check()` follows the generator: the component exists, only the
  editable fields change, the font exists, the box stays within x 0..450 (the EU bezel hides the rest) and y 0..320,
  is at least 4 x 4, and a changed touch area does not overlap another touch area on its page. `clean()` drops values
  equal to the firmware's.
- Websocket commands (admins): `nspanel_easy/custom/layout` returns the layout, the saved changes and their
  problems; `nspanel_easy/custom/layout/save` refuses changes with problems and answers the `overrides.json`.
- The General tab of the NSPanels page has an *HMI editor (custom firmware)* group: a page picker, a 480 x 320
  canvas with the bezel strip hatched, tap to select, drag to move, drag the corner to resize (2 px steps), number
  fields and a font list, a reset per component, the problems in red, *Save* and *Download overrides.json*.
- The editor does not build: the downloaded file goes into `layout/` of the firmware repository, CI builds the display
  file, and *Upload display* (ADR 0028) installs it.

## Consequences

- A layout that saves also builds; the same rules run in the browser (quick feedback), in Python (before saving)
  and in the generator (before building).
- A change of the rules in the firmware needs the same change here; the tests name each rule.
- Building a personal display file still goes through GitHub. A build from Home Assistant would need nxwright and
  its fonts in Home Assistant and is left for later.

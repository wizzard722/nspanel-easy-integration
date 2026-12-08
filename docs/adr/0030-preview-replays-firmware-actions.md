# 0030. The preview draws action pages by replaying the firmware actions

- Status: Accepted
- Date: 2026-12-08

## Context

The live preview (ADR 0012) knows, for the home, button and entity pages, what every component shows: preview.py
repeats the logic of the firmware and the blueprint. The other pages (weather, utilities, climate, ...) are
filled by firmware actions that the integration already builds (`weather_pages.page_calls`,
`utilities.page_calls`, ...). Writing that logic a second time for the preview would make two copies that drift
apart.

## Decision

- Pages that the integration fills with firmware actions are drawn by playing those same actions on the TFT
  layout (`preview_pages.play`): `component_text_list` (a text, or an icon when it is one character of the icon
  font), `icon`, `component_color`, `mem.command` (Nextion `x.txt=`, `x.pco=`, `x.bco=`, `vis x,0/1`),
  `utilities_group_refresh` and `mem.weather_icon`. Anything the firmware adds by itself (relative day, date,
  page dots, the screensaver clock) is added next to it from the firmware's localization data in
  `data/preview.json` (`words`).
- The layout of every page the preview may draw is read from the TFT sources by `scripts/build_preview_data.py`,
  including pages that are not drawn yet, so a later phase needs no new data build.
- Secret-looking content stays on the server: the QR code page draws a sign, never the code's text.
- The details pages are drawn by the firmware from the entity snapshot; there is no action list to replay. The
  preview draws their main parts from the entity's state (`preview_details.py`): name, icon, value and slider,
  the supported buttons and the active one. Values the integration does send there (the climate page values)
  are replayed as above. *Now on the panel* uses the entity the panel reported with the page change.

## Consequences

- A change in what the integration sends for such a page shows up in the preview without extra work.
- Actions the preview does not know are ignored; the page then misses that part, it does not fail.
- The screensaver and the weather pages can be seen in *Now on the panel* as well.

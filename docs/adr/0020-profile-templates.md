# 0020. Ready-made profiles from a room type and an area

- Status: Accepted
- Date: 2026-12-07

## Context

Paul asked (v0.25) for ready-made profiles such as bedroom, living room and hallway. A fixed profile with
entity ids can't fit anyone's home, while an empty profile means filling every button by hand.

## Decision

- A template (`templates.py`) is a room type: which kinds of entities fill the button pages and in which order
  (lights and switches, scenes and scripts, covers, media, fans), which domains become chips, whether the
  area's climate entity and a motion sensor (wake-up) are used, and a few display choices (a dimmed clock as
  screensaver for the bedroom).
- The entities come from a Home Assistant **area** the user picks when creating the profile: the entity's own
  area, or its device's area. Hidden, disabled and configuration/diagnostic entities, and the NSPanels' own
  entities (relays), are left out. The first `weather` entity and the area's temperature sensor are filled in.
- The result is validated with `SETTINGS_SCHEMA` and saved as an ordinary profile; after that the template
  plays no role. Without an area only the display choices are set.
- Templates: living room, bedroom, kitchen, hallway, bathroom, office.
- Before creating, the page shows the **devices found in the area** (devices placed in it, and devices of
  entities placed in it; NSPanels left out) and what the profile will get. Picking an area without a room type
  chooses one that fits: by words in the area's name (Dutch and English, e.g. "slaapkamer", "hal", "wc"), else
  by what is in it (a media player: living room; a fan: bathroom). Paul asked for this in v0.25.1.

## Consequences

- A usable profile in one step, which the user then tidies up in the editor and live preview.
- Templates are code, not user data: new room types need a release. A user's own profile can be duplicated
  instead (v0.5).

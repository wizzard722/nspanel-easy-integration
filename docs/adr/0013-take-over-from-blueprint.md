# 0013. Taking over settings from blueprint automations

- Status: Accepted
- Date: 2026-12-07

## Context

People who switch from the blueprint have their settings in one blueprint automation per panel (12 for the
owner). Typing them again is the biggest step in switching, and while the old automation runs, the panel shows
what the blueprint sends, not what the integration's profile says.

## Decision

- `blueprint_import.py` reads the blueprint inputs from `automations.yaml` (the file Home Assistant keeps the UI
  automations in), for automations whose blueprint path contains `nspanel_easy`. It does not use private
  attributes of the automation integration.
- Only inputs the integration supports are converted (date/time, weather, temperatures, home values, chips,
  button pages); the indoor temperature becomes empty when it is the panel's own sensor, as the firmware then
  shows that sensor anyway.
- Automations with identical converted settings share one profile; the profile is named after the first
  automation. On request the panels get their profile (own settings removed) and the automations are turned
  off (not deleted), so going back is turning them on again.

## Consequences

- Switching takes one click per set of panels; differences between panels stay visible as separate profiles.
- Automations in YAML packages are not found.
- Inputs for pages the integration does not handle yet stay in the automation until those pages are converted.

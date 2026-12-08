# 0024. The panel's housing colour is a setting

- Status: Accepted
- Date: 2026-12-08

## Context

The Sonoff NSPanel comes in black and in white. The drawings of a panel (the live preview on the NSPanels page,
and later the HMI editor of the custom firmware) showed only the screen. Paul wants users to choose how their panel
looks: black or white.

## Decision

- A setting `housing_color`, `black` (default) or `white`, in the *Display* card. Like every setting it can be set in
  a profile and overridden per panel, which is where it usually belongs.
- The preview's render result carries `housing`; the page draws the screen inside a housing of that colour, with the
  two hardware buttons below it.
- The setting changes only drawings; nothing is sent to the panel.

## Consequences

Previews look like the panel on the wall. Any new drawing of a panel (HMI editor, live view) uses the same setting.

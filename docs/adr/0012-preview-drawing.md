# 0012. Drawing the live preview

- Status: Accepted
- Date: 2026-12-07

## Context

ADR 0005 decided that the preview follows the NSPanel Easy TFT source files and icon set. The TFT fonts are
Nextion bitmap fonts (`.zi`) with the Material Design icons built in at U+E000 + the index in the icon names;
the browser can't use them. The icon font of NSPanel Easy (`MaterialDesignIconsDesktop-*.ttf`, 1.2 MB) has the
same icons as Home Assistant's own `ha-icon`.

## Decision

- `scripts/build_preview_data.py` reads `hmi/src/nspanel_landscape/pages/*.page.toml` (home, button pages 1–4)
  and `components/nspanel_easy/icon_rules.h` and writes `data/preview.json`: per component its position, size,
  colours, alignment and font height, plus the icon rules. It is run for every followed release.
- `preview.py` decides what every component shows for given settings and the current states (texts, icons by
  the firmware's rules, button state, chips that are hidden when off); the page only draws it (principle 9).
- The page draws the screen as an SVG of 480×320 that scales, with `ha-icon` for icons (same names as the
  panel) and the browser's sans-serif font for text, shrunk to fit its component.

## Consequences

- No fonts shipped; the preview stays small and uses Home Assistant's icon set.
- Close to the panel, not pixel-exact: fonts and button pictures differ slightly. The page says so.
- When upstream changes a layout or icon rule, the daily upstream check reports it and the script is run again.

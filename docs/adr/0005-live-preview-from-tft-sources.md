# 0005. Live preview from the TFT source files and the icon set

- Status: Accepted
- Date: 2026-12-06

## Context

Paul wants a live preview of the panel screen per profile. A screen drawn by hand falls behind the real TFT.

## Decision

The preview is built from the NSPanel Easy source files: `hmi/src/nspanel_landscape/pages/*.page.toml`
(position, size, font and colour per component on 480×320) and the icon set
(`docs/icons/MaterialDesignIconsDesktop-*.ttf`, `mdi_icons.json`, `icon_rules.h`). The integration ships these
files per supported upstream version.

## Consequences

- The preview matches the TFT on the panel.
- On an upstream release, changed `*.page.toml` files and icons are checked when it is ported.
- The preview is on the NSPanels page since v0.4.0; how it is drawn is in ADR 0012.

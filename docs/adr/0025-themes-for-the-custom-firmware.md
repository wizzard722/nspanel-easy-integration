# 0025. Ready-made themes for the custom firmware, also for the white panel

- Status: Accepted
- Date: 2026-12-08

## Context

The custom firmware takes its colours from the integration (its `theme` action, seven roles). Paul wants new themes
to be easy to load, and themes that suit the white NSPanel (ADR 0024).

## Decision

- `custom_firmware.THEMES` holds ready-made themes by name: dark ones (`default-dark`, `graphite`) and light ones
  for the white housing (`light`, `light-blue`, `sand`, listed in `LIGHT_THEMES`).
- The setting `custom_theme` is either a theme name, or own colours on top of one (`{"base": "sand", "accent": [...]}`).
  Unknown names fall back to `default-dark`. The schema checks names and colours.
- A new theme is one entry in `THEMES`; nothing else changes. The firmware applies it live (its ADR 0024).
- The light themes follow the light mockups for the white panel; their colours are refined when those are final.

## Consequences

Users pick a theme by name per profile or panel. The NSPanels page gets a theme picker together with the other
custom firmware options.

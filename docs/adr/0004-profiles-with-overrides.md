# 0004. Profiles with overrides per panel

- Status: Accepted
- Date: 2026-12-06

## Context

Paul has 12 panels. Most share the same setup, with small differences per room.

## Decision

Settings belong to a **profile**, stored in `.storage/nspanel_easy.profiles` and shared by all panels. Each panel
(config entry) picks a profile and keeps only its **overrides** in its options. Effective settings:
defaults ← profile ← override. For each form you choose whether a change applies to the profile or only to this
panel. A profile change sets `settings_stale` on every panel with that profile.

## Consequences

- One change reaches every panel with that profile.
- Profiles live outside the config entries; a backup of `.storage` includes them.
- Later: choosing by area ("lights in this room") so one profile fits every room.

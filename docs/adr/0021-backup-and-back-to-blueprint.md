# 0021. Backups, and always a way back to the blueprint

- Status: Accepted
- Date: 2026-12-07

## Context

Paul asked (v0.26) to export profiles back to blueprint automations, so a panel can always return to the
NSPanel Easy blueprint, and to import again. Profiles and panel settings live only in `.storage` and config
entries; Home Assistant's own backup covers them, but not per integration and not in a readable form.

## Decision

- **Integration backup (JSON)**, `nspanel_easy/backup`: format `nspanel_easy_backup` version 1 with all profiles
  (by id, including the blueprint inputs kept at import) and per panel its device id, profile id and own
  settings. **Restore** (`backup/restore`) validates the file and every settings block with `SETTINGS_SCHEMA`,
  adds or overwrites profiles by id (optionally removing the others, except ones a panel outside the backup
  still uses) and gives panels that are set up here, matched by device, their profile and own settings; they
  are then asked to fetch their settings again.
- **Back to the blueprint (YAML)**, `export/blueprint`: `blueprint_export.inputs()` is the exact reverse of the
  import's `convert()` for every input the import takes over; a test checks import, export and import again
  give the same settings. Per panel the effective settings (profile plus own settings) become one automation.
  Inputs the integration doesn't handle come from the automation the profile was imported from, whose id and
  name are reused so the export can replace it in `automations.yaml`. The blueprint path is the one found under
  `blueprints/automation`, else the upstream default.
- The integration does not write `automations.yaml` itself: the user downloads the YAML and pastes it, and turns
  the automations on only after removing the panel from the integration, or the panel gets settings twice.

## Consequences

- Nothing set up in the integration is lost when going back to the blueprint.
- Every new setting needs both directions (import and export); the round-trip test catches a missing one.
- Settings the blueprint can't express (none today) would be dropped from the export.

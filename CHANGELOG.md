# Changelog

## v0.2.1 – 2026-12-07

**New**
- NSPanels page: group panels **per floor** (lowest floor first, sorted by area) or per profile, like RoomControl.
  Each panel shows its area and floor; the choice is remembered in the browser.
- NSPanels page: **General** tab for administrators with **Only administrators see this page**. Off (default):
  everyone sees the overview and only administrators change things. On: the page leaves other users' sidebar and
  the read commands refuse them.
- Websocket: `floor` and `floor_level` per panel; `nspanel_easy/page/settings` and `nspanel_easy/page/settings/update`.

**Changed**
- All documentation on GitHub is now in English: README, architecture principles, ADRs (renamed to English file
  names) and this changelog.

## v0.2.0 – 2026-12-07

New **NSPanels** page in the sidebar, with an overview of all panels.

**New**
- Overview of all panels, grouped by profile, with online/offline, area, firmware, compatibility, settings last
  sent and own settings
- Search field and a "Needs attention" tab (offline, not loaded or not compatible)
- Send settings again to one panel or to a selection (administrators)
- Websocket API `nspanel_easy/panels`, `nspanel_easy/subscribe` (live) and `nspanel_easy/panel/resync`
- ADR 0009 (own sidebar page) and ADR 0010 (frontend as one bundle)

**Next**: v0.3.0 editing profiles and panel settings on the page, v0.4.0 live preview.

## v0.1.0 – 2026-12-06

First release: phase 1 of the NSPanel Easy integration, replacing the blueprint.

**Works**
- Setup wizard with automatic discovery of NSPanels and a choice of profile
- Profiles shared by several panels, with overrides per panel
- Settings per part: date/time, home page (weather, temperatures, 4 values), 7 chips, 4 button pages
- Settings and icon names on the panel's request, API subscriptions, short press on buttons
- Version check with Repairs issues, diagnostics, action `nspanel_easy.resync`
- Entities: Profile, Compatibility, Settings last sent, Resend settings

**Requires** NSPanel Easy firmware ≥ 2026.11.18 (API 4.0), Home Assistant ≥ 2026.11.

**Not yet**: entity pages, utilities, climate/alarm/media/weather/QR pages, hardware buttons, screensaver, long
press, import from the blueprint, live preview.

Installation: unzip `nspanel_easy.zip` into `config/custom_components/nspanel_easy/` and restart Home Assistant.

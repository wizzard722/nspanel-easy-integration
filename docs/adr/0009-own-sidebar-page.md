# 0009. Own NSPanels sidebar page next to the config flow

- Status: Accepted
- Date: 2026-12-07

## Context

Paul has 12 panels. The config flow and the options per panel work, but give no overview: you can't see at a
glance which panels are offline, which profile they use or when they got their settings. A live preview of the
screen doesn't fit in a Home Assistant form. Paul's own integration RoomControl has its own sidebar page for this.

## Decision

The integration registers its own **NSPanels** page (`panel_custom`, web component `nspanel-easy-panel`, path
`/nspanel_easy`), like RoomControl. Data goes through websocket commands under `nspanel_easy/`:

- reading is open to every user (`panels`, `subscribe`, `page/settings`);
- writing requires an administrator (`panel/resync`, `page/settings/update`, later profiles and overrides);
- an administrator can limit the whole page to administrators (`admin_only`, decided 7 December 2026): the page
  is then registered with `require_admin` and the read commands refuse other users.

The config flow stays for adding a panel (discovery, choosing the profile) and remains what the Quality Scale
asks for. From v0.3.0 the options flow becomes a pointer to the page.

The page is only registered when the frontend is loaded (`after_dependencies`), so the integration works without
it (tests, minimal installations).

## Consequences

- One place for all panels, with live status and bulk actions.
- An extra public contract (the websocket commands), pinned down by tests.
- Extensions (editing profiles, live preview) arrive release by release.

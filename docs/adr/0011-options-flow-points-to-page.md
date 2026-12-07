# 0011. The options flow points to the NSPanels page

- Status: Accepted
- Date: 2026-12-07

## Context

Since v0.3.0 the NSPanels page can edit everything the options flow could: profiles, own settings per panel
and the choice of profile. Two places to set the same thing lead to confusion, and the options flow can't show
which setting comes from the profile or offer a live preview. Paul agreed in the plan (7 December 2026).

## Decision

**Configure** on an NSPanel Easy entry shows one step that explains where the settings are and links to
`/nspanel_easy`. Submitting it changes nothing. Adding a panel (config flow, discovery) and **Reconfigure**
(another profile) stay, as the Quality Scale asks for them. The page saves through websocket commands that
validate with `schema.py` and require an administrator.

## Consequences

- One place to edit settings, with the profile/own-setting state visible per card.
- The page must keep up with every new setting; the websocket schema is the single definition of what can be saved.
- Users without access to the page (limited to administrators) can't change settings, which matches who may change them.

## Addendum (v0.22.1, 2026-12-07)

Paul asked to rename a profile later from the integration as well. **Configure** now has one field, the name of
the panel's profile (shared by every panel with that profile), next to the link to the page. All other settings
stay on the page. When adding a panel, *New profile* is selected and its name is the panel's name.

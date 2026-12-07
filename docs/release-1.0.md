# Release 1.0.0 checklist

v1.0.0 is released only after the owner has tested on all panels and agreed.

- [ ] All panels moved with [migration.md](migration.md), blueprint automations off.
- [ ] Per panel: home page, button pages 1-4 (swiping), entity pages, QR code, climate chip and page,
      weather pages, utilities, hardware buttons (click, double click, hold), relays, screensaver/wake-up,
      notification icon.
- [ ] Profile changes reach the panels (*Send settings again*), panel own settings override the profile.
- [ ] Ready-made profile from an area; backup download and restore; export to blueprint and back.
- [ ] ESPHome tab: configuration read, add-ons saved, build and install with progress.
- [ ] Repairs: panel offline for 15 minutes, firmware older than the newest release.
- [ ] CI green (lint, mypy, tests, Hassfest, HACS Action without ignores).
- [ ] Then: version 1.0.0 in `manifest.json` and the bundle, CHANGELOG section, push; afterwards the HACS
      default list ([hacs-default.md](hacs-default.md)).

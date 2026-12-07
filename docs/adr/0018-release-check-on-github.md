# 0018. Looking up the newest NSPanel Easy release on GitHub

- Status: Accepted
- Date: 2026-12-07

## Context

Paul asked (v0.22) to see when a newer NSPanel Easy release exists, next to *Send settings again* per panel.
The firmware only reports its own version. Principle 2 said the integration makes no network calls of its own.

## Decision

- `upstream.py` asks the public GitHub API for the latest release of `edwardtfn/NSPanel-Easy`: one anonymous
  request, with HA's shared aiohttp session (`inject-websession`), at most every six hours, after HA started and
  when an administrator presses *Check now*. Nothing about the user or the panels is sent.
- A failed check keeps the last known release and shows the error; it never blocks the panels.
- A panel whose firmware (device registry `sw_version`) is older gets the orange update icon on the page and a
  repair (ADR 0019). The icon starts *build and install* (ADR 0016); the build installs what the panel's YAML
  points to, so a pinned `ref` must be changed first.
- Principle 2 now allows this one lookup; the panels themselves are still only reached through ESPHome.

## Consequences

- Paul sees outdated panels without reading release notes.
- The release check depends on GitHub's rate limit for anonymous calls (60 per hour per IP), far above our use.
- Porting the integration to a new release stays manual (ADR 0006 withdrawn); this only reports the firmware.

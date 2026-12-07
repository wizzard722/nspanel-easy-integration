# 0006. Follow upstream releases automatically

- Status: Withdrawn (2026-12-07): the workflow and script were removed at the owner's request; upstream releases
  are followed by hand. `upstream.json` still records the release the integration follows.
- Date: 2026-12-06

## Context

NSPanel Easy published 40 releases between 8 September and 1 December 2026. Tracking that by hand is not feasible.

## Decision

`upstream.json` records which release we follow. The `upstream-check.yml` workflow runs daily, compares it with the
latest release (`scripts/check_upstream.py`) and opens an issue with: API version, minimum firmware, added, removed
and changed firmware actions, changed screen layouts, icons and the blueprint commits.

## Consequences

- Every upstream release results in exactly one issue.
- After updating the integration, `upstream.json` is updated.

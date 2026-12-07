# 0010. Frontend as one JS bundle without a build

- Status: Accepted
- Date: 2026-12-07

## Context

A sidebar page needs JavaScript. A TypeScript/Lit project with a build gives type checking, but also a second
toolchain, a generated file in the repository and a step that can be forgotten. Paul chose RoomControl's approach.

## Decision

The page is one file, `custom_components/nspanel_easy/frontend/nspanel-easy-panel.js`: a web component without
dependencies, edited directly, with Dutch and English texts in the file itself. The URL gets
`?v=<modification time>`, so browsers load the new version after an update. CI checks the syntax with
`node --check`.

## Consequences

- No build and no `node_modules`; the release zip contains the right bundle as is.
- No type checking on the frontend: the logic therefore stays thin and the data arrives ready-made from Python,
  where strict typing and tests apply.
- If the page grows too large, a later ADR can switch to a build.

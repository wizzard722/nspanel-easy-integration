# 0003. ESPHome as transport, entities on the existing device

- Status: Accepted
- Date: 2026-12-06

## Context

The panel is already connected through the ESPHome integration. A second connection would mean double work and
conflicts.

## Decision

The integration uses the bus events and actions of the ESPHome integration and opens no connection of its own.
Its entities (profile, compatibility, resend settings) are added to the panel's existing ESPHome device.
Availability follows the ESPHome entities of that device.

## Consequences

- No polling, no library, no network code: rules such as `appropriate-polling` and `inject-websession` don't apply.
- New panels are found through the device registry (model `NSPanel-Easy`).

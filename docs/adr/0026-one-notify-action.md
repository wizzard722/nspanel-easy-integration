# 0026. One notify action for all panels

- Status: Accepted
- Date: 2026-12-08

## Context

Messages to panels were sent with each firmware's own action (NSPanel Easy's `notification_show`, RoomControl's
scripts). The custom firmware now has a message queue with priority, levels and an action button (firmware ADR
0036), and a panel reports how a message was closed.

## Decision

- An integration action `nspanel_easy.notify` sends a message to the panels given, or to all. Each driver
  translates it: the custom firmware gets the full message; NSPanel Easy gets title and text.
- When the call gives no priority or sound, the level decides: info 10, warning 50, doorbell 70, alarm 90; sound on
  for doorbell and alarm.
- The custom firmware's `notify_closed` becomes the Home Assistant event `nspanel_easy_message_closed` (panel, id,
  reason), so an automation can act on OK or on the action button, e.g. open the door from the doorbell message.

## Consequences

- Automations and RoomControl can use one action for every panel, whatever its firmware.
- What the action button does stays in Home Assistant; the panel only reports the press.

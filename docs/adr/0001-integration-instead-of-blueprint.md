# 0001. Custom integration instead of a blueprint

- Status: Accepted
- Date: 2026-12-06

## Context

NSPanel Easy is set up with a blueprint of more than 13,000 lines and about 660 inputs. Every panel has its own
automation. With 12 panels that means maintaining the same settings 12 times, and every panel event starts an
automation run with a trace.

## Decision

We build a Home Assistant custom integration `nspanel_easy` that takes over the blueprint's role: setup through
a config flow and settings pages, logic in Python.

## Consequences

- Settings live with the integration instead of in automation YAML.
- No automation runs and traces per event any more.
- We have to track what the blueprint changes upstream ourselves (see 0006).
- The old blueprint automation has to be turned off per panel after switching.

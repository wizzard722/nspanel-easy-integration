# 0001. Custom integratie in plaats van blueprint

- Status: Aangenomen
- Datum: 2026-12-06

## Context

NSPanel Easy wordt ingesteld met een blueprint van ruim 13.000 regels en ongeveer 660 invoervelden.
Elk paneel heeft een eigen automatisering. Met 12 panelen betekent dat 12 keer dezelfde instellingen
onderhouden, en elke paneel-event start een automation-run met trace.

## Besluit

We bouwen een Home Assistant custom integratie `nspanel_easy` die de rol van de blueprint overneemt:
instellen via config flow en options flow, logica in Python.

## Gevolgen

- Instellingen staan bij de integratie in plaats van in automation-YAML.
- Geen automation-runs en traces meer per event.
- We moeten zelf bijhouden wat de blueprint upstream verandert (zie 0006).
- De oude blueprint-automatisering moet per paneel worden uitgeschakeld na de overstap.

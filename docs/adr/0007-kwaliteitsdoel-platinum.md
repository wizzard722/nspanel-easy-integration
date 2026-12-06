# 0007. Kwaliteitsdoel Platinum

- Status: Aangenomen
- Datum: 2026-12-06

## Context

Paul wil dat de integratie voldoet aan de [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/).

## Besluit

Doel is Platinum. `custom_components/nspanel_easy/quality_scale.yaml` houdt per regel de status bij, met
reden bij `exempt`. CI dwingt af: ruff, mypy strict, testdekking ≥ 95% en hassfest.

## Gevolgen

- Elke nieuwe functie komt met tests, vertalingen (Engels en Nederlands) en types.
- Open punt: `brands` (logo) kan pas als de repository publiek is.

# 0006. Upstream-releases automatisch volgen

- Status: Aangenomen
- Datum: 2026-12-06

## Context

NSPanel Easy bracht 40 releases uit tussen 8 september en 1 december 2026. Handmatig bijhouden is niet te doen.

## Besluit

`upstream.json` legt vast welke release we volgen. De workflow `upstream-check.yml` draait dagelijks, vergelijkt
met de nieuwste release (`scripts/check_upstream.py`) en opent een issue met: API-versie, minimale firmware,
toegevoegde, verwijderde en gewijzigde firmware-acties, gewijzigde schermindelingen, iconen en de blueprint-commits.

## Gevolgen

- Elke upstream-release levert precies één issue op.
- Na het bijwerken van de integratie wordt `upstream.json` aangepast.

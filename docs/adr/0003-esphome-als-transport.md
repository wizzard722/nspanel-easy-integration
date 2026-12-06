# 0003. ESPHome als transport, entiteiten op het bestaande apparaat

- Status: Aangenomen
- Datum: 2026-12-06

## Context

Het paneel is al verbonden via de ESPHome-integratie. Een tweede verbinding zou dubbel werk en conflicten geven.

## Besluit

De integratie gebruikt de bus-events en acties van de ESPHome-integratie en opent zelf geen verbinding.
Haar entiteiten (profiel, compatibiliteit, instellingen opnieuw sturen) komen op het bestaande
ESPHome-apparaat van het paneel. Beschikbaarheid volgt de ESPHome-entiteiten van dat apparaat.

## Gevolgen

- Geen polling, geen library, geen netwerkcode: regels als `appropriate-polling` en `inject-websession` zijn niet van toepassing.
- Nieuwe panelen worden gevonden via het apparaatregister (model `NSPanel-Easy`).

# 0009. Eigen zijbalkpagina NSPanels naast de config flow

- Status: Aangenomen
- Datum: 2026-12-07

## Context

Paul heeft 12 panelen. De config flow en de opties per paneel werken, maar geven geen overzicht: je ziet niet
in één keer welke panelen offline zijn, welk profiel ze gebruiken of wanneer ze hun instellingen kregen. Een
live voorbeeld van het scherm past niet in een HA-formulier. Pauls eigen integratie RoomControl heeft hiervoor
een eigen pagina in de zijbalk.

## Besluit

De integratie registreert een eigen pagina **NSPanels** (`panel_custom`, web component `nspanel-easy-panel`,
pad `/nspanel_easy`), net als RoomControl. Gegevens lopen via websocket-commando's onder `nspanel_easy/`:

- lezen mag iedereen (`panels`, `subscribe`);
- schrijven alleen beheerders (`panel/resync`, later profielen en afwijkingen).

De config flow blijft voor het toevoegen van een paneel (ontdekking, keuze van het profiel) en blijft de plek
die de Quality Scale vraagt. Vanaf v0.3.0 wordt de options flow een verwijzing naar de pagina.

De pagina registreert alleen als de frontend geladen is (`after_dependencies`), zodat de integratie zonder
frontend (tests, minimale installaties) gewoon werkt.

## Gevolgen

- Eén plek voor alle panelen, met live status en bulkacties.
- Een extra publiek contract (de websocket-commando's) dat met tests wordt vastgelegd.
- Uitbreidingen (profielen bewerken, live voorbeeld) komen per release, zie het plan.

# 0010. Frontend als één JS-bundel zonder build

- Status: Aangenomen
- Datum: 2026-12-07

## Context

Een zijbalkpagina heeft JavaScript nodig. Een TypeScript/Lit-project met build geeft typecontrole maar ook een
tweede toolchain, een gegenereerd bestand in de repo en een stap die vergeten kan worden. Paul koos voor de aanpak
van RoomControl.

## Besluit

De pagina is één bestand, `custom_components/nspanel_easy/frontend/nspanel-easy-panel.js`: een web component
zonder afhankelijkheden, direct bewerkt, met Nederlandse en Engelse teksten in het bestand zelf. De URL krijgt
`?v=<wijzigingstijd>`, zodat browsers na een update de nieuwe versie laden. CI controleert de syntax met
`node --check`.

## Gevolgen

- Geen build en geen `node_modules`; de zip van de release bevat direct de juiste bundel.
- Geen typecontrole op de frontend: de logica blijft daarom dun en de gegevens komen kant-en-klaar uit Python,
  waar wel strikte typing en tests gelden.
- Wordt de pagina te groot, dan kan een later ADR overstappen op een build.

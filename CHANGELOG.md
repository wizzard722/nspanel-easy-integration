# Changelog

## v0.1.0 – 2026-12-06

Eerste release: fase 1 van de NSPanel Easy-integratie, ter vervanging van de blueprint.

**Werkt**
- Installatiewizard met automatisch vinden van NSPanels en profielkeuze
- Profielen gedeeld door meerdere panelen, met afwijkingen per paneel
- Instellingen per onderdeel: datum/tijd, home-pagina (weer, temperaturen, 4 waarden), 7 chips, 4 knoppenpagina's
- Instellingen en iconnamen op verzoek van het paneel, API-subscriptions, korte druk op knoppen
- Versiecontrole met Reparaties-meldingen, diagnostiek, actie `nspanel_easy.resync`
- Entiteiten: Profiel, Compatibiliteit, Instellingen laatst verstuurd, Instellingen opnieuw sturen

**Vereist** NSPanel Easy-firmware ≥ 2026.11.18 (API 4.0), Home Assistant ≥ 2026.11.

**Nog niet**: entiteitenpagina's, utilities, klimaat/alarm/media/weer/QR-pagina's, hardwareknoppen, screensaver, lange druk, import uit blueprint, live voorbeeld.

Installatie: pak `nspanel_easy.zip` uit in `config/custom_components/nspanel_easy/` en herstart Home Assistant.

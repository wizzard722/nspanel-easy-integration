# Architectuur

De integratie `nspanel_easy` vervangt de blueprint-automatisering van NSPanel Easy. Ze praat met dezelfde
ESPHome-firmware en verandert daar niets aan.

## Overzicht

```
 NSPanel (ESPHome-firmware NSPanel Easy)
        │  event esphome.nspanel_easy (boot, icon_names_request, button_click, ...)
        ▼
 ESPHome-integratie (transport, eigenaar van de verbinding)
        │                                   ▲
        ▼                                   │  acties esphome.<prefix>_component_*, _api_subscribe, _buttons_setup, ...
 NSPanelCoordinator (één per paneel) ───────┘
        │  leest instellingen
        ▼
 ProfileStore (.storage/nspanel_easy.profiles)  +  paneel-afwijkingen (config entry options)

 Zijbalkpagina NSPanels (frontend/nspanel-easy-panel.js)
        │  websocket nspanel_easy/panels, /subscribe, /panel/resync
        ▼
 websocket.py ── leest config entries en coordinators, luistert naar SIGNAL_PANELS_UPDATED
```

| Module | Verantwoordelijkheid |
| --- | --- |
| `__init__.py` | Setup, platforms, discovery van nieuwe panelen, acties registreren |
| `config_flow.py` | Wizard (apparaat, profiel), reconfigure (profiel wisselen), opties per onderdeel |
| `coordinator.py` | Eén paneel: events afhandelen, instellingen versturen, beschikbaarheid, versiecontrole |
| `settings.py` | Pure functies: instellingen samenvoegen en omzetten naar firmware-payloads |
| `profiles.py` | Gedeelde profielen opslaan en wijzigingen melden |
| `versions.py` | Firmware- en API-versie parsen en vergelijken |
| `icons.py` | Iconnamen van de NSPanel Easy-iconenset |
| `entity.py`, `sensor.py`, `button.py` | Entiteiten op het ESPHome-apparaat van het paneel |
| `services.py` | Actie `nspanel_easy.resync` |
| `diagnostics.py` | Diagnostiek |
| `websocket.py` | Websocket-commando's voor de zijbalkpagina (lezen: iedereen, schrijven: beheerders) |
| `frontend/nspanel-easy-panel.js` | De zijbalkpagina NSPanels: één bundel zonder build (ADR 0010) |

## Principes

1. **Firmware is leidend.** Het API-contract van de NSPanel Easy-firmware (`api_version`, acties, events)
   bepaalt wat de integratie doet. We wijken er niet van af en pinnen de versie in `const.py`.
2. **Geen eigen verbinding.** ESPHome is het transport. Er is geen polling, geen netwerkcode en geen
   externe library.
3. **Het paneel vraagt, de integratie antwoordt.** Net als de blueprint sinds v2026.11.18 duwt de integratie
   geen instellingen; ze zet `settings_stale` en het paneel vraagt ze zelf op, in zijn eigen tijdslot.
   Zo blijven 12 of meer panelen die tegelijk starten rustig.
4. **Eén keer instellen, overal gebruiken.** Instellingen horen bij een profiel. Een paneel legt alleen
   vast wat afwijkt. Effectieve instellingen = standaard ← profiel ← paneel.
5. **Logica puur houden.** Alles wat payloads berekent staat in `settings.py` zonder Home Assistant-state,
   zodat het los te testen is en eenvoudig mee te bewegen met upstream-wijzigingen.
6. **Gelijk aan de blueprint waar het gedrag zichtbaar is.** Knopacties, iconkeuze en volgordes volgen de
   blueprint, zodat een paneel er na de overstap hetzelfde uitziet en werkt.
7. **Kwaliteit is een eis.** Doel is de Integration Quality Scale Platinum: strict typing, ≥ 95% testdekking,
   vertaalbare teksten, diagnostiek en repairs. `quality_scale.yaml` houdt de stand bij.
8. **Upstream volgen is werk dat de machine doet.** Een dagelijkse workflow vergelijkt de nieuwste
   NSPanel Easy-release met `upstream.json` en opent een issue met de verschillen.
9. **De pagina toont, Python beslist.** De zijbalkpagina krijgt kant-en-klare gegevens via de websocket en
   rekent zelf niets uit dat ergens anders ook nodig is. Alle regels en controles staan in Python, getest.

## Beslissingen

Zie [adr/](adr/README.md).

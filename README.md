# NSPanel Easy – Home Assistant-integratie

Een Home Assistant-integratie voor Sonoff NSPanels met de [NSPanel Easy](https://github.com/edwardtfn/NSPanel-Easy)-firmware.
Ze vervangt de NSPanel Easy-blueprint: geen automatisering per paneel meer, maar instellen via
**Apparaten & diensten**, met gedeelde **profielen** voor meerdere panelen.

> Status: v0.1.0, fase 1. Home-pagina (weer, temperaturen, waarden), chips, vier knoppenpagina's,
> datum/tijd en iconen werken. De overige pagina's volgen; zie [Beperkingen](#bekende-beperkingen).

## Wat het doet

- Koppelt aan het bestaande ESPHome-apparaat van het paneel; geen eigen verbinding.
- Antwoordt op de vragen van het paneel (instellingen, iconnamen) en voert knopdrukken uit.
- Laat het paneel entiteiten zelf volgen via de API-subscriptions van de firmware: geen automation-runs per statuswijziging.
- Profielen: één keer instellen, gebruiken op alle panelen. Per paneel kun je afwijken.
- Controleert firmware- en API-versie en meldt problemen in **Reparaties**.

### Gebruiksvoorbeelden

- Twaalf panelen in huis met drie profielen: *Woonruimtes*, *Slaapkamers* en *Bijgebouw*.
- Eén paneel in de woonkamer met eigen lampen op knoppenpagina 1, verder alles van het profiel.
- Na een wijziging in het profiel halen alle panelen met dat profiel hun nieuwe instellingen op.

## Ondersteunde apparaten

| Apparaat | Ondersteund |
| --- | --- |
| Sonoff NSPanel (EU/US, liggend) met NSPanel Easy-firmware ≥ 2026.11.18 | Ja |
| NSPanel met oudere NSPanel Easy-firmware | Nee: eerst firmware bijwerken |
| NSPanel Pro, of NSPanel met andere firmware | Nee |

De integratie volgt NSPanel Easy **v2026.12.0**, API-versie **4.0** (zie `upstream.json`).

## Installatie

Vereisten: Home Assistant 2026.11 of nieuwer, en het paneel moet al in de ESPHome-integratie staan.

1. Kopieer de map `custom_components/nspanel_easy` naar `config/custom_components/` van Home Assistant,
   of pak `nspanel_easy.zip` van de [laatste release](https://github.com/wizzard722/nspanel-easy-integration/releases/latest) daar uit.
   Via HACS (aangepaste repository) kan zodra deze repository publiek is.
2. Herstart Home Assistant.
3. Nieuwe panelen verschijnen onder **Instellingen → Apparaten & diensten** als *Ontdekt*. Of kies
   **Integratie toevoegen → NSPanel Easy**.
4. Schakel daarna de oude NSPanel Easy-blueprint-automatisering van dat paneel uit.

### Velden bij het instellen

| Veld | Uitleg |
| --- | --- |
| NSPanel-apparaat | Het ESPHome-apparaat van het paneel (model `NSPanel-Easy`). |
| Profiel | Een bestaand profiel, of *Nieuw profiel*. |
| Naam van het nieuwe profiel | Alleen bij een nieuw profiel. |
| Datumnotatie, Tijdnotatie | `strftime`-notatie, bijvoorbeeld `%A, %d.%m` en `%H:%M`. Alleen bij een nieuw profiel. |

Een ander profiel kiezen kan later via **⋮ → Opnieuw configureren**.

## Configuratie (opties)

Via **Configureren** op het paneel. Elk formulier heeft **Toepassen op**: het profiel (alle panelen die het
gebruiken) of alleen dit paneel.

| Onderdeel | Optie | Uitleg |
| --- | --- | --- |
| Datum, tijd en eenheden | Datumnotatie, Tijdnotatie | `strftime`-notatie van datum en klok. |
| | Compacte eenheden | Waarden zonder spatie voor de eenheid (21°C). |
| Home-pagina | Weer | Weer-entiteit; leeg = de eerste die er is. |
| | Buitentemperatuur | Sensor of weer-entiteit; leeg = temperatuur van het weer. |
| | Binnentemperatuur | Sensor of klimaat-entiteit. |
| | Buiten-/binnentemperatuur tonen | Aan of uit op de home-pagina. |
| | Waarden | Tot 4 entiteiten met eenheid. |
| Chips | Chips | Tot 7 statusiconen bovenaan. |
| Knoppenpagina 1–4 | Paginatitel | Titel bovenaan. |
| | Knoppen | Tot 8 entiteiten. Kort drukken schakelt (lamp, schakelaar, cover, scène, script, ...). |

## De pagina NSPanels in de zijbalk

Na installatie staat **NSPanels** in de zijbalk van Home Assistant. Daar zie je alle panelen in één overzicht,
gegroepeerd per profiel:

- per profiel een kaart met een samenvatting (aantal panelen, online, aandacht nodig, laatst verstuurd);
- per paneel: online of offline, ruimte, firmware, compatibiliteit, wanneer de instellingen voor het laatst
  zijn gestuurd en hoeveel eigen instellingen het paneel heeft;
- een zoekveld (naam, ruimte, profiel of firmware) en het tabblad **Aandacht nodig** met panelen die offline,
  niet geladen of niet compatibel zijn;
- **Instellingen opnieuw sturen** voor één paneel of voor een selectie (alleen beheerders);
- snelkoppelingen naar het apparaat en naar de instellingen van het paneel.

De pagina werkt live bij. Profielen bewerken en het live voorbeeld van het paneel komen in v0.3.0 en v0.4.0
(zie [het plan](https://claude.ai/artifact/H6rQGiUw8CkVwsSu5Aew1W)).

## Entiteiten

| Entiteit | Soort | Uitleg |
| --- | --- | --- |
| Profiel | Sensor | Het profiel van het paneel. |
| Compatibiliteit | Sensor (diagnostisch) | `compatible`, `firmware_outdated`, `firmware_unknown` of `integration_outdated`. |
| Instellingen laatst verstuurd | Sensor (diagnostisch, standaard uit) | Tijdstip van de laatste keer dat het paneel zijn instellingen ophaalde. |
| Instellingen opnieuw sturen | Knop (configuratie) | Laat het paneel alle instellingen opnieuw ophalen. |

## Acties

### `nspanel_easy.resync`

Laat een paneel al zijn instellingen opnieuw ophalen.

| Veld | Verplicht | Uitleg |
| --- | --- | --- |
| `config_entry_id` | Ja | Het NSPanel Easy-item van het paneel. |

```yaml
action: nspanel_easy.resync
data:
  config_entry_id: 01JXYZ...
```

## Voorbeelden

Alle panelen opnieuw laten synchroniseren na een herstart van Home Assistant:

```yaml
automation:
  - alias: NSPanels synchroniseren na start
    triggers:
      - trigger: homeassistant
        event: start
    actions:
      - action: button.press
        target:
          entity_id:
            - button.nspanel_woonkamer_instellingen_opnieuw_sturen
            - button.nspanel_keuken_instellingen_opnieuw_sturen
```

Melding als een paneel nieuwe firmware nodig heeft:

```yaml
automation:
  - alias: NSPanel firmware verouderd
    triggers:
      - trigger: state
        entity_id: sensor.nspanel_woonkamer_compatibiliteit
        to: firmware_outdated
    actions:
      - action: notify.notify
        data:
          message: "NSPanel woonkamer: firmware bijwerken in ESPHome."
```

## Hoe gegevens worden bijgewerkt

Er wordt niets gepold. Het paneel stuurt events via ESPHome; de integratie reageert daarop.
Statuswijzigingen van entiteiten op het scherm volgt het paneel zelf via de API-subscriptions van ESPHome.
Na een wijziging in de instellingen zet de integratie `settings_stale`; het paneel haalt dan in zijn eigen
tijdslot de nieuwe instellingen op, zodat veel panelen niet tegelijk vragen.

## Bekende beperkingen

- Nog niet omgezet uit de blueprint: entiteitenpagina's, utilities, klimaat-, boiler-, luchtbevochtiger-,
  alarm-, media-, weer- en QR-pagina's, hardwareknoppen, screensaver, notificaties, lange druk (detailpagina's)
  en eigen iconen/kleuren per knop in het formulier.
- Importeren van instellingen uit een bestaande blueprint-automatisering volgt in fase 4.
- Het live voorbeeld per profiel volgt in v0.4.0; profielen bewerken op de NSPanels-pagina in v0.3.0.
- Alleen de liggende indeling is getest.

## Problemen oplossen

| Probleem | Oplossing |
| --- | --- |
| Paneel staat niet in de lijst bij instellen | Controleer dat het in ESPHome staat met model `NSPanel-Easy` en online is. |
| *Firmware is te oud* | Installeer de nieuwste NSPanel Easy-firmware via het ESPHome-dashboard. |
| Reparatie *Integratie verouderd* | De firmware is nieuwer dan de integratie aankan. Werk de integratie bij en wacht tot dan met firmware-updates. |
| Scherm toont oude instellingen | Druk op **Instellingen opnieuw sturen**. |
| Paneel doet dubbel werk | Schakel de oude blueprint-automatisering uit. |

Diagnostiek downloaden kan via **⋮ → Diagnostiek downloaden** op het paneel.

## Verwijderen

1. **Instellingen → Apparaten & diensten → NSPanel Easy → ⋮ → Verwijderen** per paneel.
2. Verwijder de map `custom_components/nspanel_easy` en herstart Home Assistant.
3. Profielen staan in `.storage/nspanel_easy.profiles`; verwijder dat bestand als je ze niet meer nodig hebt.
4. Wil je terug naar de blueprint, zet de blueprint-automatisering dan weer aan.

## Ontwikkelen

```bash
pip install -r requirements_test.txt
ruff check . && mypy custom_components/nspanel_easy && pytest --cov
```

Architectuur en beslissingen: [docs/architecture.md](docs/architecture.md) en [docs/adr](docs/adr/README.md).

## Licentie

MIT, zie [LICENSE](LICENSE) en [NOTICE.md](NOTICE.md).

# 0004. Profielen met afwijkingen per paneel

- Status: Aangenomen
- Datum: 2026-12-06

## Context

Paul heeft 12 panelen. De meeste delen dezelfde opzet, met kleine verschillen per kamer.

## Besluit

Instellingen horen bij een **profiel**, opgeslagen in `.storage/nspanel_easy.profiles` en gedeeld door alle
panelen. Elk paneel (config entry) kiest een profiel en bewaart alleen **afwijkingen** in zijn options.
Effectief geldt: standaard ← profiel ← afwijking. Bij elk formulier kies je of de wijziging voor het profiel
of alleen voor dit paneel geldt. Een profielwijziging zet `settings_stale` op alle panelen met dat profiel.

## Gevolgen

- Eén wijziging bereikt alle panelen met dat profiel.
- Profielen staan buiten de config entries; een back-up van `.storage` neemt ze mee.
- Later: per area kiezen ("lampen in deze ruimte") zodat één profiel in elke kamer klopt.

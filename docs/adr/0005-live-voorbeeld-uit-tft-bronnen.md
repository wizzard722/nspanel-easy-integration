# 0005. Live voorbeeld uit de TFT-bronbestanden en de iconenset

- Status: Aangenomen
- Datum: 2026-12-06

## Context

Paul wil per profiel een eigen live voorbeeld van het paneelscherm. Een nagetekend scherm loopt achter
op de echte TFT.

## Besluit

Het voorbeeld wordt opgebouwd uit de bronbestanden van NSPanel Easy:
`hmi/src/nspanel_landscape/pages/*.page.toml` (positie, maat, lettertype en kleur per component op 480×320)
en de iconenset (`docs/icons/MaterialDesignIconsDesktop-*.ttf`, `mdi_icons.json`, `icon_rules.h`).
De integratie levert deze bestanden mee per ondersteunde upstream-versie.

## Gevolgen

- Het voorbeeld komt overeen met de TFT op het paneel.
- Bij een upstream-release meldt de upstream-controle gewijzigde `*.page.toml`-bestanden en iconen.
- Het voorbeeld zelf komt in een latere fase (frontend-paneel).

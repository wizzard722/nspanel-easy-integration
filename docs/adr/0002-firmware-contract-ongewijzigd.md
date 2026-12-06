# 0002. Firmware en API-contract van NSPanel Easy ongewijzigd gebruiken

- Status: Aangenomen
- Datum: 2026-12-06

## Context

De firmware en de blueprint delen een contract: events (`esphome.nspanel_easy` met `type`), acties
(`esphome.<prefix>_component_text_list`, `_api_subscribe`, ...) en een API-versie. In november 2026 ging
die versie van 1 naar 4. Een eigen firmware zou ons loskoppelen van de upstream-verbeteringen.

## Besluit

We gebruiken de upstream-firmware ongewijzigd. De integratie meldt zich als blueprint-versie
`COMPAT_BLUEPRINT_VERSION` en spreekt `API_VERSION`, beide vastgelegd in `const.py`. Bij een mismatch
stopt de integratie voor dat paneel en maakt een Repairs-melding, zoals de blueprint.

## Gevolgen

- Firmware-updates van upstream werken direct, zolang de API-hoofdversie gelijk blijft.
- Bij een nieuwe API-hoofdversie moet de integratie eerst worden bijgewerkt; tot dan de firmware niet bijwerken.

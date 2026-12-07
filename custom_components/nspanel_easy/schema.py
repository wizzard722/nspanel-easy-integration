"""Validation of settings that the NSPanels page sends, and the parts of the settings it edits."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.helpers import config_validation as cv

from .climate_page import CHIP_ACTIVE_ONLY, CHIP_ALWAYS, CHIP_NEVER, CONF_CLIMATE, CONF_CLIMATE_CHIP
from .const import (
    BUTTON_PAGES,
    BUTTONS_PER_PAGE,
    CHIP_COUNT,
    CONF_BUTTON_PAGES,
    CONF_CHIPS,
    CONF_COMPACT_UNITS,
    CONF_DATE_FORMAT,
    CONF_HOME_VALUES,
    CONF_INDOOR_TEMP,
    CONF_OUTDOOR_TEMP,
    CONF_SHOW_INDOOR,
    CONF_SHOW_OUTDOOR,
    CONF_TIME_FORMAT,
    CONF_WEATHER,
    HOME_VALUE_COUNT,
)
from .details import CONF_TAP_BEHAVIOR, TAP_DETAILS, TAP_TOGGLE
from .entity_pages import (
    CONF_ENTITY_PAGES,
    CONF_ENTITY_PAGES_ALIGNMENT,
    CONF_ENTITY_PAGES_ICONS,
    CONF_QRCODE,
    ENTITIES_PER_PAGE,
    ENTITY_PAGES,
)
from .weather_pages import CONF_WEATHER_MAX_FIRST

# The setting keys per group card on the page, in the order the page shows them.
GROUPS: dict[str, list[str]] = {
    "datetime": [CONF_DATE_FORMAT, CONF_TIME_FORMAT, CONF_COMPACT_UNITS],
    "home": [
        CONF_WEATHER,
        CONF_OUTDOOR_TEMP,
        CONF_INDOOR_TEMP,
        CONF_SHOW_OUTDOOR,
        CONF_SHOW_INDOOR,
        CONF_HOME_VALUES,
        CONF_WEATHER_MAX_FIRST,
    ],
    "chips": [CONF_CHIPS],
    "buttons": [CONF_BUTTON_PAGES],
    "entities": [CONF_ENTITY_PAGES],
    "entity_options": [CONF_ENTITY_PAGES_ALIGNMENT, CONF_ENTITY_PAGES_ICONS],
    "qrcode": [CONF_QRCODE],
    "tap": [CONF_TAP_BEHAVIOR],
    "climate": [CONF_CLIMATE, CONF_CLIMATE_CHIP],
}
EDITABLE_KEYS = [key for keys in GROUPS.values() for key in keys]

_OPTIONAL_ENTITY = vol.Any("", cv.entity_id)
_ENTITY_ITEM = vol.Schema({vol.Required("entity"): cv.entity_id}, extra=vol.ALLOW_EXTRA)
_FORMAT = vol.All(str, vol.Length(min=1, max=64))
# An entity page keeps the place of each entity: an empty slot is {}.
_SLOT = vol.Schema({vol.Optional("entity"): cv.entity_id}, extra=vol.ALLOW_EXTRA)

SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_DATE_FORMAT): _FORMAT,
        vol.Optional(CONF_TIME_FORMAT): _FORMAT,
        vol.Optional(CONF_COMPACT_UNITS): bool,
        vol.Optional(CONF_WEATHER): _OPTIONAL_ENTITY,
        vol.Optional(CONF_OUTDOOR_TEMP): _OPTIONAL_ENTITY,
        vol.Optional(CONF_INDOOR_TEMP): _OPTIONAL_ENTITY,
        vol.Optional(CONF_SHOW_OUTDOOR): bool,
        vol.Optional(CONF_SHOW_INDOOR): bool,
        vol.Optional(CONF_WEATHER_MAX_FIRST): bool,
        vol.Optional(CONF_HOME_VALUES): vol.All([_ENTITY_ITEM], vol.Length(max=HOME_VALUE_COUNT)),
        vol.Optional(CONF_CHIPS): vol.All([_ENTITY_ITEM], vol.Length(max=CHIP_COUNT)),
        vol.Optional(CONF_BUTTON_PAGES): vol.All(
            [
                vol.Schema(
                    {
                        vol.Optional("label", default=""): vol.All(str, vol.Length(max=32)),
                        vol.Optional("buttons", default=list): vol.All(
                            [_ENTITY_ITEM], vol.Length(max=BUTTONS_PER_PAGE)
                        ),
                    }
                )
            ],
            vol.Length(max=len(BUTTON_PAGES)),
        ),
        vol.Optional(CONF_ENTITY_PAGES): vol.All(
            [
                vol.Schema(
                    {
                        vol.Optional("label", default=""): vol.All(str, vol.Length(max=32)),
                        vol.Optional("entities", default=list): vol.All([_SLOT], vol.Length(max=ENTITIES_PER_PAGE)),
                    }
                )
            ],
            vol.Length(max=len(ENTITY_PAGES)),
        ),
        vol.Optional(CONF_ENTITY_PAGES_ALIGNMENT): vol.All(vol.Coerce(int), vol.Range(min=0, max=2)),
        vol.Optional(CONF_ENTITY_PAGES_ICONS): bool,
        vol.Optional(CONF_CLIMATE): _OPTIONAL_ENTITY,
        vol.Optional(CONF_CLIMATE_CHIP): vol.In([CHIP_ACTIVE_ONLY, CHIP_ALWAYS, CHIP_NEVER]),
        vol.Optional(CONF_TAP_BEHAVIOR): vol.In([TAP_TOGGLE, TAP_DETAILS]),
        vol.Optional(CONF_QRCODE): vol.Schema(
            {
                vol.Optional("title"): vol.All(str, vol.Length(max=64)),
                vol.Optional("value"): vol.All(str, vol.Length(max=300)),
                vol.Optional("entity"): _OPTIONAL_ENTITY,
            },
            extra=vol.ALLOW_EXTRA,
        ),
    }
)


def editable(settings: dict[str, Any]) -> dict[str, Any]:
    """Only the settings the page edits."""
    return {key: settings[key] for key in EDITABLE_KEYS if key in settings}

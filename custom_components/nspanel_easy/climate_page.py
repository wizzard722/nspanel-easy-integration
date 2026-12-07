"""The main climate entity: the climate chip on the home page and the climate page, as the blueprint does them.

When the climate entity is the panel's own thermostat (Climate add-on), the panel controls it itself
("embedded climate"); the integration only tells the panel so.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import State

from .const import COLOR_OFF
from .hardware import Call
from .settings import is_entity

CONF_CLIMATE = "climate_entity"
CONF_CLIMATE_CHIP = "climate_chip_visibility"
CONF_CLIMATE_BUTTON_FONT = "climate_button_font"
CHIP_ACTIVE_ONLY = "active_only"
CHIP_ALWAYS = "always"
CHIP_NEVER = "never"
EMBEDDED = "embedded_climate"  # the entity name the firmware uses for its own thermostat
ACTIVE_ACTIONS = ("heating", "cooling", "drying", "fan", "preheating", "defrosting")

# Icon and colour per HVAC action or mode; the first whose name is in the action wins (blueprint
# entity_state_styles.climate.actions).
STYLES: tuple[tuple[str, list[int], str], ...] = (
    ("off", COLOR_OFF, ""),  # mdi:thermostat
    ("heat_cool", [255, 193, 7], ""),  # mdi:autorenew
    ("heat", [255, 87, 34], ""),  # mdi:thermometer-lines
    ("cool", [0, 128, 248], ""),  # mdi:snowflake
    ("dry", [255, 152, 0], ""),  # mdi:water-percent
    ("fan", [0, 188, 212], ""),  # mdi:fan
    ("auto", [76, 175, 80], ""),  # mdi:refresh-auto
    ("idle", COLOR_OFF, ""),  # mdi:thermometer
)
DEFAULT_ICON = ""  # mdi:thermostat


def climate_entity(settings: Mapping[str, Any]) -> str:
    entity = settings.get(CONF_CLIMATE)
    return str(entity) if is_entity(entity) and str(entity).startswith("climate.") else ""


def is_embedded(settings: Mapping[str, Any], thermostat: str | None) -> bool:
    entity = climate_entity(settings)
    return bool(entity) and entity == thermostat


def boot_calls(settings: Mapping[str, Any], thermostat: str | None, friendly_name: str = "") -> list[Call]:
    """Whether there is a climate, whether it is the panel's own, and the climate page buttons font."""
    entity = climate_entity(settings)
    embedded = is_embedded(settings, thermostat)
    calls: list[Call] = [
        ("component_val", {"page": "mem", "id": "is_climate", "val": int(bool(entity))}),
        ("component_val", {"page": "mem", "id": "embedded_climate", "val": int(embedded)}),
    ]
    if embedded and friendly_name:
        calls.append(
            ("component_text_list", {"page": "mem", "id": "addon_climate_friendly_name", "txt_list": [friendly_name]})
        )
    calls.append(
        (
            "component_val",
            {"page": "climate", "id": "button_font", "val": _int(settings.get(CONF_CLIMATE_BUTTON_FONT), 8)},
        )
    )
    return calls


def chip_call(settings: Mapping[str, Any], state: State | None, thermostat: str | None) -> Call | None:
    """The climate chip on the home page: icon and colour by what the climate does, black when hidden."""
    if not climate_entity(settings) or is_embedded(settings, thermostat) or state is None:
        return None
    has_value = state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
    action = state.attributes.get("hvac_action")
    known_action = isinstance(action, str) and action and action not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
    active = action in ACTIVE_ACTIONS if known_action else state.state not in ("off", STATE_UNAVAILABLE, STATE_UNKNOWN)
    visibility = settings.get(CONF_CLIMATE_CHIP) or CHIP_ACTIVE_ONLY
    visible = has_value and visibility != CHIP_NEVER and (visibility == CHIP_ALWAYS or active)
    current = str(action) if known_action else state.state
    icon, color = DEFAULT_ICON, COLOR_OFF
    for match, style_color, style_icon in STYLES:
        if match in current:
            icon, color = style_icon, style_color
            break
    return (
        "icon",
        {
            "page": "chips",
            "id": "chip_climate",
            "icon": icon,
            "icon_color": color if visible else [0, 0, 0],
            "visible": True,
        },
    )


def _int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default

"""Own actions of buttons (blueprint "custom action" inputs), run as a Home Assistant script sequence.

The settings keep the actions as the action selector gives them; they are checked with the script schema when
saved, and turned into a script when they run. The panel event is available as the variable ``nspanel_event``,
as in the blueprint.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.script import Script

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

HOLD_DEFAULT = "default"
HOLD_CUSTOM = "custom"


def validate(value: Any) -> Any:
    """The actions as given, when the script schema accepts them."""
    if value in (None, []):
        return []
    sequence = value if isinstance(value, list) else [value]
    cv.SCRIPT_SCHEMA(sequence)
    return sequence


ACTIONS = vol.All(vol.Any(list, dict, None), validate)


def has_actions(value: Any) -> bool:
    return bool(value) and isinstance(value, (list, dict))


async def async_run(
    hass: HomeAssistant, value: Any, name: str, event: Mapping[str, Any], context: Context | None = None
) -> str | None:
    """Run the actions; returns an error text when they could not run."""
    if not has_actions(value):
        return None
    try:
        sequence = cv.SCRIPT_SCHEMA(value if isinstance(value, list) else [value])
        script = Script(hass, sequence, name, DOMAIN, logger=_LOGGER)
        await script.async_run({"nspanel_event": dict(event)}, context or Context())
    except (vol.Invalid, HomeAssistantError) as err:
        return str(err)
    return None

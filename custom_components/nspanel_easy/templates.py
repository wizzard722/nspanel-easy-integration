"""Ready-made profiles: a room type, filled with the entities of a Home Assistant area.

A template only decides *which kinds* of entities go where and a few display choices; the entities come
from the area the user picks, so the result fits their home. The outcome is an ordinary profile.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .climate_page import CONF_CLIMATE
from .const import (
    BUTTONS_PER_PAGE,
    CHIP_COUNT,
    CONF_BUTTON_PAGES,
    CONF_CHIPS,
    CONF_INDOOR_TEMP,
    CONF_WEATHER,
    DEVICE_MODELS,
)
from .schema import SETTINGS_SCHEMA
from .screen import CONF_SCREENSAVER, CONF_WAKE_UP

# Domains a button can switch, in the order they fill the button pages.
BUTTON_DOMAINS = {
    "lighting": ("light", "switch"),
    "covers": ("cover",),
    "media": ("media_player",),
    "fans": ("fan",),
    "scenes": ("scene", "script"),
}


@dataclass(frozen=True)
class Template:
    """A room type: which button pages to fill, and a few display choices."""

    pages: tuple[str, ...]
    chips: tuple[str, ...] = ()
    climate: bool = True
    wake_up: bool = False
    screensaver: dict[str, Any] = field(default_factory=dict)


TEMPLATES: dict[str, Template] = {
    "living_room": Template(pages=("lighting", "scenes", "covers", "media"), chips=("light", "media_player")),
    "bedroom": Template(
        pages=("lighting", "covers", "media"),
        chips=("light",),
        screensaver={"show_time": True, "time_color": [64, 64, 64], "background": [0, 0, 0]},
    ),
    "kitchen": Template(pages=("lighting", "scenes", "media"), chips=("light",)),
    "hallway": Template(pages=("lighting", "scenes"), chips=("lock", "light"), climate=False, wake_up=True),
    "bathroom": Template(pages=("lighting", "fans"), chips=("fan", "light"), wake_up=True),
    "office": Template(pages=("lighting", "covers", "media"), chips=("light", "media_player")),
}


def _area_entities(hass: HomeAssistant, area_id: str) -> list[er.RegistryEntry]:
    """Visible entities in the area: their own area, or their device's area when they have none.

    The NSPanels themselves are left out: their relays and sensors are not room devices.
    """
    entities = er.async_get(hass)
    devices = dr.async_get(hass)
    result = []
    for entry in entities.entities.values():
        if entry.disabled_by or entry.hidden_by or entry.entity_category is not None:
            continue
        device = devices.async_get(entry.device_id) if entry.device_id else None
        if device is not None and device.model in DEVICE_MODELS:
            continue
        area = entry.area_id or (device.area_id if device else None)
        if area == area_id:
            result.append(entry)
    return sorted(result, key=lambda e: (e.name or e.original_name or e.entity_id).lower())


def _of(entries: Iterable[er.RegistryEntry], domains: Iterable[str]) -> list[str]:
    wanted = tuple(domains)
    return [e.entity_id for e in entries if e.domain in wanted]


def _first_sensor(hass: HomeAssistant, entries: list[er.RegistryEntry], device_class: str) -> str:
    for entry in entries:
        if entry.domain != "sensor":
            continue
        state = hass.states.get(entry.entity_id)
        if (entry.device_class or entry.original_device_class) == device_class or (
            state is not None and state.attributes.get("device_class") == device_class
        ):
            return entry.entity_id
    return ""


def build(hass: HomeAssistant, template_id: str, area_id: str | None) -> dict[str, Any]:
    """The settings of a new profile from a template, filled from the area (none: only the display choices)."""
    template = TEMPLATES[template_id]
    entries = _area_entities(hass, area_id) if area_id else []
    settings: dict[str, Any] = {}

    pages = []
    for kind in template.pages:
        ids = _of(entries, BUTTON_DOMAINS[kind])
        for start in range(0, len(ids), BUTTONS_PER_PAGE):
            pages.append({"label": "", "buttons": [{"entity": e} for e in ids[start : start + BUTTONS_PER_PAGE]]})
    if pages:
        settings[CONF_BUTTON_PAGES] = pages[:4]

    chips = [{"entity": e} for e in _of(entries, template.chips)][:CHIP_COUNT]
    if chips:
        settings[CONF_CHIPS] = chips
    if template.climate and (climate := _of(entries, ("climate",))):
        settings[CONF_CLIMATE] = climate[0]
    if temperature := _first_sensor(hass, entries, "temperature"):
        settings[CONF_INDOOR_TEMP] = temperature
    if weather := sorted(hass.states.async_entity_ids("weather")):
        settings[CONF_WEATHER] = weather[0]
    if template.wake_up and (motion := _of(entries, ("binary_sensor",))):
        moving = [e for e in motion if _device_class(hass, e) in ("motion", "occupancy", "presence")]
        if moving:
            settings[CONF_WAKE_UP] = moving[:1]
    if template.screensaver:
        settings[CONF_SCREENSAVER] = dict(template.screensaver)
    validated: dict[str, Any] = SETTINGS_SCHEMA(settings)
    return validated


def _device_class(hass: HomeAssistant, entity_id: str) -> str | None:
    entry = er.async_get(hass).async_get(entity_id)
    if entry is not None and (entry.device_class or entry.original_device_class):
        return entry.device_class or entry.original_device_class
    state = hass.states.get(entity_id)
    return state.attributes.get("device_class") if state else None

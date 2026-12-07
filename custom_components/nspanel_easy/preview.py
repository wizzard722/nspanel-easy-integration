"""Live preview of the panel screen for the NSPanels page.

The layout (positions, sizes, colours, fonts) comes from the NSPanel Easy TFT source files and the
icon choice from the firmware's icon rules, both in data/preview.json (scripts/build_preview_data.py,
ADR 0005). This module decides what each component shows; the page only draws it (principle 9).
The panel itself draws some details differently (fonts, button pictures): the preview is close, not exact.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import (
    BUTTON_PAGES,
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
    DOMAIN,
    HOME_VALUE_COUNT,
)
from .icons import icon_names
from .settings import is_entity, resolve_weather

DATA_FILE = Path(__file__).parent / "data" / "preview.json"
PREVIEW_DATA: HassKey[dict[str, Any]] = HassKey(f"{DOMAIN}_preview")
PAGES = ["home", *BUTTON_PAGES]

# Colours of the panel (as the firmware uses them).
GREY = "#cecfce"
DIM = "#848284"
WHITE = "#ffffff"
BUTTON_ON = "#cecfce"
BUTTON_OFF = "#212421"
ACTIVE_STATES = {STATE_ON, "open", "opening", "closing", "playing", "home", "heat", "cool", "heat_cool", "auto"}

WEATHER_ICONS = {
    "clear-night": "mdi:weather-night",
    "cloudy": "mdi:weather-cloudy",
    "exceptional": "mdi:alert-circle-outline",
    "fog": "mdi:weather-fog",
    "hail": "mdi:weather-hail",
    "lightning": "mdi:weather-lightning",
    "lightning-rainy": "mdi:weather-lightning-rainy",
    "partlycloudy": "mdi:weather-partly-cloudy",
    "pouring": "mdi:weather-pouring",
    "rainy": "mdi:weather-rainy",
    "snowy": "mdi:weather-snowy",
    "snowy-rainy": "mdi:weather-snowy-rainy",
    "sunny": "mdi:weather-sunny",
    "windy": "mdi:weather-windy",
    "windy-variant": "mdi:weather-windy-variant",
}


async def async_get_preview_data(hass: HomeAssistant) -> dict[str, Any]:
    """The layout and icon rules, read once (file read in the executor)."""
    if (data := hass.data.get(PREVIEW_DATA)) is None:
        loaded: dict[str, Any] = await hass.async_add_executor_job(_read_data)
        hass.data[PREVIEW_DATA] = loaded
        return loaded
    return data


def _read_data() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return data


def entity_icon(state: State | None, rules: Mapping[str, str], own_icon: str = "") -> str:
    """The icon of an entity, like the firmware: own icon, then device class and state, then domain."""
    if own_icon:
        return own_icon
    if state is None:
        return rules.get("unknown", "mdi:alert-circle")
    if isinstance(icon := state.attributes.get("icon"), str) and icon.startswith("mdi:"):
        return icon
    domain = state.domain
    device_class = state.attributes.get("device_class")
    for key in (
        f"{domain}.{device_class}-{state.state}" if device_class else None,
        f"{domain}.{device_class}" if device_class else None,
        f"{domain}-{state.state}",
        domain,
    ):
        if key and key in rules:
            return rules[key]
    return rules.get("unknown", "mdi:alert-circle")


def _tft_icon(text: str) -> str:
    """A fixed icon in the TFT: a character from U+E000 on, by its index in the icon names."""
    names = icon_names()
    index = ord(text[0]) - 0xE000 if text else -1
    return f"mdi:{names[index]}" if 0 <= index < len(names) else "mdi:help"


def _value(state: State | None, compact: bool, attribute: str = "") -> str:
    if state is None:
        return ""
    raw = state.attributes.get(attribute) if attribute else state.state
    if raw in (None, STATE_UNKNOWN, STATE_UNAVAILABLE):
        return "--"
    unit = state.attributes.get("temperature_unit" if attribute == "temperature" else "unit_of_measurement") or ""
    if attribute in ("temperature", "current_temperature") and not unit:
        unit = "°"
    try:
        number = float(raw)
        text = f"{number:.1f}".rstrip("0").rstrip(".") if not number.is_integer() else str(int(number))
    except (TypeError, ValueError):
        text = str(raw)
    if not unit:
        return text
    return f"{text}{unit}" if compact else f"{text} {unit}"


def _active(state: State | None) -> bool:
    return state is not None and state.state in ACTIVE_STATES


def render(
    hass: HomeAssistant,
    data: Mapping[str, Any],
    settings: Mapping[str, Any],
    page: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """What the panel shows on one page for these settings and the current states."""
    layout = data["pages"][page]
    rules: Mapping[str, str] = data["icon_rules"]
    compact = bool(settings.get(CONF_COMPACT_UNITS))
    now = now or dt_util.now()
    shown: dict[str, dict[str, Any]] = {}
    entities: set[str] = set()

    def state(entity_id: str) -> State | None:
        if not is_entity(entity_id):
            return None
        entities.add(entity_id)
        return hass.states.get(entity_id)

    def put(component: str, card: str | None = None, **values: Any) -> None:
        shown[component] = {**values, **({"card": card} if card else {})}

    # Chips: on both the home page and the button pages.
    for index, chip in enumerate(settings.get(CONF_CHIPS, [])[:CHIP_COUNT], start=1):
        entity_id = chip.get("entity", "")
        st = state(entity_id)
        if st is None or (not _active(st) and st.domain in ("light", "switch", "binary_sensor", "input_boolean")):
            continue  # the firmware hides a chip whose entity is off
        put(f"chip{index:02d}", "chips", icon=entity_icon(st, rules, chip.get("icon", "")), entity=entity_id)

    if page == "home":
        time_format = settings.get(CONF_TIME_FORMAT) or "%H:%M"
        put("time", "datetime", text=now.strftime(time_format.replace(" %p", "")).strip())
        if "%p" in time_format:
            put("meridiem", "datetime", text=now.strftime("%p"))
        put("date", "datetime", text=now.strftime(settings.get(CONF_DATE_FORMAT) or "%A, %d.%m"))

        weather_entities = sorted(hass.states.async_entity_ids("weather"))
        weather = resolve_weather(settings, weather_entities)
        if (wst := state(weather)) is not None:
            put("weather", "home", icon=WEATHER_ICONS.get(wst.state, "mdi:weather-cloudy"), entity=weather, color=WHITE)
        if settings.get(CONF_SHOW_OUTDOOR, True):
            outdoor = settings.get(CONF_OUTDOOR_TEMP) or weather
            ost = state(outdoor)
            put(
                "outdoor_temp",
                "home",
                text=_value(ost, compact, "temperature" if outdoor == weather else ""),
                entity=outdoor,
            )
        if settings.get(CONF_SHOW_INDOOR, True) and (indoor := settings.get(CONF_INDOOR_TEMP) or ""):
            ist = state(indoor)
            put("indr_temp_icon", "home", icon="mdi:home-thermometer-outline")
            put(
                "indr_temp",
                "home",
                text=_value(ist, compact, "current_temperature" if indoor.startswith("climate.") else ""),
                entity=indoor,
            )
        for index, item in enumerate(settings.get(CONF_HOME_VALUES, [])[:HOME_VALUE_COUNT], start=1):
            entity_id = item.get("entity", "")
            if (vst := state(entity_id)) is None:
                continue
            put(f"value{index:02d}_icon", "home", icon=entity_icon(vst, rules, item.get("icon", "")), entity=entity_id)
            put(f"value{index:02d}", "home", text=_value(vst, compact), entity=entity_id)
    else:
        number = BUTTON_PAGES.index(page) + 1
        card = f"buttons_{number}"
        pages = settings.get(CONF_BUTTON_PAGES, [])
        config = pages[number - 1] if number <= len(pages) else {}
        put("page_label", card, text=str(config.get("label") or ""))
        put("page_index", card, text=f"{number}/{len(BUTTON_PAGES)}")
        for index, button in enumerate(config.get("buttons", [])[:8], start=1):
            entity_id = button.get("entity", "")
            bst = state(entity_id)
            if bst is None and not is_entity(entity_id):
                continue
            active = _active(bst)
            fg = BUTTON_OFF if active else GREY
            name = button.get("name") or (bst.attributes.get("friendly_name") if bst else None) or entity_id
            put(f"button{index:02d}pic", card, box=BUTTON_ON if active else BUTTON_OFF, entity=entity_id)
            put(f"button{index:02d}icon", card, icon=entity_icon(bst, rules, button.get("icon", "")), color=fg)
            put(f"button{index:02d}text", card, text=str(name), color=fg)
            brightness = bst.attributes.get("brightness") if bst is not None and active else None
            if isinstance(brightness, (int, float)):
                put(f"button{index:02d}bri", card, text=f"{round(brightness * 100 / 255)}%", color=fg)

    items = []
    for comp in layout["components"]:
        what = shown.get(comp["name"])
        static = (
            comp.get("txt") if comp["name"].startswith(("bt_", "button_back")) and comp["name"] != "bt_icon" else None
        )
        if what is None and not static:
            continue
        item = {key: comp[key] for key in ("name", "x", "y", "w", "h") if key in comp}
        item["size"] = comp.get("size", 24)
        item["align"] = {0: "left", 1: "center", 2: "right"}.get(comp.get("xcen", 1), "center")
        item["color"] = comp.get("pco") or GREY
        if what is None:
            item["icon"] = _tft_icon(str(static))  # a fixed icon of the TFT (utilities, QR code, back, ...)
        else:
            item.update(what)
        items.append(item)
    return {
        "page": page,
        "background": layout.get("bco", "#000000"),
        "width": data["width"],
        "height": data["height"],
        "release": data["release"],
        "items": items,
        "entities": sorted(entities),
    }

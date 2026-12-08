"""The live preview of the details pages (light, cover, fan, switch, climate, media player, alarm).

The firmware draws these pages itself from the entity snapshot the integration sends (ADR 0015). The preview
draws the main parts of each page from the same entity state: the name and icon, the value and its slider,
the buttons the entity supports and which of them is active. The exact pictures and fonts of the TFT are not
copied (ADR 0030).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import State

from .climate_page import STYLES

PAGES = ("light", "cover", "fan", "switch", "climate", "media_player", "alarm")
DOMAIN_PAGES = {
    "light": "light",
    "cover": "cover",
    "fan": "fan",
    "switch": "switch",
    "input_boolean": "switch",
    "climate": "climate",
    "media_player": "media_player",
    "alarm_control_panel": "alarm",
}
WHITE = "#ffffff"
GREY = "#cecfce"
DARK = "#292c29"
ACCENT = "#1fa9ff"
OFF = "#5c5c5c"
# Climate page mode buttons of the TFT, by HVAC mode.
CLIMATE_MODES = {
    "auto": "button01",
    "heat_cool": "button02",
    "heat": "button03",
    "cool": "button04",
    "dry": "button05",
    "fan_only": "button06",
    "off": "button07",
}
# Alarm page buttons: arm service suffix, the button's component prefix, its text key and the state it shows.
ALARM_BUTTONS = (
    (1, "bt_home", "alarm.home", "armed_home"),
    (2, "bt_away", "alarm.away", "armed_away"),
    (4, "bt_night", "alarm.night", "armed_night"),
    (32, "bt_vacat", "alarm.vacation", "armed_vacation"),
    (16, "bt_bypass", "alarm.bypass", "armed_custom_bypass"),
    (0, "bt_disarm", "alarm.disarm", "disarmed"),
)
# Supported feature bits.
LIGHT_EFFECT = 4
COVER_STOP = 8
FAN_OSCILLATE = 2
FAN_PRESET = 8
MEDIA_VOLUME_SET = 4
MEDIA_VOLUME_MUTE = 8
MEDIA_PREVIOUS = 16
MEDIA_NEXT = 32
MEDIA_TURN_ON = 128

Put = Callable[..., None]


def page_for(entity_id: str) -> str | None:
    return DOMAIN_PAGES.get(entity_id.split(".")[0])


def _features(state: State) -> int:
    value = state.attributes.get("supported_features")
    return int(value) if isinstance(value, (int, float)) else 0


def _percent(value: Any) -> int | None:
    return max(0, min(100, round(value))) if isinstance(value, (int, float)) else None


def _number(value: Any, decimals: int = 1) -> str | None:
    return f"{value:.{decimals}f}" if isinstance(value, (int, float)) else None


def _slider(put: Put, name: str, level: int | None, color: str = ACCENT) -> None:
    if level is not None:
        put(name, level=level, color=color, vertical=True)


def draw(
    put: Put,
    page: str,
    state: State,
    name: str,
    icon: str,
    words: Mapping[str, str],
    unit: str,
) -> None:
    """Draw the details page of one entity."""
    available = state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
    on = state.state not in ("off", "closed", "idle", "standby", "disarmed", STATE_UNAVAILABLE, STATE_UNKNOWN)
    put("page_label", text=name)
    put("icon_state", icon=icon, color=WHITE if on else GREY)
    features = _features(state)
    attrs = state.attributes
    if page == "light":
        level = _percent(attrs.get("brightness", 0) * 100 / 255 if on and attrs.get("brightness") else 0)
        put("light_value", text=f"{level}%")
        _slider(put, "lightslider", level)
        put("power_button", icon="mdi:power", color=ACCENT if on else GREY)
        if features & LIGHT_EFFECT and attrs.get("effect_list"):
            put("effect_button", icon="mdi:creation", color=GREY)
    elif page == "cover":
        position = _percent(attrs.get("current_position"))
        if position is not None:
            put("cover_value", text=f"{position}%")
            _slider(put, "coverslider", position)
        if (tilt := _percent(attrs.get("current_tilt_position"))) is not None:
            put("tilt_value", text=f"{tilt}%")
            _slider(put, "tiltslider", tilt)
        put("cover_open", icon="mdi:window-shutter-open", color=GREY)
        put("cover_close", icon="mdi:window-shutter", color=GREY)
        if features & COVER_STOP:
            put("cover_stop", icon="mdi:stop-circle-outline", color=GREY)
    elif page == "fan":
        level = _percent(attrs.get("percentage")) if on else 0
        if level is not None:
            put("fan_value", text=f"{level}%")
            _slider(put, "fanslider", level)
        put("button_up", icon="mdi:fan-chevron-up", color=GREY)
        put("button_down", icon="mdi:fan-chevron-down", color=GREY)
        put("power_button", icon="mdi:power", color=ACCENT if on else GREY)
        if features & FAN_OSCILLATE:
            put("bt_oscillate", icon="mdi:autorenew", color=ACCENT if attrs.get("oscillating") else GREY)
        if features & FAN_PRESET and attrs.get("preset_modes"):
            put("mode_button", icon="mdi:tune-variant", color=GREY)
    elif page == "climate":
        _climate(put, state, words, unit, available)
    elif page == "media_player":
        _media(put, state, features, on)
    elif page == "alarm":
        for bit, prefix, key, armed in ALARM_BUTTONS:
            if bit and not features & bit:
                continue
            active = state.state == armed
            put(f"{prefix}_pic", fill=ACCENT if active else GREY)
            put(f"{prefix}_text", text=words.get(key, key.split(".")[1]), color=WHITE if active else DARK)
            put(f"{prefix}_icon", color=WHITE if active else DARK)


def _climate(put: Put, state: State, words: Mapping[str, str], unit: str, available: bool) -> None:
    attrs = state.attributes
    current = _number(attrs.get("current_temperature"))
    put("current_temp", text=f"{current}{unit}" if current else words.get("unavailable", "--"))
    low, high = _number(attrs.get("target_temp_low")), _number(attrs.get("target_temp_high"))
    target = _number(attrs.get("temperature"))
    if low and high:
        put("target_low", text=f"{low}{unit}")
        put("target_high", text=f"{high}{unit}")
    elif target:
        put("target_high", text=f"{target}{unit}")
    modes = attrs.get("hvac_modes") or []
    for mode, component in CLIMATE_MODES.items():
        if mode not in modes:
            continue
        put(component, color=_mode_color(mode) if available and state.state == mode else OFF)


def _mode_color(mode: str) -> str:
    """The colour of the active HVAC mode, as the climate chip uses it; white for off."""
    if mode == "off":
        return WHITE
    rgb = next((color for match, color, _icon in STYLES if match in mode), None)
    return "#{:02x}{:02x}{:02x}".format(*rgb) if rgb else ACCENT


def _media(put: Put, state: State, features: int, on: bool) -> None:
    attrs = state.attributes
    put("track", text=str(attrs.get("media_title") or ""))
    put("artist", text=str(attrs.get("media_artist") or attrs.get("app_name") or ""))
    volume = _percent((attrs.get("volume_level") or 0) * 100) if on else None
    if features & MEDIA_VOLUME_SET and volume is not None:
        put("vol_text", text=f"{volume}%")
        put("vol_slider", level=volume, color=WHITE, vertical=False)
        put("bt_vol_down", color=WHITE)
        put("bt_vol_up", color=WHITE)
    if features & MEDIA_VOLUME_MUTE:
        put("bt_mute", icon="mdi:volume-off" if attrs.get("is_volume_muted") else "mdi:volume-mute", color=WHITE)
    duration, position = attrs.get("media_duration"), attrs.get("media_position")
    if isinstance(duration, (int, float)) and duration > 0 and isinstance(position, (int, float)):
        put("time_current", text=_clock(position))
        put("time_total", text=_clock(duration))
        put("time_progress", level=_percent(position * 100 / duration), color="#840042", vertical=False)
    if features & MEDIA_PREVIOUS:
        put("bt_prev", color=WHITE)
    put("bt_play_pause", icon="mdi:pause" if state.state == "playing" else "mdi:play", color=WHITE)
    if features & MEDIA_NEXT:
        put("bt_next", color=WHITE)
    if features & MEDIA_TURN_ON:
        put("bt_on_off", color=ACCENT if on else WHITE)


def _clock(seconds: float) -> str:
    total = int(seconds)
    return (
        f"{total // 3600}:{total // 60 % 60:02d}:{total % 60:02d}"
        if total >= 3600
        else f"{total // 60}:{total % 60:02d}"
    )

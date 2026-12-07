"""Tests of the live preview."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, State
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy.const import DOMAIN
from custom_components.nspanel_easy.preview import _tft_icon, _value, async_get_preview_data, entity_icon, render

RULES = {
    "light": "mdi:lightbulb",
    "binary_sensor.door-on": "mdi:door-open",
    "sensor.temperature": "mdi:thermometer",
    "sun-below_horizon": "mdi:weather-night",
    "unknown": "mdi:alert-circle",
}


def _items(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["name"]: item for item in result["items"]}


def test_entity_icon() -> None:
    assert entity_icon(None, RULES) == "mdi:alert-circle"
    assert entity_icon(State("light.a", "on"), RULES, "mdi:star") == "mdi:star"
    assert entity_icon(State("light.a", "on", {"icon": "mdi:lamp"}), RULES) == "mdi:lamp"
    assert entity_icon(State("light.a", "on"), RULES) == "mdi:lightbulb"
    assert entity_icon(State("binary_sensor.d", "on", {"device_class": "door"}), RULES) == "mdi:door-open"
    assert entity_icon(State("sensor.t", "21", {"device_class": "temperature"}), RULES) == "mdi:thermometer"
    assert entity_icon(State("sun.sun", "below_horizon"), RULES) == "mdi:weather-night"
    assert entity_icon(State("vacuum.x", "docked"), RULES) == "mdi:alert-circle"
    assert entity_icon(State("vacuum.x", "docked"), {}) == "mdi:alert-circle"


def test_value_and_tft_icon() -> None:
    assert _value(None, False) == ""
    assert _value(State("sensor.t", "21.50", {"unit_of_measurement": "°C"}), False) == "21.5 °C"
    assert _value(State("sensor.t", "21.0", {"unit_of_measurement": "°C"}), True) == "21°C"
    assert _value(State("sensor.t", "unavailable"), False) == "--"
    assert _value(State("sensor.t", "abc"), False) == "abc"
    assert (
        _value(State("weather.h", "sunny", {"temperature": 7, "temperature_unit": "°C"}), True, "temperature") == "7°C"
    )
    assert _value(State("climate.c", "heat", {"current_temperature": 20.5}), False, "current_temperature") == "20.5 °"
    assert _tft_icon("") == "mdi:qrcode-scan"
    assert _tft_icon("") == "mdi:help"


async def test_render_pages(hass: HomeAssistant) -> None:
    hass.states.async_set("weather.home", "rainy", {"temperature": 7, "temperature_unit": "°C"})
    hass.states.async_set("sensor.indoor", "21.4", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.power", "350", {"unit_of_measurement": "W"})
    hass.states.async_set("light.on", "on", {"brightness": 128, "friendly_name": "Plafond"})
    hass.states.async_set("light.off", "off")
    data = await async_get_preview_data(hass)
    assert await async_get_preview_data(hass) is data
    settings = {
        "time_format": "%-I:%M %p",
        "date_format": "%d.%m",
        "indoor_temp_entity": "sensor.indoor",
        "home_values": [{"entity": "sensor.power"}, {"entity": "sensor.gone"}],
        "chips": [{"entity": "light.on"}, {"entity": "light.off"}],
        "button_pages": [
            {"label": "Woonkamer", "buttons": [{"entity": "light.on"}, {"entity": "light.off", "name": "Uit"}]}
        ],
    }
    now = datetime(2026, 12, 7, 14, 5)
    home = render(hass, data, settings, "home", now)
    items = _items(home)
    assert home["background"] == "#000000" and home["width"] == 480
    assert home["background_picture"] == "/nspanel_easy/frontend/pictures/picture-0000.png"
    assert items["time"]["text"] == "2:05" and items["meridiem"]["text"] == "PM"
    assert items["date"]["text"] == "07.12"
    assert items["weather"]["picture"] == "/nspanel_easy/frontend/pictures/picture-0004.png"
    assert items["wifi_icon"]["icon"] == "mdi:wifi" and items["indr_temp_icon"]["icon"] == "mdi:thermometer"
    assert items["outdoor_temp"]["text"] == "7 °C"
    assert items["indr_temp"]["text"] == "21.4 °C"
    assert items["value01"]["text"] == "350 W" and items["value01"]["card"] == "home"
    assert "value02" not in items
    assert items["chip01"]["icon"] == "mdi:lightbulb" and "chip02" not in items
    assert items["bt_qrcode"]["icon"] == "mdi:qrcode-scan"
    assert "bt_icon" not in items
    assert set(home["entities"]) >= {"weather.home", "sensor.indoor", "light.on"}

    page = _items(render(hass, data, settings, "buttonpage01", now))
    assert page["page_label"]["text"] == "Woonkamer"
    assert page["button01pic"]["crop"].endswith("picture-0047.png")
    assert page["button02pic"]["crop"].endswith("picture-0046.png")
    assert page["button01text"]["text"] == "Plafond" and page["button02text"]["text"] == "Uit"
    assert page["button01bri"]["text"] == "50%" and "button02bri" not in page
    assert page["chip01"]["card"] == "chips"
    # The panel's own parts: its temperature without an indoor entity, relay chips, offline wifi.
    hass.states.async_set("sensor.panel_temperature", "19.84", {"unit_of_measurement": "°C"})
    hass.states.async_set("switch.panel_relay_1", "on")
    hass.states.async_set("switch.panel_relay_2", "off")
    hass.states.async_set("sun.sun", "below_horizon")
    hass.states.async_set("weather.home", "sunny", {"temperature": 7, "temperature_unit": "°C"})
    panel = {
        "temperature": "sensor.panel_temperature",
        "relay1": "switch.panel_relay_1",
        "relay2": "switch.panel_relay_2",
        "online": False,
    }
    own = _items(render(hass, data, {**settings, "indoor_temp_entity": ""}, "home", now, panel=panel))
    assert own["indr_temp"]["text"] == "19.8 °C" and own["indr_temp"]["entity"] == "sensor.panel_temperature"
    assert own["chip_relay1"]["icon"] == "mdi:numeric-1-box-outline" and "chip_relay2" not in own
    assert own["wifi_icon"]["icon"] == "mdi:wifi-off"
    assert own["weather"]["picture"].endswith("picture-0015.png")
    hass.states.async_set("sensor.indoor", "unavailable")
    assert _items(render(hass, data, settings, "home", now, panel=panel))["indr_temp"]["text"] == "19.8 °C"
    assert _items(render(hass, data, settings, "home", now))["indr_temp"]["text"] == "--"
    hass.states.async_set("weather.home", "something-new")
    assert _items(render(hass, data, settings, "home", now))["weather"]["picture"].endswith("picture-0001.png")
    empty = _items(render(hass, data, {**settings, "show_outdoor_temp": False, "show_indoor_temp": False}, "home", now))
    assert "outdoor_temp" not in empty and "indr_temp" not in empty
    assert _items(render(hass, data, settings, "buttonpage04", now))["page_label"]["text"] == ""


async def test_render_websocket(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    hass.states.async_set("light.hal", "on")
    client = await hass_ws_client(hass)

    async def call(**data: Any) -> dict[str, Any]:
        await client.send_json_auto_id({"type": f"{DOMAIN}/preview/render", **data})
        return await client.receive_json()

    msg = await call(page="buttonpage01", entry_id=config_entry.entry_id)
    assert _items(msg["result"])["page_label"]["text"] == "Woonkamer"
    msg = await call(page="buttonpage01", profile_id="p1", settings={"button_pages": [{"label": "Nieuw"}]})
    assert _items(msg["result"])["page_label"]["text"] == "Nieuw"
    msg = await call(page="home")
    assert msg["success"]
    msg = await call(page="home", profile_id="p1")
    assert _items(msg["result"])["wifi_icon"]["icon"] == "mdi:wifi"
    msg = await call(page="home", entry_id=config_entry.entry_id)
    assert _items(msg["result"])["wifi_icon"]["icon"] == "mdi:wifi"
    assert (await call(page="home", profile_id="nope"))["error"]["code"] == "not_found"
    assert (await call(page="home", entry_id="nope"))["error"]["code"] == "not_found"
    assert (await call(page="nope"))["error"]["code"] == "invalid_format"

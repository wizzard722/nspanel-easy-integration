"""Tests of the live preview."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, State
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy.const import DOMAIN
from custom_components.nspanel_easy.preview import (
    _tft_icon,
    _value,
    async_get_preview_data,
    entity_icon,
    format_date,
    hex_color,
    language,
    render,
)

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
    assert home["housing"] == "black"
    assert render(hass, data, {**settings, "housing_color": "white"}, "home", now)["housing"] == "white"
    items = _items(home)
    assert home["background"] == "#000000" and home["width"] == 480
    assert home["background_picture"] == "/nspanel_easy/frontend/pictures/picture-0000.png"
    assert items["time"]["text"] == "2:05" and items["meridiem"]["text"] == "PM"
    assert items["date"]["text"] == "07.12"
    assert items["weather"]["picture"] == "/nspanel_easy/frontend/pictures/picture-0004.png"
    assert items["wifi_icon"]["icon"] == "mdi:wifi" and items["indr_temp_icon"]["icon"] == "mdi:thermometer"
    assert items["outdoor_temp"]["text"] == "7.0 °C"
    assert items["indr_temp"]["text"] == "21.4 °C"
    assert items["value01"]["text"] == "350 W" and items["value01"]["card"] == "home"
    assert "value02" not in items
    assert items["chip01"]["icon"] == "mdi:lightbulb" and "chip02" not in items
    assert items["chip01"]["color"] == "#c8ccc8"
    # The home page icons of pages the blueprint did not show stay hidden.
    assert "bt_qrcode" not in items and "bt_utilities" not in items
    # Hardware buttons without an entity: no bar, no label.
    assert "left_bt_bar" not in items and "left_bt_text" not in items
    assert "bt_icon" not in items
    assert set(home["entities"]) >= {"weather.home", "sensor.indoor", "light.on"}

    page = _items(render(hass, data, settings, "buttonpage01", now))
    assert page["page_label"]["text"] == "Woonkamer"
    assert page["button01pic"]["crop"].endswith("picture-0047.png")
    assert page["button02pic"]["crop"].endswith("picture-0046.png")
    assert page["button01text"]["text"] == "Plafond" and page["button02text"]["text"] == "Uit"
    assert page["button01bri"]["text"] == "50%" and "button02bri" not in page
    # By default the firmware shows no chips on the button pages; with chips_page_buttons the title goes under them.
    assert "chip01" not in page
    chips = _items(render(hass, data, settings, "buttonpage01", now, panel={"chips_buttons": True}))
    assert chips["chip01"]["card"] == "chips" and chips["label_chips"]["text"] == "Woonkamer"
    assert "page_label" not in chips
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


async def test_render_like_the_panel(hass: HomeAssistant) -> None:
    """Dutch date, compact temperatures, colours, home buttons and the hardware buttons."""
    hass.config.language = "nl"
    hass.states.async_set("weather.home", "cloudy", {"temperature": 17})
    hass.states.async_set("binary_sensor.motion", "on", {"device_class": "motion"})
    hass.states.async_set("light.fan", "on", {"icon": "mdi:ceiling-fan"})
    hass.states.async_set("light.desk", "off")
    hass.states.async_set("switch.panel_relay_1", "on")
    data = await async_get_preview_data(hass)
    settings = {
        "date_format": "%A, %d.%m",
        "compact_unit_display": True,
        "chips": [{"entity": "binary_sensor.motion", "icon_color": [255, 128, 0]}],
        "home_buttons": [{"entity": "light.fan", "icon_color": [255, 0, 0]}, {}, {"entity": "light.desk"}],
        "home_icons": {"qrcode": True},
        "hardware": {
            "left": {"entity": "light.fan", "name": "Licht ventilator", "color": [255, 255, 255]},
            "right": {"entity": "light.desk", "label_type": "Icon"},
            "bars_pages": ["home", "buttonpage01"],
            "relay1_icon": "mdi:fan",
            "relay1_icon_color": [0, 0, 255],
        },
    }
    now = datetime(2026, 12, 7, 14, 5)
    items = _items(render(hass, data, settings, "home", now, panel={"relay1": "switch.panel_relay_1"}))
    assert items["date"]["text"] == "Maandag, 07.12"
    assert items["outdoor_temp"]["text"] == "17.0°C"
    assert items["chip01"]["color"] == "#ff8000"
    assert items["chip_relay1"]["icon"] == "mdi:fan" and items["chip_relay1"]["color"] == "#0000ff"
    assert items["button01"]["icon"] == "mdi:ceiling-fan" and items["button01"]["color"] == "#ff0000"
    assert items["button03"]["color"] == "#5c5c5c" and "button02" not in items
    assert items["bt_qrcode"]["icon"] == "mdi:qrcode-scan" and "bt_entities" not in items
    assert items["left_bt_text"]["text"] == "Licht ventilator" and items["left_bt_text"]["color"] == "#ffffff"
    assert items["right_bt_text"]["icon"] == "mdi:alert-circle"
    assert items["left_bt_bar"]["fill"] == "#1fa9ff" and items["right_bt_bar"]["fill"] == "#2c2c2c"
    page = _items(render(hass, data, settings, "buttonpage01", now))
    assert "left_bt_bar" in page and "left_bt_text" not in page
    assert "left_bt_bar" not in _items(render(hass, data, settings, "buttonpage02", now))
    hass.states.async_set("weather.home", "cloudy", {"temperature": "n/a"})
    assert (
        _items(render(hass, data, {**settings, "temperature_unit": "°F"}, "home", now))["outdoor_temp"]["text"] == "--"
    )
    hass.states.async_set("weather.home", "cloudy", {"temperature": 63.4})
    assert (
        _items(render(hass, data, {**settings, "temperature_unit": "°F"}, "home", now))["outdoor_temp"]["text"]
        == "63°F"
    )


def test_language_and_date() -> None:
    dates = {"nl": {}, "zh-tw": {}, "en": {}}
    assert language("nl", dates) == "nl" and language("nl-BE", dates) == "nl"
    assert language("zh-Hant", dates) == "zh-tw" and language("xx", dates) == "en" and language(None, dates) == "en"
    names = {"A": ["Ma%"] * 7, "a": ["ma"] * 7, "B": ["mei"] * 12, "b": ["m"] * 12}
    assert format_date(datetime(2026, 5, 4), "%A %a %-d %B %b %-m", names) == "Ma% ma 4 mei m 5"
    assert format_date(datetime(2026, 5, 4), "%d.%m", None) == "04.05"
    assert hex_color("x", [1, 2, 3]) == "#010203" and hex_color([300, -1, 16], [0, 0, 0]) == "#ff0010"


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


async def test_render_entity_pages(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.power", "350", {"unit_of_measurement": "W", "friendly_name": "Vermogen"})
    data = await async_get_preview_data(hass)
    settings = {
        "entity_pages": [
            {"label": "Energie", "entities": [{"entity": "sensor.power"}, {}, {"entity": "sensor.gone", "name": "Weg"}]}
        ],
        "qrcode": {"value": "x"},
    }
    now = datetime(2026, 12, 7, 14, 5)
    page = _items(render(hass, data, settings, "entitypage01", now))
    assert page["page_label"]["text"] == "Energie" and page["page_label"]["card"] == "entities_1"
    assert page["value01_label"]["text"] == "Vermogen" and page["value01"]["text"] == "350 W"
    assert page["value01_icon"]["icon"]
    assert page["value03_label"]["text"] == "Weg" and page["value03"]["text"] == "--"
    assert "value02" not in page and page["button_back"]["icon"]
    hidden = _items(render(hass, data, {**settings, "entity_pages_show_icons": False}, "entitypage01", now))
    assert "value01_icon" not in hidden
    home = _items(render(hass, data, settings, "home", now))
    assert home["bt_entities"]["card"] == "entities_1" and home["bt_qrcode"]["card"] == "qrcode"
    assert home["bt_entities"]["icon"] == "mdi:format-list-bulleted-square"
    assert _items(render(hass, data, {}, "entitypage04", now))["page_label"]["text"] == ""


async def test_render_climate_chip(hass: HomeAssistant) -> None:
    """The climate chip shows like on the panel: always, or only while the climate is active."""
    hass.states.async_set("climate.room", "heat", {"hvac_action": "idle"})
    data = await async_get_preview_data(hass)
    settings: dict[str, Any] = {"climate_entity": "climate.room", "climate_chip_visibility": "always"}
    chip = _items(render(hass, data, settings, "home"))["chip_climate"]
    assert (chip["icon"], chip["entity"], chip["color"], chip["card"]) == (
        "mdi:thermometer",
        "climate.room",
        "#5c5c5c",
        "climate",
    )
    assert "chip_climate" not in _items(render(hass, data, {**settings, "climate_chip_visibility": ""}, "home"))
    hass.states.async_set("climate.room", "heat", {"hvac_action": "heating"})
    assert _items(render(hass, data, {"climate_entity": "climate.room"}, "home"))["chip_climate"]["icon"] == (
        "mdi:thermometer-lines"
    )
    assert "chip_climate" not in _items(render(hass, data, settings, "buttonpage01"))


async def test_render_action_pages(hass: HomeAssistant) -> None:
    """Weather, utilities, QR code and screensaver: drawn from the actions the integration sends."""
    from unittest.mock import patch

    from custom_components.nspanel_easy import preview as pv

    hass.config.language = "nl"
    hass.states.async_set("weather.home", "rainy", {"temperature": 5, "temperature_unit": "°C", "humidity": 90})
    hass.states.async_set("sensor.solar", "1200", {"unit_of_measurement": "W"})
    data = await async_get_preview_data(hass)
    now = datetime(2026, 12, 7, 14, 5)
    forecast = [
        {"datetime": "2026-12-08T12:00:00+00:00", "condition": "sunny", "temperature": 8, "templow": 2},
    ]
    with patch.object(pv, "async_forecast", return_value=("daily", forecast)):
        today = _items(await pv.async_render(hass, data, {}, "weather01", now))
        tomorrow = _items(await pv.async_render(hass, data, {}, "weather02", now))
    assert today["day"]["text"] == "Vandaag" and today["date"]["text"] == "Maandag, 07.12"
    assert today["weather_icon"]["picture"].endswith("picture-0004.png")
    assert today["page_index"]["text"] == "●○○○○" and today["weather_icon"]["card"] == "home"
    assert tomorrow["day"]["text"] == "Morgen" and tomorrow["temperature"]["text"] == "2 °C / 8 °C"
    assert tomorrow["weather_icon"]["picture"].endswith("picture-0002.png")

    settings: dict[str, Any] = {
        "utilities": {
            "enabled": True,
            "title": "Energie",
            "groups": {"group01": {"label": "Zon", "icon": "mdi:solar-power", "value1": "sensor.solar"}},
        }
    }
    util = _items(await pv.async_render(hass, data, settings, "utilities", now))
    assert util["title"]["text"] == "Energie" and util["title_icon"]["icon"] == "mdi:gauge"
    assert util["group01"]["text"] == "1200 W" and util["group01_label"]["text"] == "Zon"
    assert util["group01_icon"]["icon"] == "mdi:solar-power" and util["group01_line"]["fill"].startswith("#")
    assert "group02" not in util

    qr = _items(render(hass, data, {"qrcode": {"title": "Gasten", "value": "WIFI:S:x;P:geheim;;"}}, "qrcode", now))
    assert qr["qr"]["qr"] is True and qr["page_label"]["text"] == "Gasten"
    assert "geheim" not in str(qr)
    assert "qr" not in _items(render(hass, data, {}, "qrcode", now))

    saver = render(hass, data, {"screensaver": {"show_time": True, "background": [0, 0, 64]}}, "screensaver", now)
    assert saver["background"] == "#000040" and _items(saver)["text"]["text"] == "14:05"
    big = _items(
        render(
            hass,
            data,
            {"screensaver": {"show_time": True, "time_font": 12}, "time_format": "%I:%M %p"},
            "screensaver",
            now,
        )
    )
    assert big["time_hour"]["text"] == "02" and big["time_hour"]["size"] == 188 and big["time_meridiem"]["text"] == "PM"
    assert _items(render(hass, data, {}, "screensaver", now)) == {}


def test_play_commands() -> None:
    from custom_components.nspanel_easy import preview_pages as pp

    shown: dict[str, dict[str, Any]] = {}

    def put(component: str, **values: Any) -> None:
        shown[component] = {**shown.get(component, {}), **values}

    calls = [
        (
            "component_text_list",
            {
                "page": "mem",
                "id": "command",
                "txt_list": ['a.txt="say \\"hi\\""', "a.pco=63488", "vis b,1", "vis a,0", "x.bco=31", "nonsense"],
            },
        ),
        ("icon", {"page": "p", "id": "c", "icon": "", "icon_color": [1, 2, 3], "visible": True}),
        ("icon", {"page": "p", "id": "b", "icon": "", "visible": False}),
        ("component_color", {"page": "p", "id": "d", "color": [255, 0, 0]}),
        ("component_text_list", {"page": "other", "id": "e", "txt_list": ["x"]}),
    ]
    pp.play("p", calls, put, lambda c: shown.pop(c, None), lambda n: f"pic{n}")
    assert "a" not in shown and "b" not in shown and shown["x"] == {"fill": "#0000ff"}
    assert shown["c"] == {"icon": "mdi:vector-square", "color": "#010203"} and shown["d"] == {"color": "#ff0000"}
    assert "e" not in shown
    assert pp.glyph_icon("ab") is None and pp.glyph_icon("a") is None and pp.rgb_hex("x") is None
    assert pp.rgb565_hex(65535) == "#ffffff"


async def test_render_details_pages(hass: HomeAssistant) -> None:
    """Details pages are drawn from the entity the panel shows (the main climate for the climate page)."""
    from custom_components.nspanel_easy import preview as pv

    hass.config.language = "nl"
    hass.states.async_set("light.desk", "on", {"brightness": 128, "supported_features": 4, "effect_list": ["a"]})
    hass.states.async_set(
        "cover.blind", "open", {"current_position": 40, "current_tilt_position": 10, "supported_features": 15}
    )
    hass.states.async_set(
        "fan.vent", "on", {"percentage": 60, "supported_features": 10, "oscillating": True, "preset_modes": ["x"]}
    )
    hass.states.async_set("switch.pump", "off", {"friendly_name": "Pomp"})
    hass.states.async_set(
        "climate.room",
        "heat",
        {
            "current_temperature": 20.5,
            "temperature": 21,
            "hvac_modes": ["off", "heat", "auto"],
            "friendly_name": "Kamer",
        },
    )
    hass.states.async_set("sensor.hum", "45", {"unit_of_measurement": "%"})
    hass.states.async_set(
        "media_player.tv",
        "playing",
        {
            "media_title": "Song",
            "media_artist": "Band",
            "volume_level": 0.3,
            "is_volume_muted": False,
            "media_duration": 3700,
            "media_position": 65,
            "supported_features": 4 | 8 | 16 | 32 | 128,
        },
    )
    hass.states.async_set("alarm_control_panel.home", "armed_away", {"supported_features": 3})
    data = await async_get_preview_data(hass)
    now = datetime(2026, 12, 7, 14, 5)

    async def draw(page: str, entity: str | None = None, settings: dict[str, Any] | None = None) -> dict[str, Any]:
        panel = {"entity": entity} if entity else None
        return _items(await pv.async_render(hass, data, settings or {}, page, now, panel))

    light = await draw("light", "light.desk")
    assert light["light_value"]["text"] == "50%" and light["lightslider"]["level"] == 50
    assert light["power_button"]["color"] == "#1fa9ff" and light["effect_button"]["icon"] == "mdi:creation"
    assert light["page_label"]["entity"] == "light.desk"
    cover = await draw("cover", "cover.blind")
    assert cover["cover_value"]["text"] == "40%" and cover["tilt_value"]["text"] == "10%" and "cover_stop" in cover
    fan = await draw("fan", "fan.vent")
    assert fan["fanslider"]["level"] == 60 and fan["bt_oscillate"]["color"] == "#1fa9ff" and "mode_button" in fan
    switch = await draw("switch", "switch.pump")
    assert switch["page_label"]["text"] == "Pomp" and switch["icon_state"]["color"] == "#cecfce"
    # The wrong kind of entity for the page draws nothing but the back button.
    assert set(await draw("light", "switch.pump")) == {"button_back"}

    settings = {"climate_entity": "climate.room", "climate_values": [{"entity": "sensor.hum"}]}
    climate = await draw("climate", settings=settings)
    assert climate["current_temp"]["text"] == "20.5°C" and climate["target_high"]["text"] == "21.0°C"
    assert climate["button03"]["color"] == "#ff5722" and climate["button03"]["icon"] == "mdi:fire"
    assert climate["button07"]["color"] == "#5c5c5c" and "button04" not in climate
    assert climate["value01"]["text"] == "45 %" and climate["page_label"]["text"] == "Kamer"
    hass.states.async_set(
        "climate.room", "heat_cool", {"target_temp_low": 19, "target_temp_high": 23, "hvac_modes": ["heat_cool", "off"]}
    )
    dual = await draw("climate", settings=settings)
    assert dual["target_low"]["text"] == "19.0°C" and dual["current_temp"]["text"] == "Niet beschikbaar"
    assert dual["button02"]["color"] == "#ffc107"
    hass.states.async_set("climate.room", "off", {"hvac_modes": ["heat", "off"]})
    assert (await draw("climate", settings=settings))["button07"]["color"] == "#ffffff"

    media = await draw("media_player", "media_player.tv")
    assert media["track"]["text"] == "Song" and media["artist"]["text"] == "Band" and media["vol_text"]["text"] == "30%"
    assert media["time_total"]["text"] == "1:01:40" and media["time_current"]["text"] == "1:05"
    assert media["bt_play_pause"]["icon"] == "mdi:pause" and media["bt_on_off"]["color"] == "#1fa9ff"
    alarm = await draw("alarm", "alarm_control_panel.home")
    assert alarm["bt_away_text"]["text"] == "Weg" and alarm["bt_away_pic"]["fill"] == "#1fa9ff"
    assert alarm["bt_home_icon"]["icon"] == "mdi:shield-home" and "bt_night_pic" not in alarm
    assert alarm["bt_disarm_text"]["text"] == "Uit"


async def test_render_more_details_pages(hass: HomeAssistant) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.nspanel_easy import preview as pv

    end = (dt_util.utcnow() + timedelta(minutes=5, seconds=3)).isoformat()
    hass.states.async_set("timer.tea", "active", {"duration": "0:10:00", "finishes_at": end})
    hass.states.async_set("timer.egg", "paused", {"duration": "0:06:00", "remaining": "0:02:00"})
    hass.states.async_set("timer.idle", "idle", {"duration": "0:01:00"})
    hass.states.async_set("vacuum.robo", "returning", {"battery_level": 45})
    hass.states.async_set("vacuum.full", "docked", {"battery_level": 100})
    hass.states.async_set(
        "water_heater.boiler",
        "eco",
        {"current_temperature": 55, "temperature": 60, "operation_list": ["eco", "off"], "operation_mode": "eco"},
    )
    hass.states.async_set("humidifier.hum", "on", {"current_humidity": 40, "humidity": 50})
    hass.states.async_set("sensor.flow", "3", {"unit_of_measurement": "l/min"})
    data = await async_get_preview_data(hass)

    async def draw(page: str, entity: str, settings: dict[str, Any] | None = None) -> dict[str, Any]:
        return _items(await pv.async_render(hass, data, settings or {}, page, None, {"entity": entity}))

    tea = await draw("timer", "timer.tea")
    assert tea["countdown"]["text"] in ("0:05:03", "0:05:02") and tea["bt_play_pic"]["fill"] == "#1fa9ff"
    assert (await draw("timer", "timer.egg"))["countdown"]["text"] == "0:02:00"
    assert (await draw("timer", "timer.idle"))["countdown"]["text"] == "0:01:00"
    robo = await draw("vacuum", "vacuum.robo")
    assert robo["state_label"]["text"] == "Returning" and robo["battery_value"]["text"] == "45%"
    assert robo["battery_icon"]["icon"] == "mdi:battery-40" and robo["bt_stop"]["icon"] == "mdi:stop-circle-outline"
    assert (await draw("vacuum", "vacuum.full"))["battery_icon"]["icon"] == "mdi:battery"
    boiler = await draw("water_heater", "water_heater.boiler", {"water_heater_values": [{"entity": "sensor.flow"}]})
    assert boiler["current_temp"]["text"] == "55.0°C" and boiler["target"]["text"] == "60.0°C"
    assert boiler["button02"]["color"] == "#1fa9ff" and boiler["button08"]["color"] == "#5c5c5c"
    assert boiler["value01"]["text"] == "3 l/min"
    hum = await draw("water_heater", "humidifier.hum")
    assert hum["current_temp"]["text"] == "40%" and hum["target"]["text"] == "50%"

"""Tests of going back to the blueprint: settings -> blueprint inputs, the reverse of the import."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy import blueprint_export as bx
from custom_components.nspanel_easy.blueprint_import import TAKEN, convert
from custom_components.nspanel_easy.const import DOMAIN
from custom_components.nspanel_easy.profiles import async_get_profile_store

NOTIFY = [{"action": "notify.notify", "data": {"message": "hi"}}]

# Every kind of input the import takes over (taken from the import tests).
INPUTS: dict[str, Any] = {
    "date_format": "%A, %d %B",
    "time_format": "%-I:%M %p",
    "compact_unit_display": True,
    "home_indoor_temp_visible": False,
    "home_outdoor_temp_visible": True,
    "temperature_unit": "°F",
    "weather_entity": "weather.home",
    "outdoortemp": "sensor.outside",
    "indoortemp": "sensor.room",
    "date_label_color": [255, 0, 0],
    "time_label_color": [0, 255, 0],
    "button_pages_icon_size": 7,
    "home_value01": "sensor.power",
    "home_value01_icon": "mdi:gauge",
    "home_value01_label_color": [1, 2, 3],
    "home_value01_graph": True,
    "home_value01_graph_min": "0",
    "home_value03": "sensor.humidity",
    "chip02": "light.hal",
    "chip02_inverted": True,
    "chip02_icon_color": [3, 3, 3],
    "button_page01_label": "Woonkamer",
    "entity01": "light.a",
    "entity01_name": "Plafond",
    "entity01_confirm": True,
    "entity01_state_entity": "binary_sensor.door",
    "entity01_custom_action": NOTIFY,
    "entity10": "cover.b",
    "button_page03_label": "Leeg",
    "home_custom_button01": "light.fan",
    "home_custom_button01_icon": "mdi:fan",
    "home_custom_button01_confirm": True,
    "home_custom_button03": "light.desk",
    "alarm": "alarm_control_panel.home",
    "home_custom_button07_icon": "mdi:shield",
    "custom_buttons_font_size": 10,
    "left_button_entity": "light.fan",
    "left_button_name": "Licht ventilator",
    "left_button_color": [255, 255, 255],
    "hw_button_bar_left_always_show": True,
    "left_button_hold_select": "Custom Action",
    "left_button_hold_custom_action": NOTIFY,
    "left_button_double_click_custom_action": NOTIFY,
    "right_button_entity": "switch.desk",
    "right_button_state_entity": "light.desk",
    "right_button_label_type": "Icon",
    "right_button_click_custom_action": NOTIFY,
    "hw_buttons_bars_visible_pages": ["home", "buttonpage01"],
    "hw_buttons_labels_pages": [],
    "hw_buttons_bar_color_on": [1, 2, 3],
    "relay_1_local_fallback": True,
    "relay01_icon": "mdi:fan",
    "relay02_icon_color": [0, 0, 255],
    "entity_page01_label": "Energie",
    "entities_entity01": "sensor.power",
    "entities_entity01_name": "Vermogen",
    "entities_entity03": "sensor.gas",
    "entities_entity03_icon": "mdi:fire",
    "entities_entity10": "sensor.water",
    "entitypages_value_alignment": 1,
    "entitypages_show_entities_icons": False,
    "home_button06_icon": "mdi:list-box",
    "home_button06_icon_color": [1, 2, 3],
    "qrcode_label": "Wifi",
    "qrcode_value": "WIFI:S:x;;",
    "qrcode_entity": "input_text.qr",
    "home_button05_icon": "mdi:wifi",
    "home_button05_icon_color": [4, 5, 6],
    "climate": "climate.living",
    "climate_chip_visibility": "always",
    "climate_page_button_font_size": 9,
    "button_back_font_size": 7,
    "decimal_separator": ",",
    "weather_forecast_max_first": True,
    "button_tap_behavior": "details_when_adjustable",
    "climate_value01": "sensor.flow",
    "climate_value01_icon": "mdi:water",
    "water_heater_value03": "sensor.t",
    "humidifier_value01": "sensor.h",
    "home_indoor_temp_icon": "mdi:home",
    "home_indoor_temp_icon_color": [4, 5, 6],
    "icon_color_fallback_on": [7, 8, 9],
    "icon_color_fallback_off": [9, 8, 7],
    "sun_zone": "zone.work",
    "domain_automation_button_action": "trigger",
    "entity_details_pages_debounce": 1500,
    "entity_details_pages_update_interval": 30,
    "media_player_update_interval": 2000,
    "media_player_update_delay": 300,
    "home_outdoor_temp_label_color": [7, 7, 7],
    "home_indoor_temp_label_color": [8, 8, 8],
    "climate_button09": "fan.b",
    "climate_button09_icon": "mdi:fan",
    "climate_button09_icon_color": [1, 2, 3],
    "climate_button09_hold_custom_action": NOTIFY,
    "temp_calibration_reference": "sensor.room",
    "thermostat_use_temp_reference": True,
    "relay_1_entity": "switch.r1",
    "thermostat_embedded_entity": "climate.t",
    "screensaver_display_time": True,
    "screensaver_display_time_font_size": 11,
    "screensaver_display_time_font_color": [10, 10, 10],
    "screensaver_background_color": [0, 0, 1],
    "wake_up_sensors": ["binary_sensor.motion"],
    "home_button04_icon": "mdi:bell",
    "home_button04_icon_color01": [1, 1, 1],
    "home_button04_icon_color02": [2, 2, 2],
    "chip_font_size": 8,
    "chip_calendar_lead": {"days": 1, "hours": 2, "minutes": 3},
    "unavailable_behavior": 2,
    "home_outdoor_temp_font": 5,
    "value_hide_when_zero": True,
    "utilities_enabled": True,
    "home_button08_icon": "mdi:flash",
    "home_button08_icon_color": [1, 2, 3],
    "utilities_page_cursor_width": 6,
    "utilities_page01_label": "Energie",
    "utilities_page01_icon": "mdi:gauge",
    "utilities_page01_grid_label": "Net",
    "utilities_page01_grid_value1": "sensor.grid",
    "utilities_page01_grid_color": [9, 9, 9],
    "utilities_page01_home_label": "",
    "utilities_page01_main_line_reference": "sensor.flow",
    "utilities_page01_main_line_inverted": True,
    "utilities_page01_group01_value2": "sensor.solar",
}


def test_round_trip() -> None:
    """Import -> export -> import gives the same settings: nothing is lost going back to the blueprint."""
    settings = convert(INPUTS)
    exported = bx.inputs(settings)
    assert convert(exported) == settings
    assert all(TAKEN.match(key) for key in exported)
    assert exported["alarm"] == "alarm_control_panel.home"
    assert exported["chip_calendar_lead"] == {"days": 1, "hours": 2, "minutes": 3}
    assert exported["hw_buttons_labels_pages"] == []
    assert bx.inputs({}) == {}


def test_automation_and_dump() -> None:
    kept = {"nspanel_name": "old", "date_format": "%d", "some_new_input": 5, "chip01": "light.x"}
    automation = bx.automation(
        automation_id="nspanel_easy_abc",
        alias="NSPanel Hal",
        device_id="dev1",
        settings={"date_format": "%A", "chips": [{"entity": "light.y"}]},
        kept=kept,
    )
    inputs = automation["use_blueprint"]["input"]
    assert automation["use_blueprint"]["path"] == bx.DEFAULT_BLUEPRINT_PATH
    assert inputs["nspanel_name"] == "dev1"
    assert inputs["some_new_input"] == 5  # not handled by the integration: kept from the old automation
    assert inputs["date_format"] == "%A" and inputs["chip01"] == "light.y"
    text = bx.dump([automation])
    assert text.startswith("- id: nspanel_easy_abc") and "nspanel_name: dev1" in text


async def _client(hass: HomeAssistant, entry: MockConfigEntry, ws: WebSocketGenerator) -> Any:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return await ws(hass)


async def _send(client: Any, **msg: Any) -> dict[str, Any]:
    await client.send_json_auto_id(msg)
    response: dict[str, Any] = await client.receive_json()
    return response


async def test_backup_and_restore(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    client = await _client(hass, config_entry, hass_ws_client)
    hass.config_entries.async_update_entry(config_entry, options={"overrides": {"date_format": "%d"}})
    saved = (await _send(client, type=f"{DOMAIN}/backup"))["result"]
    assert saved["format"] == "nspanel_easy_backup" and saved["version"] == 1
    assert saved["profiles"]["p1"]["name"] == "Woonruimtes"
    assert saved["panels"][0]["overrides"] == {"date_format": "%d"}

    # Things change after the backup...
    store = await async_get_profile_store(hass)
    await store.async_rename("p1", "Anders")
    extra = await store.async_create("Extra")
    hass.config_entries.async_update_entry(config_entry, options={"overrides": {}})
    # ...and the backup puts them back (merge: the extra profile stays).
    result = (await _send(client, type=f"{DOMAIN}/backup/restore", backup=saved))["result"]
    assert result == {"profiles": 1, "panels": [config_entry.entry_id]}
    assert store.name("p1") == "Woonruimtes" and extra in store.profiles
    assert config_entry.options["overrides"] == {"date_format": "%d"}
    # Replace: profiles not in the backup go, unless a panel outside the backup still uses one.
    other = MockConfigEntry(domain=DOMAIN, data={"device_id": "elsewhere", "profile_id": extra}, unique_id="x")
    other.add_to_hass(hass)
    gone = await store.async_create("Gone")
    await _send(client, type=f"{DOMAIN}/backup/restore", backup=saved, replace=True)
    assert gone not in store.profiles and extra in store.profiles
    # A panel whose profile is not in the backup keeps its own.
    lost = {**saved, "panels": [{**saved["panels"][0], "profile_id": "nope"}]}
    await _send(client, type=f"{DOMAIN}/backup/restore", backup=lost)
    assert config_entry.data["profile_id"] == "p1"
    for bad in ({"format": "x"}, {**saved, "profiles": {"p1": {"name": "x", "settings": {"date_format": 5}}}}):
        response = await _send(client, type=f"{DOMAIN}/backup/restore", backup=bad)
        assert response["error"]["code"] == "invalid_backup"


async def test_export_blueprint(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
    tmp_path: Path,
) -> None:
    client = await _client(hass, config_entry, hass_ws_client)
    result = (await _send(client, type=f"{DOMAIN}/export/blueprint"))["result"]
    assert result["count"] == 1 and result["path"] == bx.DEFAULT_BLUEPRINT_PATH
    assert f"id: nspanel_easy_{panel_device.id}" in result["yaml"]
    assert "chip01: light.hal" in result["yaml"] and "NSPanel Easy - " in result["yaml"]
    assert (await _send(client, type=f"{DOMAIN}/export/blueprint", entry_ids=[]))["result"]["yaml"] == ""

    # A profile taken over from an automation: its id, name and other inputs come back; the blueprint is found.
    store = await async_get_profile_store(hass)
    store.profiles["p1"]["blueprint"] = {
        "automations": {
            "123": {"name": "NSPanel Woonkamer", "inputs": {"nspanel_name": panel_device.id, "future_input": 1}},
            "456": "broken",
        }
    }
    hass.config.config_dir = str(tmp_path)
    blueprints = tmp_path / "blueprints" / "automation" / "edwardtfn"
    blueprints.mkdir(parents=True, exist_ok=True)
    (blueprints / "nspanel_easy_blueprint_v2.yaml").write_text("blueprint: {}\n")
    result = (await _send(client, type=f"{DOMAIN}/export/blueprint", entry_ids=[config_entry.entry_id]))["result"]
    assert result["path"] == "edwardtfn/nspanel_easy_blueprint_v2.yaml"
    assert "- id: '123'" in result["yaml"] and "alias: NSPanel Woonkamer" in result["yaml"]
    assert "future_input: 1" in result["yaml"]

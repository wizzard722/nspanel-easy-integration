"""Tests of the climate and water heater page values and the system options."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, State
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nspanel_easy import page_values as pv
from custom_components.nspanel_easy import settings as s
from custom_components.nspanel_easy.blueprint_import import convert, not_taken
from custom_components.nspanel_easy.const import ESPHOME_EVENT
from custom_components.nspanel_easy.schema import SETTINGS_SCHEMA

from .conftest import PREFIX

VALUES = [{"entity": "sensor.flow", "icon": "mdi:water", "label_color": [255, 0, 0]}, {}, {"entity": "sensor.zero"}]


def _icon(_state: State | None, own: str) -> str:
    return own or "mdi:flash"


def _event(hass: HomeAssistant, device_id: str, **data: Any) -> None:
    hass.bus.async_fire(ESPHOME_EVENT, {"device_id": device_id, "device_name": PREFIX, "api_version": "4.0", **data})


def test_page_values() -> None:
    settings = {"climate_values": VALUES, "water_heater_values": VALUES[:1], "humidifier_values": [{"entity": "x"}]}
    found = pv.page_values(settings, "climate", "climate.a")
    assert [(v["page"], v["component"]) for v in found] == [("climate", "value01"), ("climate", "value03")]
    assert pv.page_values(settings, "water_heater", "water_heater.a")[0]["page"] == "water_heater"
    assert pv.page_values(settings, "water_heater", "humidifier.a") == []
    assert pv.page_values(settings, "climate", "water_heater.a") == []


async def test_value_calls(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.flow", "1.5", {"unit_of_measurement": "l/min"})
    hass.states.async_set("sensor.zero", "0")
    climate = pv.page_values({"climate_values": VALUES}, "climate", "climate.a")
    calls = pv.value_calls(hass, {}, climate[0], _icon, constructor=True)
    texts = {d["id"]: d["txt_list"] for a, d in calls if a == "component_text_list"}
    assert texts["value01"] == ["1.5 l/min"] and texts["command"] == ["value01.pco=63488", "value01_icon.pco=63488"]
    assert ("components_visibility", {"page": "climate", "ids": ["value01", "value01_icon"], "visible": True}) in calls

    hidden = pv.value_calls(hass, {"values_hide_zero": True}, climate[1], _icon, constructor=False)
    assert hidden == [
        ("components_visibility", {"page": "climate", "ids": ["value03", "value03_icon"], "visible": False})
    ]
    shown = pv.value_calls(hass, {}, climate[1], _icon, constructor=False)
    assert shown[0][1]["txt_list"] == [pv.icon_char("mdi:flash")]
    hass.states.async_set("sensor.zero", "text")
    assert len(pv.value_calls(hass, {"values_hide_zero": True}, climate[1], _icon, constructor=False)) == 3

    gone = {**climate[0], "entity": "sensor.gone"}
    assert pv.value_calls(hass, {}, gone, _icon, constructor=False)[0][1]["txt_list"] == [pv.UNAVAILABLE]

    heater = pv.page_values({"water_heater_values": VALUES}, "water_heater", "water_heater.a")[0]
    calls = pv.value_calls(hass, {}, heater, _icon, constructor=True)
    assert ("component_color", {"page": "water_heater", "id": "value01", "color": [255, 0, 0]}) in calls
    assert calls[-2][1]["id"] == "value01_icon"


def test_system_import_and_schema() -> None:
    inputs = {
        "climate_value01": "sensor.flow",
        "climate_value01_icon": "mdi:water",
        "climate_value02_label_color": [1, 2, 3],
        "water_heater_value03": "sensor.t",
        "home_indoor_temp_icon": "mdi:home",
        "home_indoor_temp_icon_color": [4, 5, 6],
        "icon_color_fallback_on": [7, 8, 9],
        "sun_zone": "zone.work",
        "domain_automation_button_action": "trigger",
        "delay": 5,
    }
    settings = convert(inputs)
    assert settings["climate_values"][0] == {"entity": "sensor.flow", "icon": "mdi:water"}
    assert len(settings["water_heater_values"]) == 3 and "humidifier_values" not in settings
    assert settings["indoor_temp_icon"] == "mdi:home" and settings["indoor_temp_icon_color"] == [4, 5, 6]
    assert settings["icon_color_on"] == [7, 8, 9] and settings["sun_zone"] == "zone.work"
    assert settings["automation_button_action"] == "trigger"
    assert not_taken(inputs) == []
    SETTINGS_SCHEMA({k: v for k, v in settings.items() if k in ("climate_values", "sun_zone", "icon_color_on")})


def test_click_and_subscribe() -> None:
    assert s.short_click_action("automation.a", "on", automation_action="trigger") == "automation.trigger"
    assert s.short_click_action("automation.a", "on") == "automation.toggle"
    payload = s.subscribe_payload(
        {"entity": "light.a", "page": "home", "component": "c"}, "x", lambda *_: None, [1, 1, 1], [2, 2, 2]
    )
    assert payload["color_on"] == [1, 1, 1] and payload["color_off"] == [2, 2, 2]


async def test_flow(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    overrides = {
        "climate_entity": "climate.living",
        "climate_values": [{"entity": "sensor.flow"}],
        "sun_zone": "zone.work",
        "details_debounce_ms": 300,
        "details_interval_s": 30,
    }
    hass.config_entries.async_update_entry(config_entry, options={"overrides": overrides})
    hass.states.async_set("zone.work", "0", {"latitude": 1.5, "longitude": 2.5})
    hass.states.async_set("climate.living", "heat", {"temperature": 21})
    hass.states.async_set("sensor.flow", "3")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    _event(hass, panel_device.id, type="boot", step="setup")
    await hass.async_block_till_done()
    sun = [c.data["txt_list"] for c in esphome_calls["component_text_list"] if c.data["id"] == "sun_coordinates"]
    assert sun[-1] == ["1.5", "2.5"]
    coordinator = config_entry.runtime_data
    assert coordinator._timing("details_debounce_ms", 1.0, 0.001) == 0.3
    assert coordinator._timing("media_delay_ms", 0.5, 0.001) == 0.5

    _event(hass, panel_device.id, type="page_changed", page="climate")
    await hass.async_block_till_done()
    assert any(c.data["id"] == "value01" for c in esphome_calls["component_text_list"])
    count = len(esphome_calls["component_text_list"])
    hass.states.async_set("sensor.flow", "4")
    await hass.async_block_till_done()
    assert esphome_calls["component_text_list"][-1].data["txt_list"] == ["4"]
    assert len(esphome_calls["component_text_list"]) > count

    hass.states.async_remove("zone.work")
    assert coordinator._sun_coordinates() == [str(hass.config.latitude), str(hass.config.longitude)]
    assert await hass.config_entries.async_unload(config_entry.entry_id)

"""Tests of the entity details pages."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed, async_mock_service

from custom_components.nspanel_easy import details as d
from custom_components.nspanel_easy.const import ESPHOME_EVENT

from .conftest import PREFIX


def _event(hass: HomeAssistant, device_id: str, **data: Any) -> None:
    hass.bus.async_fire(ESPHOME_EVENT, {"device_id": device_id, "device_name": PREFIX, "api_version": "4.0", **data})


async def test_has_details_and_tap(hass: HomeAssistant) -> None:
    hass.states.async_set("light.dim", "on", {"supported_color_modes": ["brightness"]})
    hass.states.async_set("light.onoff", "on", {"supported_color_modes": ["onoff"]})
    hass.states.async_set("light.fx", "on", {"supported_color_modes": ["onoff"], "effect_list": ["a"]})
    hass.states.async_set("fan.speed", "on", {"supported_features": 1})
    hass.states.async_set("fan.plain", "on", {"supported_features": 16})
    hass.states.async_set("cover.pos", "open", {"supported_features": 4})
    hass.states.async_set("cover.plain", "open", {"supported_features": 3})
    hass.states.async_set("climate.x", "heat")
    hass.states.async_set("sensor.x", "1")
    get = hass.states.get
    assert d.has_details(get("light.dim")) and not d.has_details(get("light.onoff")) and d.has_details(get("light.fx"))
    assert d.has_details(get("fan.speed")) and not d.has_details(get("fan.plain")) and d.has_details(get("cover.plain"))
    assert not d.has_details(get("sensor.x"))
    assert d.tap_opens_details(get("climate.x"), d.TAP_TOGGLE)
    assert not d.tap_opens_details(get("light.dim"), d.TAP_TOGGLE)
    assert d.tap_opens_details(get("light.dim"), d.TAP_DETAILS) and not d.tap_opens_details(
        get("light.onoff"), d.TAP_DETAILS
    )
    assert d.tap_opens_details(get("cover.pos"), d.TAP_DETAILS) and not d.tap_opens_details(
        get("cover.plain"), d.TAP_DETAILS
    )
    assert d.tap_opens_details(get("fan.speed"), d.TAP_DETAILS)
    assert d.detail_page("input_boolean.a") == "switch" and d.detail_page("sensor.a") is None
    assert d.show_calls("light.a", "home") == [
        ("component_text_list", {"page": "mem", "id": "details_overlap", "txt_list": ["light.a", "", ""]}),
        ("entity_details_show", {"entity": "light.a", "back_page": "home"}),
    ]
    assert d.show_calls("light.a", "buttonpage01", "Lamp", "mdi:fan")[-1][1]["txt_list"] == ["Lamp"]


async def test_snapshot_and_battery(hass: HomeAssistant, esphome_entry: MockConfigEntry) -> None:
    device = dr.async_get(hass).async_get_or_create(config_entry_id=esphome_entry.entry_id, identifiers={("x", "1")})
    registry = er.async_get(hass)
    cover = registry.async_get_or_create("cover", "x", "c", device_id=device.id, suggested_object_id="blind")
    battery = registry.async_get_or_create("sensor", "x", "b", device_id=device.id, suggested_object_id="blind_power")
    hass.states.async_set(cover.entity_id, "open", {"current_position": 40, "friendly_name": "Blind", "x": 1})
    hass.states.async_set(battery.entity_id, "88", {"device_class": "battery"})
    assert d.roles(hass, "cover", cover.entity_id) == {"main": cover.entity_id, "battery": battery.entity_id}
    hass.states.async_set("cover.other", "open")
    hass.states.async_set("sensor.other_battery", "50")
    assert d.battery_entity(hass, "cover.other") == "sensor.other_battery"
    hass.states.async_set("vacuum.robot", "docked", {"battery_level": 90})
    assert d.roles(hass, "vacuum", "vacuum.robot") == {"main": "vacuum.robot"}
    assert d.battery_entity(hass, "cover.none") == ""
    hass.states.async_set("cover.lonely", "open")
    assert d.battery_entity(hass, "cover.lonely") == ""

    hass.states.async_set(
        "media_player.tv", "playing", {"media_position_updated_at": dt_util.utcnow(), "volume_level": 0.5}
    )
    action, data = d.snapshot_call(
        hass,
        "media_player",
        {"main": "media_player.tv", "gone": "light.gone"},
        constructor=True,
        settled=False,
        compact=True,
    )
    snap = json.loads(data["snapshot"])
    assert action == "entity_snapshot" and snap["page"] == "media_player" and snap["constructor"] is True
    main, gone = snap["entities"]
    assert main["attributes"]["volume_level"] == 0.5 and isinstance(
        main["attributes"]["media_position_updated_at"], str
    )
    assert gone == {
        "role": "gone",
        "entity_id": "light.gone",
        "exists": False,
        "state": "unknown",
        "name": "",
        "attributes": {},
    }
    cover_snap = json.loads(
        d.snapshot_call(hass, "cover", {"main": cover.entity_id}, constructor=False, settled=True, compact=False)[1][
            "snapshot"
        ]
    )
    assert cover_snap["entities"][0]["attributes"] == {"current_position": 40}


async def test_action_call(hass: HomeAssistant) -> None:
    hass.states.async_set("climate.x", "heat_cool", {"target_temp_low": 18, "target_temp_high": 24})
    hass.states.async_set("climate.none", "heat")
    hass.states.async_set("fan.x", "on", {"oscillating": True})
    hass.states.async_set("vacuum.x", "cleaning")
    hass.states.async_set("lawn_mower.x", "docked")
    call = d.action_call
    assert call(hass, {"action": "light.toggle", "entity": "light.a"}) == [
        ("light", "toggle", {"entity_id": "light.a"})
    ]
    assert call(hass, {"action": "light.turn_on", "entity": "light.a", "key": "brightness_pct", "value": "40"}) == [
        ("light", "turn_on", {"entity_id": "light.a", "brightness_pct": 40})
    ]
    assert call(hass, {"action": "select.select_option", "entity": "select.a", "key": "option", "value": "1"})[0][
        2
    ] == {
        "entity_id": "select.a",
        "option": "1",
    }
    assert (
        call(
            hass,
            {
                "action": "media_player.volume_mute",
                "entity": "media_player.a",
                "key": "is_volume_muted",
                "value": "true",
            },
        )[0][2]["is_volume_muted"]
        is True
    )
    assert (
        call(
            hass,
            {"action": "media_player.volume_set", "entity": "media_player.a", "key": "volume_level", "value": "0.4"},
        )[0][2]["volume_level"]
        == 0.4
    )
    assert call(
        hass, {"action": "climate.set_temperature", "entity": "climate.x", "key": "target_temp_low", "value": "19"}
    ) == [("climate", "set_temperature", {"entity_id": "climate.x", "target_temp_low": 19, "target_temp_high": 24})]
    assert (
        call(
            hass,
            {"action": "climate.set_temperature", "entity": "climate.none", "key": "target_temp_low", "value": "19"},
        )
        == []
    )
    assert (
        call(hass, {"action": "fan.oscillate", "entity": "fan.x", "key": "oscillating"})[0][2]["oscillating"] is False
    )
    assert call(hass, {"action": "fan.turn_on", "entity": "fan.x", "key": "percentage", "value": "50"}) == [
        ("fan", "turn_on", {"entity_id": "fan.x"}),
        ("fan", "set_percentage", {"entity_id": "fan.x", "percentage": 50}),
    ]
    assert call(
        hass,
        {"action": "light.turn_on", "entity": "light.a", "key": "rgb_color", "red": "1", "green": "2", "blue": "3"},
    )[0][2]["rgb_color"] == [1, 2, 3]
    assert call(hass, {"action": "_vacuum_start_pause_toggle_", "entity": "vacuum.x"}) == [
        ("vacuum", "pause", {"entity_id": "vacuum.x"})
    ]
    assert call(hass, {"action": "_lawn_mower_start_pause_toggle_", "entity": "lawn_mower.x"})[0][1] == "start_mowing"
    # Refused: another domain than the entity's, alarms, no value, malformed.
    assert call(hass, {"action": "lock.unlock", "entity": "light.a"}) == []
    assert call(hass, {"action": "alarm_control_panel.alarm_disarm", "entity": "alarm_control_panel.a"}) == []
    assert call(hass, {"action": "light.turn_on", "entity": "light.a", "key": "brightness"}) == []
    assert call(hass, {"action": "light", "entity": "light.a"}) == []
    assert call(hass, {"action": "light.", "entity": "light.a"}) == []


async def test_details_flow(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    """Long press opens the page; the page gets snapshots; actions on the page are carried out."""
    hass.states.async_set("light.plafond", "on", {"supported_color_modes": ["brightness"], "brightness": 100})
    hass.states.async_set("cover.rolluik", "open", {"supported_features": 4})
    turn_on = async_mock_service(hass, "light", "turn_on")
    toggles = async_mock_service(hass, "light", "toggle")
    async_mock_service(hass, "homeassistant", "update_entity")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    _event(hass, panel_device.id, type="button_click", page="buttonpage01", component="button01", command="long_click")
    await hass.async_block_till_done()
    assert esphome_calls["entity_details_show"][-1].data == {"entity": "light.plafond", "back_page": "buttonpage01"}
    assert toggles == []

    _event(hass, panel_device.id, type="page_changed", page="light", entity="light.plafond")
    await hass.async_block_till_done()
    snap = json.loads(esphome_calls["entity_snapshot"][-1].data["snapshot"])
    assert (
        snap["page"] == "light"
        and snap["constructor"] is True
        and snap["entities"][0]["attributes"]["brightness"] == 100
    )

    # Changes are sent once the entity is quiet for a moment.
    hass.states.async_set("light.plafond", "on", {"supported_color_modes": ["brightness"], "brightness": 50})
    hass.states.async_set("light.plafond", "on", {"supported_color_modes": ["brightness"], "brightness": 60})
    await hass.async_block_till_done()
    assert len(esphome_calls["entity_snapshot"]) == 1
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=2))
    await hass.async_block_till_done()
    snap = json.loads(esphome_calls["entity_snapshot"][-1].data["snapshot"])
    assert len(esphome_calls["entity_snapshot"]) == 2 and snap["constructor"] is False
    assert snap["entities"][0]["attributes"]["brightness"] == 60
    # Fallback refresh.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=62))
    await hass.async_block_till_done()
    assert json.loads(esphome_calls["entity_snapshot"][-1].data["snapshot"])["settled"] is True

    _event(
        hass,
        panel_device.id,
        type="action_call",
        action="light.turn_on",
        entity="light.plafond",
        key="brightness_pct",
        value="30",
    )
    _event(hass, panel_device.id, type="action_call", action="lock.unlock", entity="light.plafond")
    await hass.async_block_till_done()
    assert turn_on[-1].data == {"entity_id": "light.plafond", "brightness_pct": 30}
    log = config_entry.runtime_data.log
    assert any(item["kind"] == "action_refused" for item in log)

    # Leaving the page stops the snapshots.
    _event(hass, panel_device.id, type="page_changed", page="home")
    await hass.async_block_till_done()
    count = len(esphome_calls["entity_snapshot"])
    hass.states.async_set("light.plafond", "off")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=130))
    await hass.async_block_till_done()
    assert len(esphome_calls["entity_snapshot"]) == count
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_details_fan_media_and_tap(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    overrides = {
        "button_tap_behavior": "details_when_adjustable",
        "button_pages": [{"label": "", "buttons": [{"entity": "cover.rolluik"}, {"entity": "media_player.tv"}]}],
        "hardware": {"left": {"entity": "climate.x"}},
    }
    hass.config_entries.async_update_entry(config_entry, options={"overrides": overrides})
    hass.states.async_set("cover.rolluik", "open", {"supported_features": 4})
    hass.states.async_set("media_player.tv", "playing")
    hass.states.async_set("climate.x", "heat")
    hass.states.async_set("fan.x", "on", {"supported_features": 1})
    updates = async_mock_service(hass, "homeassistant", "update_entity")
    async_mock_service(hass, "media_player", "media_play_pause")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # A tap opens the details of an adjustable cover; a hardware button tap on a climate opens them too.
    _event(hass, panel_device.id, type="button_click", page="buttonpage01", component="button01", command="short_click")
    _event(hass, panel_device.id, type="button_click", page="home", component="hw_bt_left", command="short_click")
    await hass.async_block_till_done()
    shown = [c.data for c in esphome_calls["entity_details_show"]]
    assert shown == [
        {"entity": "cover.rolluik", "back_page": "buttonpage01"},
        {"entity": "climate.x", "back_page": "home"},
    ]

    # The fan page gets one more snapshot, settled, after the entity is quiet.
    _event(hass, panel_device.id, type="page_changed", page="fan", entity="fan.x")
    await hass.async_block_till_done()
    hass.states.async_set("fan.x", "on", {"supported_features": 1, "percentage": 30})
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=2))
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=4))
    await hass.async_block_till_done()
    settled = [json.loads(c.data["snapshot"])["settled"] for c in esphome_calls["entity_snapshot"]]
    assert settled == [False, False, True]

    # The media player is polled: on opening, then every few seconds; a poll without change sends nothing.
    _event(hass, panel_device.id, type="page_changed", page="media_player", entity="media_player.tv")
    await hass.async_block_till_done()
    count = len(esphome_calls["entity_snapshot"])
    assert updates[-1].data == {"entity_id": "media_player.tv"}
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    assert len(esphome_calls["entity_snapshot"]) == count
    _event(hass, panel_device.id, type="action_call", action="media_player.media_play_pause", entity="media_player.tv")
    await hass.async_block_till_done()
    assert len(updates) >= 3
    assert await hass.config_entries.async_unload(config_entry.entry_id)


def test_climate_chip(hass: HomeAssistant) -> None:
    from custom_components.nspanel_easy import climate_page as cl

    settings = {"climate_entity": "climate.living"}
    hass.states.async_set("climate.living", "heat", {"hvac_action": "heating"})
    action, data = cl.chip_call(settings, hass.states.get("climate.living"), None)
    assert action == "icon" and data["icon"] == "" and data["icon_color"] == [255, 87, 34]
    hass.states.async_set("climate.living", "heat", {"hvac_action": "idle"})
    assert cl.chip_call(settings, hass.states.get("climate.living"), None)[1]["icon_color"] == [0, 0, 0]
    always = {**settings, "climate_chip_visibility": "always"}
    assert cl.chip_call(always, hass.states.get("climate.living"), None)[1]["icon"] == ""
    hass.states.async_set("climate.living", "heat_cool")
    assert cl.chip_call(always, hass.states.get("climate.living"), None)[1]["icon_color"] == [255, 193, 7]
    hass.states.async_set("climate.living", "something")
    assert cl.chip_call(always, hass.states.get("climate.living"), None)[1]["icon"] == cl.DEFAULT_ICON
    never = {**settings, "climate_chip_visibility": "never"}
    assert cl.chip_call(never, hass.states.get("climate.living"), None)[1]["icon_color"] == [0, 0, 0]
    assert cl.chip_call(settings, hass.states.get("climate.living"), "climate.living") is None
    assert cl.chip_call({}, None, None) is None
    assert cl.boot_calls({"climate_entity": "climate.t", "climate_button_font": "x"}, "climate.t", "Thermostaat") == [
        ("component_val", {"page": "mem", "id": "is_climate", "val": 1}),
        ("component_val", {"page": "mem", "id": "embedded_climate", "val": 1}),
        ("component_text_list", {"page": "mem", "id": "addon_climate_friendly_name", "txt_list": ["Thermostaat"]}),
        ("component_val", {"page": "mem", "id": "climate_chip_visibility", "val": 0}),
        ("component_val", {"page": "climate", "id": "button_font", "val": 8}),
    ]
    for visibility, val in (("always", 1), ("never", 2), ("active_only", 0)):
        calls = cl.boot_calls({"climate_entity": "climate.t", "climate_chip_visibility": visibility}, None)
        assert ("component_val", {"page": "mem", "id": "climate_chip_visibility", "val": val}) in calls


async def test_climate_flow(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    hass.config_entries.async_update_entry(config_entry, options={"overrides": {"climate_entity": "climate.living"}})
    hass.states.async_set("climate.living", "heat", {"hvac_action": "heating", "temperature": 21})
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    _event(hass, panel_device.id, type="boot", step="setup")
    await hass.async_block_till_done()
    vals = {c.data["id"]: c.data["val"] for c in esphome_calls["component_val"]}
    assert vals["is_climate"] == 1 and vals["embedded_climate"] == 0 and vals["button_back_font"] == 8
    lists = {c.data["id"]: c.data["txt_list"] for c in esphome_calls["component_text_list"]}
    assert lists["decimal_separator"] == ["."] and lists["temp_unit"] == ["°C"]
    assert any(c.data["id"] == "chip_climate" for c in esphome_calls["icon"])

    # The chip follows the climate; the home page refreshes it.
    hass.states.async_set("climate.living", "off", {"hvac_action": "off", "temperature": 21})
    await hass.async_block_till_done()
    assert esphome_calls["icon"][-1].data["icon_color"] == [0, 0, 0]
    count = len(esphome_calls["icon"])
    _event(hass, panel_device.id, type="page_changed", page="home")
    await hass.async_block_till_done()
    assert len(esphome_calls["icon"]) == count + 1

    # The climate page opened without an entity shows the main climate.
    _event(hass, panel_device.id, type="page_changed", page="climate")
    await hass.async_block_till_done()
    assert esphome_calls["entity_details_show"][-1].data == {"entity": "climate.living", "back_page": ""}
    snap = json.loads(esphome_calls["entity_snapshot"][-1].data["snapshot"])
    assert snap["page"] == "climate" and snap["entities"][0]["attributes"]["temperature"] == 21

    # The panel's own thermostat: the panel runs the page itself.
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "climate", "esphome", "th", device_id=panel_device.id, suggested_object_id="nspanel_test_thermostat"
    )
    hass.config_entries.async_update_entry(
        config_entry, options={"overrides": {"climate_entity": "climate.nspanel_test_thermostat"}}
    )
    await hass.async_block_till_done()
    count = len(esphome_calls["entity_snapshot"])
    _event(hass, panel_device.id, type="page_changed", page="climate")
    await hass.async_block_till_done()
    assert len(esphome_calls["entity_snapshot"]) == count
    hass.config_entries.async_update_entry(config_entry, options={"overrides": {}})
    await hass.async_block_till_done()
    _event(hass, panel_device.id, type="page_changed", page="climate")
    await hass.async_block_till_done()
    assert len(esphome_calls["entity_snapshot"]) == count
    assert await hass.config_entries.async_unload(config_entry.entry_id)

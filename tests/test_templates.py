"""Tests of the ready-made profiles."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy import templates
from custom_components.nspanel_easy.const import DOMAIN
from custom_components.nspanel_easy.profiles import async_get_profile_store


def _room(hass: HomeAssistant, panel_device: dr.DeviceEntry) -> str:
    """An area with lights, a cover, a climate, sensors and the panel itself."""
    area = ar.async_get(hass).async_create("Slaapkamer")
    entities = er.async_get(hass)
    other = MockConfigEntry(domain="demo")
    other.add_to_hass(hass)
    lamp = dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("demo", "lamp")}, name="Lamp", model="Bulb"
    )
    dr.async_get(hass).async_update_device(lamp.id, area_id=area.id)
    entities.async_get_or_create("light", "demo", "l1", device_id=lamp.id, suggested_object_id="plafond")
    for n in range(9):  # more than one page of switches
        entry = entities.async_get_or_create("switch", "demo", f"s{n}", suggested_object_id=f"stekker_{n}")
        entities.async_update_entity(entry.entity_id, area_id=area.id)
    for domain, uid, extra in (
        ("cover", "c1", {}),
        ("climate", "t1", {}),
        ("sensor", "temp", {"original_device_class": "temperature"}),
        ("sensor", "hum", {"original_device_class": "humidity"}),
        ("binary_sensor", "pir", {"original_device_class": "motion"}),
        ("light", "hidden", {"hidden_by": er.RegistryEntryHider.USER}),
    ):
        entry = entities.async_get_or_create(domain, "demo", uid, suggested_object_id=uid, **extra)
        entities.async_update_entity(entry.entity_id, area_id=area.id)
    # The panel is in the room too; its relays must not become buttons.
    dr.async_get(hass).async_update_device(panel_device.id, area_id=area.id)
    entities.async_get_or_create("switch", "esphome", "relay1", device_id=panel_device.id, suggested_object_id="relay")
    hass.states.async_set("weather.thuis", "sunny")
    return area.id


async def test_build_bedroom(hass: HomeAssistant, panel_device: dr.DeviceEntry) -> None:
    area_id = _room(hass, panel_device)
    settings = templates.build(hass, "bedroom", area_id)
    pages = settings["button_pages"]
    first = [b["entity"] for b in pages[0]["buttons"]]
    assert first[0] == "light.plafond" and len(first) == 8
    assert "switch.relay" not in first and "light.hidden" not in first
    assert [b["entity"] for b in pages[1]["buttons"]] == ["switch.stekker_7", "switch.stekker_8"]
    assert pages[2]["buttons"] == [{"entity": "cover.c1"}]
    assert settings["climate_entity"] == "climate.t1"
    assert settings["indoor_temp_entity"] == "sensor.temp"
    assert settings["weather_entity"] == "weather.thuis"
    assert settings["screensaver"]["show_time"] is True
    assert settings["chips"] == [{"entity": "light.plafond"}]
    assert "wake_up_sensors" not in settings


async def test_build_hallway_and_empty(hass: HomeAssistant, panel_device: dr.DeviceEntry) -> None:
    area_id = _room(hass, panel_device)
    hallway = templates.build(hass, "hallway", area_id)
    assert hallway["wake_up_sensors"] == ["binary_sensor.pir"]
    assert "climate_entity" not in hallway
    hass.states.async_remove("weather.thuis")
    assert templates.build(hass, "office", None) == {}


async def test_create_from_template(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    hass_storage_profiles: Any,
) -> None:
    area_id = _room(hass, panel_device)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/profiles/create", "name": "Slaapkamer", "template": "bedroom", "area_id": area_id}
    )
    result = (await client.receive_json())["result"]
    store = await async_get_profile_store(hass)
    assert store.get_settings(result["profile_id"])["climate_entity"] == "climate.t1"
    await client.send_json_auto_id({"type": f"{DOMAIN}/profiles/create", "name": "X", "template": "garage"})
    assert not (await client.receive_json())["success"]


async def test_suggest_and_preview(hass: HomeAssistant, panel_device: dr.DeviceEntry) -> None:
    area_id = _room(hass, panel_device)
    areas = ar.async_get(hass)
    assert templates.suggest(hass, area_id) == "bedroom"
    assert templates.suggest(hass, areas.async_create("Ouderslaapkamer").id) == "bedroom"
    assert templates.suggest(hass, areas.async_create("Hal boven").id) == "hallway"
    assert templates.suggest(hass, areas.async_create("WC 1ste").id) == "bathroom"
    assert templates.suggest(hass, areas.async_create("Halfway").id) is None
    assert templates.suggest(hass, "missing") is None
    zolder = areas.async_create("Zolder")
    entry = er.async_get(hass).async_get_or_create("media_player", "demo", "tv", suggested_object_id="tv")
    er.async_get(hass).async_update_entity(entry.entity_id, area_id=zolder.id)
    assert templates.suggest(hass, zolder.id) == "living_room"
    schuur = areas.async_create("Schuur")
    entry = er.async_get(hass).async_get_or_create("fan", "demo", "f", suggested_object_id="afzuiging")
    er.async_get(hass).async_update_entity(entry.entity_id, area_id=schuur.id)
    assert templates.suggest(hass, schuur.id) == "bathroom"

    found = templates.preview(hass, None, area_id)
    assert found["suggested"] == found["template"] == "bedroom"
    assert found["devices"] == ["Lamp"]  # the NSPanel itself is not listed
    assert found["buttons"] == 11 and found["pages"] == 3 and found["chips"] == 1
    assert found["climate"] == "climate.t1" and found["temperature"] == "sensor.temp"
    assert found["wake_up"] is None
    assert templates.preview(hass, "hallway", area_id)["wake_up"] == "binary_sensor.pir"
    assert templates.preview(hass, None, None)["template"] is None


async def test_preview_command(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    hass_storage_profiles: Any,
) -> None:
    area_id = _room(hass, panel_device)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/templates/preview", "template": "", "area_id": area_id})
    assert (await client.receive_json())["result"]["template"] == "bedroom"

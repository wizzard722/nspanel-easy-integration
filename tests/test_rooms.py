"""Tests of room-aware panels: profiles linked to rooms (ADR 0030)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy import rooms
from custom_components.nspanel_easy.config_flow import NEW_PROFILE
from custom_components.nspanel_easy.const import CONF_PROFILE_ID, DOMAIN
from custom_components.nspanel_easy.profiles import async_get_profile_store


async def test_store_areas(hass: HomeAssistant, hass_storage_profiles: Any) -> None:
    store = await async_get_profile_store(hass)
    other = await store.async_create("Slaapkamers")
    assert store.areas("p1") == [] and store.areas("nope") == []
    assert store.for_area(None) is None and store.for_area("hal") is None
    await store.async_set_areas("p1", ["hal", "keuken", "hal"])
    assert store.areas("p1") == ["hal", "keuken"]
    assert store.for_area("keuken") == "p1"
    # A room has one profile
    await store.async_set_areas(other, ["keuken"])
    assert store.areas("p1") == ["hal"]
    assert store.for_area("keuken") == other


async def test_websocket_areas(
    hass: HomeAssistant, config_entry: MockConfigEntry, hass_storage_profiles: Any, hass_ws_client: WebSocketGenerator
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    area = ar.async_get(hass).async_create("Slaapkamer")
    taken = ar.async_get(hass).async_create("Zolder")
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "nspanel_easy/profiles/save", "profile_id": "p1", "areas": [taken.id]})
    assert (await client.receive_json())["success"]

    # From a template with a room: linked, unless the room has a profile already
    for area_id in (area.id, taken.id):
        await client.send_json_auto_id(
            {"type": "nspanel_easy/profiles/create", "name": area_id, "template": "bedroom", "area_id": area_id}
        )
        assert (await client.receive_json())["success"]
    await client.send_json_auto_id({"type": "nspanel_easy/profiles"})
    profiles = {p["name"]: p["areas"] for p in (await client.receive_json())["result"]["profiles"]}
    assert profiles["Woonruimtes"] == [taken.id]
    assert profiles[area.id] == [area.id]
    assert profiles[taken.id] == []


async def test_flow_room_profile(hass: HomeAssistant, panel_device: dr.DeviceEntry, hass_storage_profiles: Any) -> None:
    area = ar.async_get(hass).async_create("Slaapkamer Jan")
    dr.async_get(hass).async_update_device(panel_device.id, area_id=area.id)
    er.async_get(hass).async_get_or_create("light", "demo", "bed", suggested_object_id="bed")
    er.async_get(hass).async_update_entity("light.bed", area_id=area.id)

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device_id": panel_device.id})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"profile_id": NEW_PROFILE, "profile_name": "Slaapkamer"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    store = await async_get_profile_store(hass)
    profile_id = result["data"]["profile_id"]
    assert store.areas(profile_id) == [area.id]
    settings = store.get_settings(profile_id)
    assert settings["button_pages"][0]["buttons"] == [{"entity": "light.bed"}]
    assert "time_format" in settings

    # The next panel in that room is offered the room's profile
    await hass.config_entries.async_remove(result["result"].entry_id)
    await hass.async_block_till_done()
    for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN):
        hass.config_entries.flow.async_abort(flow["flow_id"])
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device_id": panel_device.id})
    assert result["step_id"] == "profile", result
    schema = result["data_schema"].schema
    assert next(k for k in schema if k == CONF_PROFILE_ID).default() == profile_id


async def test_follow_area(
    hass: HomeAssistant, panel_device: dr.DeviceEntry, config_entry: MockConfigEntry, hass_storage_profiles: Any
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    store = await async_get_profile_store(hass)
    hal = ar.async_get(hass).async_create("Hal")
    keuken = ar.async_get(hass).async_create("Keuken")
    other = await store.async_create("Keuken")
    await store.async_set_areas(other, [keuken.id])
    devices = dr.async_get(hass)

    # p1 is not a room profile: it stays
    devices.async_update_device(panel_device.id, area_id=keuken.id)
    await hass.async_block_till_done()
    assert config_entry.data[CONF_PROFILE_ID] == "p1"

    # As a room profile of the hall, the panel follows the move to the kitchen
    await store.async_set_areas("p1", [hal.id])
    devices.async_update_device(panel_device.id, area_id=hal.id)
    await hass.async_block_till_done()
    assert config_entry.data[CONF_PROFILE_ID] == "p1"
    devices.async_update_device(panel_device.id, area_id=keuken.id)
    await hass.async_block_till_done()
    assert config_entry.data[CONF_PROFILE_ID] == other

    # No room, no entry, or a room without profile: nothing changes
    devices.async_update_device(panel_device.id, area_id=None)
    await hass.async_block_till_done()
    assert await rooms.async_follow_area(hass, "nope") is None
    zolder = ar.async_get(hass).async_create("Zolder")
    devices.async_update_device(panel_device.id, area_id=zolder.id)
    await hass.async_block_till_done()
    assert config_entry.data[CONF_PROFILE_ID] == other

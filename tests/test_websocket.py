"""Tests of the websocket API and the NSPanels sidebar page."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import floor_registry as fr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy.const import DOMAIN

from .conftest import PREFIX


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_panels(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    floor = fr.async_get(hass).async_create("Begane grond", level=0)
    area = ar.async_get(hass).async_create("Woonkamer", floor_id=floor.floor_id)
    dr.async_get(hass).async_update_device(panel_device.id, area_id=area.id)
    missing = MockConfigEntry(domain=DOMAIN, title="Zolder", data={"device_id": "gone", "profile_id": "p1"})
    missing.add_to_hass(hass)
    await _setup(hass, config_entry)
    assert missing.state is ConfigEntryState.SETUP_RETRY

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/panels"})
    msg = await client.receive_json()
    assert msg["success"]
    panels = msg["result"]["panels"]
    assert [p["name"] for p in panels] == ["NSPanel Test", "Zolder"]
    panel, other = panels
    assert panel == {
        "entry_id": config_entry.entry_id,
        "device_id": panel_device.id,
        "name": "NSPanel Test",
        "area": "Woonkamer",
        "floor": "Begane grond",
        "floor_level": 0,
        "firmware": "2026.12.0 (ESPHome 2026.11.0)",
        "profile_id": "p1",
        "profile_name": "Woonruimtes",
        "overrides": [],
        "state": "loaded",
        "loaded": True,
        "available": True,
        "compatibility": "unknown",
        "last_settings_sent": None,
    }
    assert other["loaded"] is False
    assert other["available"] is False
    assert other["area"] is None
    assert other["floor"] is None
    assert other["profile_name"] is None


async def test_subscribe(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    msg = await client.receive_json()
    assert msg["success"]
    sub_id = msg["id"]
    msg = await client.receive_json()
    assert msg["event"]["panels"][0]["available"] is True

    # The panel goes offline: a new list.
    hass.states.async_set(f"sensor.{PREFIX}_device_name", "unavailable")
    await hass.async_block_till_done()
    msg = await client.receive_json()
    assert msg["event"]["panels"][0]["available"] is False

    # Unloading the entry: new lists while its state changes.
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    msg = await client.receive_json()
    while msg["event"]["panels"][0]["state"] != "not_loaded":
        msg = await client.receive_json()
    assert msg["event"]["panels"][0]["loaded"] is False

    # Entries of other integrations are ignored.
    other = MockConfigEntry(domain="esphome", data={})
    other.add_to_hass(hass)
    await client.send_json_auto_id({"type": "unsubscribe_events", "subscription": sub_id})
    msg = await client.receive_json()
    assert msg["success"]


async def test_resync(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    other = MockConfigEntry(domain=DOMAIN, data={"device_id": "gone", "profile_id": "p1"})
    other.add_to_hass(hass)
    esphome = MockConfigEntry(domain="esphome", data={})
    esphome.add_to_hass(hass)
    await _setup(hass, config_entry)
    before = len(esphome_calls["component_val"])

    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {
            "type": f"{DOMAIN}/panel/resync",
            "entry_ids": [config_entry.entry_id, other.entry_id, esphome.entry_id, "nope"],
        }
    )
    msg = await client.receive_json()
    assert msg["success"]
    assert msg["result"]["results"] == {
        config_entry.entry_id: "ok",
        other.entry_id: "not_loaded",
        esphome.entry_id: "not_found",
        "nope": "not_found",
    }
    assert len(esphome_calls["component_val"]) == before + 1

    # A panel without a known ESPHome name cannot be reached.
    config_entry.runtime_data._prefix = None
    hass.states.async_set(f"sensor.{PREFIX}_device_name", "unavailable")
    await client.send_json_auto_id({"type": f"{DOMAIN}/panel/resync", "entry_ids": [config_entry.entry_id]})
    msg = await client.receive_json()
    assert msg["result"]["results"] == {config_entry.entry_id: "not_connected"}

    await client.send_json_auto_id({"type": f"{DOMAIN}/panel/resync", "entry_ids": []})
    msg = await client.receive_json()
    assert not msg["success"]


async def test_resync_requires_admin(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_access_token: str,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": f"{DOMAIN}/panel/resync", "entry_ids": [config_entry.entry_id]})
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "unauthorized"
    # Reading is allowed for everyone.
    await client.send_json_auto_id({"type": f"{DOMAIN}/panels"})
    assert (await client.receive_json())["success"]


async def test_sidebar_panel_registered(hass: HomeAssistant) -> None:
    hass.config.components.add("frontend")
    with (
        patch("homeassistant.components.panel_custom.async_register_panel", new=AsyncMock()) as register,
        patch("homeassistant.components.http.HomeAssistantHTTP.async_register_static_paths", new=AsyncMock()) as static,
    ):
        assert await async_setup_component(hass, DOMAIN, {})
    register.assert_awaited_once()
    kwargs = register.await_args.kwargs
    assert kwargs["webcomponent_name"] == "nspanel-easy-panel"
    assert kwargs["frontend_url_path"] == DOMAIN
    assert kwargs["sidebar_title"] == "NSPanels"
    assert kwargs["require_admin"] is False
    assert kwargs["module_url"].startswith("/nspanel_easy/frontend/nspanel-easy-panel.js?v=")
    static.assert_awaited_once()


async def test_sidebar_panel_needs_frontend(hass: HomeAssistant) -> None:
    with patch("homeassistant.components.panel_custom.async_register_panel", new=AsyncMock()) as register:
        assert await async_setup_component(hass, DOMAIN, {})
    register.assert_not_awaited()


async def test_page_admin_only(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_access_token: str,
    hass_storage: dict[str, Any],
) -> None:
    hass_storage["nspanel_easy.page"] = {"version": 1, "minor_version": 1, "key": "nspanel_easy.page", "data": {}}
    hass.config.components.add("frontend")
    with (
        patch("homeassistant.components.panel_custom.async_register_panel", new=AsyncMock()) as register,
        patch("homeassistant.components.http.HomeAssistantHTTP.async_register_static_paths", new=AsyncMock()),
        patch("homeassistant.components.frontend.async_remove_panel") as remove,
    ):
        assert await async_setup_component(hass, DOMAIN, {})
        assert register.await_args.kwargs["require_admin"] is False

        admin = await hass_ws_client(hass)
        await admin.send_json_auto_id({"type": f"{DOMAIN}/page/settings"})
        assert (await admin.receive_json())["result"] == {"admin_only": False}

        # Read-only users may not change it.
        user = await hass_ws_client(hass, hass_read_only_access_token)
        await user.send_json_auto_id({"type": f"{DOMAIN}/page/settings/update", "admin_only": True})
        assert (await user.receive_json())["error"]["code"] == "unauthorized"

        # An admin limits the page: registered again for admins only.
        await admin.send_json_auto_id({"type": f"{DOMAIN}/page/settings/update", "admin_only": True})
        assert (await admin.receive_json())["result"] == {"admin_only": True}
        remove.assert_called_once_with(hass, DOMAIN)
        assert register.await_args.kwargs["require_admin"] is True
        assert hass_storage["nspanel_easy.page"]["data"] == {"admin_only": True}

        # The same value again: no new registration.
        await admin.send_json_auto_id({"type": f"{DOMAIN}/page/settings/update", "admin_only": True})
        await admin.receive_json()
        assert register.await_count == 2

    # Others can no longer read.
    for command in ("panels", "subscribe", "page/settings"):
        await user.send_json_auto_id({"type": f"{DOMAIN}/{command}"})
        msg = await user.receive_json()
        assert msg["error"]["code"] == "unauthorized"
    await admin.send_json_auto_id({"type": f"{DOMAIN}/panels"})
    assert (await admin.receive_json())["success"]


async def test_page_settings_loaded_without_frontend(hass: HomeAssistant, hass_storage: dict[str, Any]) -> None:
    hass_storage["nspanel_easy.page"] = {
        "version": 1,
        "minor_version": 1,
        "key": "nspanel_easy.page",
        "data": {"admin_only": True},
    }
    from custom_components.nspanel_easy.page import PAGE_SETTINGS

    assert await async_setup_component(hass, DOMAIN, {})
    settings = hass.data[PAGE_SETTINGS]
    assert settings.admin_only is True
    # Not registered (no frontend): a change does not register the page.
    await settings.async_update({"admin_only": False})
    assert settings.registered is False

"""Tests of reading a panel's ESPHome configuration through the ESPHome dashboard."""

from __future__ import annotations

import sys
import types
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy import esphome_config as ec
from custom_components.nspanel_easy.const import DOMAIN

YAML = """substitutions:
  # Settings
  device_name: "nspanel-test"
  friendly_name: Test  # comment
  wifi_password: !secret wifi_password
  api_encryption_key: abc
  heater_relay: "1"
  language: nl

packages:
  remote_package:
    url: https://github.com/edwardtfn/NSPanel-Easy
    ref: v2026.12.0
    refresh: 300s
    files:
      - nspanel_esphome.yaml
      - esphome/nspanel_esphome_addon_climate_heat.yaml
      # - esphome/nspanel_esphome_addon_cover.yaml
      - esphome/nspanel_esphome_addon_unknown.yaml
"""

DEVICES = {
    "configured": [
        {"name": "other", "configuration": "other.yaml"},
        {
            "name": "nspanel-test",
            "configuration": "nspanel-test.yaml",
            "address": "nspanel-test.local",
            "current_version": "2026.12.0",
            "deployed_version": "2026.11.0",
            "target_platform": "ESP32",
        },
    ],
    "importable": [],
}


class FakeWs:
    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self.replies = replies
        self.sent: list[dict[str, Any]] = []

    async def receive_json(self) -> dict[str, Any]:
        return self.replies.pop(0)

    async def send_json(self, data: dict[str, Any]) -> None:
        self.sent.append(data)


class FakeResp:
    def __init__(self, status: int, text: str) -> None:
        self.status = status
        self._text = text

    async def text(self) -> str:
        return self._text


class FakeSession:
    def __init__(self, ws_replies: list[dict[str, Any]] | None, legacy: tuple[int, str] = (404, "")) -> None:
        self.ws_replies = ws_replies
        self.legacy = legacy
        self.ws: FakeWs | None = None

    @asynccontextmanager
    async def ws_connect(self, url: str) -> AsyncIterator[FakeWs]:
        if self.ws_replies is None:
            raise OSError("no /ws")
        self.ws = FakeWs(self.ws_replies)
        yield self.ws

    @asynccontextmanager
    async def get(self, url: str, params: dict[str, Any]) -> AsyncIterator[FakeResp]:
        yield FakeResp(*self.legacy)


class FakeApi:
    url = "http://esphome:6052"

    def __init__(self, session: Any, devices: Any = DEVICES, config: Any = None) -> None:
        self.session = session
        self.devices = devices
        self.config = config

    async def get_devices(self) -> Any:
        if isinstance(self.devices, Exception):
            raise self.devices
        return self.devices

    async def get_config(self, configuration: str) -> Any:
        if isinstance(self.config, Exception):
            raise self.config
        return self.config


def _ws_ok(text: str) -> list[dict[str, Any]]:
    return [
        {"server_version": "1"},
        {"message_id": "other", "result": None},
        {"message_id": "1", "event": "output", "data": "x"},
        {"message_id": "1", "result": text},
    ]


def test_parsers() -> None:
    assert ec.addons(YAML) == {**dict.fromkeys(ec.ADDONS, False), "climate_heat": True}
    subs = ec.substitutions(YAML)
    assert subs == {"device_name": "nspanel-test", "friendly_name": "Test", "heater_relay": "1", "language": "nl"}
    assert ec.substitutions("substitutions:\n  boot_sound: !secret x\nesphome:\n  language: en\n") == {}
    assert ec.package(YAML) == {"source": "remote", "ref": "v2026.12.0"}
    assert ec.package("packages:\n  local: !include x.yaml\n") == {"source": "local", "ref": None}
    assert ec.framework({"esp32": {"framework": {"type": "esp-idf"}}}) == "esp-idf"
    assert ec.framework({"esp32": "x"}) is None and ec.framework(None) is None
    assert ec.find_device(DEVICES, {"nobody"}) is None


async def test_command_errors() -> None:
    api = FakeApi(FakeSession([{"server_version": "1"}, {"message_id": "1", "error_code": "not_found"}]))
    with pytest.raises(ec.DashboardError, match="not_found"):
        await ec.async_command(api, "devices/get_config", {})
    with pytest.raises(ec.DashboardError):
        await ec.async_command(object(), "x", {})  # type: ignore[arg-type]
    assert await ec.async_read_yaml(object(), "x.yaml") is None  # type: ignore[arg-type]
    # An older dashboard: no /ws, the editor endpoint answers.
    assert await ec.async_read_yaml(FakeApi(FakeSession(None, (200, "old"))), "x.yaml") == "old"
    assert await ec.async_read_yaml(FakeApi(FakeSession(None)), "x.yaml") is None


async def test_panel_config(hass: HomeAssistant, panel_device: dr.DeviceEntry, esphome_entry: MockConfigEntry) -> None:
    with patch.object(ec, "dashboard_api", return_value=None):
        assert await ec.async_panel_config(hass, panel_device.id, None) == {"status": "no_dashboard"}
    with patch.object(ec, "dashboard_api", return_value=FakeApi(FakeSession(None), devices=OSError())):
        assert (await ec.async_panel_config(hass, panel_device.id, None))["status"] == "unreachable"
    with patch.object(ec, "dashboard_api", return_value=FakeApi(FakeSession(None))):
        assert (await ec.async_panel_config(hass, panel_device.id, None))["status"] == "not_found"

    # The node name comes from the ESPHome config entry.
    hass.config_entries.async_update_entry(esphome_entry, data={"device_name": "nspanel-test"})
    session = FakeSession(_ws_ok(YAML))
    api = FakeApi(session, config={"esp32": {"framework": {"type": "esp-idf"}}})
    with patch.object(ec, "dashboard_api", return_value=api):
        result = await ec.async_panel_config(hass, panel_device.id, None)
    assert session.ws is not None and session.ws.sent[0]["command"] == "devices/get_config"
    assert result["status"] == "ok" and result["configuration"] == "nspanel-test.yaml"
    assert result["update_available"] and result["framework"] == "esp-idf"
    assert result["addons"]["climate_heat"] and not result["addons"]["cover"]
    assert "wifi_password" not in result["substitutions"] and "api_encryption_key" not in result["substitutions"]
    assert result["package"]["ref"] == "v2026.12.0"

    # Unreadable YAML and a failing validation still give the dashboard's facts.
    class Broken(FakeSession):
        @asynccontextmanager
        async def get(self, url: str, params: dict[str, Any]) -> AsyncIterator[FakeResp]:
            raise OSError("down")
            yield FakeResp(500, "")  # pragma: no cover

    with patch.object(ec, "dashboard_api", return_value=FakeApi(Broken(None), config=ValueError())):
        result = await ec.async_panel_config(hass, panel_device.id, "nspanel_test")
    assert result["status"] == "ok" and result["framework"] is None and not any(result["addons"].values())


def test_dashboard_api(hass: HomeAssistant) -> None:
    class Dashboard:
        api = "api"

    module = types.ModuleType("homeassistant.components.esphome.dashboard")
    module.async_get_dashboard = lambda _hass: Dashboard()  # type: ignore[attr-defined]
    package = types.ModuleType("homeassistant.components.esphome")
    with patch.dict(
        sys.modules,
        {"homeassistant.components.esphome": package, "homeassistant.components.esphome.dashboard": module},
    ):
        assert ec.dashboard_api(hass) == "api"
        module.async_get_dashboard = lambda _hass: None  # type: ignore[attr-defined]
        assert ec.dashboard_api(hass) is None


async def test_ws_panel_esphome(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    hass_storage_profiles: Any,
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    with patch.object(ec, "dashboard_api", return_value=None):
        await client.send_json_auto_id({"type": f"{DOMAIN}/panel/esphome", "entry_id": config_entry.entry_id})
        msg = await client.receive_json()
    assert msg["result"] == {"status": "no_dashboard"}
    await client.send_json_auto_id({"type": f"{DOMAIN}/panel/esphome", "entry_id": "gone"})
    assert (await client.receive_json())["error"]["code"] == "not_found"

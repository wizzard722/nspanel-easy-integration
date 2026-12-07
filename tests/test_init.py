"""Tests of setup, the panel's events and the entities."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.nspanel_easy.const import DOMAIN, ESPHOME_EVENT
from custom_components.nspanel_easy.profiles import async_get_profile_store

from .conftest import PREFIX


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _event(hass: HomeAssistant, device_id: str, **data: Any) -> None:
    hass.bus.async_fire(ESPHOME_EVENT, {"device_id": device_id, "device_name": PREFIX, "api_version": "4.0", **data})


async def test_setup_marks_settings_stale(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    vals = esphome_calls["component_val"]
    assert vals[0].data == {"page": "mem", "id": "settings_stale", "val": 1}


async def test_setup_device_missing(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"device_id": "missing", "profile_id": "p1"}, unique_id="missing")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_boot_sends_settings(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    hass.states.async_set("weather.home", "sunny", {"temperature": 7.5})
    hass.states.async_set("light.plafond", "on", {"friendly_name": "Plafond"})
    await _setup(hass, config_entry)
    _event(hass, panel_device.id, type="boot", step="start")
    await hass.async_block_till_done()
    assert esphome_calls["component_text_list"][-1].data["txt_list"] == ["2026.12.0"]

    _event(hass, panel_device.id, type="boot", step="setup")
    await hass.async_block_till_done()
    subs = esphome_calls["api_subscribe"]
    components = {c.data["component"] for c in subs}
    assert {"chip01", "button01", "button01:v", "weather", "outdoor_temp"} <= components
    end = esphome_calls["api_subscribe_end"][-1].data
    assert end["count"] == len(subs)
    setups = esphome_calls["buttons_setup"]
    assert setups[0].data["labels"] == ["Plafond", "rolluik"] or setups[0].data["page_label"] == "Woonkamer"
    ids = [c.data["id"] for c in esphome_calls["component_text_list"]]
    assert {"sun_coordinates", "date_format", "time_format", "units_separator"} <= set(ids)
    assert esphome_calls["component_val"][-1].data["id"] == "settings_end"
    assert esphome_calls["component_val"][-1].data["val"] == 256
    state = hass.states.get("sensor.nspanel_test_settings_last_sent")
    assert state is None  # disabled by default


async def test_other_panel_ignored(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    _event(hass, "other-device", type="boot", step="setup")
    await hass.async_block_till_done()
    assert esphome_calls["api_subscribe_end"] == []


async def test_icon_names_request(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    _event(hass, panel_device.id, type="icon_names_request", start=0, count=3)
    _event(hass, panel_device.id, type="icon_names_request", start="x", count=3)
    _event(hass, panel_device.id, type="icon_names_request", start=99999, count=3)
    await hass.async_block_till_done()
    calls = esphome_calls["api_subscribe_icon_names"]
    assert len(calls) == 1
    assert calls[0].data["total"] == 7447
    assert calls[0].data["names"].count(",") == 2


async def test_button_click(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    toggles = async_mock_service(hass, "light", "toggle")
    hass.states.async_set("light.plafond", "on")
    hass.states.async_set("cover.rolluik", "unavailable")
    await _setup(hass, config_entry)
    _event(hass, panel_device.id, type="button_click", page="buttonpage01", component="button01", command="short_click")
    _event(hass, panel_device.id, type="button_click", page="buttonpage01", component="button02", command="short_click")
    _event(hass, panel_device.id, type="button_click", page="buttonpage01", component="button03", command="short_click")
    _event(hass, panel_device.id, type="button_click", page="buttonpage01", component="button01", command="long_click")
    await hass.async_block_till_done()
    assert len(toggles) == 1
    assert toggles[0].data["entity_id"] == "light.plafond"
    assert any(item["kind"] == "button" and "light.plafond" in item["detail"] for item in config_entry.runtime_data.log)


async def test_button_click_service_error(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    hass.states.async_set("light.plafond", "on")
    await _setup(hass, config_entry)

    async def _fail(call: ServiceCall) -> None:
        raise HomeAssistantError("boom")

    hass.services.async_register("light", "toggle", _fail)
    _event(hass, panel_device.id, type="button_click", page="buttonpage01", component="button01", command="short_click")
    await hass.async_block_till_done()
    assert "failed" in caplog.text
    assert config_entry.runtime_data.log[0]["kind"] == "action_failed"


async def test_action_failure_is_logged(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    hass_storage_profiles: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await _setup(hass, config_entry)  # no mocked esphome actions: every call fails
    _event(hass, panel_device.id, type="boot", step="start")
    await hass.async_block_till_done()
    assert "component_text_list failed" in caplog.text
    coordinator = config_entry.runtime_data
    assert coordinator.errors >= 1
    assert any(item["kind"] == "action_failed" and item["level"] == "error" for item in coordinator.log)


async def test_version_mismatch_creates_issue(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    hass.bus.async_fire(
        ESPHOME_EVENT,
        {"device_id": panel_device.id, "device_name": PREFIX, "api_version": "5.0", "type": "boot", "step": "setup"},
    )
    await hass.async_block_till_done()
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, f"version_{panel_device.id}") is not None
    assert esphome_calls["api_subscribe_end"] == []
    assert hass.states.get("sensor.nspanel_test_compatibility").state == "integration_outdated"
    assert config_entry.runtime_data.log[0] == {
        **config_entry.runtime_data.log[0],
        "kind": "compatibility",
        "detail": "integration_outdated",
        "level": "error",
    }

    _event(hass, panel_device.id, type="boot", step="setup")
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, f"version_{panel_device.id}") is None
    assert hass.states.get("sensor.nspanel_test_compatibility").state == "compatible"


async def test_profile_change_marks_stale(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    before = len(esphome_calls["component_val"])
    store = await async_get_profile_store(hass)
    await store.async_update_settings("p1", {"time_format": "%H:%M"})
    await hass.async_block_till_done()
    assert len(esphome_calls["component_val"]) == before + 1
    other = await store.async_create("Ander")
    await store.async_update_settings(other, {"time_format": "%H:%M"})
    await hass.async_block_till_done()
    assert len(esphome_calls["component_val"]) == before + 1


async def test_entities_and_resync(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.nspanel_test_profile").state == "Woonruimtes"
    before = len(esphome_calls["component_val"])
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.nspanel_test_resend_settings"}, blocking=True
    )
    await hass.services.async_call(DOMAIN, "resync", {"config_entry_id": config_entry.entry_id}, blocking=True)
    assert len(esphome_calls["component_val"]) == before + 2


async def test_resync_errors(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "resync", {"config_entry_id": "nope"}, blocking=True)
    other = MockConfigEntry(domain=DOMAIN, data={"device_id": "x"}, unique_id="x")
    other.add_to_hass(hass)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "resync", {"config_entry_id": other.entry_id}, blocking=True)
    coordinator = config_entry.runtime_data
    coordinator._prefix = None
    hass.states.async_set("sensor.nspanel_test_device_name", "unavailable")
    with pytest.raises(HomeAssistantError):
        await coordinator.async_resync()


async def test_availability(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.nspanel_test_profile").state == "Woonruimtes"
    hass.states.async_set("sensor.nspanel_test_device_name", "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.nspanel_test_profile").state == "unavailable"
    assert "offline" in caplog.text
    hass.states.async_set("sensor.nspanel_test_device_name", "unavailable", {"x": 1})
    await hass.async_block_till_done()
    hass.states.async_set("sensor.nspanel_test_device_name", PREFIX)
    await hass.async_block_till_done()
    assert "back online" in caplog.text
    assert [item["kind"] for item in list(config_entry.runtime_data.log)[:2]] == ["online", "offline"]


async def test_unload_and_remove_device(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    from custom_components.nspanel_easy import async_remove_config_entry_device

    await _setup(hass, config_entry)
    assert not await async_remove_config_entry_device(hass, config_entry, panel_device)
    other = dr.async_get(hass).async_get_or_create(config_entry_id=config_entry.entry_id, identifiers={(DOMAIN, "old")})
    assert await async_remove_config_entry_device(hass, config_entry, other)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_discovery_of_new_panel(hass: HomeAssistant, esphome_entry: MockConfigEntry) -> None:
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=esphome_entry.entry_id,
        identifiers={("esphome", "new")},
        name="Nieuw",
        model="NSPanel-Easy",
        sw_version="2026.12.0",
    )
    dr.async_get(hass).async_get_or_create(
        config_entry_id=esphome_entry.entry_id,
        identifiers={("esphome", "other")},
        name="Other",
        model="ESP32",
    )
    dr.async_get(hass).async_remove_device(device.id)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1
    assert flows[0]["context"]["unique_id"] == device.id

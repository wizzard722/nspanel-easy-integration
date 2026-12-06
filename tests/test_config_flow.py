"""Tests of the config flow, reconfigure flow and options flow."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY, SOURCE_USER
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nspanel_easy.config_flow import NEW_PROFILE
from custom_components.nspanel_easy.const import CONF_OVERRIDES, DOMAIN
from custom_components.nspanel_easy.profiles import async_get_profile_store


async def test_user_flow_new_profile(hass: HomeAssistant, panel_device: dr.DeviceEntry) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device_id": panel_device.id})
    assert result["step_id"] == "profile"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"profile_id": NEW_PROFILE})
    assert result["errors"] == {"profile_name": "profile_name_required"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"profile_id": NEW_PROFILE, "profile_name": "Woonruimtes", "time_format": "%H:%M"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "NSPanel Test"
    store = await async_get_profile_store(hass)
    assert store.name(result["data"]["profile_id"]) == "Woonruimtes"


async def test_user_flow_existing_profile(
    hass: HomeAssistant, panel_device: dr.DeviceEntry, hass_storage_profiles: Any
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device_id": panel_device.id})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"profile_id": "p1"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["profile_id"] == "p1"


@pytest.mark.parametrize(
    ("model", "sw_version", "error"),
    [
        ("ESP32", "2026.12.0", "not_nspanel"),
        ("NSPanel-Easy", None, "firmware_unknown"),
        ("NSPanel-Easy", "2026.10.0", "firmware_outdated"),
    ],
)
async def test_user_flow_errors_recover(
    hass: HomeAssistant,
    esphome_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    model: str,
    sw_version: str | None,
    error: str,
) -> None:
    bad = dr.async_get(hass).async_get_or_create(
        config_entry_id=esphome_entry.entry_id, identifiers={("esphome", "bad")}, model=model, sw_version=sw_version
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device_id": bad.id})
    assert result["errors"] == {"base": error}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device_id": panel_device.id})
    assert result["step_id"] == "profile"


async def test_user_flow_already_configured(
    hass: HomeAssistant, config_entry: MockConfigEntry, panel_device: dr.DeviceEntry
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device_id": panel_device.id})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_discovery_flow(hass: HomeAssistant, panel_device: dr.DeviceEntry, hass_storage_profiles: Any) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_INTEGRATION_DISCOVERY},
        data={"device_id": panel_device.id, "name": "NSPanel Test"},
    )
    assert result["step_id"] == "discovery_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "profile"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"profile_id": "p1"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_discovery_flow_device_gone(hass: HomeAssistant, panel_device: dr.DeviceEntry) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_INTEGRATION_DISCOVERY}, data={"device_id": "gone"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["errors"] == {"base": "not_nspanel"}


async def test_reconfigure(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"profile_id": NEW_PROFILE})
    assert result["errors"] == {"profile_name": "profile_name_required"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"profile_id": NEW_PROFILE, "profile_name": "Slaapkamers"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    store = await async_get_profile_store(hass)
    assert store.name(config_entry.data["profile_id"]) == "Slaapkamers"


async def _options(hass: HomeAssistant, entry: MockConfigEntry, step: str) -> dict[str, Any]:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": step})


async def test_options_datetime_profile_and_panel(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await _options(hass, config_entry, "datetime")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"date_format": "%a %d", "time_format": "%H:%M", "compact_unit_display": True, "scope": "panel"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert config_entry.options[CONF_OVERRIDES]["date_format"] == "%a %d"

    result = await _options(hass, config_entry, "datetime")
    assert (
        result["data_schema"]({"date_format": "x", "time_format": "y", "compact_unit_display": False})["scope"]
        == "panel"
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"date_format": "%A", "time_format": "%H:%M", "compact_unit_display": False, "scope": "profile"},
    )
    await hass.async_block_till_done()
    assert "date_format" not in config_entry.options[CONF_OVERRIDES]
    store = await async_get_profile_store(hass)
    assert store.get_settings("p1")["date_format"] == "%A"


async def test_options_home(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await _options(hass, config_entry, "home")
    base = {"show_outdoor_temp": True, "show_indoor_temp": True, "scope": "panel"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**base, "home_values": ["sensor.a", "sensor.b", "sensor.c", "sensor.d", "sensor.e"]}
    )
    assert result["errors"] == {"home_values": "too_many_values"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**base, "weather_entity": "weather.home", "home_values": ["sensor.a"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert config_entry.options[CONF_OVERRIDES]["home_values"] == [{"entity": "sensor.a"}]
    assert config_entry.options[CONF_OVERRIDES]["weather_entity"] == "weather.home"


async def test_options_chips(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await _options(hass, config_entry, "chips")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"chips": [f"light.l{i}" for i in range(8)], "scope": "profile"}
    )
    assert result["errors"] == {"chips": "too_many_chips"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"chips": ["light.l1"], "scope": "profile"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    store = await async_get_profile_store(hass)
    assert store.get_settings("p1")["chips"] == [{"entity": "light.l1"}]


@pytest.mark.parametrize("page", [1, 2, 3, 4])
async def test_options_button_pages(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
    page: int,
) -> None:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await _options(hass, config_entry, f"buttons_{page}")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"buttons": [f"light.l{i}" for i in range(9)], "scope": "profile"}
    )
    assert result["errors"] == {"buttons": "too_many_buttons"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"label": "Boven", "buttons": ["light.plafond", "light.nieuw"], "scope": "profile"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    store = await async_get_profile_store(hass)
    pages = store.get_settings("p1")["button_pages"]
    assert pages[page - 1]["label"] == "Boven"
    assert pages[page - 1]["buttons"] == [{"entity": "light.plafond"}, {"entity": "light.nieuw"}]


async def test_options_profile_missing_falls_back_to_panel(
    hass: HomeAssistant, panel_device: dr.DeviceEntry, esphome_calls: dict[str, list[ServiceCall]]
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=panel_device.id,
        data={"device_id": panel_device.id, "profile_id": "missing"},
        options={CONF_OVERRIDES: {}},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await _options(hass, entry, "chips")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"chips": ["light.a"], "scope": "profile"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_OVERRIDES]["chips"] == [{"entity": "light.a"}]

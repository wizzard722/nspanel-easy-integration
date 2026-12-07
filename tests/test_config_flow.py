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
from custom_components.nspanel_easy.const import DOMAIN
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
    choice = next(k for k in result["data_schema"].schema if k == "profile_id")
    assert choice.default() == NEW_PROFILE
    assert result["data_schema"].schema[choice].config["mode"] == "list"
    field = next(k for k in result["data_schema"].schema if k == "profile_name")
    assert field.description == {"suggested_value": "NSPanel Test"}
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


async def test_options_point_to_the_page(
    hass: HomeAssistant, config_entry: MockConfigEntry, hass_storage_profiles: Any
) -> None:
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"] == {"url": "/nspanel_easy"}
    before = dict(config_entry.options)
    store = await async_get_profile_store(hass)
    old = store.name(config_entry.data["profile_id"])
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"profile_name": old})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert dict(config_entry.options) == before
    assert store.name(config_entry.data["profile_id"]) == old


async def test_options_rename_profile(
    hass: HomeAssistant, config_entry: MockConfigEntry, hass_storage_profiles: Any
) -> None:
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"profile_name": "  "})
    assert result["errors"] == {"profile_name": "profile_name_required"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"profile_name": " Beneden "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    store = await async_get_profile_store(hass)
    assert store.name(config_entry.data["profile_id"]) == "Beneden"


async def test_options_without_profile(hass: HomeAssistant, hass_storage_profiles: Any) -> None:
    entry = MockConfigEntry(domain="nspanel_easy", data={"device_id": "x", "profile_id": "gone"}, options={})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY

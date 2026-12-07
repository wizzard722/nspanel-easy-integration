"""Tests of the panel health repair issues."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.nspanel_easy import upstream
from custom_components.nspanel_easy.const import DOMAIN, SIGNAL_PANELS_UPDATED
from custom_components.nspanel_easy.health import OFFLINE_AFTER

from .conftest import PREFIX


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_offline_issue(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    issues = ir.async_get(hass)
    issue_id = f"offline_{panel_device.id}"
    hass.states.async_set("sensor.nspanel_test_device_name", "unavailable")
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, issue_id) is None  # not yet: it may come back soon
    async_fire_time_changed(hass, dt_util.utcnow() + OFFLINE_AFTER)
    await hass.async_block_till_done()
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_key == "panel_offline"
    assert issue.severity is ir.IssueSeverity.WARNING
    hass.states.async_set("sensor.nspanel_test_device_name", PREFIX)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, issue_id) is None


async def test_short_outage_no_issue(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    hass.states.async_set("sensor.nspanel_test_device_name", "unavailable")
    await hass.async_block_till_done()
    hass.states.async_set("sensor.nspanel_test_device_name", PREFIX)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + OFFLINE_AFTER)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"offline_{panel_device.id}") is None
    # Offline again, then unloaded: the timer is stopped.
    hass.states.async_set("sensor.nspanel_test_device_name", "unavailable")
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    async_fire_time_changed(hass, dt_util.utcnow() + OFFLINE_AFTER * 2)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"offline_{panel_device.id}") is None


async def test_firmware_issue(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await _setup(hass, config_entry)
    issues = ir.async_get(hass)
    issue_id = f"update_{panel_device.id}"
    assert issues.async_get_issue(DOMAIN, issue_id) is None  # no release known yet
    known = upstream.release(hass)
    known.tag, known.url = "v2026.12.1", "https://example.invalid/r"

    async_dispatcher_send(hass, SIGNAL_PANELS_UPDATED)
    await hass.async_block_till_done()
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_key == "firmware_update"
    assert issue.translation_placeholders is not None
    assert issue.translation_placeholders["latest"] == "v2026.12.1"
    assert issue.learn_more_url == "https://example.invalid/r"
    # The panel is updated: the device registry gets the new version and the issue goes.
    dr.async_get(hass).async_update_device(panel_device.id, sw_version="2026.12.1 (ESPHome 2026.11.0)")
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    # Removing the panel drops its issues.
    dr.async_get(hass).async_update_device(panel_device.id, sw_version="2026.12.0 (ESPHome 2026.11.0)")
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, issue_id) is not None
    assert await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, issue_id) is None

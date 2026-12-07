"""Tests of the diagnostics."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nspanel_easy.diagnostics import _redact_settings, async_get_config_entry_diagnostics


async def test_diagnostics(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diag["contract"]["api_version"] == "4.0"
    assert diag["state"]["profile"] == "Woonruimtes"
    assert diag["device"]["model"] == "NSPanel-Easy"
    assert diag["state"]["last_settings_sent"] is None
    assert diag["state"]["log"] == []
    assert diag["state"]["errors"] == 0


def test_qrcode_value_redacted() -> None:
    settings = {"qrcode": {"title": "Gasten", "value": "WIFI:S:net;T:WPA;P:secret;;"}, "latitude": 52.1}
    result = _redact_settings(settings)
    assert result["qrcode"] == {"title": "Gasten", "value": "**REDACTED**"}
    assert result["latitude"] == "**REDACTED**"
    assert settings["qrcode"]["value"].startswith("WIFI:")
    assert _redact_settings({"qrcode": {"entity": "sensor.qr"}}) == {"qrcode": {"entity": "sensor.qr"}}

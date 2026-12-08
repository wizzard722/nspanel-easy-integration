"""Tests of the notify action (firmware ADR 0036 for the custom firmware, notification_show for NSPanel Easy)."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.nspanel_easy.services import message

from .conftest import PREFIX


def test_message_defaults() -> None:
    assert message({"title": "T", "level": "alarm"})["priority"] == 90
    assert message({"title": "T", "level": "alarm"})["beep"] is True
    assert message({"title": "T"})["beep"] is False


async def test_notify_on_nspanel_easy(
    hass: HomeAssistant, config_entry: MockConfigEntry, hass_storage_profiles: Any
) -> None:
    shown = async_mock_service(hass, "esphome", f"{PREFIX}_notification_show")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call("nspanel_easy", "notify", {"title": "Post", "message": "In the box"}, True)
    assert shown[-1].data == {"label": "Post", "message": "In the box"}
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("nspanel_easy", "notify", {"config_entry_id": "nope", "title": "Post"}, True)

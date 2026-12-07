"""Tests of the weather pages and the other panel events."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.nspanel_easy import weather_pages as wp
from custom_components.nspanel_easy.blueprint_import import convert
from custom_components.nspanel_easy.const import ESPHOME_EVENT

from .conftest import PREFIX


def _event(hass: HomeAssistant, device_id: str, **data: Any) -> None:
    hass.bus.async_fire(ESPHOME_EVENT, {"device_id": device_id, "device_name": PREFIX, "api_version": "4.0", **data})


def _texts(calls: list[tuple[str, dict[str, Any]]]) -> dict[str, list[str]]:
    return {d["id"]: d["txt_list"] for a, d in calls if a == "component_text_list"}


def test_forecast_type() -> None:
    assert wp.forecast_type(0) == "daily" and wp.forecast_type(1) == "daily"
    assert wp.forecast_type(4) == "twice_daily" and wp.forecast_type(2) == "hourly"
    assert wp.forecast_type(8) is None


async def test_page_calls(hass: HomeAssistant) -> None:
    now = dt_util.now()
    today = dt_util.start_of_local_day(now)
    hass.states.async_set(
        "weather.home",
        "sunny",
        {"temperature": 12, "wind_speed": 9, "precipitation_unit": "mm", "temperature_unit": "°C"},
    )
    hass.states.async_set("sun.sun", "below_horizon")
    forecast = [
        {
            "datetime": (today + timedelta(days=1, hours=12)).isoformat(),
            "condition": "rainy",
            "temperature": 14.6,
            "templow": 6.2,
            "precipitation": 3.25,
            "precipitation_probability": 80,
            "wind_speed": 20,
            "humidity": 70,
            "pressure": 1013,
            "uv_index": 2,
        },
        {"datetime": "nonsense", "condition": "sunny"},
    ]
    calls = wp.page_calls(hass, {}, "weather02", "weather.home", "daily", forecast, now)
    assert ("component_val", {"page": "mem", "id": "weather_icon", "val": 4}) in calls
    texts = _texts(calls)
    assert texts["temperature"] == ["6 °C / 15 °C"]
    assert texts["value01"] == ["3.2 mm - 80 %"] and texts["value01_icon"] == [wp.ICONS["precipitation"]]
    assert texts["value02"] == ["2"] and texts["value05"] == ["1013"] and "value06" not in texts

    # Compact, maximum first.
    calls = wp.page_calls(
        hass, {"compact_unit_display": True, wp.CONF_WEATHER_MAX_FIRST: True}, "weather02", "weather.home", "daily",
        forecast, now,
    )  # fmt: skip
    assert _texts(calls)["temperature"] == ["15°C / 6°C"]

    # Today without a forecast: the current state, at night.
    calls = wp.page_calls(hass, {}, "weather01", "weather.home", None, [], now)
    assert ("component_val", {"page": "mem", "id": "weather_icon", "val": 15}) in calls
    assert _texts(calls)["temperature"] == ["12 °C"] and _texts(calls)["value01"] == ["9"]
    hass.states.async_set("sun.sun", "above_horizon")
    hass.states.async_set("weather.home", "lightning-rainy", {"temperature": 12})
    assert wp.page_calls(hass, {}, "weather01", "weather.home", None, [], now)[0][1]["val"] == 13
    hass.states.async_set("weather.home", "unknown", {})
    assert wp.page_calls(hass, {}, "weather01", "weather.home", None, [], now) == []

    # A day without forecast.
    assert wp.page_calls(hass, {}, "weather05", "weather.home", "daily", forecast, now) == [
        ("component_text_list", {"page": "weather05", "id": "value01", "txt_list": [wp.UNAVAILABLE]})
    ]

    # Twice daily: night halves give the night picture; clear-night by day the sun.
    night = [
        {
            "datetime": (today + timedelta(days=2, hours=22)).isoformat(),
            "condition": "partlycloudy",
            "is_daytime": False,
        }
    ]
    assert wp.page_calls(hass, {}, "weather03", "weather.home", "twice_daily", night, now)[0][1]["val"] == 12
    day = [{"datetime": (today + timedelta(days=2, hours=12)).isoformat(), "condition": "clear-night"}]
    assert wp.page_calls(hass, {}, "weather03", "weather.home", "twice_daily", day, now)[0][1]["val"] == 2
    odd = [{"datetime": (today + timedelta(days=2, hours=12)).isoformat(), "condition": "fog"}]
    assert wp.page_calls(hass, {}, "weather03", "weather.home", "twice_daily", odd, now)[0][1]["val"] == 8


async def test_is_night(hass: HomeAssistant) -> None:
    now = dt_util.utcnow()
    assert not wp.is_night("daily", [{"datetime": "x"}], hass)
    assert not wp.is_night("hourly", [], hass)
    assert not wp.is_night("other", [{"datetime": "x"}], hass)
    slots = [{"datetime": (now + timedelta(hours=1)).isoformat()}]
    assert not wp.is_night("hourly", slots, hass)  # no sun
    hass.states.async_set(
        "sun.sun",
        "below_horizon",
        {
            "next_rising": (now + timedelta(hours=8)).isoformat(),
            "next_setting": (now + timedelta(hours=20)).isoformat(),
        },
    )
    assert wp.is_night("hourly", slots, hass)
    assert not wp.is_night("hourly", [{"datetime": (now + timedelta(hours=12)).isoformat()}], hass)
    assert not wp.is_night("hourly", [{"datetime": "x"}], hass)
    hass.states.async_set(
        "sun.sun",
        "below_horizon",
        {"next_rising": (now + timedelta(days=3)).isoformat(), "next_setting": (now + timedelta(hours=20)).isoformat()},
    )
    assert not wp.is_night("hourly", slots, hass)


async def test_async_forecast(hass: HomeAssistant) -> None:
    assert await wp.async_forecast(hass, "weather.none") == (None, [])
    hass.states.async_set("weather.odd", "sunny", {"supported_features": 8})
    assert await wp.async_forecast(hass, "weather.odd") == (None, [])
    hass.states.async_set("weather.home", "sunny", {"supported_features": 1})
    async_mock_service(
        hass, "weather", "get_forecasts", response={"weather.home": {"forecast": [{"condition": "sunny"}, "x"]}}
    )
    assert await wp.async_forecast(hass, "weather.home") == ("daily", [{"condition": "sunny"}])
    hass.states.async_set("weather.other", "sunny", {"supported_features": 2})
    assert await wp.async_forecast(hass, "weather.other") == ("hourly", [])
    hass.services.async_remove("weather", "get_forecasts")
    async_mock_service(hass, "weather", "get_forecasts", raise_exception=HomeAssistantError("x"))
    assert await wp.async_forecast(hass, "weather.home") == ("daily", [])


async def test_weather_page_and_generic_events(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    hass.config_entries.async_update_entry(config_entry, options={"overrides": {"climate_entity": "climate.living"}})
    hass.states.async_set("climate.living", "heat", {"temperature": 21})
    hass.states.async_set("weather.home", "rainy", {"supported_features": 1, "temperature": 9})
    async_mock_service(
        hass,
        "weather",
        "get_forecasts",
        response={
            "weather.home": {
                "forecast": [{"datetime": dt_util.now().isoformat(), "condition": "rainy", "temperature": 10}]
            }
        },
    )
    lights = async_mock_service(hass, "light", "turn_on")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    _event(hass, panel_device.id, type="page_changed", page="weather01")
    await hass.async_block_till_done()
    assert any(c.data["id"] == "weather_icon" and c.data["val"] == 4 for c in esphome_calls["component_val"])

    _event(hass, panel_device.id, type="generic", page="light", component="brightness_pct", entity="light.a", value=40)
    _event(hass, panel_device.id, type="generic", page="light", component="brightness_pct", entity="switch.a", value=4)
    await hass.async_block_till_done()
    assert [c.data for c in lights] == [{"entity_id": "light.a", "brightness_pct": 40}]

    _event(hass, panel_device.id, type="generic", page="home", component="climate", value="release")
    await hass.async_block_till_done()
    assert esphome_calls["entity_details_show"][-1].data == {"entity": "climate.living", "back_page": "home"}
    assert await hass.config_entries.async_unload(config_entry.entry_id)


def test_import_alarm_button_and_weather() -> None:
    settings = convert({"alarm": "alarm_control_panel.home", "weather_forecast_max_first": True})
    assert settings["home_buttons"][6] == {"entity": "alarm_control_panel.home"}
    assert settings[wp.CONF_WEATHER_MAX_FIRST] is True

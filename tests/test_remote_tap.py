"""Tests of tapping and swiping on the drawn screen of the NSPanels page."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy.const import DOMAIN
from custom_components.nspanel_easy.preview import remote_component


def test_remote_component() -> None:
    assert remote_component("buttonpage02", "button03icon") == "button03"
    assert remote_component("buttonpage02", "button03") == "button03"
    assert remote_component("home", "button03icon") is None
    assert remote_component("home", "bt_qrcode") == "page:qrcode"
    assert remote_component("home", "weather") == "page:weather01"
    assert remote_component("home", "button07") == "button07"
    assert remote_component("home", "left_bt_bar") == "hw_bt_left"
    assert remote_component("buttonpage01", "right_bt_text") == "hw_bt_right"
    assert remote_component("home", "bt_entities") == "page:entitypage01"
    assert remote_component("entitypage01", "button_back") == "page:home"
    assert remote_component("home", "chip01") is None


async def test_tap(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    overrides = {
        "home_buttons": [{"entity": "switch.pump"}],
        "hardware": {"left": {"entity": "switch.nspanel_test_relay_1"}, "right": {"entity": "script.go"}},
        "climate_entity": "climate.living",
    }
    hass.config_entries.async_update_entry(config_entry, options={"overrides": overrides})
    hass.states.async_set("light.plafond", "on", {"supported_color_modes": ["brightness"], "brightness": 100})
    hass.states.async_set("cover.rolluik", "unavailable")
    hass.states.async_set("switch.pump", "off")
    hass.states.async_set("switch.nspanel_test_relay_1", "off")
    hass.states.async_set("script.go", "off")
    toggles = async_mock_service(hass, "switch", "toggle")
    lights = async_mock_service(hass, "light", "toggle")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def tap(page: str, name: str, hold: bool = False, entry_id: str | None = None) -> dict[str, Any]:
        await client.send_json_auto_id(
            {
                "type": f"{DOMAIN}/panel/tap",
                "entry_id": entry_id or config_entry.entry_id,
                "page": page,
                "name": name,
                "hold": hold,
            }
        )
        msg = await client.receive_json()
        return msg["result"] if msg["success"] else msg["error"]

    shows = len(esphome_calls["entity_details_show"])
    # A dimmable light: a tap switches it, a hold shows the entity instead of a details page on the panel.
    assert await tap("buttonpage01", "button01text") == {
        "kind": "done",
        "action": "light.toggle",
        "entity": "light.plafond",
    }
    assert lights[-1].data == {"entity_id": "light.plafond"}
    assert await tap("buttonpage01", "button01pic", hold=True) == {"kind": "more_info", "entity": "light.plafond"}
    assert len(esphome_calls["entity_details_show"]) == shows
    assert (await tap("buttonpage01", "button02icon"))["kind"] == "unavailable"
    assert await tap("buttonpage01", "button05") == {"kind": "none"}
    assert await tap("home", "chip01") == {"kind": "none"}
    assert await tap("home", "bt_entities") == {"kind": "page", "page": "entitypage01"}
    # The home page's own button, and the panel's own relay (switched through Home Assistant from the page).
    assert (await tap("home", "button01"))["entity"] == "switch.pump"
    assert (await tap("home", "left_bt_text"))["entity"] == "switch.nspanel_test_relay_1"
    assert len(toggles) == 2
    # A script on a hold without its own action: shown, not run.
    assert await tap("home", "right_bt_bar", hold=True) == {"kind": "more_info", "entity": "script.go"}

    async def broken(call: ServiceCall) -> None:
        raise HomeAssistantError("nope")

    hass.services.async_register("switch", "toggle", broken)
    result = await tap("home", "button01")
    assert result["kind"] == "failed" and result["error"] == "nope"

    assert (await tap("home", "x", entry_id="gone"))["code"] == "not_found"
    await hass.config_entries.async_unload(config_entry.entry_id)
    assert (await tap("home", "button01"))["code"] == "not_loaded"


async def test_live_other_page(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    hass.bus.async_fire(
        "esphome.nspanel_easy",
        {
            "device_id": panel_device.id,
            "device_name": "nspanel_test",
            "api_version": "4.0",
            "type": "boot",
            "step": "setup",
        },
    )
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/panel/live", "entry_id": config_entry.entry_id, "page": "buttonpage01"}
    )
    result = (await client.receive_json())["result"]
    assert result["page"] is None and result["render"]["page"] == "buttonpage01"


def test_button_pages_mask() -> None:
    from custom_components.nspanel_easy.settings import button_pages_mask_command

    pages = [{"buttons": [{"entity": "light.a"}, {}, {"entity": "switch.b"}]}, {"buttons": []}]
    assert button_pages_mask_command({"button_pages": pages}) == [
        "is_buttonpage01=5",
        "is_buttonpage02=0",
        "is_buttonpage03=0",
        "is_buttonpage04=0",
    ]


async def test_boot_sends_masks_and_chips_option(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    panel_device: dr.DeviceEntry,
    esphome_calls: dict[str, list[ServiceCall]],
    hass_storage_profiles: Any,
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    hass.bus.async_fire(
        "esphome.nspanel_easy",
        {
            "device_id": panel_device.id,
            "device_name": "nspanel_test",
            "api_version": "4.0",
            "type": "boot",
            "step": "setup",
        },
    )
    await hass.async_block_till_done()
    lists = [c.data["txt_list"] for c in esphome_calls["component_text_list"] if c.data["id"] == "command"]
    assert ["is_buttonpage01=3", "is_buttonpage02=0", "is_buttonpage03=0", "is_buttonpage04=0"] in lists
    coordinator = config_entry.runtime_data
    assert coordinator.chips_on_button_pages is False
    coordinator.esphome_seen({"status": "ok", "substitutions": {"chips_page_buttons": "true"}})
    assert coordinator.chips_on_button_pages is True
    coordinator.esphome_seen({"status": "no_dashboard"})
    assert coordinator.chips_on_button_pages is True

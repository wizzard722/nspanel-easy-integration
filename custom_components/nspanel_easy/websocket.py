"""Websocket API for the NSPanels sidebar page."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.websocket_api import async_register_command
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import async_response, require_admin, websocket_command
from homeassistant.components.websocket_api.messages import event_message
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryChange, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import CONF_DEVICE_ID, CONF_OVERRIDES, CONF_PROFILE_ID, DOMAIN, SIGNAL_PANELS_UPDATED
from .coordinator import NSPanelCoordinator
from .models import NSPanelConfigEntry
from .page import CONF_ADMIN_ONLY, PAGE_SETTINGS


def _may_read(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> bool:
    """Everyone may read, unless an admin limited the page to admins."""
    settings = hass.data.get(PAGE_SETTINGS)
    if settings is not None and settings.admin_only and not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "The NSPanels page is limited to administrators")
        return False
    return True


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the websocket commands of the sidebar page."""
    async_register_command(hass, ws_panels)
    async_register_command(hass, ws_subscribe)
    async_register_command(hass, ws_resync)
    async_register_command(hass, ws_page_settings)
    async_register_command(hass, ws_page_settings_update)


def _panel(hass: HomeAssistant, entry: NSPanelConfigEntry) -> dict[str, Any]:
    """Describe one configured panel for the page."""
    device_id: str = entry.data[CONF_DEVICE_ID]
    device = dr.async_get(hass).async_get(device_id)
    area = ar.async_get(hass).async_get_area(device.area_id) if device and device.area_id else None
    floor = fr.async_get(hass).async_get_floor(area.floor_id) if area and area.floor_id else None
    coordinator: NSPanelCoordinator | None = entry.runtime_data if entry.state is ConfigEntryState.LOADED else None
    profile_id: str | None = entry.data.get(CONF_PROFILE_ID)
    profile_name = coordinator.profiles.name(profile_id) if coordinator else None
    return {
        "entry_id": entry.entry_id,
        "device_id": device_id,
        "name": (device.name_by_user or device.name) if device else entry.title,
        "area": area.name if area else None,
        "floor": floor.name if floor else None,
        "floor_level": floor.level if floor else None,
        "firmware": device.sw_version if device else None,
        "profile_id": profile_id,
        "profile_name": profile_name,
        "overrides": sorted(entry.options.get(CONF_OVERRIDES, {})),
        "state": entry.state.value,
        "loaded": coordinator is not None,
        "available": coordinator.available if coordinator else False,
        "compatibility": coordinator.compatibility if coordinator else "unknown",
        "last_settings_sent": coordinator.last_settings_sent.isoformat()
        if coordinator and coordinator.last_settings_sent
        else None,
    }


@callback
def async_panels(hass: HomeAssistant) -> list[dict[str, Any]]:
    """All configured panels, sorted by name."""
    entries: list[NSPanelConfigEntry] = hass.config_entries.async_entries(DOMAIN)
    return sorted((_panel(hass, entry) for entry in entries), key=lambda p: str(p["name"]).casefold())


@websocket_command({vol.Required("type"): f"{DOMAIN}/panels"})
@callback
def ws_panels(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Return all panels."""
    if not _may_read(hass, connection, msg):
        return
    connection.send_result(msg["id"], {"panels": async_panels(hass)})


@websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Send all panels now and again after each change."""
    if not _may_read(hass, connection, msg):
        return

    @callback
    def _send() -> None:
        connection.send_message(event_message(msg["id"], {"panels": async_panels(hass)}))

    @callback
    def _entry_changed(_change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            _send()

    unsubs = [
        async_dispatcher_connect(hass, SIGNAL_PANELS_UPDATED, _send),
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed),
    ]

    @callback
    def _unsubscribe() -> None:
        for unsub in unsubs:
            unsub()

    connection.subscriptions[msg["id"]] = _unsubscribe
    connection.send_result(msg["id"])
    _send()


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/panel/resync",
        vol.Required("entry_ids"): vol.All([str], vol.Length(min=1)),
    }
)
@require_admin
@async_response
async def ws_resync(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Send the settings again to the chosen panels; report the result per panel."""
    results: dict[str, str] = {}
    for entry_id in msg["entry_ids"]:
        entry: NSPanelConfigEntry | None = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            results[entry_id] = "not_found"
        elif entry.state is not ConfigEntryState.LOADED:
            results[entry_id] = "not_loaded"
        else:
            try:
                await entry.runtime_data.async_resync()
            except HomeAssistantError:
                results[entry_id] = "not_connected"
            else:
                results[entry_id] = "ok"
    connection.send_result(msg["id"], {"results": results})


@websocket_command({vol.Required("type"): f"{DOMAIN}/page/settings"})
@callback
def ws_page_settings(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """General settings of the page."""
    if not _may_read(hass, connection, msg):
        return
    connection.send_result(msg["id"], dict(hass.data[PAGE_SETTINGS].data))


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/page/settings/update",
        vol.Optional(CONF_ADMIN_ONLY): bool,
    }
)
@require_admin
@async_response
async def ws_page_settings_update(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Change the general settings of the page (admins)."""
    settings = hass.data[PAGE_SETTINGS]
    await settings.async_update({key: value for key, value in msg.items() if key not in ("id", "type")})
    connection.send_result(msg["id"], dict(settings.data))

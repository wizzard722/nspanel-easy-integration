"""The NSPanel Easy integration: replaces the NSPanel Easy blueprint."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_DEVICE_ID,
    DEVICE_MODELS,
    DOMAIN,
    FRONTEND_URL,
    PANEL_COMPONENT,
    PANEL_ICON,
    PANEL_TITLE,
    PANEL_URL_PATH,
)
from .coordinator import NSPanelCoordinator
from .models import NSPanelConfigEntry
from .profiles import async_get_profile_store
from .services import async_setup_services
from .websocket import async_setup_websocket

_LOGGER = logging.getLogger(__name__)
FRONTEND_DIR = Path(__file__).parent / "frontend"
BUNDLE = f"{PANEL_COMPONENT}.js"

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions and the discovery of new panels."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    await async_register_panel(hass)

    @callback
    def _device_registry_updated(event: Event[dr.EventDeviceRegistryUpdatedData]) -> None:
        if event.data["action"] not in ("create", "update"):
            return
        device = dr.async_get(hass).async_get(event.data["device_id"])
        if device is not None:
            async_discover_device(hass, device)

    hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, _device_registry_updated)
    for device in list(dr.async_get(hass).devices.values()):
        async_discover_device(hass, device)
    return True


def _bundle_version() -> str:
    """Modification time of the bundle: a new bundle gets a new URL."""
    return str(int((FRONTEND_DIR / BUNDLE).stat().st_mtime))


async def async_register_panel(hass: HomeAssistant) -> None:
    """Serve the frontend bundle and add the NSPanels page to the sidebar."""
    bundle_found = await hass.async_add_executor_job((FRONTEND_DIR / BUNDLE).is_file)
    if "frontend" not in hass.config.components or not bundle_found:
        _LOGGER.debug("Frontend or bundle not available: the NSPanels page is not registered")
        return
    from homeassistant.components import panel_custom  # only with the frontend loaded

    await hass.http.async_register_static_paths(
        [StaticPathConfig(FRONTEND_URL, str(FRONTEND_DIR), cache_headers=False)]
    )
    version = await hass.async_add_executor_job(_bundle_version)
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=PANEL_COMPONENT,
        frontend_url_path=PANEL_URL_PATH,
        module_url=f"{FRONTEND_URL}/{BUNDLE}?v={version}",
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        require_admin=False,
    )


@callback
def async_discover_device(hass: HomeAssistant, device: dr.DeviceEntry) -> None:
    """Offer a found NSPanel Easy device for setup."""
    if device.model not in DEVICE_MODELS or device.disabled:
        return
    if hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, device.id):
        return
    hass.async_create_task(
        hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_INTEGRATION_DISCOVERY},
            data={CONF_DEVICE_ID: device.id, "name": device.name_by_user or device.name or ""},
        )
    )


async def async_setup_entry(hass: HomeAssistant, entry: NSPanelConfigEntry) -> bool:
    """Set up one panel."""
    device = dr.async_get(hass).async_get(entry.data[CONF_DEVICE_ID])
    if device is None:
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="device_not_found")
    profiles = await async_get_profile_store(hass)
    coordinator = NSPanelCoordinator(hass, entry, profiles)
    entry.runtime_data = coordinator
    await coordinator.async_start()
    entry.async_on_unload(coordinator.async_stop)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NSPanelConfigEntry) -> bool:
    """Unload a panel."""
    unloaded: bool = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    return unloaded


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: NSPanelConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow removing a device that is no longer the configured panel."""
    configured: str = entry.data[CONF_DEVICE_ID]
    return device.id != configured

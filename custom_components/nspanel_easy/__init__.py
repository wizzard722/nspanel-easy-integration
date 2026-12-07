"""The NSPanel Easy integration: replaces the NSPanel Easy blueprint."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import CONF_DEVICE_ID, DEVICE_MODELS, DOMAIN
from .coordinator import NSPanelCoordinator
from .models import NSPanelConfigEntry
from .page import async_setup_page
from .profiles import async_get_profile_store
from .services import async_setup_services
from .websocket import async_setup_websocket

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions and the discovery of new panels."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    await async_setup_page(hass)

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

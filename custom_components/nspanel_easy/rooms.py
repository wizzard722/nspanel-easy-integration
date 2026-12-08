"""Room-aware panels: a panel that moves to another room takes that room's profile (ADR 0030)."""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_PROFILE_ID, DOMAIN
from .profiles import async_get_profile_store

_LOGGER = logging.getLogger(__name__)


async def async_follow_area(hass: HomeAssistant, device_id: str) -> str | None:
    """Give a panel the profile of its (new) room; the profile id it got, or None when nothing changed.

    Only a panel with a room profile (a profile linked to rooms) follows; a profile picked for its own sake stays.
    """
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, device_id)
    device = dr.async_get(hass).async_get(device_id)
    if entry is None or device is None or not device.area_id:
        return None
    store = await async_get_profile_store(hass)
    new = store.for_area(device.area_id)
    current = entry.data.get(CONF_PROFILE_ID)
    if new is None or new == current:
        return None
    if current in store.profiles and not store.areas(current):
        return None
    _LOGGER.info("%s moved to another room: now uses profile %s", entry.title, store.name(new))
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_PROFILE_ID: new})
    hass.config_entries.async_schedule_reload(entry.entry_id)
    return new

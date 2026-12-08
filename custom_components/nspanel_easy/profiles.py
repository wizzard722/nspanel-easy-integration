"""Shared profiles: one set of settings used by several panels."""

from __future__ import annotations

import asyncio
import copy
import uuid
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, SIGNAL_PANELS_UPDATED, STORAGE_KEY_PROFILES, STORAGE_VERSION

ProfileListener = Callable[[str], None]
PROFILE_STORE: HassKey[ProfileStore] = HassKey(f"{DOMAIN}_profiles")
PROFILE_LOCK: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_profiles_lock")


class ProfileStore:
    """Profiles, kept in .storage and shared by all panels."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY_PROFILES)
        self._profiles: dict[str, dict[str, Any]] = {}
        self._listeners: list[ProfileListener] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self._profiles = data.get("profiles", {})

    async def _async_save(self) -> None:
        await self._store.async_save({"profiles": self._profiles})

    @property
    def profiles(self) -> dict[str, dict[str, Any]]:
        return self._profiles

    def get_settings(self, profile_id: str | None) -> dict[str, Any]:
        profile = self._profiles.get(profile_id or "")
        return copy.deepcopy(profile["settings"]) if profile else {}

    def name(self, profile_id: str | None) -> str:
        profile = self._profiles.get(profile_id or "")
        return profile["name"] if profile else ""

    async def async_create(
        self, name: str, settings: dict[str, Any] | None = None, blueprint: dict[str, Any] | None = None
    ) -> str:
        """A new profile; "blueprint" keeps the complete inputs of the automations it was taken over from."""
        profile_id = uuid.uuid4().hex[:8]
        self._profiles[profile_id] = {"name": name, "settings": settings or {}}
        if blueprint:
            self._profiles[profile_id]["blueprint"] = blueprint
        await self._async_save()
        async_dispatcher_send(self.hass, SIGNAL_PANELS_UPDATED)
        return profile_id

    async def async_update_settings(self, profile_id: str, changes: dict[str, Any]) -> None:
        self._profiles[profile_id]["settings"].update(changes)
        await self._async_save()
        self._notify(profile_id)

    async def async_rename(self, profile_id: str, name: str) -> None:
        self._profiles[profile_id]["name"] = name
        await self._async_save()
        async_dispatcher_send(self.hass, SIGNAL_PANELS_UPDATED)

    async def async_restore(self, profiles: dict[str, dict[str, Any]], replace: bool) -> None:
        """Profiles from a backup, by their own ids: added or overwritten; with `replace` the others go."""
        restored = copy.deepcopy(profiles)
        self._profiles = restored if replace else {**self._profiles, **restored}
        await self._async_save()
        for profile_id in restored:
            self._notify(profile_id)
        async_dispatcher_send(self.hass, SIGNAL_PANELS_UPDATED)

    def areas(self, profile_id: str | None) -> list[str]:
        """The rooms (areas) this profile is for (ADR 0031)."""
        profile = self._profiles.get(profile_id or "")
        return list(profile.get("areas", [])) if profile else []

    def for_area(self, area_id: str | None) -> str | None:
        """The profile of a room, if one is linked to it."""
        if not area_id:
            return None
        return next((pid for pid, p in self._profiles.items() if area_id in p.get("areas", [])), None)

    async def async_set_areas(self, profile_id: str, areas: list[str]) -> None:
        """Link rooms to a profile; a room has one profile, so other profiles lose these rooms."""
        for pid, profile in self._profiles.items():
            if pid != profile_id and profile.get("areas"):
                profile["areas"] = [a for a in profile["areas"] if a not in areas]
        self._profiles[profile_id]["areas"] = list(dict.fromkeys(areas))
        await self._async_save()
        async_dispatcher_send(self.hass, SIGNAL_PANELS_UPDATED)

    async def async_delete(self, profile_id: str) -> None:
        self._profiles.pop(profile_id)
        await self._async_save()
        async_dispatcher_send(self.hass, SIGNAL_PANELS_UPDATED)

    @callback
    def async_add_listener(self, listener: ProfileListener) -> Callable[[], None]:
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    def _notify(self, profile_id: str) -> None:
        for listener in list(self._listeners):
            listener(profile_id)
        async_dispatcher_send(self.hass, SIGNAL_PANELS_UPDATED)


async def async_get_profile_store(hass: HomeAssistant) -> ProfileStore:
    """The shared profile store, loaded once.

    Panels set up at the same time all ask for it; the lock makes sure they get one and the same store.
    With a store per caller, profiles made later (e.g. by the blueprint import) were unknown to some panels.
    """
    lock = hass.data.setdefault(PROFILE_LOCK, asyncio.Lock())
    async with lock:
        if (store := hass.data.get(PROFILE_STORE)) is None:
            store = ProfileStore(hass)
            await store.async_load()
            hass.data[PROFILE_STORE] = store
    return store

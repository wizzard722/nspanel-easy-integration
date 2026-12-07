"""Tests of the shared profile store."""

from __future__ import annotations

import asyncio

import pytest
from homeassistant.core import HomeAssistant

from custom_components.nspanel_easy.profiles import ProfileStore, async_get_profile_store


async def test_one_store_for_concurrent_callers(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    """Panels that set up at the same time share one store, so a new profile is known to all of them."""
    load = ProfileStore.async_load

    async def slow_load(self: ProfileStore) -> None:
        await asyncio.sleep(0.01)  # reading .storage takes a moment in a real HA
        await load(self)

    monkeypatch.setattr(ProfileStore, "async_load", slow_load)
    stores = await asyncio.gather(*(async_get_profile_store(hass) for _ in range(5)))
    assert all(store is stores[0] for store in stores)
    profile_id = await stores[0].async_create("Beneden")
    assert stores[-1].name(profile_id) == "Beneden"

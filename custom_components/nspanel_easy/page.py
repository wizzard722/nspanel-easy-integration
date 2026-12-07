"""The NSPanels sidebar page: registration and its general settings."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from .const import (
    DOMAIN,
    FRONTEND_URL,
    PANEL_COMPONENT,
    PANEL_ICON,
    PANEL_TITLE,
    PANEL_URL_PATH,
    STORAGE_KEY_PAGE,
)

_LOGGER = logging.getLogger(__name__)
FRONTEND_DIR = Path(__file__).parent / "frontend"
BUNDLE = f"{PANEL_COMPONENT}.js"
CONF_ADMIN_ONLY = "admin_only"
DEFAULT_PAGE_SETTINGS: dict[str, Any] = {CONF_ADMIN_ONLY: False}


class PageSettings:
    """General settings of the page, kept in .storage/nspanel_easy.page."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, STORAGE_KEY_PAGE)
        self.data: dict[str, Any] = dict(DEFAULT_PAGE_SETTINGS)
        self.registered = False

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        if stored:
            self.data.update(stored)

    @property
    def admin_only(self) -> bool:
        return bool(self.data[CONF_ADMIN_ONLY])

    async def async_update(self, changes: dict[str, Any]) -> None:
        """Save changes; register the page again when who may see it changed."""
        before = self.admin_only
        self.data.update(changes)
        await self._store.async_save(self.data)
        if self.registered and before != self.admin_only:
            from homeassistant.components import frontend  # only with the frontend loaded

            frontend.async_remove_panel(self.hass, PANEL_URL_PATH)
            self.registered = False
            await async_register_panel(self.hass)


PAGE_SETTINGS: HassKey[PageSettings] = HassKey(f"{DOMAIN}_page")


def _bundle_version() -> str:
    """Modification time of the bundle: a new bundle gets a new URL."""
    return str(int((FRONTEND_DIR / BUNDLE).stat().st_mtime))


async def async_setup_page(hass: HomeAssistant) -> None:
    """Load the page settings and add the page to the sidebar."""
    settings = PageSettings(hass)
    await settings.async_load()
    hass.data[PAGE_SETTINGS] = settings
    bundle_found = await hass.async_add_executor_job((FRONTEND_DIR / BUNDLE).is_file)
    if "frontend" not in hass.config.components or not bundle_found:
        _LOGGER.debug("Frontend or bundle not available: the NSPanels page is not registered")
        return
    await hass.http.async_register_static_paths(
        [StaticPathConfig(FRONTEND_URL, str(FRONTEND_DIR), cache_headers=False)]
    )
    await async_register_panel(hass)


async def async_register_panel(hass: HomeAssistant) -> None:
    """Add the NSPanels page to the sidebar, for everyone or only for admins."""
    from homeassistant.components import panel_custom  # only with the frontend loaded

    settings = hass.data[PAGE_SETTINGS]
    version = await hass.async_add_executor_job(_bundle_version)
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=PANEL_COMPONENT,
        frontend_url_path=PANEL_URL_PATH,
        module_url=f"{FRONTEND_URL}/{BUNDLE}?v={version}",
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        require_admin=settings.admin_only,
    )
    settings.registered = True

"""The newest NSPanel Easy release on GitHub, to show which panels have older firmware.

The release is looked up at most every six hours (and when an administrator asks), with the public GitHub API.
Nothing about the user or the panels is sent: it is one anonymous request for the latest release.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from aiohttp import ClientTimeout
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import SIGNAL_PANELS_UPDATED
from .versions import parse_firmware_version

_LOGGER = logging.getLogger(__name__)

LATEST_URL = "https://api.github.com/repos/edwardtfn/NSPanel-Easy/releases/latest"
CHECK_EVERY = timedelta(hours=6)
TIMEOUT = ClientTimeout(total=15)


@dataclass
class Release:
    """The result of the last check."""

    tag: str | None = None
    url: str | None = None
    published: str | None = None
    checked: datetime | None = None
    error: str | None = None
    checking: bool = False

    @property
    def version(self) -> tuple[int, int, int] | None:
        """The release as a version tuple ("v2026.12.1" -> (2026, 12, 1))."""
        return parse_firmware_version(self.tag.lstrip("v")) if self.tag else None

    def as_dict(self) -> dict[str, Any]:
        """For the NSPanels page."""
        return {
            "tag": self.tag,
            "url": self.url,
            "published": self.published,
            "checked": self.checked.isoformat() if self.checked else None,
            "error": self.error,
        }

    def newer_than(self, sw_version: str | None) -> bool:
        """Whether this release is newer than a panel's firmware (device registry sw_version)."""
        latest, panel = self.version, parse_firmware_version(sw_version)
        return latest is not None and panel is not None and latest > panel


DATA_RELEASE: HassKey[Release] = HassKey("nspanel_easy_release")


def release(hass: HomeAssistant) -> Release:
    """The last known release (empty until the first check)."""
    if (known := hass.data.get(DATA_RELEASE)) is None:
        known = hass.data[DATA_RELEASE] = Release()
    return known


def check_if_due(hass: HomeAssistant) -> None:
    """Start a check in the background when the last one is older than six hours."""
    known = release(hass)
    if known.checking or (known.checked and dt_util.utcnow() - known.checked < CHECK_EVERY):
        return
    known.checking = True
    hass.async_create_background_task(async_check(hass), "nspanel_easy release check")


async def async_check(hass: HomeAssistant) -> Release:
    """Ask GitHub for the latest NSPanel Easy release; the panels list is sent again afterwards."""
    known = release(hass)
    known.checking = True
    try:
        session = async_get_clientsession(hass)
        async with session.get(LATEST_URL, headers={"Accept": "application/vnd.github+json"}, timeout=TIMEOUT) as resp:
            if resp.status != 200:
                raise ValueError(f"GitHub answered {resp.status}")
            data = await resp.json()
        known.tag = str(data.get("tag_name") or "") or None
        known.url = data.get("html_url")
        known.published = data.get("published_at")
        known.error = None
    except Exception as err:  # offline, rate limited, ...: keep the last known release
        _LOGGER.debug("NSPanel Easy release check failed: %s", err)
        known.error = str(err) or type(err).__name__
    finally:
        known.checked = dt_util.utcnow()
        known.checking = False
    async_dispatcher_send(hass, SIGNAL_PANELS_UPDATED)
    return known

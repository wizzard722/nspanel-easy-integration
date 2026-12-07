"""Panel health in Home Assistant's repairs: a panel that stays offline, or firmware older than the newest release.

Both are warnings that clear themselves: the offline one when the panel is back, the firmware one when the
panel runs the newest NSPanel Easy release (see upstream.py).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later

from . import upstream
from .const import DOMAIN, PANEL_URL_PATH

OFFLINE_AFTER = timedelta(minutes=15)


class PanelHealth:
    """The repair issues of one panel."""

    def __init__(self, hass: HomeAssistant, device_id: str, name: Callable[[], str]) -> None:
        self.hass = hass
        self.device_id = device_id
        self._name = name
        self._offline_timer: CALLBACK_TYPE | None = None

    @property
    def offline_issue(self) -> str:
        return f"offline_{self.device_id}"

    @property
    def update_issue(self) -> str:
        return f"update_{self.device_id}"

    @callback
    def online_changed(self, online: bool) -> None:
        """Offline for OFFLINE_AFTER: raise an issue. Back online: clear it."""
        if online:
            self._cancel_timer()
            ir.async_delete_issue(self.hass, DOMAIN, self.offline_issue)
        elif self._offline_timer is None:
            self._offline_timer = async_call_later(self.hass, OFFLINE_AFTER, self._still_offline)

    @callback
    def _still_offline(self, _now: object) -> None:
        self._offline_timer = None
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self.offline_issue,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="panel_offline",
            translation_placeholders={"panel": self._name(), "minutes": str(int(OFFLINE_AFTER.total_seconds() // 60))},
        )

    @callback
    def firmware_seen(self, sw_version: str | None) -> None:
        """Raise an issue while the panel's firmware is older than the newest NSPanel Easy release."""
        latest = upstream.release(self.hass)
        if not latest.newer_than(sw_version):
            ir.async_delete_issue(self.hass, DOMAIN, self.update_issue)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self.update_issue,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="firmware_update",
            translation_placeholders={
                "panel": self._name(),
                "current": str(sw_version),
                "latest": str(latest.tag),
                "url": f"/{PANEL_URL_PATH}",
            },
            learn_more_url=latest.url,
        )

    @callback
    def stop(self) -> None:
        """Unloading: stop the timer; the issues stay until the panel is removed or healthy again."""
        self._cancel_timer()

    def _cancel_timer(self) -> None:
        if self._offline_timer is not None:
            self._offline_timer()
            self._offline_timer = None

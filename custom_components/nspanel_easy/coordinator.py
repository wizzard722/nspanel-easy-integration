"""Runtime of one NSPanel: answers the panel's events, as the blueprint did.

The panel pushes events; nothing is polled.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event

from . import settings as s
from .const import (
    BOOT_SETTINGS_STEPS,
    COMPAT_BLUEPRINT_VERSION,
    CONF_COMPACT_UNITS,
    CONF_DATE_COLOR,
    CONF_DATE_FORMAT,
    CONF_DEVICE_ID,
    CONF_OVERRIDES,
    CONF_PROFILE_ID,
    CONF_TIME_COLOR,
    CONF_TIME_FORMAT,
    DELAY_BOOT_MS,
    DELAY_DEFAULT_MS,
    DEVICE_MODELS,
    DOMAIN,
    ESPHOME_EVENT,
    SIGNAL_PANELS_UPDATED,
)
from .entity_pages import CONF_QRCODE, page_calls, page_entities, qrcode_call
from .entity_pages import boot_calls as entity_boot_calls
from .hardware import boot_calls, button_entity, button_on, hardware_button, hardware_settings, home_button_bindings
from .icons import icon_names_block
from .models import NSPanelConfigEntry
from .preview import async_get_preview_data, entity_icon, panel_entities
from .profiles import ProfileStore
from .versions import check, parse_api_version, parse_firmware_version

_LOGGER = logging.getLogger(__name__)

LOG_SIZE = 30


class NSPanelCoordinator:
    """One panel, bound to its ESPHome device."""

    def __init__(self, hass: HomeAssistant, entry: NSPanelConfigEntry, profiles: ProfileStore) -> None:
        self.hass = hass
        self.entry = entry
        self.profiles = profiles
        self.device_id: str = entry.data[CONF_DEVICE_ID]
        self._prefix: str | None = None
        self._lock = asyncio.Lock()
        self._unsubs: list[Callable[[], None]] = []
        self._listeners: list[Callable[[], None]] = []
        self.compatibility: str = "unknown"
        self._available = False
        self.last_settings_sent: datetime | None = None
        self.last_event: datetime | None = None
        self.api_version: str | None = None
        self.errors = 0
        self.log: deque[dict[str, str]] = deque(maxlen=LOG_SIZE)
        self._hw_unsub: Callable[[], None] | None = None
        self._qr_unsub: Callable[[], None] | None = None
        self._page_unsub: Callable[[], None] | None = None
        self.current_page: str | None = None

    # ----- configuration -------------------------------------------------

    @property
    def profile_id(self) -> str | None:
        return self.entry.data.get(CONF_PROFILE_ID)

    @property
    def settings(self) -> dict[str, Any]:
        return s.merge_settings(
            self.profiles.get_settings(self.profile_id),
            self.entry.options.get(CONF_OVERRIDES, {}),
        )

    # ----- lifecycle -----------------------------------------------------

    async def async_start(self) -> None:
        self._unsubs.append(self.hass.bus.async_listen(ESPHOME_EVENT, self._handle_event, self._event_filter))
        self._unsubs.append(self.profiles.async_add_listener(self._profile_changed))
        panel_entities = [
            entry.entity_id
            for entry in er.async_entries_for_device(er.async_get(self.hass), self.device_id)
            if entry.platform == "esphome"
        ]
        if panel_entities:
            self._unsubs.append(async_track_state_change_event(self.hass, panel_entities, self._panel_state_changed))
        self._available = self._panel_online()
        await self.async_mark_settings_stale()

    # ----- availability --------------------------------------------------

    @property
    def available(self) -> bool:
        return self._available

    def _panel_online(self) -> bool:
        for entry in er.async_entries_for_device(er.async_get(self.hass), self.device_id):
            if entry.platform != "esphome":
                continue
            state = self.hass.states.get(entry.entity_id)
            if state is not None and state.state != STATE_UNAVAILABLE:
                return True
        return False

    @callback
    def _panel_state_changed(self, _event: Event[EventStateChangedData]) -> None:
        online = self._panel_online()
        if online == self._available:
            return
        self._available = online
        if online:
            _LOGGER.info("NSPanel %s is back online", self.name)
        else:
            _LOGGER.info("NSPanel %s is offline", self.name)
        self._record("online" if online else "offline")
        self._notify()

    # ----- listeners for entities ----------------------------------------

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()
        async_dispatcher_send(self.hass, SIGNAL_PANELS_UPDATED)

    @callback
    def _record(self, kind: str, detail: str = "", *, error: bool = False) -> None:
        """Keep the recent happenings of this panel for the diagnostics tab (newest first)."""
        if error:
            self.errors += 1
        self.log.appendleft(
            {
                "time": datetime.now(UTC).isoformat(),
                "kind": kind,
                "detail": detail,
                "level": "error" if error else "info",
            }
        )

    def diagnostics(self) -> dict[str, Any]:
        """What the diagnostics tab and the diagnostics download show of the runtime."""
        return {
            "available": self.available,
            "compatibility": self.compatibility,
            "prefix": self._prefix,
            "api_version": self.api_version,
            "last_event": self.last_event.isoformat() if self.last_event else None,
            "last_settings_sent": self.last_settings_sent.isoformat() if self.last_settings_sent else None,
            "errors": self.errors,
            "log": list(self.log),
        }

    @property
    def name(self) -> str:
        device = self._device()
        return (device.name_by_user or device.name or self.device_id) if device else self.device_id

    async def async_resync(self) -> None:
        """Ask the panel to request its settings again."""
        if self._resolve_prefix(None) is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="panel_not_connected",
                translation_placeholders={"panel": self.name},
            )
        await self.async_mark_settings_stale()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        for name in ("_hw_unsub", "_qr_unsub", "_page_unsub"):
            if unsub := getattr(self, name):
                unsub()
                setattr(self, name, None)

    def _state(self, entity_id: str) -> str | None:
        state = self.hass.states.get(entity_id)
        return state.state if state else None

    @callback
    def _track_hardware_buttons(self) -> None:
        """Keep the bars of the hardware buttons in step with their entities, as the blueprint does."""
        if self._hw_unsub:
            self._hw_unsub()
            self._hw_unsub = None
        hw = hardware_settings(self.settings)
        sides = {side: button_entity(hw[side]) for side in ("left", "right")}
        entities = sorted({e for e in sides.values() if e})
        if not entities:
            return

        @callback
        def _changed(event: Event[EventStateChangedData]) -> None:
            for side, entity in sides.items():
                if entity == event.data["entity_id"]:
                    value = int(button_on(hw[side], self._state))
                    self.entry.async_create_background_task(
                        self.hass,
                        self._call("component_val", {"page": "mem", "id": f"hw_bt_{side}", "val": value}, 0),
                        "nspanel_easy_hw_button_bar",
                    )

        self._hw_unsub = async_track_state_change_event(self.hass, entities, _changed)

    @callback
    def _event_filter(self, event_data: Mapping[str, Any]) -> bool:
        return event_data.get("device_id") == self.device_id

    @callback
    def _profile_changed(self, profile_id: str) -> None:
        if profile_id == self.profile_id:
            self.entry.async_create_background_task(
                self.hass, self.async_mark_settings_stale(), "nspanel_easy_settings_stale"
            )

    async def async_mark_settings_stale(self) -> None:
        """Tell the panel its settings changed; it then requests them itself."""
        if self._resolve_prefix(None) is None:
            return
        await self._call("component_val", {"page": "mem", "id": "settings_stale", "val": 1})

    # ----- helpers -------------------------------------------------------

    def _device(self) -> dr.DeviceEntry | None:
        return dr.async_get(self.hass).async_get(self.device_id)

    def _resolve_prefix(self, event_data: Mapping[str, Any] | None) -> str | None:
        name = (event_data or {}).get("device_name")
        if isinstance(name, str) and name:
            self._prefix = name
            return name
        if self._prefix:
            return self._prefix
        for entry in er.async_entries_for_device(er.async_get(self.hass), self.device_id):
            if entry.domain == "sensor" and entry.entity_id.endswith("_device_name"):
                state = self.hass.states.get(entry.entity_id)
                if state and state.state not in ("unknown", "unavailable", ""):
                    self._prefix = state.state
                    return state.state
        return None

    def _get_attr(self, entity_id: str, attribute: str) -> Any:
        state = self.hass.states.get(entity_id)
        return state.attributes.get(attribute) if state else None

    def _friendly_name(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        return state.name if state else ""

    def _panel_device_ids(self) -> list[str]:
        return [device.id for device in dr.async_get(self.hass).devices.values() if device.model in DEVICE_MODELS]

    async def _call(self, action: str, data: dict[str, Any], delay_ms: int | None = None) -> None:
        prefix = self._prefix
        if not prefix:
            return
        try:
            await self.hass.services.async_call("esphome", f"{prefix}_{action}", data, blocking=True)
        except HomeAssistantError as err:
            _LOGGER.warning("NSPanel %s: action %s failed: %s", prefix, action, err)
            self._record("action_failed", f"{action}: {err}", error=True)
        if delay_ms is None:
            delay_ms = DELAY_DEFAULT_MS
        if delay_ms:
            await asyncio.sleep(delay_ms / 1000)

    # ----- events --------------------------------------------------------

    async def _handle_event(self, event: Event[dict[str, Any]]) -> None:
        data = event.data
        if self._resolve_prefix(data) is None:
            return
        event_type = data.get("type")
        self.last_event = datetime.now(UTC)
        if data.get("api_version") is not None:
            self.api_version = str(data["api_version"])
        self._record("event", " ".join(str(v) for v in (event_type, data.get("step") or data.get("component")) if v))
        if not self._compatible(data):
            return
        if event_type == "boot":
            step = data.get("step")
            if step == "start":
                await self._send_blueprint_version()
            elif step in BOOT_SETTINGS_STEPS:
                async with self._lock:
                    await self._send_settings()
        elif event_type == "icon_names_request":
            await self._send_icon_names(data)
        elif event_type == "button_click":
            await self._handle_button_click(data)
        elif event_type == "page_changed":
            await self._page_changed(str(data.get("page") or ""))

    async def _page_changed(self, page: str) -> None:
        """Fill an entity page when it opens, and keep its values up to date while it is open."""
        self.current_page = page
        if self._page_unsub:
            self._page_unsub()
            self._page_unsub = None
        entities = page_entities(self.settings, page)
        if not entities:
            return
        await self._send_page(page, constructor=True)

        @callback
        def _changed(_event: Event[EventStateChangedData]) -> None:
            if self.current_page == page:
                self.entry.async_create_background_task(
                    self.hass, self._send_page(page, constructor=False), "nspanel_easy_entity_page"
                )

        self._page_unsub = async_track_state_change_event(self.hass, entities, _changed)

    async def _send_page(self, page: str, *, constructor: bool) -> None:
        rules = (await async_get_preview_data(self.hass))["icon_rules"]
        for action, data in page_calls(
            self.hass, self.settings, page, lambda st, own: entity_icon(st, rules, own), constructor=constructor
        ):
            await self._call(action, data)

    @callback
    def _track_qrcode(self) -> None:
        """Send the QR code again when its entity changes, as the blueprint does."""
        if self._qr_unsub:
            self._qr_unsub()
            self._qr_unsub = None
        entity = (self.settings.get(CONF_QRCODE) or {}).get("entity")
        if not s.is_entity(entity):
            return

        @callback
        def _changed(_event: Event[EventStateChangedData]) -> None:
            if qrcode := qrcode_call(self.hass, self.settings):
                self.entry.async_create_background_task(self.hass, self._call(*qrcode), "nspanel_easy_qrcode")

        self._qr_unsub = async_track_state_change_event(self.hass, [str(entity)], _changed)

    def _compatible(self, data: Mapping[str, Any]) -> bool:
        device = self._device()
        result = check(
            parse_firmware_version(device.sw_version if device else None),
            parse_api_version(data.get("api_version")),
        )
        issue_id = f"version_{self.device_id}"
        new_state = "compatible" if result.ok else str(result.reason)
        if new_state != self.compatibility:
            self.compatibility = new_state
            self._record("compatibility", new_state, error=not result.ok)
            self._notify()
        if result.ok:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return True
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key=result.reason or "firmware_unknown",
            translation_placeholders={"panel": self.name},
        )
        return False

    async def _send_blueprint_version(self) -> None:
        await self._call(
            "component_text_list",
            {"page": "mem", "id": "ver_blueprint", "txt_list": [COMPAT_BLUEPRINT_VERSION]},
            DELAY_BOOT_MS,
        )

    async def _send_settings(self) -> None:
        """Everything the blueprint's "Boot init" sends, for the supported pages."""
        cfg = self.settings
        await self._send_blueprint_version()

        # Sun position, for the day and night weather pictures
        await self._call(
            "component_text_list",
            {
                "page": "mem",
                "id": "sun_coordinates",
                "txt_list": [str(self.hass.config.latitude), str(self.hass.config.longitude)],
            },
        )

        # API subscriptions
        weather = s.resolve_weather(cfg, sorted(self.hass.states.async_entity_ids("weather")))
        bindings = s.build_bindings(cfg, weather, self._get_attr) + home_button_bindings(cfg)
        push_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        for binding in bindings:
            await self._call("api_subscribe", s.subscribe_payload(binding, push_id, self._get_attr))
        await self._call("api_subscribe_end", {"push_id": push_id, "count": len(bindings)})

        for payload in s.buttons_setup_payloads(cfg, self._friendly_name):
            await self._call("buttons_setup", payload)

        # Home page buttons, relays and hardware buttons; the panel needs these to call itself ready.
        relays = panel_entities(self.hass, self.device_id)
        for action, data in boot_calls(cfg, relays, self._state, self._get_attr):
            await self._call(action, data, DELAY_BOOT_MS)
        self._track_hardware_buttons()

        # Entity pages, the home page entities icon and the QR code.
        for action, data in entity_boot_calls(cfg):
            await self._call(action, data, DELAY_BOOT_MS)
        if qrcode := qrcode_call(self.hass, cfg):
            await self._call(*qrcode, DELAY_BOOT_MS)
        self._track_qrcode()

        # Date and time
        await self._call(
            "component_color", {"page": "mem", "id": "date_color", "color": cfg[CONF_DATE_COLOR]}, DELAY_BOOT_MS
        )
        await self._call(
            "component_color", {"page": "mem", "id": "time_color", "color": cfg[CONF_TIME_COLOR]}, DELAY_BOOT_MS
        )
        await self._call(
            "component_text_list",
            {"page": "mem", "id": "date_format", "txt_list": [cfg[CONF_DATE_FORMAT]]},
            DELAY_BOOT_MS,
        )
        await self._call(
            "component_text_list",
            {"page": "mem", "id": "time_format", "txt_list": [cfg[CONF_TIME_FORMAT]]},
            DELAY_BOOT_MS,
        )
        await self._call(
            "component_text_list",
            {"page": "mem", "id": "units_separator", "txt_list": ["none" if cfg[CONF_COMPACT_UNITS] else "space"]},
            DELAY_BOOT_MS,
        )

        # End of settings: the panel count and this panel's position
        await self._call(
            "component_val",
            {
                "page": "mem",
                "id": "settings_end",
                "val": s.settings_end_value(self.device_id, self._panel_device_ids()),
            },
        )
        self.last_settings_sent = datetime.now(UTC)
        self._record("settings_sent", f"{len(bindings)} subscriptions")
        self._notify()

    async def _send_icon_names(self, data: Mapping[str, Any]) -> None:
        try:
            start, count = int(data.get("start", 0)), int(data.get("count", 0))
        except (TypeError, ValueError):
            return
        block = icon_names_block(start, count)
        if block is None:
            return
        total, names = block
        await self._call("api_subscribe_icon_names", {"start": start, "total": total, "names": names}, 0)

    async def _handle_button_click(self, data: Mapping[str, Any]) -> None:
        if data.get("command") != "short_click":
            return  # Long clicks open the details pages: a later phase.
        page, component = str(data.get("page", "")), str(data.get("component", ""))
        cfg = self.settings
        button = (
            s.find_button(cfg, page, component)
            or hardware_button(cfg, component)
            or s.find_home_button(cfg, page, component)
        )
        if button is None or not s.is_entity(button.get("entity")):
            return
        relays = panel_entities(self.hass, self.device_id)
        if component in ("hw_bt_left", "hw_bt_right") and button["entity"] == relays.get(
            "relay1" if component == "hw_bt_left" else "relay2"
        ):
            return  # the panel switches its own relay (local control)
        entity_id = button["entity"]
        state = self.hass.states.get(entity_id)
        if state is None or state.state == "unavailable":
            return
        action = s.short_click_action(entity_id, state.state, int(state.attributes.get("supported_features", 0) or 0))
        domain, service = action.split(".")
        try:
            await self.hass.services.async_call(domain, service, {"entity_id": entity_id}, blocking=True)
        except HomeAssistantError as err:
            _LOGGER.warning("NSPanel %s: %s on %s failed: %s", self._prefix, action, entity_id, err)
            self._record("action_failed", f"{action} {entity_id}: {err}", error=True)
        else:
            self._record("button", f"{action} {entity_id}")

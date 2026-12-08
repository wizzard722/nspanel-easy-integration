"""The coordinator for a panel with the NSPanel custom firmware (github.com/wizzard722/nspanel-custom-firmware).

It reuses the NSPanel Easy coordinator for everything that does not depend on the firmware (profiles, availability,
health, the button logic) and speaks the custom firmware's own small API for the rest (ADR 0023).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from homeassistant.core import Event, EventStateChangedData, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from . import custom_details as cd
from . import custom_firmware as cf
from . import home_values as hv
from . import settings as s
from . import weather_pages as wp
from .const import DOMAIN
from .coordinator import NSPanelCoordinator
from .entity_pages import UNAVAILABLE, format_value
from .hardware import ON_STATES, icon_char
from .preview import async_get_preview_data, entity_icon, panel_entities
from .utilities import rgb565

_LOGGER = logging.getLogger(__name__)
DETAILS_PAGE = "30"  # page number of the details page in the page event


class CustomPanelCoordinator(NSPanelCoordinator):
    """One panel with the custom firmware."""

    event_type = cf.CUSTOM_EVENT

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._state_unsub: Callable[[], None] | None = None
        self._slots: dict[str, list[tuple[int, int]]] = {}
        self._config_version = 0
        self._icon_rules: Any = {}
        self._rows: dict[str, list[tuple[int, int, Mapping[str, Any]]]] = {}
        self._details: tuple[str, str] | None = None  # entity and own icon of the details page shown
        self._details_unsub: Callable[[], None] | None = None

    async def async_start(self) -> None:
        self._unsubs.append(self.hass.bus.async_listen(cf.CUSTOM_EVENT, self._handle_event, self._event_filter))
        self._unsubs.append(self.profiles.async_add_listener(self._profile_changed))
        self._available = self._panel_online()
        self.health.online_changed(self._available)
        await self.async_mark_settings_stale()

    async def async_stop(self) -> None:
        self._stop_tracking()
        self._stop_details()
        await super().async_stop()

    @callback
    def _check_firmware(self) -> None:
        """The NSPanel Easy release check does not apply to this firmware."""

    @callback
    def _track_hardware_buttons(self) -> None:
        """The custom firmware has no bars for the hardware buttons."""

    def _compatible(self, data: Mapping[str, Any]) -> bool:
        api = str(data.get("api_version") or "")
        ok = api in cf.CUSTOM_API_VERSIONS
        new_state = "compatible" if ok else "api_unsupported"
        if new_state != self.compatibility:
            self.compatibility = new_state
            self._record("compatibility", f"{new_state} (API {api or '?'})", error=not ok)
            self._notify()
        issue_id = f"version_{self.device_id}"
        if ok:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        else:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="custom_api_unsupported",
                translation_placeholders={"panel": self.name, "api": api or "?"},
            )
        return ok

    async def async_mark_settings_stale(self) -> None:
        """A profile changed: send the configuration again, live (no restart of the panel)."""
        if self._resolve_prefix(None) is None:
            return
        async with self._lock:
            await self._send_config()

    async def _handle_event(self, event: Event[dict[str, Any]]) -> None:
        data = event.data
        if self._resolve_prefix(data) is None:
            return
        event_type = data.get("type")
        self.last_event = datetime.now(UTC)
        if data.get("api_version") is not None:
            self.api_version = str(data["api_version"])
        self._record("event", " ".join(str(v) for v in (event_type, data.get("page"), data.get("slot")) if v))
        if not self._compatible(data):
            return
        if event_type in ("boot", "config_request"):
            async with self._lock:
                await self._send_config()
        elif event_type in ("tap", "hw_button"):
            if (click := cf.click_data(data)) is not None:
                await self._handle_button_click(click)
        elif event_type == "page":
            self.current_page = str(data.get("page") or "")
            if self.current_page != DETAILS_PAGE:
                self._stop_details()
        elif event_type == "detail":
            await self._detail_tap(data)
        elif event_type == "notify_closed":
            self._record("notification", f"{data.get('notify_id') or ''} {data.get('reason') or ''}".strip())

    async def _send_config(self) -> None:
        cfg = self.settings
        weather = s.resolve_weather(cfg, sorted(self.hass.states.async_entity_ids("weather")))
        self._config_version += 1
        relays = panel_entities(self.hass, self.device_id, cfg)
        calls = cf.config_calls(
            cfg,
            weather,
            self._state,
            self._get_attr,
            self._friendly_name,
            str(self._config_version),
            relays,
            self._decimals,
            self._room(),
        )
        for action, data in calls[:-1]:  # config_done last, after the pages
            await self._call(action, data, 0)
        self._icon_rules = (await async_get_preview_data(self.hass))["icon_rules"]
        for action, data in cf.entity_page_calls(cfg, self._icon, self._format, self._friendly_name):
            await self._call(action, data, 0)
        await self._send_weather(cfg, weather)
        await self._call(*cf.qrcode_call(cfg, self._qr_value(cfg)), 0)
        await self._call(*calls[-1], 0)
        self._track_states(cfg, weather)
        self.last_settings_sent = datetime.now(UTC)
        self._record("settings_sent", f"{len(calls)} actions")
        self._notify()

    # ----- details page (firmware ADR 0028) -----

    def _language(self) -> str:
        return str(self.settings.get(cf.CONF_LANGUAGE) or "en")

    def _details_view(self, entity: str, own_icon: str) -> tuple[str, int, str, str, list[cd.Button]]:
        state = self.hass.states.get(entity)
        value = state.state if state else "unavailable"
        attributes = state.attributes if state else {}
        t = cf.theme(self.settings)
        on = value in ON_STATES
        color = rgb565(t["accent"] if on else t["text_color"])
        unit = str(self.settings.get("temperature_unit") or "°C")
        return (
            icon_char(self._icon(entity, own_icon)),
            color,
            self._format(entity),
            cd.info(entity.split(".")[0], attributes, self._language(), unit),
            cd.buttons(entity.split(".")[0], value, attributes),
        )

    async def _show_details(self, entity_id: str, back: str, name: str, icon: str) -> None:
        if not self._icon_rules:
            self._icon_rules = (await async_get_preview_data(self.hass))["icon_rules"]
        glyph, color, text, line, items = self._details_view(entity_id, icon)
        title = name or self._friendly_name(entity_id) or entity_id
        for action, data in cd.show_calls(entity_id, title, glyph, color, text, line, items, self._language()):
            await self._call(action, data, 0)
        self._details = (entity_id, icon)
        self._stop_details_tracking()

        @callback
        def _changed(_event: Event[EventStateChangedData]) -> None:
            self.entry.async_create_background_task(self.hass, self._update_details(), "nspanel_custom_details")

        self._details_unsub = async_track_state_change_event(self.hass, [entity_id], _changed)
        self._record("details", f"open {entity_id}")

    async def _update_details(self) -> None:
        if self._details is None:
            return
        entity, own = self._details
        glyph, color, text, line, items = self._details_view(entity, own)
        for action, data in cd.update_calls(entity, glyph, color, text, line, items, self._language()):
            await self._call(action, data, 0)

    async def _detail_tap(self, data: Mapping[str, Any]) -> None:
        entity = str(data.get("key") or "")
        state = self.hass.states.get(entity)
        try:
            index = int(data.get("index", 0))
        except (TypeError, ValueError):
            return
        items = cd.buttons(entity.split(".")[0], state.state, state.attributes) if state else []
        if not 1 <= index <= len(items):
            return
        item = items[index - 1]
        domain, service = item.service.split(".")
        try:
            await self.hass.services.async_call(domain, service, {"entity_id": entity, **item.data}, blocking=True)
        except HomeAssistantError as err:
            self._record("action_failed", f"{item.service} {entity}: {err}", error=True)
            return
        self._record("button", f"{item.service} {entity} (details)")

    @callback
    def _stop_details_tracking(self) -> None:
        if self._details_unsub:
            self._details_unsub()
            self._details_unsub = None

    @callback
    def _stop_details(self) -> None:
        self._stop_details_tracking()
        self._details = None

    def _icon(self, entity: str, own: str) -> str:
        return entity_icon(self.hass.states.get(entity), self._icon_rules, own)

    def _format(self, entity: str) -> str:
        text = format_value(self.hass, self.hass.states.get(entity), bool(self.settings.get("compact_unit_display")))
        return "-" if text == UNAVAILABLE else text

    async def _send_weather(self, cfg: Mapping[str, Any], weather: str) -> None:
        """The 5 days of the weather page, from the weather entity's forecast."""
        _kind, forecast = await wp.async_forecast(self.hass, weather) if weather else (None, [])
        now = dt_util.now()
        days = [wp.day_slots(forecast, index, now) for index in range(cf.CUSTOM_WEATHER_DAYS)]
        state = self.hass.states.get(weather) if weather else None
        if not days[0] and state is not None:
            days[0] = [{"condition": state.state, "temperature": state.attributes.get("temperature")}]
        unit = str((state.attributes.get("temperature_unit") if state else None) or cfg.get("temperature_unit") or "°C")
        for action, data in cf.weather_day_calls(cfg, days, now.weekday(), unit):
            await self._call(action, data, 0)

    def _qr_value(self, cfg: Mapping[str, Any]) -> str:
        entity = cf.qrcode_entity(cfg)
        state = self.hass.states.get(entity) if entity else None
        if state is None or state.state in ("unavailable", "unknown", ""):
            return ""
        return state.state

    def _decimals(self, entity: str) -> int | None:
        value = hv.decimals(self.hass, entity)
        return None if value == 255 else value

    def _room(self) -> str:
        """The panel's area, else its name, for the top bar of home."""
        device = self._device()
        if device is not None and device.area_id and (area := ar.async_get(self.hass).async_get_area(device.area_id)):
            return area.name
        return self.name

    @callback
    def _stop_tracking(self) -> None:
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None

    @callback
    def _track_states(self, cfg: Mapping[str, Any], weather: str) -> None:
        """Keep the slots and the home texts in step with their entities: only what changed is sent."""
        self._stop_tracking()
        self._slots = cf.slot_entities(cfg)
        texts = set(cf.home_text_entities(cfg, weather))
        home = set(cf.home_entities(cfg))
        self._rows = cf.entity_rows(cfg)
        extra = {e for e in (weather, cf.qrcode_entity(cfg)) if e}
        entities = sorted(set(self._slots) | texts | home | set(self._rows) | extra)
        if not entities:
            return

        @callback
        def _changed(event: Event[EventStateChangedData]) -> None:
            entity = event.data["entity_id"]
            self.entry.async_create_background_task(
                self.hass,
                self._send_changed(entity, entity in texts, entity in home, weather),
                "nspanel_custom_state",
            )

        self._state_unsub = async_track_state_change_event(self.hass, entities, _changed)

    async def _send_changed(self, entity: str, home_text: bool, home: bool, weather: str) -> None:
        state = cf.slot_state(entity, self._state)
        for page, slot in self._slots.get(entity, []):
            await self._call("slot_state", {"page": page, "slot": slot, "state": state}, 0)
        if home_text:
            for action, data in cf.home_text_calls(self.settings, weather, self._state, self._get_attr):
                await self._call(action, data, 0)
        cfg = self.settings
        for page, row, item in self._rows.get(entity, []):
            await self._call(
                *cf.entity_row_call(page, row, item, cfg, self._icon, self._format, self._friendly_name), 0
            )
        if entity == weather:
            await self._send_weather(cfg, weather)
        if entity == cf.qrcode_entity(cfg):
            await self._call(*cf.qrcode_call(cfg, self._qr_value(cfg)), 0)
        if home:
            relays = panel_entities(self.hass, self.device_id, self.settings)
            calls = cf.home_calls(self.settings, self._state, self._get_attr, self._decimals, relays)
            for action, data in calls:
                await self._call(action, data, 0)

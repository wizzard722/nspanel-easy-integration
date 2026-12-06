"""Config flow (setup wizard), reconfigure flow and options flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import selector

from .const import (
    BUTTON_PAGES,
    BUTTONS_PER_PAGE,
    CHIP_COUNT,
    CONF_BUTTON_PAGES,
    CONF_CHIPS,
    CONF_COMPACT_UNITS,
    CONF_DATE_FORMAT,
    CONF_DEVICE_ID,
    CONF_HOME_VALUES,
    CONF_INDOOR_TEMP,
    CONF_OUTDOOR_TEMP,
    CONF_OVERRIDES,
    CONF_PROFILE_ID,
    CONF_SHOW_INDOOR,
    CONF_SHOW_OUTDOOR,
    CONF_TIME_FORMAT,
    CONF_WEATHER,
    DEFAULT_SETTINGS,
    DEVICE_MODELS,
    DOMAIN,
    HOME_VALUE_COUNT,
    MIN_ESPHOME_VERSION,
)
from .models import NSPanelConfigEntry
from .profiles import async_get_profile_store
from .settings import merge_settings
from .versions import parse_firmware_version

NEW_PROFILE = "new_profile"
CONF_PROFILE_NAME = "profile_name"
CONF_SCOPE = "scope"
SCOPE_PROFILE = "profile"
SCOPE_PANEL = "panel"

DATE_FORMATS = ["%A, %d.%m", "%A, %d %B", "%a, %d %b", "%A, %d/%m", "%a, %d.%m.%Y"]
TIME_FORMATS = ["%H:%M", "%-I:%M %p"]


def _device_selector() -> selector.DeviceSelector:
    return selector.DeviceSelector(
        selector.DeviceSelectorConfig(
            filter=[selector.DeviceFilterSelectorConfig(integration="esphome", model=model) for model in DEVICE_MODELS]
        )
    )


def _check_device(device: dr.DeviceEntry | None) -> str | None:
    """Test before configure: the device must be an NSPanel Easy with a recent firmware."""
    if device is None or device.model not in DEVICE_MODELS:
        return "not_nspanel"
    firmware = parse_firmware_version(device.sw_version)
    if firmware is None:
        return "firmware_unknown"
    if firmware < MIN_ESPHOME_VERSION:
        return "firmware_outdated"
    return None


class NSPanelEasyConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one panel: pick the device, then a profile."""

    VERSION = 1

    def __init__(self) -> None:
        self._device_id: str | None = None
        self._name: str = ""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: NSPanelConfigEntry) -> NSPanelOptionsFlow:
        return NSPanelOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            device = dr.async_get(self.hass).async_get(user_input[CONF_DEVICE_ID])
            if (error := _check_device(device)) is not None:
                errors["base"] = error
            else:
                assert device is not None
                await self.async_set_unique_id(device.id)
                self._abort_if_unique_id_configured()
                self._device_id = device.id
                self._name = device.name_by_user or device.name or device.id
                return await self.async_step_profile()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_DEVICE_ID): _device_selector()}),
            errors=errors,
        )

    async def async_step_integration_discovery(self, discovery_info: dict[str, Any]) -> ConfigFlowResult:
        await self.async_set_unique_id(discovery_info[CONF_DEVICE_ID])
        self._abort_if_unique_id_configured()
        self._device_id = discovery_info[CONF_DEVICE_ID]
        self._name = discovery_info.get("name") or self._device_id
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            device = dr.async_get(self.hass).async_get(self._device_id or "")
            if (error := _check_device(device)) is not None:
                errors["base"] = error
            else:
                return await self.async_step_profile()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={"name": self._name},
            errors=errors,
        )

    async def async_step_profile(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        store = await async_get_profile_store(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            profile_id = user_input[CONF_PROFILE_ID]
            if profile_id == NEW_PROFILE:
                name = (user_input.get(CONF_PROFILE_NAME) or "").strip()
                if not name:
                    errors[CONF_PROFILE_NAME] = "profile_name_required"
                else:
                    profile_id = await store.async_create(
                        name,
                        {
                            CONF_DATE_FORMAT: user_input.get(CONF_DATE_FORMAT, DEFAULT_SETTINGS[CONF_DATE_FORMAT]),
                            CONF_TIME_FORMAT: user_input.get(CONF_TIME_FORMAT, DEFAULT_SETTINGS[CONF_TIME_FORMAT]),
                        },
                    )
            if not errors:
                return self.async_create_entry(
                    title=self._name,
                    data={CONF_DEVICE_ID: self._device_id, CONF_PROFILE_ID: profile_id},
                    options={CONF_OVERRIDES: {}},
                )
        return self.async_show_form(step_id="profile", data_schema=_profile_schema(store.profiles), errors=errors)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        store = await async_get_profile_store(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            profile_id = user_input[CONF_PROFILE_ID]
            if profile_id == NEW_PROFILE:
                name = (user_input.get(CONF_PROFILE_NAME) or "").strip()
                if not name:
                    errors[CONF_PROFILE_NAME] = "profile_name_required"
                else:
                    profile_id = await store.async_create(name)
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_PROFILE_ID: profile_id})
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _profile_schema(store.profiles, with_formats=False),
                {CONF_PROFILE_ID: entry.data.get(CONF_PROFILE_ID)},
            ),
            errors=errors,
        )


def _profile_schema(profiles: dict[str, dict[str, Any]], with_formats: bool = True) -> vol.Schema:
    options = [selector.SelectOptionDict(value=pid, label=p["name"]) for pid, p in profiles.items()]
    options.append(selector.SelectOptionDict(value=NEW_PROFILE, label="+"))
    default = next(iter(profiles), NEW_PROFILE)
    schema: dict[Any, Any] = {
        vol.Required(CONF_PROFILE_ID, default=default): selector.SelectSelector(
            selector.SelectSelectorConfig(options=options, translation_key="profile_choice")
        ),
        vol.Optional(CONF_PROFILE_NAME): selector.TextSelector(),
    }
    if with_formats:
        schema[vol.Optional(CONF_DATE_FORMAT, default=DEFAULT_SETTINGS[CONF_DATE_FORMAT])] = _format_selector(
            DATE_FORMATS
        )
        schema[vol.Optional(CONF_TIME_FORMAT, default=DEFAULT_SETTINGS[CONF_TIME_FORMAT])] = _format_selector(
            TIME_FORMATS
        )
    return vol.Schema(schema)


def _format_selector(values: list[str]) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(options=values, custom_value=True, mode=selector.SelectSelectorMode.DROPDOWN)
    )


def _entities(domains: list[str] | None = None, multiple: bool = False) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domains or [], multiple=multiple))


SCOPE_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(options=[SCOPE_PROFILE, SCOPE_PANEL], translation_key="scope")
)


class NSPanelOptionsFlow(OptionsFlowWithReload):
    """Edit a panel's settings, for its profile or for this panel only."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=["datetime", "home", "chips", *[f"buttons_{i}" for i in range(1, len(BUTTON_PAGES) + 1)]],
        )

    # --- helpers ---

    async def _current(self) -> dict[str, Any]:
        store = await async_get_profile_store(self.hass)
        return merge_settings(
            store.get_settings(self.config_entry.data.get(CONF_PROFILE_ID)),
            self.config_entry.options.get(CONF_OVERRIDES, {}),
        )

    async def _save(self, scope: str, changes: dict[str, Any]) -> ConfigFlowResult:
        overrides = dict(self.config_entry.options.get(CONF_OVERRIDES, {}))
        profile_id = self.config_entry.data.get(CONF_PROFILE_ID)
        store = await async_get_profile_store(self.hass)
        if scope == SCOPE_PROFILE and profile_id in store.profiles:
            for key in changes:
                overrides.pop(key, None)
            await store.async_update_settings(profile_id, changes)
        else:
            overrides.update(changes)
        return self.async_create_entry(data={**self.config_entry.options, CONF_OVERRIDES: overrides})

    def _scope_default(self, keys: list[str]) -> str:
        overrides = self.config_entry.options.get(CONF_OVERRIDES, {})
        return SCOPE_PANEL if any(key in overrides for key in keys) else SCOPE_PROFILE

    # --- steps ---

    async def async_step_datetime(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        keys = [CONF_DATE_FORMAT, CONF_TIME_FORMAT, CONF_COMPACT_UNITS]
        if user_input is not None:
            scope = user_input.pop(CONF_SCOPE)
            return await self._save(scope, {key: user_input[key] for key in keys})
        cur = await self._current()
        schema = vol.Schema(
            {
                vol.Required(CONF_DATE_FORMAT, default=cur[CONF_DATE_FORMAT]): _format_selector(DATE_FORMATS),
                vol.Required(CONF_TIME_FORMAT, default=cur[CONF_TIME_FORMAT]): _format_selector(TIME_FORMATS),
                vol.Required(CONF_COMPACT_UNITS, default=cur[CONF_COMPACT_UNITS]): selector.BooleanSelector(),
                vol.Required(CONF_SCOPE, default=self._scope_default(keys)): SCOPE_SELECTOR,
            }
        )
        return self.async_show_form(step_id="datetime", data_schema=schema)

    async def async_step_home(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        keys = [
            CONF_WEATHER,
            CONF_OUTDOOR_TEMP,
            CONF_INDOOR_TEMP,
            CONF_SHOW_OUTDOOR,
            CONF_SHOW_INDOOR,
            CONF_HOME_VALUES,
        ]
        errors: dict[str, str] = {}
        if user_input is not None:
            values = user_input.get(CONF_HOME_VALUES, [])
            if len(values) > HOME_VALUE_COUNT:
                errors[CONF_HOME_VALUES] = "too_many_values"
            else:
                scope = user_input.pop(CONF_SCOPE)
                changes = {key: user_input.get(key, "") for key in keys if key != CONF_HOME_VALUES}
                changes[CONF_HOME_VALUES] = [{"entity": entity} for entity in values]
                return await self._save(scope, changes)
        cur = await self._current()
        schema = vol.Schema(
            {
                vol.Optional(CONF_WEATHER): _entities(["weather"]),
                vol.Optional(CONF_OUTDOOR_TEMP): _entities(["sensor", "weather"]),
                vol.Optional(CONF_INDOOR_TEMP): _entities(["sensor", "climate"]),
                vol.Required(CONF_SHOW_OUTDOOR, default=cur[CONF_SHOW_OUTDOOR]): selector.BooleanSelector(),
                vol.Required(CONF_SHOW_INDOOR, default=cur[CONF_SHOW_INDOOR]): selector.BooleanSelector(),
                vol.Optional(CONF_HOME_VALUES): _entities(multiple=True),
                vol.Required(CONF_SCOPE, default=self._scope_default(keys)): SCOPE_SELECTOR,
            }
        )
        suggested = {
            CONF_WEATHER: cur[CONF_WEATHER] or None,
            CONF_OUTDOOR_TEMP: cur[CONF_OUTDOOR_TEMP] or None,
            CONF_INDOOR_TEMP: cur[CONF_INDOOR_TEMP] or None,
            CONF_HOME_VALUES: [v["entity"] for v in cur[CONF_HOME_VALUES] if v.get("entity")],
        }
        return self.async_show_form(
            step_id="home", data_schema=self.add_suggested_values_to_schema(schema, suggested), errors=errors
        )

    async def async_step_chips(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            chips = user_input.get(CONF_CHIPS, [])
            if len(chips) > CHIP_COUNT:
                errors[CONF_CHIPS] = "too_many_chips"
            else:
                return await self._save(user_input[CONF_SCOPE], {CONF_CHIPS: [{"entity": e} for e in chips]})
        cur = await self._current()
        schema = vol.Schema(
            {
                vol.Optional(CONF_CHIPS): _entities(multiple=True),
                vol.Required(CONF_SCOPE, default=self._scope_default([CONF_CHIPS])): SCOPE_SELECTOR,
            }
        )
        suggested = {CONF_CHIPS: [c["entity"] for c in cur[CONF_CHIPS] if c.get("entity")]}
        return self.async_show_form(
            step_id="chips", data_schema=self.add_suggested_values_to_schema(schema, suggested), errors=errors
        )

    async def _button_page(self, number: int, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        cur = await self._current()
        pages: list[dict[str, Any]] = [dict(p) for p in cur[CONF_BUTTON_PAGES]]
        while len(pages) < number:
            pages.append({"label": "", "buttons": []})
        page = pages[number - 1]
        if user_input is not None:
            entities = user_input.get("buttons", [])
            if len(entities) > BUTTONS_PER_PAGE:
                errors["buttons"] = "too_many_buttons"
            else:
                old = {b.get("entity"): b for b in page.get("buttons", [])}
                pages[number - 1] = {
                    "label": user_input.get("label", ""),
                    "buttons": [old.get(e, {"entity": e}) for e in entities],
                }
                return await self._save(user_input[CONF_SCOPE], {CONF_BUTTON_PAGES: pages})
        schema = vol.Schema(
            {
                vol.Optional("label"): selector.TextSelector(),
                vol.Optional("buttons"): _entities(multiple=True),
                vol.Required(CONF_SCOPE, default=self._scope_default([CONF_BUTTON_PAGES])): SCOPE_SELECTOR,
            }
        )
        suggested = {
            "label": page.get("label", ""),
            "buttons": [b["entity"] for b in page.get("buttons", []) if b.get("entity")],
        }
        return self.async_show_form(
            step_id=f"buttons_{number}",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
            description_placeholders={"page": str(number)},
        )

    async def async_step_buttons_1(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._button_page(1, user_input)

    async def async_step_buttons_2(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._button_page(2, user_input)

    async def async_step_buttons_3(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._button_page(3, user_input)

    async def async_step_buttons_4(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._button_page(4, user_input)

"""Config flow (setup wizard), reconfigure flow and options flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import selector

from . import templates
from .const import (
    CONF_DATE_FORMAT,
    CONF_DEVICE_ID,
    CONF_OVERRIDES,
    CONF_PROFILE_ID,
    CONF_TIME_FORMAT,
    CUSTOM_MODEL,
    DEFAULT_SETTINGS,
    DEVICE_MODELS,
    DOMAIN,
    MIN_ESPHOME_VERSION,
    PANEL_URL_PATH,
)
from .models import NSPanelConfigEntry
from .profiles import async_get_profile_store
from .versions import parse_firmware_version

NEW_PROFILE = "new_profile"
CONF_PROFILE_NAME = "profile_name"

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
    if device.model == CUSTOM_MODEL:
        return None  # the custom firmware is checked by its API version once it talks (ADR 0023)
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
                    # In a room without a profile, the new profile is made for that room (ADR 0031).
                    area_id = self._area_id()
                    room_type = templates.suggest(self.hass, area_id) if area_id else None
                    settings = templates.build(self.hass, room_type, area_id) if room_type else {}
                    settings[CONF_DATE_FORMAT] = user_input.get(CONF_DATE_FORMAT, DEFAULT_SETTINGS[CONF_DATE_FORMAT])
                    settings[CONF_TIME_FORMAT] = user_input.get(CONF_TIME_FORMAT, DEFAULT_SETTINGS[CONF_TIME_FORMAT])
                    profile_id = await store.async_create(name, settings)
                    if area_id and store.for_area(area_id) is None:
                        await store.async_set_areas(profile_id, [area_id])
            if not errors:
                return self.async_create_entry(
                    title=self._name,
                    data={CONF_DEVICE_ID: self._device_id, CONF_PROFILE_ID: profile_id},
                    options={CONF_OVERRIDES: {}},
                )
        return self.async_show_form(
            step_id="profile",
            data_schema=self.add_suggested_values_to_schema(
                # The room's profile when the panel's room has one (ADR 0031)
                _profile_schema(store.profiles, default=store.for_area(self._area_id()) or NEW_PROFILE),
                {CONF_PROFILE_NAME: self._name},
            ),
            errors=errors,
        )

    def _area_id(self) -> str | None:
        device = dr.async_get(self.hass).async_get(self._device_id or "")
        return device.area_id if device else None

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
                {CONF_PROFILE_ID: entry.data.get(CONF_PROFILE_ID), CONF_PROFILE_NAME: entry.title},
            ),
            errors=errors,
        )


def _profile_schema(
    profiles: dict[str, dict[str, Any]], with_formats: bool = True, default: str | None = None
) -> vol.Schema:
    options = [selector.SelectOptionDict(value=pid, label=p["name"]) for pid, p in profiles.items()]
    options.append(selector.SelectOptionDict(value=NEW_PROFILE, label="+"))
    default = default or next(iter(profiles), NEW_PROFILE)
    schema: dict[Any, Any] = {
        vol.Required(CONF_PROFILE_ID, default=default): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=options, translation_key="profile_choice", mode=selector.SelectSelectorMode.LIST
            )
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


class NSPanelOptionsFlow(OptionsFlow):
    """Renames the panel's profile; everything else is edited on the NSPanels page."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        store = await async_get_profile_store(self.hass)
        profile_id: str = self.config_entry.data.get(CONF_PROFILE_ID) or ""
        has_profile = profile_id in store.profiles
        errors: dict[str, str] = {}
        if user_input is not None:
            name = (user_input.get(CONF_PROFILE_NAME) or "").strip()
            if has_profile and not name:
                errors[CONF_PROFILE_NAME] = "profile_name_required"
            else:
                if has_profile and name != store.name(profile_id):
                    await store.async_rename(profile_id, name[:64])
                return self.async_create_entry(data=dict(self.config_entry.options))
        schema = vol.Schema({})
        if has_profile:
            schema = self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_PROFILE_NAME): selector.TextSelector()}),
                {CONF_PROFILE_NAME: store.name(profile_id)},
            )
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            description_placeholders={"url": f"/{PANEL_URL_PATH}"},
            errors=errors,
        )

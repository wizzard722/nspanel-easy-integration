"""Backups: the integration's own backup (JSON), and going back to blueprint automations (YAML).

The JSON backup holds the profiles and, per panel (by device), its profile and own settings; restoring it
puts them back. The blueprint export writes one NSPanel Easy blueprint automation per panel, so a panel can
always return to the blueprint (ADR 0021).
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from . import blueprint_export as bx
from .blueprint_import import BLUEPRINT_MARK
from .const import CONF_DEVICE_ID, CONF_INDOOR_TEMP, CONF_OVERRIDES, CONF_PROFILE_ID, DOMAIN
from .models import NSPanelConfigEntry
from .preview import panel_entities
from .profiles import async_get_profile_store
from .schema import SETTINGS_SCHEMA
from .settings import merge_settings

BACKUP_FORMAT = "nspanel_easy_backup"
BACKUP_VERSION = 1

BACKUP_SCHEMA = vol.Schema(
    {
        vol.Required("format"): BACKUP_FORMAT,
        vol.Required("version"): vol.All(int, vol.Range(min=1, max=BACKUP_VERSION)),
        vol.Required("profiles"): {
            str: vol.Schema(
                {vol.Required("name"): vol.All(str, vol.Length(min=1, max=64)), vol.Optional("settings"): dict},
                extra=vol.ALLOW_EXTRA,
            )
        },
        vol.Optional("panels", default=list): [
            vol.Schema(
                {
                    vol.Required("device_id"): str,
                    vol.Optional("profile_id"): vol.Any(None, str),
                    vol.Optional("overrides"): dict,
                },
                extra=vol.ALLOW_EXTRA,
            )
        ],
    },
    extra=vol.ALLOW_EXTRA,
)


def _entries(hass: HomeAssistant) -> list[NSPanelConfigEntry]:
    return hass.config_entries.async_entries(DOMAIN)


def _panel_name(hass: HomeAssistant, entry: NSPanelConfigEntry) -> str:
    device = dr.async_get(hass).async_get(entry.data[CONF_DEVICE_ID])
    return (device.name_by_user or device.name or entry.title) if device else entry.title


async def async_backup(hass: HomeAssistant, version: str) -> dict[str, Any]:
    """Everything the integration keeps about profiles and panels."""
    store = await async_get_profile_store(hass)
    return {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "integration_version": version,
        "created": dt_util.utcnow().isoformat(),
        "profiles": store.profiles,
        "panels": [
            {
                "device_id": entry.data[CONF_DEVICE_ID],
                "name": _panel_name(hass, entry),
                "profile_id": entry.data.get(CONF_PROFILE_ID),
                "overrides": entry.options.get(CONF_OVERRIDES, {}),
            }
            for entry in _entries(hass)
        ],
    }


async def async_restore(hass: HomeAssistant, data: dict[str, Any], replace: bool) -> dict[str, Any]:
    """Put a backup back. Raises vol.Invalid when it isn't a valid backup.

    Profiles are added or overwritten by id (`replace`: profiles not in the backup are removed, unless a panel
    still uses one). Panels in the backup that are set up here get their profile and own settings back.
    """
    backup = BACKUP_SCHEMA(data)
    for profile in backup["profiles"].values():
        profile["settings"] = SETTINGS_SCHEMA(profile.get("settings") or {})
    for panel in backup["panels"]:
        panel["overrides"] = SETTINGS_SCHEMA(panel.get("overrides") or {})
    store = await async_get_profile_store(hass)
    profiles = dict(backup["profiles"])
    by_device = {panel["device_id"]: panel for panel in backup["panels"]}
    entries = _entries(hass)
    if replace:  # keep profiles that panels not in the backup still use
        for entry in entries:
            used = entry.data.get(CONF_PROFILE_ID)
            if entry.data[CONF_DEVICE_ID] not in by_device and used in store.profiles and used not in profiles:
                profiles[used] = store.profiles[used]
    await store.async_restore(profiles, replace)
    restored = []
    for entry in entries:
        panel = by_device.get(entry.data[CONF_DEVICE_ID])
        if panel is None:
            continue
        profile_id = panel.get("profile_id") if panel.get("profile_id") in store.profiles else None
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_PROFILE_ID: profile_id or entry.data.get(CONF_PROFILE_ID)},
            options={**entry.options, CONF_OVERRIDES: panel["overrides"]},
        )
        restored.append(entry.entry_id)
    return {"profiles": len(backup["profiles"]), "panels": restored}


def _find_blueprint_path(config_dir: str) -> str:
    """The path of the NSPanel Easy blueprint as automations refer to it (relative to blueprints/automation)."""
    root = Path(config_dir) / "blueprints" / "automation"
    if root.is_dir():
        for path in sorted(root.rglob("*.yaml")):
            if BLUEPRINT_MARK in path.name.lower():
                return path.relative_to(root).as_posix()
    return bx.DEFAULT_BLUEPRINT_PATH


async def async_blueprint_export(hass: HomeAssistant, entry_ids: Iterable[str] | None) -> dict[str, Any]:
    """Blueprint automations for the panels (all when entry_ids is None), as YAML for automations.yaml."""
    store = await async_get_profile_store(hass)
    path = await hass.async_add_executor_job(_find_blueprint_path, hass.config.config_dir)
    wanted = set(entry_ids) if entry_ids is not None else None
    automations = []
    for entry in _entries(hass):
        if wanted is not None and entry.entry_id not in wanted:
            continue
        device_id: str = entry.data[CONF_DEVICE_ID]
        profile_id = entry.data.get(CONF_PROFILE_ID)
        settings = merge_settings(store.get_settings(profile_id), entry.options.get(CONF_OVERRIDES, {}))
        if not settings.get(CONF_INDOOR_TEMP):  # the panel's own sensor: the blueprint names it
            settings[CONF_INDOOR_TEMP] = panel_entities(hass, device_id, settings).get("temperature", "")
        # The automation the profile was taken over from: its id, name and the inputs we don't handle.
        imported: dict[str, Any] = ((store.profiles.get(profile_id or "") or {}).get("blueprint") or {}).get(
            "automations"
        ) or {}
        automation_id: str = f"nspanel_easy_{device_id}"
        source: dict[str, Any] = {}
        for aid, auto in imported.items():
            if isinstance(auto, dict) and (auto.get("inputs") or {}).get("nspanel_name") == device_id:
                automation_id, source = str(aid), auto
                break
        automations.append(
            bx.automation(
                automation_id=automation_id,
                alias=source.get("name") or f"NSPanel Easy - {_panel_name(hass, entry)}",
                device_id=device_id,
                settings=settings,
                kept=source.get("inputs"),
                path=path,
            )
        )
    return {"yaml": bx.dump(automations) if automations else "", "count": len(automations), "path": path}

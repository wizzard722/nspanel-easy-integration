"""The ESPHome configuration of a panel, read through the ESPHome dashboard (the ESPHome add-on).

Home Assistant's ESPHome integration already knows the dashboard of the ESPHome add-on (it uses it for firmware
updates). Through that connection the integration finds the panel's YAML file, reads which NSPanel Easy add-ons
the file includes, the substitutions and the versions. Secrets never leave Home Assistant: only known, harmless
substitutions are passed on, and the raw YAML stays on the server.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from typing import Any, Protocol

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

ADDON_PREFIX = "nspanel_esphome_addon_"
# The add-ons a panel's YAML can include, in the order of the upstream documentation.
ADDONS = (
    "upload_tft",
    "climate_heat",
    "climate_cool",
    "climate_dual",
    "climate_pid_single",
    "climate_pid_dual",
    "climate_backup",
    "cover",
    "display_light",
    "bluetooth_proxy",
    "espectre",
)
# Substitutions that are safe to show (no passwords, keys or SSIDs).
SHOWN_SUBSTITUTIONS = (
    "device_name",
    "friendly_name",
    "language",
    "nextion_update_url",
    "upload_tft_automatically",
    "boot_sound",
    "heater_relay",
    "cooler_relay",
    "backup_heater_relay",
    "backup_cooler_relay",
    "climate_backup_delay",
    "temp_min",
    "temp_max",
    "temp_units",
    "min_off_time",
    "min_run_time",
    "min_idle_time",
    "cover_device_class",
    "interlock_wait_time",
)
_FILE = re.compile(r"^(?P<indent>\s*)(?P<comment>#\s*)?-\s*(?P<path>\S*?" + ADDON_PREFIX + r"(?P<addon>[a-z_]+)\.yaml)")
_REF = re.compile(r"^\s*ref:\s*[\"']?(?P<ref>[^\s\"'#]+)", re.M)
_URL = re.compile(r"^\s*url:\s*[\"']?(?P<url>\S*NSPanel-Easy\S*?)[\"']?\s*$", re.M | re.I)
_SUB = re.compile(r"^  (?P<key>[a-z_]+):\s*(?P<value>[^#\n]*?)\s*(?:#.*)?$")


class DashboardApi(Protocol):
    """What the integration uses of esphome_dashboard_api.ESPHomeDashboardAPI."""

    url: str

    async def get_devices(self) -> Any: ...

    async def get_config(self, configuration: str) -> Any: ...


def dashboard_api(hass: HomeAssistant) -> DashboardApi | None:
    """The dashboard of the ESPHome add-on, as Home Assistant's ESPHome integration knows it."""
    try:
        from homeassistant.components.esphome.dashboard import async_get_dashboard
    except ImportError:  # pragma: no cover - the ESPHome integration is part of Home Assistant
        return None
    dashboard = async_get_dashboard(hass)
    return dashboard.api if dashboard is not None else None


def _normal(name: str) -> str:
    return name.strip().lower().replace("-", "_")


def node_names(hass: HomeAssistant, device_id: str, prefix: str | None) -> set[str]:
    """The ESPHome node names the panel may have: from its ESPHome config entry, else the action prefix."""
    names = {_normal(prefix)} if prefix else set()
    if device := dr.async_get(hass).async_get(device_id):
        for entry_id in device.config_entries:
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is not None and entry.domain == "esphome" and (name := entry.data.get("device_name")):
                names.add(_normal(str(name)))
    return names


def find_device(devices: Mapping[str, Any], names: set[str]) -> dict[str, Any] | None:
    """The dashboard's configured device of the panel."""
    for device in devices.get("configured") or []:
        if _normal(str(device.get("name") or "")) in names:
            return dict(device)
    return None


def addons(yaml_text: str) -> dict[str, bool]:
    """Which add-ons the YAML includes (a commented-out line counts as off)."""
    found = dict.fromkeys(ADDONS, False)
    for line in yaml_text.splitlines():
        if (match := _FILE.match(line)) and match["addon"] in found:
            found[match["addon"]] = found[match["addon"]] or not match["comment"]
    return found


def substitutions(yaml_text: str) -> dict[str, str]:
    """The harmless substitutions written in the YAML (top-level substitutions block)."""
    result: dict[str, str] = {}
    inside = False
    for line in yaml_text.splitlines():
        if re.match(r"^substitutions:\s*(#.*)?$", line):
            inside = True
            continue
        if inside and line and not line.startswith((" ", "#")):
            break
        if inside and (match := _SUB.match(line)) and match["key"] in SHOWN_SUBSTITUTIONS:
            value = match["value"].strip().strip("\"'")
            if not value.startswith("!"):
                result[match["key"]] = value
    return result


def package(yaml_text: str) -> dict[str, str | None]:
    """Where the NSPanel Easy package comes from: the remote repository and its ref, or local files."""
    url = _URL.search(yaml_text)
    ref = _REF.search(yaml_text)
    return {"source": "remote" if url else "local", "ref": ref["ref"] if url and ref else None}


def framework(config: Mapping[str, Any] | None) -> str | None:
    """The framework of the build (esp-idf or arduino), from the validated configuration."""
    esp32 = (config or {}).get("esp32")
    fw = esp32.get("framework") if isinstance(esp32, Mapping) else None
    kind = fw.get("type") if isinstance(fw, Mapping) else None
    return str(kind) if kind else None


class DashboardError(Exception):
    """The dashboard refused a command."""


async def async_command(api: DashboardApi, command: str, args: Mapping[str, Any], timeout: float = 30) -> Any:
    """One command over the Device Builder's websocket API (/ws), the dashboard of current ESPHome add-ons."""
    session = getattr(api, "session", None)
    if session is None:
        raise DashboardError("no session")
    async with asyncio.timeout(timeout), session.ws_connect(f"{api.url}/ws") as ws:
        await ws.receive_json()  # server info
        await ws.send_json({"command": command, "message_id": "1", "args": dict(args)})
        while True:
            msg = await ws.receive_json()
            if msg.get("message_id") != "1" or "event" in msg:
                continue
            if "error_code" in msg:
                raise DashboardError(f"{msg['error_code']}: {msg.get('details', '')}")
            return msg.get("result")


async def async_read_yaml(api: DashboardApi, configuration: str) -> str | None:
    """The raw YAML of a configuration: the Device Builder's devices/get_config, else the old /edit endpoint."""
    try:
        text = await async_command(api, "devices/get_config", {"configuration": configuration})
        if isinstance(text, str):
            return text
    except Exception:  # an older dashboard has no /ws; try its editor endpoint
        pass
    session = getattr(api, "session", None)
    if session is None:
        return None
    async with session.get(f"{api.url}/edit", params={"configuration": configuration}) as resp:
        if resp.status != 200:
            return None
        legacy: str = await resp.text()
        return legacy


async def async_panel_config(hass: HomeAssistant, device_id: str, prefix: str | None) -> dict[str, Any]:
    """Everything the NSPanels page shows of the panel's ESPHome configuration."""
    if (api := dashboard_api(hass)) is None:
        return {"status": "no_dashboard"}
    try:
        devices = await api.get_devices()
    except Exception:  # the dashboard is another process; any failure means unreachable
        return {"status": "unreachable"}
    if (device := find_device(devices, node_names(hass, device_id, prefix))) is None:
        return {"status": "not_found"}
    configuration = str(device.get("configuration") or "")
    result: dict[str, Any] = {
        "status": "ok",
        "configuration": configuration,
        "name": device.get("name"),
        "address": device.get("address"),
        "dashboard_version": device.get("current_version") or None,
        "deployed_version": device.get("deployed_version") or None,
        "update_available": bool(
            device.get("current_version")
            and device.get("deployed_version")
            and device["current_version"] != device["deployed_version"]
        ),
        "platform": device.get("target_platform"),
        "addons": dict.fromkeys(ADDONS, False),
        "substitutions": {},
        "package": {"source": None, "ref": None},
        "framework": None,
    }
    try:
        text = await async_read_yaml(api, configuration)
    except Exception:
        text = None
    if text is not None:
        result["addons"] = addons(text)
        result["substitutions"] = substitutions(text)
        result["package"] = package(text)
    try:
        result["framework"] = framework(await api.get_config(configuration))
    except Exception:  # validation can fail on a broken YAML; the rest is still useful
        result["framework"] = None
    return result

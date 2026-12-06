"""Version checks against the NSPanel Easy firmware."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .const import API_VERSION, MIN_ESPHOME_VERSION

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_API_RE = re.compile(r"^(\d+)\.(\d+)$")


def parse_firmware_version(sw_version: str | None) -> tuple[int, int, int] | None:
    """Parse the device registry sw_version, e.g. "2026.12.0 (ESPHome 2026.11.0)"."""
    if not sw_version:
        return None
    match = _VERSION_RE.match(str(sw_version).strip().split(" ")[0])
    if not match:
        return None
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def parse_api_version(value: object) -> tuple[int, int] | None:
    """Parse the api_version that the panel sends with its events, e.g. "4.0"."""
    if value is None:
        return None
    match = _API_RE.match(str(value).strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


@dataclass(frozen=True)
class Compatibility:
    """Result of a compatibility check."""

    ok: bool
    reason: str | None = None  # firmware_unknown, firmware_outdated, integration_outdated


def check(firmware: tuple[int, int, int] | None, api: tuple[int, int] | None) -> Compatibility:
    """Check firmware and API version, like the blueprint's version gate."""
    if api is not None and api[0] > API_VERSION[0]:
        return Compatibility(False, "integration_outdated")
    if firmware is None:
        return Compatibility(False, "firmware_unknown")
    if firmware < MIN_ESPHOME_VERSION:
        return Compatibility(False, "firmware_outdated")
    if api is not None and api < API_VERSION:
        return Compatibility(False, "firmware_outdated")
    return Compatibility(True)

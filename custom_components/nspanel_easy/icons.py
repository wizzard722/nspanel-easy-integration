"""Icon names of the NSPanel Easy icon font.

The panel's font holds a subset of Material Design Icons. An icon's
codepoint on the panel is U+E000 + its position in this list.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_DATA = Path(__file__).parent / "data" / "icon_names.txt"
SPECIAL_ICONS = ("blank", "void", "unknown", "unavailable")


@lru_cache(maxsize=1)
def icon_names() -> tuple[str, ...]:
    """Return all icon names in codepoint order."""
    return tuple(_DATA.read_text(encoding="utf-8").strip().split(","))


@lru_cache(maxsize=1)
def _known() -> frozenset[str]:
    return frozenset(icon_names()) | frozenset(SPECIAL_ICONS)


def is_known_icon(icon: str | None) -> bool:
    """Return True for an ``mdi:`` icon that the panel's font holds."""
    if not isinstance(icon, str) or not icon.startswith("mdi:"):
        return False
    return icon[4:] in _known()


def icon_names_block(start: int, count: int) -> tuple[int, str] | None:
    """Return (total, names) for a block the panel asked for, or None if invalid."""
    names = icon_names()
    total = len(names)
    if not (0 <= start < total and 0 < count <= 1000):
        return None
    return total, ",".join(names[start : start + count])

"""Build custom_components/nspanel_easy/data/preview.json from an NSPanel Easy checkout.

The live preview on the NSPanels page draws the panel screen from these data:
the screen layout of the TFT (hmi/src/nspanel_landscape/pages/*.page.toml) and the
icon rules of the firmware (components/nspanel_easy/icon_rules.h).

Usage: python scripts/build_preview_data.py <path to NSPanel-Easy> <release tag>
Run it again for every NSPanel Easy release that the integration follows (ADR 0005).
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

PAGES = ["home", "buttonpage01", "buttonpage02", "buttonpage03", "buttonpage04"]
VISIBLE = {"text", "button", "picture", "dual-state-button", "number", "xfloat"}
# Pixel height per Nextion font, from hmi/dev/fonts ("<n>. Sarasa <size> ...").
FONT_SIZES = {
    "font-00": 16,
    "font-01": 18,
    "font-02": 22,
    "font-03": 26,
    "font-04": 36,
    "font-05": 48,
    "font-06": 72,
    "SarasaGothicSC-Regular": 24,
    "font-08": 32,
    "font-09": 16,
    "font-10": 48,
    "font-11": 112,
    "font-12": 188,
}
KEYS = ("x", "y", "w", "h", "pco", "bco", "xcen", "ycen", "txt")


def _icon_name(constant: str) -> str:
    """Icons::MDI_WINDOW_SHUTTER -> mdi:window-shutter."""
    return "mdi:" + constant.removeprefix("MDI_").lower().replace("_", "-")


def build(root: Path, release: str) -> dict[str, object]:
    pages: dict[str, object] = {}
    for name in PAGES:
        data = tomllib.loads((root / f"hmi/src/nspanel_landscape/pages/{name}.page.toml").read_text())
        components = []
        for comp in data.get("component", []):
            if comp.get("type") not in VISIBLE or "x" not in comp:
                continue
            item = {"name": comp["name"], "type": comp["type"]}
            item.update({key: comp[key] for key in KEYS if key in comp})
            if "font" in comp:
                item["size"] = FONT_SIZES.get(comp["font"], 24)
            components.append(item)
        pages[name] = {"bco": data["page"].get("bco", "#000000"), "components": components}

    rules_src = (root / "components/nspanel_easy/icon_rules.h").read_text()
    rules = {key: _icon_name(const) for key, const in re.findall(r'\{"([^"]+)",\s*Icons::(\w+)\}', rules_src)}
    return {"release": release, "width": 480, "height": 320, "pages": pages, "icon_rules": rules}


def main() -> None:
    root, release = Path(sys.argv[1]), sys.argv[2]
    out = Path(__file__).resolve().parent.parent / "custom_components/nspanel_easy/data/preview.json"
    out.write_text(json.dumps(build(root, release), indent=1, sort_keys=True) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

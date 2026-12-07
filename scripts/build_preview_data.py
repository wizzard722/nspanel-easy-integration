"""Build custom_components/nspanel_easy/data/preview.json from an NSPanel Easy checkout.

The live preview on the NSPanels page draws the panel screen from these data:
the screen layout of the TFT (hmi/src/nspanel_landscape/pages/*.page.toml), the
icon rules of the firmware (components/nspanel_easy/icon_rules.h) and the weather
pictures of the dark theme (components/nspanel_easy/weather.h), which are copied to
custom_components/nspanel_easy/frontend/weather/.

Usage: python scripts/build_preview_data.py <path to NSPanel-Easy> <release tag>
Run it again for every NSPanel Easy release that the integration follows (ADR 0005).
"""

from __future__ import annotations

import json
import re
import shutil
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
    return {
        "release": release,
        "width": 480,
        "height": 320,
        "pages": pages,
        "icon_rules": rules,
        "weather_pictures": weather_pictures(root),
    }


def weather_pictures(root: Path) -> dict[str, list[int]]:
    """Condition -> [picture with the sun up, with the sun down], legacy device, dark theme (as the firmware)."""
    src = (root / "components/nspanel_easy/weather.h").read_text()
    result: dict[str, list[int]] = {}
    for key, pics in re.findall(r"\{(nullptr|\"\w+\"), \{(WPV2?\([^}]*?\)(?:, WPV2?\([^)]*\)){3})\}\}", src):
        variants = re.findall(r"WPV2?\(([^)]*)\)", pics)
        numbers = [int(n) for n in variants[1].split(",")]  # legacy_dark
        result[key.strip('"') if key != "nullptr" else ""] = numbers if len(numbers) == 2 else numbers * 2
    return result


def copy_weather_pictures(root: Path, pictures: dict[str, list[int]], out: Path) -> None:
    out.mkdir(exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    for number in sorted({n for pair in pictures.values() for n in pair}):
        name = f"picture-{number:04d}.png"
        shutil.copyfile(root / "hmi/src/nspanel_landscape/pictures" / name, out / name)


def main() -> None:
    root, release = Path(sys.argv[1]), sys.argv[2]
    out = Path(__file__).resolve().parent.parent / "custom_components/nspanel_easy/data/preview.json"
    data = build(root, release)
    out.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    copy_weather_pictures(root, data["weather_pictures"], out.parent.parent / "frontend" / "weather")  # type: ignore[arg-type]
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

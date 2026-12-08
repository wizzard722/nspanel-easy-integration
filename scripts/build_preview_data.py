"""Build custom_components/nspanel_easy/data/preview.json from an NSPanel Easy checkout.

The live preview on the NSPanels page draws the panel screen from these data:
the screen layout of the TFT (hmi/src/nspanel_landscape/pages/*.page.toml), the
icon rules of the firmware (components/nspanel_easy/icon_rules.h) and the pictures of
the dark theme that the panel draws itself (page backgrounds, button backgrounds from
components/nspanel_easy/page_buttons.h, weather pictures from components/nspanel_easy/weather.h),
which are copied to custom_components/nspanel_easy/frontend/pictures/.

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
from typing import Any

PAGES = [
    "home",
    *(f"buttonpage0{n}" for n in range(1, 5)),
    *(f"entitypage0{n}" for n in range(1, 5)),
    *(f"weather0{n}" for n in range(1, 6)),
    "qrcode",
    "utilities",
    "screensaver",
    "climate",
    "alarm",
    "media_player",
    "light",
    "cover",
    "fan",
    "switch",
    "timer",
    "vacuum",
    "water_heater",
]
VISIBLE = {"text", "button", "picture", "dual-state-button", "number", "xfloat", "slider", "progress-bar", "qr-code"}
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


def build(root: Path, release: str) -> dict[str, Any]:
    pages: dict[str, Any] = {}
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
        page = data["page"]
        picture = int(page["pic"].split("-")[1]) if page.get("sta") == 2 and "pic" in page else None
        pages[name] = {"bco": page.get("bco", "#000000"), "picture": picture, "components": components}

    rules_src = (root / "components/nspanel_easy/icon_rules.h").read_text()
    rules = {key: _icon_name(const) for key, const in re.findall(r'\{"([^"]+)",\s*Icons::(\w+)\}', rules_src)}
    return {
        "release": release,
        "width": 480,
        "height": 320,
        "pages": pages,
        "icon_rules": rules,
        "weather_pictures": weather_pictures(root),
        "button_pictures": button_pictures(root),
        "dates": date_names(root),
        "words": words(root),
    }


def date_names(root: Path) -> dict[str, dict[str, list[str]]]:
    """Language -> weekday and month names (long, short), as the firmware puts them in the date."""
    block = _localization(root)
    days = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    months = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    return {
        lang: {
            "A": [str(v["weekdays"][d]) for d in days],
            "a": [str(v["weekdays_short"][d]) for d in days],
            "B": [str(v["months"][m]) for m in months],
            "b": [str(v["months_short"][m]) for m in months],
        }
        for lang, v in block.items()
    }


def _localization(root: Path) -> dict[str, Any]:
    """The firmware's LOCALIZATION mapping (the file is an ESPHome package; only that mapping is read)."""
    import yaml

    src = (root / "esphome/nspanel_esphome_localization.yaml").read_text()
    start = src.index("  LOCALIZATION:")
    block: dict[str, Any] = yaml.safe_load(
        src[start:].split("\n\n", 1)[0].replace("  LOCALIZATION:", "LOCALIZATION:", 1).replace("\n  ", "\n")
    )["LOCALIZATION"]
    return block


def words(root: Path) -> dict[str, dict[str, str]]:
    """Language -> the firmware's own texts ("relative_day.today", "alarm.home", ...), as dotted keys."""
    skip = {"bytes_per_char", "weekdays", "weekdays_short", "months", "months_short"}

    def flat(prefix: str, value: Any, out: dict[str, str]) -> None:
        if isinstance(value, dict):
            for key, sub in value.items():
                flat(f"{prefix}.{key}" if prefix else str(key), sub, out)
        else:
            out[prefix] = str(value)

    result: dict[str, dict[str, str]] = {}
    for lang, values in _localization(root).items():
        out: dict[str, str] = {}
        flat("", {k: v for k, v in values.items() if k not in skip}, out)
        result[lang] = out
    return result


def button_pictures(root: Path) -> list[int]:
    """[off, on] background of the buttons on the button pages, dark theme (as the firmware)."""
    src = (root / "components/nspanel_easy/page_buttons.h").read_text()
    off = re.search(r"BUTTON_PIC_DARK = (\d+);", src)
    on = re.search(r"BUTTON_PIC_DARK_PRESSED = (\d+);", src)
    assert off and on, "button pictures not found"
    return [int(off.group(1)), int(on.group(1))]


def weather_pictures(root: Path) -> dict[str, list[int]]:
    """Condition -> [picture with the sun up, with the sun down], legacy device, dark theme (as the firmware)."""
    src = (root / "components/nspanel_easy/weather.h").read_text()
    result: dict[str, list[int]] = {}
    for key, pics in re.findall(r"\{(nullptr|\"\w+\"), \{(WPV2?\([^}]*?\)(?:, WPV2?\([^)]*\)){3})\}\}", src):
        variants = re.findall(r"WPV2?\(([^)]*)\)", pics)
        numbers = [int(n) for n in variants[1].split(",")]  # legacy_dark
        result[key.strip('"') if key != "nullptr" else ""] = numbers if len(numbers) == 2 else numbers * 2
    return result


def copy_pictures(root: Path, data: dict[str, Any], out: Path) -> None:
    """Copy every picture the preview uses."""
    numbers = {n for pair in data["weather_pictures"].values() for n in pair} | set(data["button_pictures"])
    numbers |= {p["picture"] for p in data["pages"].values() if p["picture"] is not None}
    out.mkdir(exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    for number in sorted(numbers):
        name = f"picture-{number:04d}.png"
        shutil.copyfile(root / "hmi/src/nspanel_landscape/pictures" / name, out / name)


def main() -> None:
    root, release = Path(sys.argv[1]), sys.argv[2]
    out = Path(__file__).resolve().parent.parent / "custom_components/nspanel_easy/data/preview.json"
    data = build(root, release)
    out.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    copy_pictures(root, data, out.parent.parent / "frontend" / "pictures")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

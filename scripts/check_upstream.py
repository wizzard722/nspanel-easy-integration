#!/usr/bin/env python3
"""Compare the newest NSPanel Easy release with the release this integration follows.

Writes a Markdown report to stdout and exits 0. When nothing changed, the report is empty.
Used by .github/workflows/upstream-check.yml, which opens an issue with the report.

Usage: check_upstream.py <path-to-upstream-clone> <upstream.json>
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

API_FILES = ["esphome/nspanel_esphome_api.yaml", "esphome/nspanel_esphome_api_subscribe.yaml"]
BLUEPRINT = "nspanel_easy_blueprint.yaml"
PAGES = "hmi/src/nspanel_landscape/pages/*.page.toml"
ICONS = ["docs/icons/mdi_icons.json", "components/nspanel_easy/icon_rules.h"]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def latest_release(repo: Path) -> str:
    tags = git(repo, "tag", "--sort=-creatordate").split()
    return next(tag for tag in tags if re.fullmatch(r"v\d+\.\d+\.\d+", tag))


def blueprint_value(repo: Path, tag: str, key: str) -> str:
    text = git(repo, "show", f"{tag}:{BLUEPRINT}")
    match = re.search(rf"^  {key}: (.+)$", text, re.MULTILINE)
    return match.group(1).strip() if match else "?"


def actions(repo: Path, tag: str) -> dict[str, list[str]]:
    """Action names with their variables, from the firmware's API files."""
    result: dict[str, list[str]] = {}
    for file in API_FILES:
        try:
            text = git(repo, "show", f"{tag}:{file}")
        except subprocess.CalledProcessError:
            continue
        current = None
        in_vars = False
        for line in text.splitlines():
            if m := re.match(r"^\s+- action: (\w+)", line):
                current, in_vars = m.group(1), False
                result[current] = []
            elif current and re.match(r"^\s+variables:\s*$", line):
                in_vars = True
            elif current and in_vars and (m := re.match(r"^\s{8,10}(\w+): ", line)):
                result[current].append(m.group(1))
            elif current and in_vars and re.match(r"^\s{0,6}\S", line):
                in_vars = False
    return result


def main() -> int:
    repo = Path(sys.argv[1])
    state = json.loads(Path(sys.argv[2]).read_text())
    old, new = state["release"], latest_release(repo)
    if old == new:
        return 0
    lines = [f"## NSPanel Easy {new} (we follow {old})", ""]
    api_old, api_new = blueprint_value(repo, old, "api_version"), blueprint_value(repo, new, "api_version")
    fw_old = blueprint_value(repo, old, "min_esphome_version")
    fw_new = blueprint_value(repo, new, "min_esphome_version")
    breaking = api_old.split(",")[0] != api_new.split(",")[0]
    lines += [
        f"- API version: `{api_old}` -> `{api_new}`" + (" **(new major: breaking)**" if breaking else ""),
        f"- Minimum firmware: `{fw_old}` -> `{fw_new}`",
        "",
    ]
    a_old, a_new = actions(repo, old), actions(repo, new)
    added = sorted(set(a_new) - set(a_old))
    removed = sorted(set(a_old) - set(a_new))
    changed = sorted(name for name in set(a_old) & set(a_new) if a_old[name] != a_new[name])
    lines.append("### Firmware actions")
    lines += [f"- added `{n}`: {', '.join(a_new[n])}" for n in added]
    lines += [f"- removed `{n}`" for n in removed]
    lines += [f"- changed `{n}`: {', '.join(a_old[n])} -> {', '.join(a_new[n])}" for n in changed]
    if not (added or removed or changed):
        lines.append("- no changes")
    pages = git(repo, "diff", "--name-only", old, new, "--", PAGES).split()
    icons = git(repo, "diff", "--name-only", old, new, "--", *ICONS).split()
    lines += ["", "### Screen layouts (TFT)"] + ([f"- `{p}`" for p in pages] or ["- no changes"])
    lines += ["", "### Icons"] + ([f"- `{p}`" for p in icons] or ["- no changes"])
    log = git(repo, "log", "--format=- %s", f"{old}..{new}", "--", BLUEPRINT).splitlines()
    log = [entry for entry in log if "Bump version" not in entry]
    lines += ["", "### Blueprint commits", *(log or ["- none"]), ""]
    lines.append("After updating the integration, set `release` in `upstream.json` to the new tag.")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())

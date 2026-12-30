#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check that fixture faux script paths resolve from the fixture directory."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "schema" / "examples"
PATH_KEYS = ("inject", "capture", "expect")
MUST_EXIST = ("inject", "expect")


def devices(doc: object) -> list[dict]:
    found: list[dict] = []
    if not isinstance(doc, dict):
        return found
    endpoints = list(doc.get("endpoints") or [])
    for site in doc.get("sites") or []:
        if isinstance(site, dict):
            endpoints.extend(site.get("endpoints") or [])
    for endpoint in endpoints:
        if not isinstance(endpoint, dict):
            continue
        device = endpoint.get("device")
        if isinstance(device, dict) and device.get("type") in ("fauxtun", "fauxtap"):
            found.append(device)
    return found


def resolve(fixture: Path, value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (fixture.parent / path).resolve()


def main() -> int:
    errors: list[str] = []
    checked = 0
    for fixture in sorted(EXAMPLES.glob("*.json")):
        doc = json.loads(fixture.read_text(encoding="utf-8"))
        valid = fixture.name.startswith("valid-")
        for device in devices(doc):
            for key in PATH_KEYS:
                value = device.get(key)
                if not isinstance(value, str) or value == "":
                    continue
                checked += 1
                resolved = resolve(fixture, value)
                if valid and key in MUST_EXIST and not resolved.is_file():
                    errors.append(
                        f"{fixture.name}: {key} {value!r} does not resolve "
                        f"from the fixture directory to an existing file"
                    )
                if (
                    valid
                    and key in MUST_EXIST
                    and not Path(value).is_absolute()
                    and (ROOT / value).is_file()
                    and not resolved.is_file()
                ):
                    errors.append(
                        f"{fixture.name}: {key} {value!r} resolves from the "
                        "repository root, not from the fixture directory"
                    )
    if errors:
        print("faux fixture path check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"faux fixture path check passed ({checked} paths)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

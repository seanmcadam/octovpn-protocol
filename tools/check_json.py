#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check that every JSON file is well-formed and pretty-printed with 2-space indent."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pretty(obj: object) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    errors: list[str] = []
    files = sorted(p for p in ROOT.rglob("*.json") if ".git" not in p.parts)
    if not files:
        print("no JSON files found", file=sys.stderr)
        return 1
    for path in files:
        rel = path.relative_to(ROOT)
        raw = path.read_text(encoding="utf-8")
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            errors.append(f"{rel}: invalid JSON: {exc}")
            continue
        expected = pretty(obj)
        if raw != expected:
            errors.append(
                f"{rel}: not pretty-printed with 2-space indent and a trailing newline"
            )
    if errors:
        print("JSON check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"JSON check passed ({len(files)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

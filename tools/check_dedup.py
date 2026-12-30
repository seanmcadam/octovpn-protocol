#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate dedup conformance vectors under testdata/dedup/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "testdata" / "dedup" / "manifest.json"
WINDOW = 4096


class Window:
    def __init__(self) -> None:
        self.session: int | None = None
        self.seen: set[int] = set()
        self.highest = 0

    def accept(self, session: int, packet_id: int) -> str:
        if packet_id == 0:
            return "Invalid"
        if self.session is None:
            self.session = session
        elif session != self.session:
            self.session = session
            self.seen = set()
            self.highest = 0
            result = self._accept_id(packet_id)
            return "SessionReset" if result == "New" else result
        return self._accept_id(packet_id)

    def _accept_id(self, packet_id: int) -> str:
        if packet_id in self.seen:
            return "Duplicate"
        if self.highest >= WINDOW and packet_id <= self.highest - WINDOW:
            return "TooOld"
        self.seen.add(packet_id)
        if packet_id > self.highest:
            self.highest = packet_id
            cutoff = self.highest - WINDOW
            self.seen = {item for item in self.seen if item > cutoff}
        return "New"


def check_vector(vector: dict) -> list[str]:
    name = vector.get("name", "<unnamed>")
    errors: list[str] = []
    window = Window()
    for i, step in enumerate(vector.get("steps") or []):
        got = window.accept(int(step["session"]), int(step["packet_id"]))
        expect = step.get("expect")
        if got != expect:
            errors.append(f"{name} step {i}: {got} != expected {expect}")
    return errors


def main() -> int:
    if not MANIFEST.is_file():
        print("testdata/dedup/manifest.json is missing", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    errors: list[str] = []
    names: set[str] = set()
    required = {
        "same-id-two-paths",
        "session-change-resets",
        "packet-id-zero",
    }
    for vector in manifest.get("vectors", []):
        name = vector.get("name")
        if name in names:
            errors.append(f"duplicate vector name {name}")
        names.add(name)
        errors.extend(check_vector(vector))
    missing = required - names
    if missing:
        errors.append(f"missing required vectors: {sorted(missing)}")
    if errors:
        print("dedup vector check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"dedup vector check passed ({len(manifest.get('vectors', []))} vectors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check that art/manifest.json hashes match the files in art/."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "art"
MANIFEST = ART / "manifest.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    errors: list[str] = []
    if not MANIFEST.is_file():
        print("art/manifest.json is missing", file=sys.stderr)
        return 1
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"art/manifest.json: invalid JSON: {exc}", file=sys.stderr)
        return 1
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        print("art/manifest.json: files must be a non-empty array", file=sys.stderr)
        return 1

    listed: set[str] = set()
    for i, entry in enumerate(files):
        if not isinstance(entry, dict):
            errors.append(f"files[{i}] is not an object")
            continue
        rel = entry.get("path")
        expected = entry.get("sha256")
        if not isinstance(rel, str) or not rel or "/" in rel or rel in {".", ".."}:
            errors.append(f"files[{i}]: path must be a file name in art/")
            continue
        if rel in listed:
            errors.append(f"duplicate path {rel}")
            continue
        listed.add(rel)
        path = ART / rel
        if not path.is_file():
            errors.append(f"{rel}: missing")
            continue
        got = sha256_file(path)
        if not isinstance(expected, str) or got != expected:
            errors.append(f"{rel}: sha256 {got} != manifest {expected!r}")
        size = path.stat().st_size
        if "bytes" in entry and entry.get("bytes") != size:
            errors.append(f"{rel}: bytes {size} != manifest {entry.get('bytes')!r}")

    present = {
        path.name
        for path in ART.iterdir()
        if path.is_file() and path.name != "manifest.json"
    }
    for name in sorted(present - listed):
        errors.append(f"{name}: present in art/ but missing from manifest")
    for name in sorted(listed - present):
        if not any(err.startswith(f"{name}: missing") for err in errors):
            errors.append(f"{name}: listed in manifest but missing from art/")

    if errors:
        print("art manifest check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"art manifest check passed ({len(listed)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

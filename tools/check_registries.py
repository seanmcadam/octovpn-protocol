#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check that registry JSON files are append-only versus a base git ref."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = ROOT / "registry"
IMMUTABLE_FIELDS = ("code", "name", "introduced_in", "description")


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def git_show(base: str, rel: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{base}:{rel}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def entries_by_code(doc: dict, rel: str) -> dict:
    if "entries" not in doc or not isinstance(doc["entries"], list):
        raise ValueError(f"{rel}: missing entries array")
    by_code = {}
    for i, entry in enumerate(doc["entries"]):
        if not isinstance(entry, dict):
            raise ValueError(f"{rel}: entries[{i}] is not an object")
        for field in IMMUTABLE_FIELDS:
            if field not in entry:
                raise ValueError(f"{rel}: entries[{i}] missing {field}")
        code = entry["code"]
        if code in by_code:
            raise ValueError(f"{rel}: duplicate code {code!r}")
        by_code[code] = entry
    return by_code


def snapshot_equal(a: dict, b: dict) -> bool:
    keys = ("recorded_in", "protocol_releases", "implementations", "deny_list")
    return all(a.get(k) == b.get(k) for k in keys)


def check_compatibility(path: Path, base: str) -> list[str]:
    errors: list[str] = []
    rel = str(path.relative_to(ROOT))
    current_doc = load_json(path)
    if not isinstance(current_doc, dict):
        return [f"{rel}: registry root must be an object"]
    history = current_doc.get("history")
    current = current_doc.get("current")
    if not isinstance(history, list) or not history:
        return [f"{rel}: history must be a non-empty array"]
    if not isinstance(current, dict):
        return [f"{rel}: current must be an object"]
    if not snapshot_equal(current, history[-1]):
        errors.append(f"{rel}: current must equal the latest history snapshot")

    previous_raw = git_show(base, rel)
    if previous_raw is None:
        return errors
    try:
        previous_doc = json.loads(previous_raw)
    except json.JSONDecodeError as exc:
        return [f"{rel}: base {base} has invalid JSON: {exc}"]
    prev_history = previous_doc.get("history")
    if not isinstance(prev_history, list):
        return [f"{rel}: base history must be an array"]
    if history[: len(prev_history)] != prev_history:
        errors.append(
            f"{rel}: history is append-only; earlier snapshots must stay unchanged"
        )
    return errors


def check_file(path: Path, base: str) -> list[str]:
    if path.name == "compatibility.json":
        return check_compatibility(path, base)
    errors: list[str] = []
    rel = str(path.relative_to(ROOT))
    current = load_json(path)
    if not isinstance(current, dict):
        return [f"{rel}: registry root must be an object"]
    try:
        current_map = entries_by_code(current, rel)
    except ValueError as exc:
        return [str(exc)]

    previous_raw = git_show(base, rel)
    if previous_raw is None:
        return errors

    try:
        previous = json.loads(previous_raw)
    except json.JSONDecodeError as exc:
        return [f"{rel}: base {base} has invalid JSON: {exc}"]
    if not isinstance(previous, dict):
        return [f"{rel}: base registry root must be an object"]
    try:
        previous_map = entries_by_code(previous, f"{base}:{rel}")
    except ValueError as exc:
        return [str(exc)]

    prev_codes = [e["code"] for e in previous["entries"]]
    curr_codes = [e["code"] for e in current["entries"]]
    if curr_codes[: len(prev_codes)] != prev_codes:
        errors.append(
            f"{rel}: existing entries must keep their order; new entries append at the end"
        )

    for code, old in previous_map.items():
        new = current_map.get(code)
        if new is None:
            errors.append(f"{rel}: code {code!r} was removed")
            continue
        for field in IMMUTABLE_FIELDS:
            if new.get(field) != old.get(field):
                errors.append(
                    f"{rel}: code {code!r} changed {field} "
                    f"from {old.get(field)!r} to {new.get(field)!r}"
                )
        if old.get("deprecated_in") and new.get("deprecated_in") != old.get(
            "deprecated_in"
        ):
            errors.append(
                f"{rel}: code {code!r} changed deprecated_in "
                f"from {old.get('deprecated_in')!r} to {new.get('deprecated_in')!r}"
            )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base",
        default="origin/main",
        help="git ref to compare against (default: origin/main)",
    )
    args = parser.parse_args()

    files = sorted(REGISTRY_DIR.glob("*.json"))
    if not files:
        print("no registry JSON files found", file=sys.stderr)
        return 1

    errors: list[str] = []
    for path in files:
        errors.extend(check_file(path, args.base))

    if errors:
        print("registry append-only check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"registry append-only check passed ({len(files)} files vs {args.base})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

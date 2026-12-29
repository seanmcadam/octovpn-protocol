#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Require CHANGES.md Unreleased updates when watched contract paths change."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGES = ROOT / "CHANGES.md"
WATCHED_PREFIXES = ("spec/", "registry/", "testdata/", "schema/", "docs/")


def git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def changed_files(base: str) -> list[str]:
    names: set[str] = set()
    committed = git(["diff", "--name-only", f"{base}...HEAD"])
    if committed.returncode != 0:
        committed = git(["diff", "--name-only", base])
    if committed.returncode != 0:
        raise RuntimeError(committed.stderr.strip() or f"git diff against {base} failed")
    names.update(line for line in committed.stdout.splitlines() if line)
    working = git(["diff", "--name-only", base])
    if working.returncode == 0:
        names.update(line for line in working.stdout.splitlines() if line)
    untracked = git(["ls-files", "--others", "--exclude-standard"])
    if untracked.returncode == 0:
        names.update(line for line in untracked.stdout.splitlines() if line)
    return sorted(names)


def unreleased_section(text: str) -> str | None:
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == "## Unreleased":
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("## "):
            end = j
            break
    return "\n".join(lines[start:end]).strip() + "\n"


def first_heading(text: str) -> str | None:
    for line in text.splitlines():
        if line.startswith("## "):
            return line.strip()
    return None


def base_changes(base: str) -> str | None:
    result = git(["show", f"{base}:CHANGES.md"])
    if result.returncode != 0:
        return None
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base",
        default="origin/main",
        help="git ref to compare against (default: origin/main)",
    )
    args = parser.parse_args()

    if not CHANGES.is_file():
        print("CHANGES.md is missing", file=sys.stderr)
        return 1

    current = CHANGES.read_text(encoding="utf-8")
    if first_heading(current) != "## Unreleased":
        print("CHANGES.md must start with an ## Unreleased section", file=sys.stderr)
        return 1
    current_unreleased = unreleased_section(current)
    if not current_unreleased or current_unreleased.strip() == "## Unreleased":
        print("CHANGES.md Unreleased section is empty", file=sys.stderr)
        return 1

    try:
        files = changed_files(args.base)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    watched = [f for f in files if f.startswith(WATCHED_PREFIXES)]
    if not watched:
        print(
            "CHANGES.md check skipped "
            "(no spec/, registry/, testdata/, schema/, or docs/ changes)"
        )
        return 0

    previous = base_changes(args.base)
    if previous is None:
        print(
            "CHANGES.md check passed "
            f"({len(watched)} watched paths; base has no CHANGES.md)"
        )
        return 0

    previous_unreleased = unreleased_section(previous)
    if previous_unreleased is None:
        print(f"{args.base}:CHANGES.md has no Unreleased section", file=sys.stderr)
        return 1
    if current_unreleased == previous_unreleased:
        print(
            "CHANGES.md Unreleased section must be updated when "
            "spec/, registry/, testdata/, schema/, or docs/ change:",
            file=sys.stderr,
        )
        for path in watched:
            print(f"  {path}", file=sys.stderr)
        return 1

    print(
        "CHANGES.md check passed "
        f"({len(watched)} watched paths; Unreleased section updated)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

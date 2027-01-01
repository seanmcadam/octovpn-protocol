# SPDX-License-Identifier: GPL-2.0-only
"""Load and validate the scenario manifest."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).resolve().parent / "scenarios.json"

REQUIRED_PHASE1 = {
    "handshake-ipv4",
    "handshake-ipv6",
    "data-ipv4",
    "data-ipv6",
    "netns-baseline-ipv4",
    "netns-baseline-ipv6",
    "netns-delay-ipv4",
    "netns-delay-ipv6",
    "netns-loss-down-ipv4",
    "netns-loss-down-ipv6",
    "netns-loss-major-ipv4",
    "netns-loss-major-ipv6",
    "netns-restore-ipv4",
    "netns-restore-ipv6",
    "mtu-1280-ipv4",
    "mtu-1280-ipv6",
    "mtu-family-gap",
    "mtu-drop-ipv4",
    "mtu-drop-ipv6",
}


def load_manifest(path: Path = MANIFEST) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list):
        raise ValueError("scenario manifest must contain a scenarios array")
    names: set[str] = set()
    for scenario in data["scenarios"]:
        name = scenario.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("scenario missing name")
        if name in names:
            raise ValueError(f"duplicate scenario {name}")
        names.add(name)
        for key in ("min_draft", "families", "phase1_go", "phase1_interop", "required"):
            if key not in scenario:
                raise ValueError(f"{name}: missing {key}")
    missing = REQUIRED_PHASE1 - names
    if missing:
        raise ValueError(f"manifest missing phase 1 scenarios: {sorted(missing)}")
    return data


def select_scenarios(manifest: dict, *, mode: str, left_draft: str, right_draft: str) -> list[dict]:
    from conformance.draft import both_support
    from conformance.modes import is_self_mode

    selected = []
    for scenario in manifest["scenarios"]:
        if is_self_mode(mode) and not scenario["phase1_go"]:
            continue
        if mode == "interop" and not scenario["phase1_interop"] and not scenario.get("declared"):
            continue
        if mode == "interop" and scenario.get("declared") and not scenario["phase1_interop"]:
            # Declared scenarios join only when both drafts support them.
            if not both_support(left_draft, right_draft, scenario["min_draft"]):
                continue
        elif not both_support(left_draft, right_draft, scenario["min_draft"]):
            # A pin below min_draft skips the scenario. Current candidates
            # pinned to an older draft must not fail scenarios they cannot run.
            selected.append({**scenario, "gate": "skip"})
            continue
        selected.append({**scenario, "gate": "run"})
    return selected

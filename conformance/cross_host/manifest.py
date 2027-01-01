# SPDX-License-Identifier: GPL-2.0-only
"""Load the cross-host scenario manifest and apply min_draft gating."""

from __future__ import annotations

import json
from pathlib import Path

from conformance.draft import both_support

MANIFEST = Path(__file__).resolve().parent / "scenarios.json"


def load_manifest(path: Path = MANIFEST) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list):
        raise ValueError("cross-host manifest must contain a scenarios array")
    names: set[str] = set()
    families = set()
    for scenario in data["scenarios"]:
        name = scenario.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("scenario missing name")
        if name in names:
            raise ValueError(f"duplicate scenario {name}")
        names.add(name)
        for key in ("kind", "families", "min_draft", "required"):
            if key not in scenario:
                raise ValueError(f"{name}: missing {key}")
        families.update(scenario["families"])
    if families != {"ipv4", "ipv6"}:
        raise ValueError("cross-host manifest must cover ipv4 and ipv6")
    kinds = {item["kind"] for item in data["scenarios"]}
    required_kinds = {
        "handshake",
        "data",
        "multipath",
        "mtu",
        "quality",
        "liveness",
        "fallback",
        "tcp",
        "close",
        "restart",
    }
    missing = required_kinds - kinds
    if missing:
        raise ValueError(f"manifest missing kinds: {sorted(missing)}")
    return data


def select_scenarios(manifest: dict, left_draft: str, right_draft: str) -> list[dict]:
    selected = []
    for scenario in manifest["scenarios"]:
        if not both_support(left_draft, right_draft, scenario["min_draft"]):
            selected.append({**scenario, "gate": "skip"})
            continue
        selected.append({**scenario, "gate": "run"})
    return selected

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate MTU discovery vectors under testdata/mtu/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "testdata" / "mtu" / "manifest.json"

BASE = 1200
OVERHEAD = {"ipv4": 28, "ipv6": 48}
REQUIRED = {
    "search-bounds",
    "search-exact-cap",
    "search-link-limit-below-cap",
    "search-base-failure",
    "heartbeat-revalidation",
    "rx-mtu-learning",
}


def overhead(family: str) -> int:
    if family not in OVERHEAD:
        raise ValueError(f"unknown family {family!r}")
    return OVERHEAD[family]


def upper_bound(mtu_max: int, link_mtu: int, family: str) -> int:
    extra = overhead(family)
    return min(mtu_max - extra, link_mtu - extra)


def probe_ok(size: int, max_ok: int) -> bool:
    return size <= max_ok


def search(mtu_max: int, link_mtu: int, family: str, max_ok: int) -> dict:
    upper = upper_bound(mtu_max, link_mtu, family)
    probes: list[int] = []
    if upper < BASE:
        return {
            "upper_bound": upper,
            "probes": probes,
            "send_mtu": None,
            "state": "Failed",
            "selectable": False,
            "event": "MTUProbeFailed",
        }
    probes.append(BASE)
    if not probe_ok(BASE, max_ok):
        return {
            "upper_bound": upper,
            "probes": probes,
            "tries": 3,
            "send_mtu": None,
            "state": "Failed",
            "selectable": False,
            "event": "MTUProbeFailed",
        }
    low = BASE
    high = upper
    while low < high:
        candidate = (low + high + 1) // 2
        probes.append(candidate)
        if probe_ok(candidate, max_ok):
            low = candidate
        else:
            high = candidate - 1
    return {
        "upper_bound": upper,
        "probes": probes,
        "send_mtu": low,
        "state": "Confirmed",
        "selectable": True,
        "event": "MTUChanged",
    }


def check_search(vector: dict) -> list[str]:
    name = vector["name"]
    got = search(
        int(vector["mtu_max"]),
        int(vector["link_mtu"]),
        vector["family"],
        int(vector["max_ok"]),
    )
    errors: list[str] = []
    expect = vector.get("expect") or {}
    for key in ("upper_bound", "probes", "send_mtu", "state", "selectable", "event"):
        if key in expect and got.get(key) != expect.get(key):
            errors.append(f"{name}: {key} {got.get(key)!r} != expected {expect.get(key)!r}")
    if (
        vector.get("kind") == "base-failure"
        and got.get("probes")
        and expect.get("tries", 3) != 3
    ):
        errors.append(f"{name}: base failure must use 3 tries")
    return errors


def check_heartbeat(vector: dict) -> list[str]:
    name = vector["name"]
    first = search(
        int(vector["mtu_max"]),
        int(vector["link_mtu"]),
        vector["family"],
        int(vector["initial_max_ok"]),
    )
    errors: list[str] = []
    if first["state"] != "Confirmed":
        return [f"{name}: initial search did not confirm"]
    losses = int(vector["heartbeat_losses"])
    pings_ok = bool(vector["pings_succeed"])
    if losses < 3 or not pings_ok:
        state = "Confirmed"
        send_mtu = first["send_mtu"]
        probes = first["probes"]
    else:
        again = search(
            int(vector["mtu_max"]),
            int(vector["link_mtu"]),
            vector["family"],
            int(vector["max_ok"]),
        )
        state = again["state"]
        send_mtu = again["send_mtu"]
        probes = again["probes"]
    expect = vector.get("expect") or {}
    got = {
        "initial_send_mtu": first["send_mtu"],
        "revalidate_state": "Revalidating" if losses >= 3 and pings_ok else "Confirmed",
        "send_mtu": send_mtu,
        "state": state,
        "probes": probes,
        "heartbeat_size": first["send_mtu"],
        "quality_unchanged": True,
    }
    for key, value in got.items():
        if key in expect and expect.get(key) != value:
            errors.append(f"{name}: {key} {value!r} != expected {expect.get(key)!r}")
    return errors


def check_rx(vector: dict) -> list[str]:
    name = vector["name"]
    learned = None
    ignored = 0
    for item in vector.get("received") or []:
        if int(item.get("direction", 0)) != 0:
            ignored += 1
            continue
        if item.get("acked"):
            size = int(item["size"])
            learned = size if learned is None else max(learned, size)
    state = "Unknown" if learned is None else "Confirmed"
    expect = vector.get("expect") or {}
    errors: list[str] = []
    if expect.get("rx_mtu") != learned:
        errors.append(f"{name}: rx_mtu {learned!r} != expected {expect.get('rx_mtu')!r}")
    if expect.get("state") != state:
        errors.append(f"{name}: state {state!r} != expected {expect.get('state')!r}")
    if "ignored_direction_1" in expect and expect["ignored_direction_1"] != ignored:
        errors.append(
            f"{name}: ignored_direction_1 {ignored} != expected {expect['ignored_direction_1']}"
        )
    return errors


def check_quality(vector: dict) -> list[str]:
    name = vector["name"]
    completed = int(vector.get("ping_completed", 0))
    lost = int(vector.get("ping_lost", 0))
    probe_losses = int(vector.get("lost_probes", 0))
    if probe_losses < 1:
        return [f"{name}: lost_probes must be positive"]
    ratio = None if completed <= 0 else lost / completed
    expect = vector.get("expect") or {}
    errors: list[str] = []
    if expect.get("loss_ratio") != ratio:
        errors.append(f"{name}: loss_ratio {ratio!r} != expected {expect.get('loss_ratio')!r}")
    if expect.get("counted_probe_losses") != 0:
        errors.append(f"{name}: lost probes must not count toward ping loss")
    return errors


def check_vector(vector: dict) -> list[str]:
    kind = vector.get("kind")
    if kind in ("search", "base-failure"):
        return check_search(vector)
    if kind == "heartbeat":
        return check_heartbeat(vector)
    if kind == "rx":
        return check_rx(vector)
    if kind == "quality":
        return check_quality(vector)
    return [f"{vector.get('name', '<unnamed>')}: unknown kind {kind!r}"]


def main() -> int:
    if not MANIFEST.is_file():
        print("testdata/mtu/manifest.json is missing", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    errors: list[str] = []
    names: set[str] = set()
    for vector in manifest.get("vectors", []):
        name = vector.get("name")
        if name in names:
            errors.append(f"duplicate vector name {name}")
        names.add(name)
        errors.extend(check_vector(vector))
    missing = REQUIRED - names
    if missing:
        errors.append(f"missing required vectors: {sorted(missing)}")
    if errors:
        print("MTU vector check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"MTU vector check passed ({len(manifest.get('vectors', []))} vectors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

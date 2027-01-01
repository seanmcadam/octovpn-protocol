#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate path quality vectors under testdata/quality/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "testdata" / "quality" / "manifest.json"

BANDS = {
    "UP": 0,
    "MINOR_LOSS": 1,
    "DEGRADED": 2,
    "MAJOR_LOSS": 3,
    "DOWN": 4,
}
USABLE = {"UP", "MINOR_LOSS", "DEGRADED"}
WINDOW = 1000
MIN_SAMPLE = 100


def loss_ratio(completed: int, lost: int) -> float | None:
    if completed <= 0:
        return None
    return lost / completed


def raw_band(ratio: float) -> str:
    if ratio <= 0.002:
        return "UP"
    if ratio < 0.007:
        return "MINOR_LOSS"
    if ratio < 0.020:
        return "DEGRADED"
    if ratio < 0.050:
        return "MAJOR_LOSS"
    return "DOWN"


def classify(lifecycle: str, completed: int, lost: int) -> str:
    if lifecycle not in ("Up", "Probing"):
        return "DOWN"
    ratio = loss_ratio(completed, lost)
    if ratio is None:
        return "UP"
    band = raw_band(ratio)
    if completed < MIN_SAMPLE and band in ("MAJOR_LOSS", "DOWN"):
        return "DEGRADED"
    return band


def ping_rate(lifecycle: str, completed: int, band: str) -> str | None:
    if lifecycle not in ("Up", "Probing"):
        return None
    if completed < WINDOW:
        return "usable"
    if band == "MAJOR_LOSS":
        return "major"
    if band == "DOWN":
        return "down"
    return "usable"


def window_counts(samples: list[int]) -> tuple[int, int]:
    window = samples[-WINDOW:]
    return len(window), sum(window)


def rank_paths(paths: list[dict], adaptive: bool) -> list[int]:
    usable = []
    for path in paths:
        band = classify(path.get("lifecycle", "Up"), path.get("completed", 0), path.get("lost", 0))
        if adaptive and band not in USABLE:
            continue
        if path.get("lifecycle", "Up") != "Up":
            continue
        usable.append((path, band))

    def key(item: tuple[dict, str]) -> tuple:
        path, band = item
        sampled = 0 if path.get("completed", 0) > 0 and path.get("srtt_ms") is not None else 1
        srtt = path.get("srtt_ms") if path.get("srtt_ms") is not None else 0
        band_rank = BANDS[band] if adaptive else 0
        return (band_rank, sampled, srtt, path["id"])

    return [item[0]["id"] for item in sorted(usable, key=key)]


def site_state(usable: int, want: int) -> str:
    if usable <= 0:
        return "DOWN"
    if usable < want:
        return "DEGRADED"
    return "OK"


PONG_TIMEOUT_MS = 3000


def ping_lost(ping: dict, now_ms: int) -> bool:
    sent = int(ping["sent_ms"])
    pong = ping.get("pong_ms")
    if pong is not None and int(pong) - sent <= PONG_TIMEOUT_MS:
        return False
    return now_ms - sent >= PONG_TIMEOUT_MS


def lifecycle_down(pings: list[dict], now_ms: int, rate: str) -> bool:
    if rate == "down":
        completed = []
        for ping in pings:
            sent = int(ping["sent_ms"])
            pong = ping.get("pong_ms")
            if pong is not None and int(pong) <= now_ms and int(pong) - sent <= PONG_TIMEOUT_MS:
                completed.append(False)
            elif now_ms - sent >= PONG_TIMEOUT_MS:
                completed.append(True)
        streak = 0
        for lost in completed:
            streak = streak + 1 if lost else 0
        return streak >= 3
    # Pings whose 3 s timeout has elapsed during the last 3 s.
    span = [
        ping
        for ping in pings
        if now_ms - 2 * PONG_TIMEOUT_MS <= int(ping["sent_ms"]) <= now_ms - PONG_TIMEOUT_MS
    ]
    if len(span) < 3:
        return False
    if any(
        ping.get("pong_ms") is not None and now_ms - PONG_TIMEOUT_MS <= int(ping["pong_ms"]) <= now_ms
        for ping in pings
    ):
        return False
    return all(ping_lost(ping, now_ms) for ping in span)


def load_trace(vector: dict) -> dict:
    if "file" not in vector:
        return vector
    path = MANIFEST.parent / vector["file"]
    loaded = json.loads(path.read_text(encoding="utf-8"))
    merged = dict(loaded)
    merged.update({key: value for key, value in vector.items() if key != "file"})
    return merged


def replay_trace(vector: dict) -> tuple[str, int, int, str]:
    lifecycle = "Up"
    samples: list[int] = []
    for step in vector.get("steps") or []:
        if "lifecycle" in step:
            lifecycle = step["lifecycle"]
            if lifecycle == "Up":
                samples = []
            continue
        if "complete" in step:
            samples.extend(int(item) for item in step["complete"])
    completed, lost = window_counts(samples)
    band = classify(lifecycle, completed, lost)
    return lifecycle, completed, lost, band


def check_band_expect(name: str, lifecycle: str, completed: int, lost: int, expect: dict) -> list[str]:
    errors: list[str] = []
    band = classify(lifecycle, completed, lost)
    if band != expect.get("band"):
        errors.append(f"{name}: band {band} != expected {expect.get('band')}")
    if "loss_ratio" in expect:
        got = loss_ratio(completed, lost)
        if got != expect["loss_ratio"]:
            errors.append(f"{name}: loss_ratio {got} != expected {expect['loss_ratio']}")
    if "completed" in expect and completed != expect["completed"]:
        errors.append(f"{name}: completed {completed} != expected {expect['completed']}")
    if "lost" in expect and lost != expect["lost"]:
        errors.append(f"{name}: lost {lost} != expected {expect['lost']}")
    if "ping_rate" in expect:
        got_rate = ping_rate(lifecycle, completed, band)
        if got_rate != expect["ping_rate"]:
            errors.append(f"{name}: ping_rate {got_rate} != expected {expect['ping_rate']}")
    return errors


def check_vector(vector: dict) -> list[str]:
    name = vector.get("name", "<unnamed>")
    errors: list[str] = []
    kind = vector.get("kind")
    expect = vector.get("expect") or {}
    if kind == "band":
        samples = vector.get("samples")
        if samples is not None:
            completed, lost = window_counts(samples)
        else:
            completed = int(vector.get("completed", 0))
            lost = int(vector.get("lost", 0))
        return check_band_expect(
            name, vector.get("lifecycle", "Up"), completed, lost, expect
        )
    if kind == "trace":
        try:
            trace = load_trace(vector)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            return [f"{name}: {exc}"]
        checkpoints = trace.get("checkpoints")
        if checkpoints:
            lifecycle = "Up"
            samples: list[int] = []
            for index, step in enumerate(trace.get("steps") or []):
                if "lifecycle" in step:
                    lifecycle = step["lifecycle"]
                    if lifecycle == "Up":
                        samples = []
                elif "complete" in step:
                    samples.extend(int(item) for item in step["complete"])
                point = next((item for item in checkpoints if item.get("after") == index), None)
                if point is None:
                    continue
                completed, lost = window_counts(samples)
                errors.extend(
                    check_band_expect(
                        f"{name}[{index}]",
                        lifecycle,
                        completed,
                        lost,
                        point.get("expect") or {},
                    )
                )
            return errors
        lifecycle, completed, lost, _band = replay_trace(trace)
        return check_band_expect(name, lifecycle, completed, lost, expect)
    if kind == "rank":
        got = rank_paths(vector.get("paths") or [], bool(vector.get("adaptive", True)))
        if got != expect.get("order"):
            errors.append(f"{name}: order {got} != expected {expect.get('order')}")
        return errors
    if kind == "site":
        usable = 0
        for path in vector.get("paths") or []:
            if path.get("lifecycle", "Up") != "Up":
                continue
            band = classify(path.get("lifecycle", "Up"), path.get("completed", 0), path.get("lost", 0))
            if vector.get("adaptive", True):
                if band in USABLE:
                    usable += 1
            else:
                usable += 1
        state = site_state(usable, int(vector.get("want", 1)))
        if state != expect.get("site_state"):
            errors.append(f"{name}: site_state {state} != expected {expect.get('site_state')}")
        return errors
    if kind == "liveness":
        down = lifecycle_down(vector.get("pings") or [], int(vector["now_ms"]), vector.get("rate", "usable"))
        got = "Down" if down else "Up"
        if got != expect.get("lifecycle"):
            errors.append(f"{name}: lifecycle {got} != expected {expect.get('lifecycle')}")
        return errors
    return [f"{name}: unknown kind {kind!r}"]


def main() -> int:
    if not MANIFEST.is_file():
        print("testdata/quality/manifest.json is missing", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    errors: list[str] = []
    names: set[str] = set()
    required = {
        "boundary-0.002",
        "boundary-0.007",
        "boundary-0.020",
        "boundary-0.050",
        "window-last-1000",
        "rank-mixed-bands",
        "site-state-transitions",
        "liveness-10ps-silence",
        "liveness-10ps-one-pong",
        "liveness-20ps-silence",
        "liveness-quality-down-three-lost",
        "liveness-exactly-3s",
        "liveness-fewer-than-3",
        "min-sample-5-of-91",
        "min-sample-100th-down",
        "reconnect-reset-window",
        "rate-window-13-of-221",
        "rate-window-full-major",
        "rate-window-full-down",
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
        print("quality vector check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"quality vector check passed ({len(manifest.get('vectors', []))} vectors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate scheduler selection vectors under testdata/sched/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHED = ROOT / "testdata" / "sched"
MANIFEST = SCHED / "manifest.json"

ELIGIBLE = {"Up", "Probing"}
STATES = {"Down", "Connecting", "Hello", "Up", "Probing", "Closing"}


def m_extra(redundancy: object, m: object) -> int:
    if redundancy == "n":
        if m is not None:
            raise ValueError("redundancy n must not set m")
        return 0
    if redundancy == "n+1":
        if m is not None:
            raise ValueError("redundancy n+1 must not set m")
        return 1
    if redundancy == "n+m":
        if not isinstance(m, int) or m < 2:
            raise ValueError("redundancy n+m requires integer m >= 2")
        return m
    raise ValueError(f"unknown redundancy {redundancy!r}")


def srtt_us(value: object) -> int | None:
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        raise ValueError(f"srtt_ms must be a non-negative number or null, got {value!r}")
    return int(round(float(value) * 1000))


def margin_us(incumbent_us: int) -> int:
    return max(incumbent_us // 10, 2000)


def rank_key(path: dict) -> tuple:
    us = path["srtt_us"]
    if us is None:
        return (1, 0, path["id"])
    return (0, us, path["id"])


class Scheduler:
    def __init__(self, redundancy: object, m: object, paths: list[dict]) -> None:
        self.want = 1 + m_extra(redundancy, m)
        self.paths: dict[int, dict] = {}
        for raw in paths:
            pid = raw["id"]
            if not isinstance(pid, int) or pid < 0:
                raise ValueError(f"path id must be a non-negative integer, got {pid!r}")
            if pid in self.paths:
                raise ValueError(f"duplicate path id {pid}")
            state = raw["state"]
            if state not in STATES:
                raise ValueError(f"path {pid}: unknown state {state!r}")
            self.paths[pid] = {
                "id": pid,
                "state": state,
                "srtt_us": srtt_us(raw.get("srtt_ms")),
            }
        self.selected: list[int] = []
        self.shortfall = 0
        self.reselect = 0
        self.streak = 0
        self.streak_pair: tuple[int, int] | None = None
        self._select_initial()

    def eligible(self) -> list[dict]:
        return [p for p in self.paths.values() if p["state"] in ELIGIBLE]

    def ranked(self, paths: list[dict]) -> list[dict]:
        return sorted(paths, key=rank_key)

    def selected_ids(self) -> list[int]:
        chosen = [self.paths[pid] for pid in self.selected]
        return [p["id"] for p in self.ranked(chosen)]

    def _note_shortfall(self) -> None:
        if len(self.eligible()) < self.want:
            self.shortfall += 1

    def _select_initial(self) -> None:
        ranked = self.ranked(self.eligible())
        self.selected = [p["id"] for p in ranked[: self.want]]
        self._note_shortfall()

    def _fill_vacancies(self) -> bool:
        changed = False
        self.selected = [pid for pid in self.selected if self.paths[pid]["state"] in ELIGIBLE]
        while len(self.selected) < self.want:
            remaining = [
                p for p in self.eligible() if p["id"] not in self.selected
            ]
            if not remaining:
                break
            self.selected.append(self.ranked(remaining)[0]["id"])
            changed = True
        return changed

    def _replace(self, incumbent: int, challenger: int) -> None:
        self.selected = [challenger if pid == incumbent else pid for pid in self.selected]
        self.reselect += 1
        self.streak = 0
        self.streak_pair = None

    def recompute(self) -> None:
        before = set(self.selected)
        filled = self._fill_vacancies()
        self._note_shortfall()
        if filled and set(self.selected) != before:
            self.reselect += 1
        if len(self.selected) < self.want:
            self.streak = 0
            self.streak_pair = None
            return
        remaining = [p for p in self.eligible() if p["id"] not in self.selected]
        if not remaining:
            self.streak = 0
            self.streak_pair = None
            return
        challenger = self.ranked(remaining)[0]
        incumbent = self.ranked([self.paths[pid] for pid in self.selected])[-1]
        if challenger["srtt_us"] is not None and incumbent["srtt_us"] is None:
            self._replace(incumbent["id"], challenger["id"])
            return
        if challenger["srtt_us"] is None or incumbent["srtt_us"] is None:
            self.streak = 0
            self.streak_pair = None
            return
        pair = (challenger["id"], incumbent["id"])
        delta = incumbent["srtt_us"] - challenger["srtt_us"]
        if delta >= margin_us(incumbent["srtt_us"]):
            if self.streak_pair != pair:
                self.streak = 0
                self.streak_pair = pair
            self.streak += 1
            if self.streak >= 3:
                self._replace(incumbent["id"], challenger["id"])
            return
        self.streak = 0
        self.streak_pair = None

    def sample(self, pid: int, srtt_ms: object) -> None:
        if pid not in self.paths:
            raise ValueError(f"sample for unknown path {pid}")
        us = srtt_us(srtt_ms)
        if us is None:
            raise ValueError("sample srtt_ms must be a number")
        self.paths[pid]["srtt_us"] = us
        self.recompute()

    def set_state(self, pid: int, state: object) -> None:
        if pid not in self.paths:
            raise ValueError(f"state change for unknown path {pid}")
        if state not in STATES:
            raise ValueError(f"unknown state {state!r}")
        self.paths[pid]["state"] = str(state)
        self.recompute()


def check_expect(name: str, where: str, sched: Scheduler, expect: dict) -> list[str]:
    errors: list[str] = []
    if "m_extra" in expect and expect["m_extra"] != sched.want - 1:
        errors.append(
            f"{name} {where}: m_extra {sched.want - 1} != expected {expect['m_extra']}"
        )
    if "selected" in expect and sched.selected_ids() != expect["selected"]:
        errors.append(
            f"{name} {where}: selected {sched.selected_ids()} != expected {expect['selected']}"
        )
    if "shortfall" in expect and sched.shortfall != expect["shortfall"]:
        errors.append(
            f"{name} {where}: shortfall {sched.shortfall} != expected {expect['shortfall']}"
        )
    if "reselect" in expect and sched.reselect != expect["reselect"]:
        errors.append(
            f"{name} {where}: reselect {sched.reselect} != expected {expect['reselect']}"
        )
    if "selected_paths" in expect and len(sched.selected) != expect["selected_paths"]:
        errors.append(
            f"{name} {where}: selected_paths {len(sched.selected)} != expected {expect['selected_paths']}"
        )
    return errors


def check_vector(vector: dict) -> list[str]:
    name = vector.get("name", "<unnamed>")
    errors: list[str] = []
    try:
        sched = Scheduler(vector.get("redundancy"), vector.get("m"), vector.get("paths") or [])
    except (KeyError, TypeError, ValueError) as exc:
        return [f"{name}: {exc}"]
    expect = vector.get("expect")
    if not isinstance(expect, dict):
        return [f"{name}: missing expect object"]
    errors.extend(check_expect(name, "initial", sched, expect))
    for i, step in enumerate(vector.get("steps") or []):
        where = f"step {i}"
        try:
            if "sample" in step:
                sample = step["sample"]
                sched.sample(sample["id"], sample["srtt_ms"])
            elif "state" in step:
                change = step["state"]
                sched.set_state(change["id"], change["state"])
            else:
                errors.append(f"{name} {where}: need sample or state")
                continue
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"{name} {where}: {exc}")
            continue
        step_expect = step.get("expect")
        if not isinstance(step_expect, dict):
            errors.append(f"{name} {where}: missing expect object")
            continue
        errors.extend(check_expect(name, where, sched, step_expect))
    return errors


def main() -> int:
    if not MANIFEST.is_file():
        print("testdata/sched/manifest.json is missing", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    errors: list[str] = []
    names: set[str] = set()
    required = {
        "enum-n",
        "enum-n1",
        "enum-nm",
        "tie-lower-path-id",
        "unsampled-after-sampled",
        "unsampled-incumbent-replaced",
        "hysteresis-equal-margin",
        "hysteresis-below-margin",
        "hysteresis-two-samples",
        "shortfall",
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
        print("scheduler vector check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"scheduler vector check passed ({len(manifest.get('vectors', []))} vectors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# SPDX-License-Identifier: GPL-2.0-only
"""Metrics snapshot parsing and assertions."""

from __future__ import annotations

import json
from pathlib import Path


class SnapshotError(ValueError):
    pass


def load_snapshot(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SnapshotError(f"{path}: {exc}") from exc
    return validate_snapshot(data)


def validate_snapshot(data: object) -> dict:
    if not isinstance(data, dict):
        raise SnapshotError("snapshot root must be an object")
    for key in ("generated_at", "version", "series"):
        if key not in data:
            raise SnapshotError(f"snapshot missing {key}")
    if not isinstance(data["generated_at"], str) or not data["generated_at"]:
        raise SnapshotError("generated_at must be a non-empty string")
    if not isinstance(data["version"], str) or not data["version"]:
        raise SnapshotError("version must be a non-empty string")
    if not isinstance(data["series"], list):
        raise SnapshotError("series must be an array")
    for i, sample in enumerate(data["series"]):
        if not isinstance(sample, dict):
            raise SnapshotError(f"series[{i}] must be an object")
        for key in ("name", "type", "value"):
            if key not in sample:
                raise SnapshotError(f"series[{i}] missing {key}")
        labels = sample.get("labels", {})
        if labels is None:
            raise SnapshotError(f"series[{i}] labels must be an object or omitted")
        if not isinstance(labels, dict):
            raise SnapshotError(f"series[{i}] labels must be an object")
    return data


def labels_of(sample: dict) -> dict:
    labels = sample.get("labels")
    if not labels:
        return {}
    return labels


def find_series(snapshot: dict, name: str, labels: dict | None = None) -> dict | None:
    want = labels or {}
    for sample in snapshot["series"]:
        if sample.get("name") != name:
            continue
        if labels_of(sample) == want:
            return sample
    return None


def series_value(snapshot: dict, name: str, labels: dict | None = None) -> float:
    sample = find_series(snapshot, name, labels)
    if sample is None:
        raise SnapshotError(f"missing series {name} {labels or {}}")
    value = sample["value"]
    if not isinstance(value, (int, float)):
        raise SnapshotError(f"series {name} value is not a number")
    return float(value)


def counter_at_least(snapshot: dict, name: str, minimum: float, labels: dict | None = None) -> None:
    got = series_value(snapshot, name, labels)
    if got < minimum:
        raise SnapshotError(f"{name} {got} < {minimum}")

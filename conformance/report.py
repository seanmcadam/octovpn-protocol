# SPDX-License-Identifier: GPL-2.0-only
"""JSON results report."""

from __future__ import annotations

import json
from pathlib import Path


def write_report(path: Path, report: dict) -> None:
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def summarize(results: list[dict]) -> dict:
    failed = [item for item in results if item.get("status") == "fail"]
    expected = [item for item in results if item.get("status") == "expected_failure"]
    na = [item for item in results if item.get("status") == "n/a"]
    passed = [item for item in results if item.get("status") == "pass"]
    status = "pass"
    if failed:
        status = "fail"
    elif expected:
        status = "expected_failure"
    return {
        "status": status,
        "passed": len(passed),
        "failed": len(failed),
        "expected_failure": len(expected),
        "not_applicable": len(na),
        "results": results,
    }

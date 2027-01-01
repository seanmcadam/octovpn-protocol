# SPDX-License-Identifier: GPL-2.0-only
"""Conformance run orchestration."""

from __future__ import annotations

from pathlib import Path

from conformance.api_check import live_api_status
from conformance.draft import both_support
from conformance.manifest import load_manifest, select_scenarios
from conformance.modes import is_self_mode
from conformance.privilege import require_privileges
from conformance.probe import probe_binary
from conformance.report import summarize, write_report
from conformance.scenarios import run_live_scenario


def run_harness(
    *,
    mode: str,
    workdir: Path,
    report_path: Path,
    bins: dict,
    ci: bool,
    api_base: str | None = None,
    implementation: str | None = None,
    privilege_check=require_privileges,
    probe=probe_binary,
    execute=run_live_scenario,
) -> dict:
    privilege_check(ci=ci)
    manifest = load_manifest()
    results: list[dict] = []
    probes = {}
    for name, paths in bins.items():
        probes[name] = probe(paths["daemon"], paths["peer"])
        if not probes[name]["ok"]:
            results.append(
                {
                    "name": f"cli-contract-{name}",
                    "status": "expected_failure",
                    "detail": "; ".join(probes[name]["reasons"]),
                }
            )
    if any(not item["ok"] for item in probes.values()):
        report = summarize(results)
        report["mode"] = mode
        if implementation:
            report["implementation"] = implementation
        report["probes"] = {
            name: {"ok": item["ok"], "reasons": item["reasons"], "version": item["version"]}
            for name, item in probes.items()
        }
        write_report(report_path, report)
        return report

    versions = {name: item["version"] for name, item in probes.items()}
    if is_self_mode(mode):
        left = implementation if implementation in versions else next(iter(versions))
        right = left
    else:
        left = next(iter(versions))
        right = [name for name in versions if name != left][0]
    left_draft = versions[left]["protocol"]
    right_draft = versions[right]["protocol"]
    selected = select_scenarios(
        manifest, mode=mode, left_draft=left_draft, right_draft=right_draft
    )
    ctx = {
        "workdir": str(workdir),
        "bins": bins,
        "left": left,
        "right": right,
    }
    for scenario in selected:
        if scenario.get("gate") in ("unsupported", "skip"):
            results.append(
                {
                    "name": scenario["name"],
                    "status": "n/a",
                    "detail": "scenario min_draft is newer than a pinned draft",
                }
            )
            continue
        if scenario.get("declared") and not scenario.get("phase1_interop") and mode == "interop":
            if not both_support(left_draft, right_draft, scenario["min_draft"]):
                results.append(
                    {
                        "name": scenario["name"],
                        "status": "n/a",
                        "detail": "declared scenario waits for both drafts",
                    }
                )
                continue
        try:
            execute(scenario, ctx)
            results.append({"name": scenario["name"], "status": "pass"})
        except Exception as exc:  # noqa: BLE001 - scenario failures become report rows
            status = "fail" if scenario.get("required") else "fail"
            results.append({"name": scenario["name"], "status": status, "detail": str(exc)})

    api_status = live_api_status(api_base)
    results.append(
        {
            "name": "live-api",
            "status": "n/a" if api_status == "n/a" else "fail",
            "detail": "HTTP API is not served yet" if api_status == "n/a" else "live API checks are required once the API is served",
        }
    )
    if api_status == "required":
        # Serving the API makes the checks required. A missing cross-check is a fail
        # until the implementation answers the endpoints.
        results[-1]["status"] = "fail"
        results[-1]["detail"] = "API is reachable; endpoint cross-check is not yet implemented in this run"

    report = summarize(results)
    report["mode"] = mode
    if implementation:
        report["implementation"] = implementation
    report["drafts"] = {"left": left_draft, "right": right_draft}
    write_report(report_path, report)
    return report

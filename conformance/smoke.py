# SPDX-License-Identifier: GPL-2.0-only
"""Unprivileged smoke run against draft.22 CLI stubs."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path

from conformance.invoke import daemon_run
from conformance.probe import probe_binary
from conformance.runner import run_harness
from conformance.snapshot import load_snapshot

STUB = Path(__file__).resolve().parent / "tests" / "fake_impl.py"


def install_stub(directory: Path, name: str, *, role: str, implementation: str, protocol: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import os, runpy\n"
        f"os.environ['FAKE_ROLE'] = {role!r}\n"
        f"os.environ['FAKE_IMPL'] = {implementation!r}\n"
        f"os.environ['FAKE_PROTOCOL'] = {protocol!r}\n"
        f"runpy.run_path({str(STUB)!r}, run_name='__main__')\n",
        encoding="utf-8",
    )
    path.chmod(0o755)
    return path


def exercise_snapshot(daemon: Path, work: Path) -> None:
    config = work / "smoke.json"
    metrics = work / "smoke-metrics.json"
    config.write_text('{"site_id": 1}\n', encoding="utf-8")
    proc = subprocess.Popen(daemon_run(str(daemon), str(config), str(metrics)))
    try:
        deadline = time.time() + 5
        while time.time() < deadline and not metrics.exists():
            time.sleep(0.05)
        os.kill(proc.pid, signal.SIGUSR1)
        deadline = time.time() + 5
        while time.time() < deadline:
            if metrics.exists():
                snap = load_snapshot(metrics)
                unlabeled = [
                    sample
                    for sample in snap["series"]
                    if sample["name"] == "octovpn_start_time_seconds"
                ]
                if unlabeled and unlabeled[0]["labels"] == {}:
                    return
            time.sleep(0.05)
        raise TimeoutError("stub snapshot with labels {} was not written")
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def smoke_execute(scenario: dict, ctx: dict) -> None:
    daemon = Path(ctx["bins"]["octovpn"]["daemon"])
    proc = subprocess.run(
        [str(daemon), "version", "--json"],
        check=True,
        text=True,
        capture_output=True,
    )
    if "commit" not in proc.stdout:
        raise RuntimeError("stub version --json omitted commit")
    if not scenario.get("name"):
        raise RuntimeError("scenario missing name")


def run_smoke(workdir: Path) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    daemon = install_stub(
        workdir / "bin",
        "octovpn",
        role="daemon",
        implementation="octovpn",
        protocol="v1.0.0-draft.21",
    )
    peer = install_stub(
        workdir / "bin",
        "octovpn-peer",
        role="peer",
        implementation="octovpn",
        protocol="v1.0.0-draft.21",
    )
    probed = probe_binary(daemon, peer)
    if not probed["ok"]:
        raise RuntimeError("stub probe failed: " + "; ".join(probed["reasons"]))
    exercise_snapshot(daemon, workdir)
    report = run_harness(
        mode="go-only",
        workdir=workdir,
        report_path=workdir / "smoke-report.json",
        bins={"octovpn": {"daemon": daemon, "peer": peer}},
        ci=False,
        privilege_check=lambda ci: None,
        execute=smoke_execute,
    )
    if report["status"] != "pass":
        raise RuntimeError(f"smoke report status {report['status']}")
    if not (workdir / "smoke-report.json").is_file():
        raise RuntimeError("smoke report was not written")

    old_daemon = install_stub(
        workdir / "bin-old",
        "octovpn",
        role="daemon",
        implementation="octovpn",
        protocol="v1.0.0-draft.8",
    )
    old_peer = install_stub(
        workdir / "bin-old",
        "octovpn-peer",
        role="peer",
        implementation="octovpn",
        protocol="v1.0.0-draft.8",
    )
    gated = run_harness(
        mode="go-only",
        workdir=workdir / "old",
        report_path=workdir / "smoke-gated.json",
        bins={"octovpn": {"daemon": old_daemon, "peer": old_peer}},
        ci=False,
        privilege_check=lambda ci: None,
        execute=smoke_execute,
    )
    if gated["status"] != "pass":
        raise RuntimeError("draft gating did not skip scenarios above the pinned draft")
    if not any(item.get("status") == "n/a" and item.get("name") == "handshake-ipv4" for item in gated["results"]):
        raise RuntimeError("gated report did not skip scenarios above the pinned draft")
    if any(item.get("name", "").startswith("tcp-") and item.get("status") != "n/a" for item in gated["results"]):
        raise RuntimeError("TCP scenarios ran against a draft below draft.24")
    return report

# SPDX-License-Identifier: GPL-2.0-only
"""Probe a built binary for the proposed CLI contract."""

from __future__ import annotations

import subprocess
from pathlib import Path

from conformance.invoke import cli_contract_error, daemon_version, parse_version_json


def run_text(cmd: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)


def probe_binary(daemon: Path, peer: Path) -> dict:
    reasons: list[str] = []
    version = None
    try:
        proc = run_text(daemon_version(str(daemon)))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "reasons": [f"version --json failed: {exc}"], "version": None}
    if proc.returncode != 0:
        reasons.append(
            "version --json exited "
            f"{proc.returncode}: {(proc.stderr or proc.stdout).strip()}"
        )
    else:
        try:
            version = parse_version_json(proc.stdout)
        except (ValueError, TypeError) as exc:
            reasons.append(f"version --json is not the contract object: {exc}")
    help_proc = run_text([str(daemon), "help"])
    help_text = (help_proc.stdout or "") + (help_proc.stderr or "")
    daemon_reason = cli_contract_error(help_text, "daemon")
    if daemon_reason:
        reasons.append(daemon_reason)
    peer_help = run_text([str(peer), "help"])
    peer_text = (peer_help.stdout or "") + (peer_help.stderr or "")
    peer_reason = cli_contract_error(peer_text, "peer")
    if peer_reason:
        reasons.append(peer_reason)
    return {"ok": not reasons, "reasons": reasons, "version": version}

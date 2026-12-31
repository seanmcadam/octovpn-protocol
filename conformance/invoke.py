# SPDX-License-Identifier: GPL-2.0-only
"""CLI invocation for the draft.22 contract proposed in PR #42.

Keep every binary argument in this module. If the CLI review changes a
flag, update this file only.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BinarySet:
    implementation: str
    daemon: str
    peer: str
    config_tool: str


BINARIES = {
    "octovpn": BinarySet("octovpn", "octovpn", "octovpn-peer", "octovpncfg"),
    "octorsvpn": BinarySet("octorsvpn", "octorsvpn", "octorsvpn-peer", "octorsvpncfg"),
}


def binaries_for(implementation: str) -> BinarySet:
    try:
        return BINARIES[implementation]
    except KeyError as exc:
        raise ValueError(f"unknown implementation {implementation!r}") from exc


def daemon_run(daemon: str, config: str, metrics: str | None = None) -> list[str]:
    cmd = [daemon, "run", "--config", config]
    if metrics:
        cmd.extend(["--metrics", metrics])
    return cmd


def daemon_version(daemon: str) -> list[str]:
    return [daemon, "version", "--json"]


def peer_run(
    peer: str,
    *,
    mode: str,
    site_id: int,
    peer_site_id: int,
    metrics: str,
    listen: str | None = None,
    remote: str | None = None,
    family: str | None = None,
) -> list[str]:
    if (listen is None) == (remote is None):
        raise ValueError("peer requires exactly one of listen or remote")
    cmd = [
        peer,
        "--mode",
        mode,
        "--site-id",
        str(site_id),
        "--peer-site-id",
        str(peer_site_id),
        "--metrics",
        metrics,
    ]
    if listen is not None:
        cmd.extend(["--listen", listen])
    if remote is not None:
        cmd.extend(["--remote", remote])
    if family is not None:
        cmd.extend(["--family", family])
    return cmd


def parse_version_json(text: str) -> dict[str, str]:
    import json

    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("version --json must be an object")
    missing = [
        key
        for key in ("implementation", "version", "protocol", "commit")
        if key not in data
    ]
    if missing:
        raise ValueError(f"version --json missing {missing}")
    return {
        "implementation": str(data["implementation"]),
        "version": str(data["version"]),
        "protocol": str(data["protocol"]),
        "commit": str(data["commit"]),
    }


def cli_contract_error(help_text: str, role: str) -> str | None:
    """Return a reason when help text does not show the proposed contract."""
    if role == "daemon":
        if "--config" not in help_text:
            return "daemon help does not document --config"
        if "run --config" not in help_text and "run" in help_text and "--config FILE" not in help_text:
            return "daemon help does not document run --config FILE"
        return None
    if role == "peer":
        if "--metrics" not in help_text:
            return "peer help does not document --metrics"
        if "--site-id" not in help_text or "--peer-site-id" not in help_text:
            return "peer help does not document --site-id and --peer-site-id"
        return None
    return f"unknown role {role}"

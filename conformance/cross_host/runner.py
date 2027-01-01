# SPDX-License-Identifier: GPL-2.0-only
"""Cross-host run orchestration."""

from __future__ import annotations

import time
from pathlib import Path

from conformance.cross_host.inventory import assign_roles, require_ready
from conformance.cross_host.manifest import load_manifest, select_scenarios
from conformance.cross_host.scenarios import run_scenario
from conformance.cross_host.session import HostSession
from conformance.draft import draft_number
from conformance.report import summarize, write_report


def decide_compatibility(left: dict, right: dict) -> dict:
    """Higher protocol draft decides. Equal drafts keep both pins."""
    left_n = draft_number(left["protocol"])
    right_n = draft_number(right["protocol"])
    if left_n > right_n:
        decider = left
    elif right_n > left_n:
        decider = right
    else:
        decider = left
    return {
        "decider": decider["implementation"],
        "protocol": decider["protocol"],
        "left": left,
        "right": right,
    }


def make_sessions(inventory: dict, roles: dict, transport) -> tuple[HostSession, HostSession]:
    workdir = inventory["workdir"]
    api = inventory["ports"]["api"]
    sudo = inventory["sudo"]
    server = HostSession(
        name=roles["server_name"],
        host=roles["server"],
        transport=transport,
        workdir=workdir,
        sudo=sudo,
        api_port=api,
    )
    client = HostSession(
        name=roles["client_name"],
        host=roles["client"],
        transport=transport,
        workdir=workdir,
        sudo=sudo,
        api_port=api,
    )
    return server, client


def run_cross_host(
    *,
    inventory: dict,
    transport,
    report_path: Path,
    swap: bool = False,
    dry_run: bool = False,
    clock=time.time,
    sleeper=time.sleep,
    execute=run_scenario,
) -> dict:
    if not dry_run:
        require_ready(inventory)
    roles = assign_roles(inventory, swap=swap)
    server, client = make_sessions(inventory, roles, transport)
    results: list[dict] = []
    versions = {}
    try:
        for session in (server, client):
            session.prepare()
            session.build()
            info = session.version()
            if info["implementation"] != session.implementation:
                raise RuntimeError(
                    f"{session.name}: version --json implementation "
                    f"{info['implementation']!r} != {session.implementation!r}"
                )
            versions[session.implementation] = info
        handshake = decide_compatibility(
            versions[roles["server_impl"]], versions[roles["client_impl"]]
        )
        left_draft = versions[roles["server_impl"]]["protocol"]
        right_draft = versions[roles["client_impl"]]["protocol"]
        selected = select_scenarios(load_manifest(), left_draft, right_draft)
        ctx = {
            "inventory": inventory,
            "roles": roles,
            "server": server,
            "client": client,
            "clock": clock,
            "sleeper": sleeper,
            "dry_run": dry_run,
        }
        for scenario in selected:
            if scenario.get("gate") == "skip":
                results.append(
                    {
                        "name": scenario["name"],
                        "status": "n/a",
                        "detail": "scenario waits for both drafts",
                    }
                )
                continue
            if dry_run:
                try:
                    execute(scenario, ctx)
                    results.append(
                        {
                            "name": scenario["name"],
                            "status": "n/a",
                            "detail": "dry-run",
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    results.append(
                        {
                            "name": scenario["name"],
                            "status": "n/a",
                            "detail": f"dry-run: {exc}",
                        }
                    )
                finally:
                    server.restore()
                    client.restore()
                continue
            try:
                execute(scenario, ctx)
                row = {"name": scenario["name"], "status": "pass"}
                if ctx.get("last_snapshots"):
                    row["snapshots"] = {
                        "server": ctx["last_snapshots"]["server"].get("generated_at"),
                        "client": ctx["last_snapshots"]["client"].get("generated_at"),
                    }
                results.append(row)
            except Exception as exc:  # noqa: BLE001 - scenario failures become report rows
                results.append(
                    {"name": scenario["name"], "status": "fail", "detail": str(exc)}
                )
            finally:
                server.restore()
                client.restore()
        payloads = ctx.get("mtu_payload") or {}
        if "ipv4" in payloads and "ipv6" in payloads:
            gap = payloads["ipv4"] - payloads["ipv6"]
            if gap != 20:
                results.append(
                    {
                        "name": "mtu-family-gap",
                        "status": "fail",
                        "detail": (
                            f"IPv6 payload MTU {payloads['ipv6']} is not 20 bytes "
                            f"below IPv4 {payloads['ipv4']}"
                        ),
                    }
                )
            else:
                results.append({"name": "mtu-family-gap", "status": "pass"})
    finally:
        server.restore()
        client.restore()

    report = summarize(results)
    if dry_run and report["status"] == "pass" and report["failed"] == 0:
        report["status"] = "pass"
    report["mode"] = "cross-host"
    report["swap"] = swap
    report["dry_run"] = dry_run
    report["roles"] = {
        "server": roles["server_name"],
        "client": roles["client_name"],
        "server_impl": roles["server_impl"],
        "client_impl": roles["client_impl"],
    }
    if versions:
        report["drafts"] = {
            "server": versions[roles["server_impl"]]["protocol"],
            "client": versions[roles["client_impl"]]["protocol"],
        }
        report["versions"] = versions
        report["compatibility"] = handshake
    write_report(report_path, report)
    return report

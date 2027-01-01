# SPDX-License-Identifier: GPL-2.0-only
"""Metric assertions for cross-host scenarios."""

from __future__ import annotations

from conformance.snapshot import SnapshotError, series_value, validate_snapshot

QUALITY_VALUE = {
    "up": 0,
    "minor": 1,
    "degraded": 2,
    "major": 3,
    "down": 4,
}

FLOOR = {"ipv4": 576, "ipv6": 1280}


def parse_metrics(data: object) -> dict:
    return validate_snapshot(data)


def path_labels(path: str, family: str) -> dict:
    return {"path": path, "family": family}


def quality_matches(band: str, loss: float, quality: float) -> bool:
    if band == "up":
        return loss <= 0.002 and quality == 0
    if band == "minor":
        return 0.002 < loss < 0.007 and quality == 1
    if band == "degraded":
        return 0.007 <= loss < 0.020 and quality == 2
    if band == "major":
        return 0.020 <= loss < 0.050 and quality == 3
    if band == "down":
        return loss >= 0.050 and quality == 4
    raise ValueError(f"unknown quality band {band}")


def require_series(snapshot: dict, name: str, labels: dict | None = None) -> float:
    return series_value(snapshot, name, labels)


def handshake_ok(snapshot: dict, path: str = "wan") -> None:
    state = require_series(snapshot, "path_state", {"path": path})
    if state != 3:
        raise AssertionError(f"path_state {state} != Up")


def data_ok(client: dict, server: dict, family: str) -> None:
    handshake_ok(client)
    handshake_ok(server)
    sent = require_series(client, "gen_sent_total", {"endpoint": "gen0", "family": family})
    recv = require_series(client, "gen_received_total", {"endpoint": "gen0", "family": family})
    bounced = require_series(server, "loop_bounced_total", {"endpoint": "loop0"})
    if sent < 10:
        raise AssertionError(f"gen_sent_total {sent} < 10")
    if recv < 10:
        raise AssertionError(f"gen_received_total {recv} < 10")
    if bounced < 10:
        raise AssertionError(f"loop_bounced_total {bounced} < 10")
    rtt = require_series(client, "path_rtt_seconds", path_labels("wan", family))
    gen_rtt = require_series(client, "gen_rtt_seconds", {"endpoint": "gen0"})
    if rtt <= 0:
        raise AssertionError("path_rtt_seconds must be a positive RTT")
    if gen_rtt <= 0:
        raise AssertionError("gen_rtt_seconds must be a positive RTT")


def multipath_ok(client: dict, server: dict, family: str) -> None:
    handshake_ok(client, "wan")
    handshake_ok(client, "wan2")
    handshake_ok(server, "wan")
    handshake_ok(server, "wan2")
    data_ok_partial = require_series(
        client, "gen_received_total", {"endpoint": "gen0", "family": family}
    )
    if data_ok_partial < 10:
        raise AssertionError("multipath generator received fewer than 10 replies")
    copies = require_series(client, "sched_copies_sent_total", {"path": "wan2"})
    copies += require_series(client, "sched_copies_sent_total", {"path": "wan"})
    dups = require_series(server, "dedup_duplicates_total", {"site": client_site_name(server)})
    accepted = require_series(server, "dedup_accepted_total", {"site": client_site_name(server)})
    if copies < 1 and dups < 1:
        raise AssertionError("N+1 produced neither redundant copies nor dedup duplicates")
    if accepted < 1:
        raise AssertionError("dedup_accepted_total stayed below 1")
    level = require_series(client, "sched_redundancy_level", {"site": server_site_name(client)})
    if level < 1:
        raise AssertionError(f"sched_redundancy_level {level} < 1 for n+1")


def client_site_name(server_snapshot: dict) -> str:
    # Site label is the configured peer name. Tests and the runner pass
    # snapshots after the runner has already used the inventory host name.
    for sample in server_snapshot["series"]:
        labels = sample.get("labels") or {}
        if sample.get("name") == "dedup_accepted_total" and "site" in labels:
            return labels["site"]
    raise SnapshotError("missing dedup_accepted_total site label")


def server_site_name(client_snapshot: dict) -> str:
    for sample in client_snapshot["series"]:
        labels = sample.get("labels") or {}
        if sample.get("name") == "sched_redundancy_level" and "site" in labels:
            return labels["site"]
    raise SnapshotError("missing sched_redundancy_level site label")


def mtu_ok(snapshot: dict, family: str, link_mtu: int) -> dict:
    labels = path_labels("wan", family)
    tx_state = require_series(snapshot, "path_mtu_state", {"path": "wan", "direction": "tx"})
    rx_state = require_series(snapshot, "path_mtu_state", {"path": "wan", "direction": "rx"})
    if tx_state != 2:
        raise AssertionError(f"path_mtu_state tx {tx_state} != Confirmed")
    if rx_state != 2:
        raise AssertionError(f"path_mtu_state rx {rx_state} != Confirmed")
    overhead = 28 if family == "ipv4" else 48
    expect_tx = min(1500, link_mtu) - overhead
    tx = require_series(snapshot, "path_tx_mtu_bytes", labels)
    rx = require_series(snapshot, "path_rx_mtu_bytes", labels)
    payload = require_series(snapshot, "path_tx_payload_mtu_bytes", labels)
    floor = require_series(snapshot, "site_mtu_floor_bytes", {"site": _site_label(snapshot, "site_mtu_floor_bytes")})
    below = require_series(snapshot, "path_below_mtu_floor", {"path": "wan"})
    if tx > expect_tx:
        raise AssertionError(f"path_tx_mtu_bytes {tx} exceeds search bound {expect_tx}")
    if rx <= 0:
        raise AssertionError("path_rx_mtu_bytes was not learned")
    want_floor = FLOOR[family]
    if floor != want_floor:
        raise AssertionError(f"site_mtu_floor_bytes {floor} != {want_floor}")
    if payload < want_floor and below != 1:
        raise AssertionError("path below floor was not marked path_below_mtu_floor=1")
    if payload >= want_floor and below != 0:
        raise AssertionError("usable path reported path_below_mtu_floor")
    return {"tx": tx, "rx": rx, "payload": payload, "floor": floor}


def _site_label(snapshot: dict, name: str) -> str:
    for sample in snapshot["series"]:
        labels = sample.get("labels") or {}
        if sample.get("name") == name and "site" in labels:
            return labels["site"]
    raise SnapshotError(f"missing {name} site label")


def underlay_is(snapshot: dict, kind: str, path: str = "wan") -> None:
    value = require_series(snapshot, "path_underlay_info", {"path": path, "kind": kind})
    if value != 1:
        raise AssertionError(f"path_underlay_info {kind} is {value}, want 1")
    handshake_ok(snapshot, path)


def close_ok(snapshot: dict, path: str = "wan") -> None:
    state = require_series(snapshot, "path_state", {"path": path})
    if state != 0:
        raise AssertionError(f"path_state {state} != Down after Close code 0")

# SPDX-License-Identifier: GPL-2.0-only
"""Canned SSH replies for dry-run and unit tests."""

from __future__ import annotations

import json
from dataclasses import dataclass, field


def series(name: str, value: float, labels: dict | None = None, typ: str = "gauge") -> dict:
    return {"name": name, "type": typ, "labels": labels or {}, "value": value}


@dataclass
class FakeCluster:
    """Two-host state machine that answers remote commands."""

    protocol: str = "v1.0.0-draft.26"
    family: str = "ipv4"
    underlay: str = "udp"
    peer_server: str = "core1"
    peer_client: str = "desktop2"
    hosts: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name, impl in (("desktop2", "octovpn"), ("core1", "octorsvpn")):
            self.hosts.setdefault(
                name,
                {
                    "implementation": impl,
                    "running": False,
                    "udp_dropped": False,
                    "loss": 0.0,
                    "link_mtu": 1500,
                    "pid": 4000 + len(self.hosts),
                },
            )

    def version_json(self, host: str) -> str:
        impl = self.hosts[host]["implementation"]
        return json.dumps(
            {
                "implementation": impl,
                "version": "v0.0.0-test",
                "protocol": self.protocol,
                "commit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            }
        )

    def snapshot(self, host: str) -> dict:
        state = self.hosts[host]
        peer = self.peer_client if host == self.peer_server else self.peer_server
        running_peer = self.hosts[self.peer_server]["running"] and self.hosts[self.peer_client]["running"]
        dropped = state["udp_dropped"] or self.hosts[self.peer_server]["udp_dropped"] or self.hosts[self.peer_client]["udp_dropped"]
        loss = max(state["loss"], self.hosts[self.peer_server]["loss"], self.hosts[self.peer_client]["loss"])
        up = state["running"] and running_peer and loss < 100
        path_state = 3 if up else 0
        quality = 0
        ratio = 0.0
        if up and loss >= 10:
            quality, ratio = 4, 0.10
        elif up and loss >= 3:
            quality, ratio = 3, 0.03
        elif up and loss >= 1.2:
            quality, ratio = 2, 0.012
        elif up and loss >= 0.4:
            quality, ratio = 1, 0.004
        underlay = "tcp" if dropped or self.underlay == "tcp" else "udp"
        overhead = 28 if self.family == "ipv4" else 48
        tx = min(1500, state["link_mtu"]) - overhead
        payload = tx - 32
        floor = 1280 if self.family == "ipv6" else 576
        samples = [
            series("path_state", path_state, {"path": "wan"}),
            series("path_state", path_state, {"path": "wan2"}),
            series("path_quality", quality if up else 4, {"path": "wan"}),
            series("path_loss_ratio", ratio, {"path": "wan", "family": self.family}),
            series("path_rtt_seconds", 0.002, {"path": "wan", "family": self.family}),
            series("path_underlay_info", 1 if underlay == "udp" else 0, {"path": "wan", "kind": "udp"}),
            series("path_underlay_info", 1 if underlay == "tcp" else 0, {"path": "wan", "kind": "tcp"}),
            series("path_fallbacks_total", 1 if dropped else 0, {"path": "wan", "family": self.family}, "counter"),
            series("path_udp_returns_total", 0 if dropped else 1, {"path": "wan", "family": self.family}, "counter"),
            series("path_mtu_state", 2 if up else 0, {"path": "wan", "direction": "tx"}),
            series("path_mtu_state", 2 if up else 0, {"path": "wan", "direction": "rx"}),
            series("path_tx_mtu_bytes", tx, {"path": "wan", "family": self.family}),
            series("path_rx_mtu_bytes", tx, {"path": "wan", "family": self.family}),
            series("path_tx_payload_mtu_bytes", payload, {"path": "wan", "family": self.family}),
            series("path_below_mtu_floor", 0, {"path": "wan"}),
            series("site_mtu_floor_bytes", floor, {"site": peer}),
            series("site_packets_routed_total", 20 if up else 0, {"site": peer}, "counter"),
            series("gen_sent_total", 20 if up else 0, {"endpoint": "gen0", "family": self.family}, "counter"),
            series("gen_received_total", 20 if up else 0, {"endpoint": "gen0", "family": self.family}, "counter"),
            series("gen_rtt_seconds", 0.003, {"endpoint": "gen0"}),
            series("loop_bounced_total", 20 if up else 0, {"endpoint": "loop0"}, "counter"),
            series("sched_copies_sent_total", 10 if up else 0, {"path": "wan"}, "counter"),
            series("sched_copies_sent_total", 10 if up else 0, {"path": "wan2"}, "counter"),
            series("sched_redundancy_level", 1, {"site": peer}),
            series("dedup_accepted_total", 20 if up else 0, {"site": peer}, "counter"),
            series("dedup_duplicates_total", 10 if up else 0, {"site": peer}, "counter"),
            series("underlay_reconnects_total", 1, {"path": "wan", "family": self.family}, "counter"),
        ]
        return {
            "generated_at": "2027-01-01T00:00:00Z",
            "version": "v0.0.0-test",
            "series": samples,
        }

    def reply(self, host: str, remote: str, stdin: str | None) -> dict:
        state = self.hosts[host]
        if "version --json" in remote or "version" in remote and "--json" in remote:
            return {"stdout": self.version_json(host)}
        if "curl " in remote and "/api/v1/metrics" in remote:
            return {"stdout": json.dumps(self.snapshot(host))}
        if remote.startswith("cat ") and remote.endswith("/mtu"):
            return {"stdout": f"{state['link_mtu']}\n"}
        if "daemon.pid" in remote and remote.startswith("cat "):
            return {"stdout": f"{state['pid']}\n"}
        if "metrics.json" in remote and "cat " in remote:
            return {"stdout": json.dumps(self.snapshot(host))}
        if "nohup " in remote:
            state["running"] = True
            return {"stdout": ""}
        if "kill -TERM" in remote:
            state["running"] = False
            return {"stdout": "0\n"}
        if "nft -f" in remote or (stdin and "meta l4proto udp drop" in (stdin or "")):
            state["udp_dropped"] = True
            return {"stdout": ""}
        if "nft delete table" in remote:
            state["udp_dropped"] = False
            return {"stdout": ""}
        if "netem" in remote and "loss" in remote:
            # last token like 10%
            for part in remote.split():
                if part.endswith("%"):
                    state["loss"] = float(part[:-1])
            return {"stdout": ""}
        if "tc qdisc del" in remote:
            state["loss"] = 0.0
            return {"stdout": ""}
        if remote.startswith("cat > "):
            if stdin and '"family": "ipv6"' in stdin:
                self.family = "ipv6"
            elif stdin and '"family": "ipv4"' in stdin:
                self.family = "ipv4"
            if stdin and '"underlay": "tcp"' in stdin:
                self.underlay = "tcp"
            elif stdin and '"underlay": "udp"' in stdin:
                self.underlay = "udp"
            if stdin and '"role": "server"' in stdin:
                self.peer_server = host
            if stdin and '"role": "client"' in stdin:
                self.peer_client = host
            return {"stdout": ""}
        return {"stdout": ""}


def handler_for(cluster: FakeCluster):
    def handle(host: str, remote: str, stdin: str | None) -> dict:
        return cluster.reply(host, remote, stdin)

    return handle

# SPDX-License-Identifier: GPL-2.0-only
"""Live scenario execution."""

from __future__ import annotations

import time
from pathlib import Path

from conformance import netns
from conformance.config import daemon_config, write_config
from conformance.invoke import daemon_run, peer_run
from conformance.process import read_pid, snapshot_now, start_in_netns, stop_process
from conformance.snapshot import SnapshotError, load_snapshot, series_value


FAMILY_ADDR = {
    "ipv4": ("192.0.2.1", "192.0.2.2", "2001:db8::1", "2001:db8::2"),
    "ipv6": ("192.0.2.1", "192.0.2.2", "2001:db8::1", "2001:db8::2"),
    "dual": ("192.0.2.1", "192.0.2.2", "2001:db8::1", "2001:db8::2"),
}


def path_labels(family: str) -> dict:
    return {"path": "wan", "family": family if family != "dual" else "ipv4"}


LOSS_SETTLE_SECONDS = 100.0
LOSS_SAMPLE_SECONDS = 180.0
LOSS_RESTORE_SECONDS = 40.0
PATH_UP = 3
QUALITY_UP = 0
QUALITY_DOWN = 4


def loss_band_matches(band: str, loss: float, quality: float, state: float = PATH_UP) -> bool:
    if band == "down":
        # A path that is neither Up nor Probing reports quality DOWN.
        if state != PATH_UP:
            return quality == QUALITY_DOWN
        return loss >= 0.050 and quality == QUALITY_DOWN
    if band == "major":
        return 0.020 <= loss < 0.050 and quality == 3
    raise ValueError(f"unknown loss band {band}")


def wait_loss_band(
    *,
    sample,
    band: str,
    settle_seconds: float = LOSS_SETTLE_SECONDS,
    sample_seconds: float = LOSS_SAMPLE_SECONDS,
    clock=time.time,
    sleeper=time.sleep,
) -> tuple[float, float]:
    """Wait for the 1000-ping window, then sample until the band matches.

    MAJOR_LOSS requires lifecycle Up. Until the 1000-ping window is
    full the path pings at 10 per second; after that, MAJOR_LOSS pings
    at 20 per second. At either rate, Down needs 3 s of total silence,
    which 3% loss almost never produces. The 100 s settle fills the
    window at the usable rate. DOWN-band settle may see lifecycle Down
    and reconnect; quality DOWN is then the pass condition. Sampling
    starts only after settle_seconds and continues until sample_seconds.
    A single read at settle_seconds can still mix pre-loss pings into
    the window.
    """
    start = clock()
    deadline = start + sample_seconds
    last_loss = None
    last_quality = None
    require_up = band != "down"
    while clock() < deadline:
        loss, quality, state = sample()
        last_loss = loss
        last_quality = quality
        if require_up and state != PATH_UP:
            raise AssertionError(f"path_state={state} during loss settle, want Up")
        if clock() - start >= settle_seconds and loss_band_matches(
            band, loss, quality, state
        ):
            return loss, quality
        sleeper(1)
    raise AssertionError(
        f"loss {last_loss} quality {last_quality} is not {band} after {sample_seconds:.0f}s"
    )


def wait_loss_restore(
    *,
    sample,
    timeout: float = LOSS_RESTORE_SECONDS,
    clock=time.time,
    sleeper=time.sleep,
) -> tuple[float, float]:
    """After DOWN-band netem is removed, require lifecycle Up.

    A path that went Down reconnects into a new ping session, so quality
    MUST also be UP. A path that stayed Up still holds the 10% losses in
    the 1000-ping window and pings once every 5 s in quality DOWN, so
    band UP cannot arrive inside the restore timeout.
    """
    deadline = clock() + timeout
    last_quality = None
    last_state = None
    saw_down = False
    while clock() < deadline:
        _loss, quality, state = sample()
        last_quality = quality
        last_state = state
        if state != PATH_UP:
            saw_down = True
        elif quality == QUALITY_UP or not saw_down:
            return state, quality
        sleeper(1)
    want = "Up and band UP" if saw_down else "Up"
    raise AssertionError(
        f"path_state={last_state} quality={last_quality} after restore, want {want}"
    )


def wait_path_up(metrics: Path, pid: int, family: str, timeout: float) -> dict:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            snapshot_now(pid, metrics)
            snap = load_snapshot(metrics)
            state = series_value(snap, "path_state", {"path": "wan"})
            if state == 3:
                return snap
            last = state
        except (SnapshotError, TimeoutError, OSError, ProcessLookupError):
            pass
        time.sleep(0.5)
    raise TimeoutError(f"path_state did not reach Up; last={last}")


def run_live_scenario(scenario: dict, ctx: dict) -> None:
    if scenario["name"] == "mtu-family-gap":
        payloads = {}
        for family in ("ipv4", "ipv6"):
            sub = dict(scenario)
            sub["name"] = f"mtu-family-gap-{family}"
            sub["families"] = [family]
            run_live_scenario(sub, ctx)
            payloads[family] = ctx["mtu_payload"][family]
        if payloads["ipv4"] - payloads["ipv6"] != 20:
            raise AssertionError(
                f"IPv6 payload MTU {payloads['ipv6']} is not 20 bytes below IPv4 {payloads['ipv4']}"
            )
        return
    family = scenario["families"][0]
    work = Path(ctx["workdir"]) / scenario["name"]
    work.mkdir(parents=True, exist_ok=True)
    token = scenario["name"].replace("-", "")[:8]
    ns_a = f"oca{token}"
    ns_b = f"ocb{token}"
    mtu = 1280 if scenario["name"].startswith("mtu-1280") else 1500
    server_impl = scenario.get("server", ctx["left"])
    client_impl = scenario.get("client", ctx["right"])
    server = ctx["bins"][server_impl]
    client = ctx["bins"][client_impl]
    procs = []
    try:
        netns.setup_veth(ns_a, ns_b, family if family != "dual" else "dual", mtu=mtu)
        a_v4, b_v4, a_v6, b_v6 = FAMILY_ADDR[family]
        server_cfg = work / "server.json"
        client_cfg = work / "client.json"
        server_metrics = work / "server-metrics.json"
        client_metrics = work / "client-metrics.json"
        underlay = "tcp" if scenario["kind"] in ("tcp-handshake", "tcp-data") else "udp"
        fallback = "tcp" if scenario["kind"] == "fallback" else ""
        write_config(
            server_cfg,
            daemon_config(
                site_id=200,
                peer_id=100,
                peer_name="client",
                role="server",
                family=family,
                local_v4=b_v4,
                local_v6=b_v6,
                remote_v4=a_v4,
                remote_v6=a_v6,
                state_dir=str(work / "server-state"),
                endpoint="loop",
                underlay=underlay,
                fallback=fallback,
            ),
        )
        write_config(
            client_cfg,
            daemon_config(
                site_id=100,
                peer_id=200,
                peer_name="server",
                role="client",
                family=family,
                local_v4=a_v4,
                local_v6=a_v6,
                remote_v4=b_v4,
                remote_v6=b_v6,
                state_dir=str(work / "client-state"),
                endpoint="generator",
                underlay=underlay,
                fallback=fallback,
            ),
        )
        (work / "server-state").mkdir(exist_ok=True)
        (work / "client-state").mkdir(exist_ok=True)
        server_pid_path = work / "server.pid"
        client_pid_path = work / "client.pid"
        server_proc = start_in_netns(
            ns_b,
            daemon_run(str(server["daemon"]), str(server_cfg), str(server_metrics)),
            work / "server.log",
            server_pid_path,
        )
        client_proc = start_in_netns(
            ns_a,
            daemon_run(str(client["daemon"]), str(client_cfg), str(client_metrics)),
            work / "client.log",
            client_pid_path,
        )
        procs.extend([server_proc, client_proc])
        time.sleep(1)
        if server_proc.poll() is not None or client_proc.poll() is not None:
            raise RuntimeError("daemon exited during startup")
        client_pid = read_pid(client_pid_path)
        snap = wait_path_up(client_metrics, client_pid, family, timeout=30)
        if scenario["kind"] in ("handshake", "tcp-handshake"):
            return
        if scenario["kind"] in ("data", "tcp-data"):
            deadline = time.time() + 20
            while time.time() < deadline:
                snapshot_now(client_pid, client_metrics)
                snap = load_snapshot(client_metrics)
                routed = series_value(snap, "site_packets_routed_total", {"site": "server"})
                if routed >= 10:
                    return
                time.sleep(0.5)
            raise TimeoutError("site_packets_routed_total stayed below 10")
        if scenario["kind"] == "delay":
            netns.add_delay(ns_a, "veth-a", 80)
            time.sleep(8)
            snapshot_now(client_pid, client_metrics)
            snap = load_snapshot(client_metrics)
            rtt = series_value(snap, "path_rtt_seconds", path_labels(family))
            if not 0.060 <= rtt <= 0.150:
                raise AssertionError(f"path_rtt_seconds {rtt} outside [0.060, 0.150]")
            return
        if scenario["kind"] == "loss":
            netns.add_loss(ns_a, "veth-a", int(scenario["loss_percent"]))

            def sample_loss():
                snapshot_now(client_pid, client_metrics)
                snap = load_snapshot(client_metrics)
                return (
                    series_value(snap, "path_loss_ratio", path_labels(family)),
                    series_value(snap, "path_quality", {"path": "wan"}),
                    series_value(snap, "path_state", {"path": "wan"}),
                )

            wait_loss_band(
                sample=sample_loss,
                band=scenario["band"],
                settle_seconds=float(scenario.get("settle_seconds", LOSS_SETTLE_SECONDS)),
                sample_seconds=float(scenario.get("sample_seconds", LOSS_SAMPLE_SECONDS)),
            )
            if scenario["band"] == "down":
                netns.delete_qdisc(ns_a, "veth-a")
                wait_loss_restore(
                    sample=sample_loss,
                    timeout=float(scenario.get("restore_seconds", LOSS_RESTORE_SECONDS)),
                )
            return
        if scenario["kind"] == "restore":
            netns.add_loss(ns_a, "veth-a", 100)
            deadline = time.time() + 40
            down = False
            while time.time() < deadline:
                snapshot_now(client_pid, client_metrics)
                snap = load_snapshot(client_metrics)
                if series_value(snap, "path_state", {"path": "wan"}) == 0:
                    down = True
                    break
                time.sleep(1)
            if not down:
                raise TimeoutError("path_state did not become Down")
            netns.delete_qdisc(ns_a, "veth-a")
            wait_path_up(client_metrics, client_pid, family, timeout=40)
            return
        if scenario["kind"] == "mtu":
            time.sleep(8)
            snapshot_now(client_pid, client_metrics)
            snap = load_snapshot(client_metrics)
            labels = path_labels(family)
            tx = series_value(snap, "path_tx_mtu_bytes", labels)
            payload = series_value(snap, "path_tx_payload_mtu_bytes", labels)
            if scenario["name"].startswith("mtu-1280"):
                expect = 1252 if family == "ipv4" else 1232
                if tx != expect:
                    raise AssertionError(f"path_tx_mtu_bytes {tx} != {expect}")
            if scenario["name"].startswith("mtu-family-gap"):
                ctx.setdefault("mtu_payload", {})[family] = payload
            if scenario["name"].startswith("mtu-drop"):
                subprocess_set_mtu(ns_a, ns_b, 1280)
                deadline = time.time() + 40
                expect = 1252 if family == "ipv4" else 1232
                while time.time() < deadline:
                    snapshot_now(client_pid, client_metrics)
                    snap = load_snapshot(client_metrics)
                    tx = series_value(snap, "path_tx_mtu_bytes", labels)
                    if tx == expect:
                        return
                    time.sleep(1)
                raise TimeoutError(f"MTU drop was not detected; last tx {tx}")
            return
        if scenario["kind"] == "fallback":
            netns.drop_udp(ns_a)
            netns.drop_udp(ns_b)
            deadline = time.time() + 40
            fell_back = False
            while time.time() < deadline:
                snapshot_now(client_pid, client_metrics)
                snap = load_snapshot(client_metrics)
                kind = series_value(snap, "path_underlay_info", {"path": "wan", "kind": "tcp"})
                state = series_value(snap, "path_state", {"path": "wan"})
                if kind == 1 and state == 3:
                    fell_back = True
                    break
                time.sleep(1)
            if not fell_back:
                raise TimeoutError("path did not fall back to TCP")
            netns.allow_udp(ns_a)
            netns.allow_udp(ns_b)
            deadline = time.time() + 150
            while time.time() < deadline:
                snapshot_now(client_pid, client_metrics)
                snap = load_snapshot(client_metrics)
                kind = series_value(snap, "path_underlay_info", {"path": "wan", "kind": "udp"})
                state = series_value(snap, "path_state", {"path": "wan"})
                quality = series_value(snap, "path_quality", {"path": "wan"})
                if kind == 1 and state == 3 and quality == 0:
                    return
                time.sleep(1)
            raise TimeoutError("path did not return to UDP")
        raise ValueError(f"unknown scenario kind {scenario['kind']}")
    finally:
        for proc in procs:
            stop_process(proc)
        netns.teardown(ns_a, ns_b)


def subprocess_set_mtu(ns_a: str, ns_b: str, mtu: int) -> None:
    netns.run_ip(["-n", ns_a, "link", "set", "veth-a", "mtu", str(mtu)])
    netns.run_ip(["-n", ns_b, "link", "set", "veth-b", "mtu", str(mtu)])


def peer_command_example() -> list[str]:
    return peer_run(
        "octovpn-peer",
        mode="loop",
        site_id=200,
        peer_site_id=100,
        metrics="/tmp/peer-metrics.json",
        listen="192.0.2.2:4500",
    )

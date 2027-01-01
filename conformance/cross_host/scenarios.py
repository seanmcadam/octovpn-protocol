# SPDX-License-Identifier: GPL-2.0-only
"""Execute one cross-host scenario against two HostSession objects."""

from __future__ import annotations

import time

from conformance.cross_host.config import daemon_config, dumps
from conformance.cross_host.inventory import second_path_ready
from conformance.cross_host.metrics import (
    close_ok,
    data_ok,
    handshake_ok,
    mtu_ok,
    multipath_ok,
    path_labels,
    quality_matches,
    require_series,
    underlay_is,
)

LOSS_SETTLE_SECONDS = 100.0
LOSS_SAMPLE_SECONDS = 180.0


def wait_until(predicate, *, timeout: float, clock, sleeper, interval: float = 0.5):
    deadline = clock() + timeout
    last = None
    while clock() < deadline:
        last = predicate()
        if last:
            return last
        sleeper(interval)
    raise TimeoutError(f"condition not met after {timeout:.0f}s; last={last!r}")


def wait_loss_band(*, sample, band: str, settle_seconds: float, sample_seconds: float, clock, sleeper):
    start = clock()
    deadline = start + sample_seconds
    last_loss = None
    last_quality = None
    while clock() < deadline:
        loss, quality, state = sample()
        last_loss = loss
        last_quality = quality
        if state != 3:
            raise AssertionError(f"path_state={state} during loss settle, want Up")
        if clock() - start >= settle_seconds and quality_matches(band, loss, quality):
            return loss, quality
        sleeper(1)
    raise AssertionError(
        f"loss {last_loss} quality {last_quality} is not {band} after {sample_seconds:.0f}s"
    )


def second_endpoints(roles: dict, inventory: dict) -> tuple[dict, dict, int]:
    server = roles["server"]
    client = roles["client"]
    udp = inventory["ports"]["udp"]
    s_second = server.get("second_path") or {"kind": "port", "udp_port": udp + 1}
    c_second = client.get("second_path") or {"kind": "port", "udp_port": udp + 1}
    if not second_path_ready(server) or not second_path_ready(client):
        raise RuntimeError(
            "second path NIC/VLAN placeholders are still unset; "
            "use second_path.kind=port or fill nic/ipv4/ipv6"
        )
    kind = s_second.get("kind", "port")
    if kind == "port":
        port = int(s_second.get("udp_port", udp + 1))
        return (
            {"ipv4": server["ipv4"], "ipv6": server["ipv6"], "nic": server["nic"]},
            {"ipv4": client["ipv4"], "ipv6": client["ipv6"], "nic": client["nic"]},
            port,
        )
    return (
        {"ipv4": s_second["ipv4"], "ipv6": s_second["ipv6"], "nic": s_second["nic"]},
        {"ipv4": c_second["ipv4"], "ipv6": c_second["ipv6"], "nic": c_second["nic"]},
        udp,
    )


def write_pair(ctx: dict, scenario: dict) -> None:
    family = scenario["families"][0]
    roles = ctx["roles"]
    inventory = ctx["inventory"]
    underlay = "tcp" if scenario["kind"] == "tcp" else "udp"
    fallback = "tcp" if scenario["kind"] == "fallback" else ""
    multipath = scenario["kind"] == "multipath"
    server_local = {
        "ipv4": roles["server"]["ipv4"],
        "ipv6": roles["server"]["ipv6"],
        "port": inventory["ports"]["udp"],
    }
    client_local = {
        "ipv4": roles["client"]["ipv4"],
        "ipv6": roles["client"]["ipv6"],
        "port": inventory["ports"]["udp"],
    }
    second_server = second_client = None
    second_port = inventory["ports"]["udp"] + 1
    if multipath:
        second_server, second_client, second_port = second_endpoints(roles, inventory)
    server_doc = daemon_config(
        site_id=200,
        peer_id=100,
        peer_name=roles["client_name"],
        role="server",
        family=family,
        local=server_local,
        remote=client_local,
        state_dir=ctx["server"].state_dir,
        endpoint="loop",
        api_port=inventory["ports"]["api"],
        underlay=underlay,
        fallback=fallback,
        multipath=multipath,
        second_local=second_server,
        second_remote=second_client,
        second_port=second_port,
    )
    client_doc = daemon_config(
        site_id=100,
        peer_id=200,
        peer_name=roles["server_name"],
        role="client",
        family=family,
        local=client_local,
        remote=server_local,
        state_dir=ctx["client"].state_dir,
        endpoint="generator",
        api_port=inventory["ports"]["api"],
        underlay=underlay,
        fallback=fallback,
        multipath=multipath,
        second_local=second_client,
        second_remote=second_server,
        second_port=second_port,
    )
    ctx["server"].write_config(dumps(server_doc))
    ctx["client"].write_config(dumps(client_doc))
    ctx["configs"] = {"server": server_doc, "client": client_doc}


def snapshots(ctx: dict) -> tuple[dict, dict]:
    server = ctx["server"].metrics()
    client = ctx["client"].metrics()
    ctx["last_snapshots"] = {"server": server, "client": client}
    return server, client


def wait_up(ctx: dict, path: str = "wan", timeout: float = 30.0) -> tuple[dict, dict]:
    def ready():
        server, client = snapshots(ctx)
        try:
            handshake_ok(server, path)
            handshake_ok(client, path)
            return server, client
        except (AssertionError, Exception):
            return None

    return wait_until(
        ready, timeout=timeout, clock=ctx["clock"], sleeper=ctx["sleeper"]
    )


def run_scenario(scenario: dict, ctx: dict) -> None:
    family = scenario["families"][0]
    clock = ctx["clock"]
    sleeper = ctx["sleeper"]
    write_pair(ctx, scenario)
    ctx["server"].start()
    ctx["client"].start()
    sleeper(1)
    wait_up(ctx)
    if scenario["kind"] == "multipath":
        wait_up(ctx, "wan2")
    kind = scenario["kind"]
    if kind == "handshake":
        return
    if kind in ("data", "tcp"):
        def data_ready():
            server, client = snapshots(ctx)
            try:
                if kind == "tcp":
                    underlay_is(client, "tcp")
                    underlay_is(server, "tcp")
                data_ok(client, server, family)
                return True
            except (AssertionError, Exception):
                return False

        wait_until(data_ready, timeout=20, clock=clock, sleeper=sleeper)
        return
    if kind == "multipath":
        def multi_ready():
            server, client = snapshots(ctx)
            try:
                multipath_ok(client, server, family)
                return True
            except (AssertionError, Exception):
                return False

        wait_until(multi_ready, timeout=30, clock=clock, sleeper=sleeper)
        return
    if kind == "mtu":
        sleeper(8)
        server, client = snapshots(ctx)
        link = min(ctx["client"].link_mtu(), ctx["server"].link_mtu())
        client_mtu = mtu_ok(client, family, link)
        server_mtu = mtu_ok(server, family, link)
        ctx.setdefault("mtu_payload", {})[family] = client_mtu["payload"]
        ctx.setdefault("mtu_server_payload", {})[family] = server_mtu["payload"]
        return
    if kind == "quality":
        nic = ctx["roles"]["client"]["nic"]
        ports = [ctx["inventory"]["ports"]["udp"]]
        loss_percent = float(scenario.get("loss_percent", 0))
        if loss_percent > 0:
            ctx["client"].add_loss(nic, loss_percent, ports, family)

        def sample_loss():
            _server, client = snapshots(ctx)
            return (
                require_series(client, "path_loss_ratio", path_labels("wan", family)),
                require_series(client, "path_quality", {"path": "wan"}),
                require_series(client, "path_state", {"path": "wan"}),
            )

        wait_loss_band(
            sample=sample_loss,
            band=scenario["band"],
            settle_seconds=float(scenario.get("settle_seconds", LOSS_SETTLE_SECONDS)),
            sample_seconds=float(scenario.get("sample_seconds", LOSS_SAMPLE_SECONDS)),
            clock=clock,
            sleeper=sleeper,
        )
        return
    if kind == "liveness":
        nic = ctx["roles"]["client"]["nic"]
        ctx["client"].add_loss(nic, 100, [ctx["inventory"]["ports"]["udp"]], family)

        def is_down():
            _server, client = snapshots(ctx)
            return require_series(client, "path_state", {"path": "wan"}) == 0

        wait_until(is_down, timeout=15, clock=clock, sleeper=sleeper)
        ctx["client"].clear_loss(nic)

        def is_up():
            _server, client = snapshots(ctx)
            return require_series(client, "path_state", {"path": "wan"}) == 3

        wait_until(is_up, timeout=40, clock=clock, sleeper=sleeper)
        return
    if kind == "fallback":
        ctx["client"].drop_udp()
        ctx["server"].drop_udp()

        def fell_back():
            server, client = snapshots(ctx)
            try:
                underlay_is(client, "tcp")
                underlay_is(server, "tcp")
                fallbacks = require_series(
                    client, "path_fallbacks_total", path_labels("wan", family)
                )
                return fallbacks >= 1
            except (AssertionError, Exception):
                return False

        wait_until(fell_back, timeout=60, clock=clock, sleeper=sleeper)
        ctx["client"].allow_udp()
        ctx["server"].allow_udp()

        def returned():
            server, client = snapshots(ctx)
            try:
                underlay_is(client, "udp")
                quality = require_series(client, "path_quality", {"path": "wan"})
                returns = require_series(
                    client, "path_udp_returns_total", path_labels("wan", family)
                )
                return quality == 0 and returns >= 1
            except (AssertionError, Exception):
                return False

        wait_until(returned, timeout=180, clock=clock, sleeper=sleeper)
        return
    if kind == "close":
        code = ctx["server"].stop()
        if code not in (0, None):
            raise AssertionError(f"server exit {code} != 0 after SIGTERM")

        def peer_down():
            _server, client = snapshots(ctx)
            try:
                close_ok(client)
                return True
            except (AssertionError, Exception):
                return False

        wait_until(peer_down, timeout=15, clock=clock, sleeper=sleeper)
        return
    if kind == "restart":
        ctx["client"].stop()
        ctx["client"].start()
        wait_up(ctx, timeout=40)

        def data_ready():
            server, client = snapshots(ctx)
            try:
                data_ok(client, server, family)
                reconnects = require_series(
                    client, "underlay_reconnects_total", path_labels("wan", family)
                )
                return reconnects >= 0
            except (AssertionError, Exception):
                return False

        wait_until(data_ready, timeout=30, clock=clock, sleeper=sleeper)
        return
    raise ValueError(f"unknown scenario kind {kind}")

# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests for the cross-host interoperability runner."""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from conformance.cross_host import config, fake, impair, inventory, manifest, metrics, runner, scenarios, session, ssh
from conformance.cross_host.__main__ import FakeClock, main
from conformance.snapshot import SnapshotError

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "conformance" / "cross_host" / "inventory.example.json"


def filled_inventory() -> dict:
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    replacements = {
        "CHANGE_ME_USER@CHANGE_ME_DESKTOP2": "tester@desktop2",
        "CHANGE_ME_USER@CHANGE_ME_CORE1": "tester@core1",
        "CHANGE_ME_OCTOVPN_SRC": "/src/octovpn",
        "CHANGE_ME_OCTORSVPN_SRC": "/src/octorsvpn",
        "CHANGE_ME_OCTOVPN_REF": "dev",
        "CHANGE_ME_OCTORSVPN_REF": "main",
        "CHANGE_ME_DESKTOP2_IPV4": "test-desktop2-v4",
        "CHANGE_ME_DESKTOP2_IPV6": "test-desktop2-v6",
        "CHANGE_ME_CORE1_IPV4": "test-core1-v4",
        "CHANGE_ME_CORE1_IPV6": "test-core1-v6",
        "CHANGE_ME_DESKTOP2_NIC": "eth-d2",
        "CHANGE_ME_CORE1_NIC": "eth-c1",
        "CHANGE_ME_DESKTOP2_SECOND_NIC": "eth-d2b",
        "CHANGE_ME_DESKTOP2_SECOND_IPV4": "test-desktop2b-v4",
        "CHANGE_ME_DESKTOP2_SECOND_IPV6": "test-desktop2b-v6",
        "CHANGE_ME_CORE1_SECOND_NIC": "eth-c1b",
        "CHANGE_ME_CORE1_SECOND_IPV4": "test-core1b-v4",
        "CHANGE_ME_CORE1_SECOND_IPV6": "test-core1b-v6",
    }

    def walk(value):
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, str):
            return replacements.get(value, value)
        return value

    return inventory.validate_inventory(walk(data))


def make_transport(cluster: fake.FakeCluster | None = None) -> ssh.RecordingTransport:
    cluster = cluster or fake.FakeCluster()
    return ssh.RecordingTransport(
        targets={"desktop2": "tester@desktop2", "core1": "tester@core1"},
        handler=fake.handler_for(cluster),
    )


def run_fake(tmp_path: Path, *, swap: bool = False, dry_run: bool = False, inv: dict | None = None):
    clock = FakeClock()
    transport = make_transport()
    report = runner.run_cross_host(
        inventory=inv or filled_inventory(),
        transport=transport,
        report_path=tmp_path / "cross-host-report.json",
        swap=swap,
        dry_run=dry_run,
        clock=clock.time,
        sleeper=clock.sleep,
    )
    return report, transport


def test_example_inventory_has_placeholders_and_host_names():
    data = inventory.load_inventory(EXAMPLE)
    assert set(data["hosts"]) == {"desktop2", "core1"}
    missing = inventory.placeholders(data)
    assert missing
    with pytest.raises(inventory.InventoryError):
        inventory.require_ready(data)


def test_inventory_validation_errors(tmp_path: Path):
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory([])
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory({})
    base = filled_inventory()
    bad = json.loads(json.dumps(base))
    del bad["hosts"]["core1"]
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["hosts"]["desktop2"]["implementation"] = "octorsvpn"
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["hosts"]["desktop2"] = "nope"
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["hosts"]["desktop2"]["ssh"] = ""
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["hosts"]["desktop2"]["implementation"] = "other"
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["ports"] = "x"
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["ports"] = {"udp": 0, "api": 9100}
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["workdir"] = ""
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    no_second = json.loads(json.dumps(base))
    del no_second["hosts"]["desktop2"]["second_path"]
    inventory.validate_inventory(no_second)
    listed = json.loads(json.dumps(base))
    listed["hosts"]["desktop2"]["notes_list"] = ["CHANGE_ME_LIST"]
    assert "hosts.desktop2.notes_list[0]" in inventory.placeholders(listed)
    bad_json = tmp_path / "bad-inv.json"
    bad_json.write_text("{", encoding="utf-8")
    with pytest.raises(inventory.InventoryError):
        inventory.load_inventory(bad_json)
    bad = json.loads(json.dumps(base))
    bad["hosts"]["desktop2"]["second_path"] = "x"
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["hosts"]["desktop2"]["second_path"] = {"kind": "wifi"}
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["hosts"]["desktop2"]["second_path"] = {"kind": "port", "udp_port": 0}
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    bad = json.loads(json.dumps(base))
    bad["hosts"]["desktop2"]["second_path"] = {"kind": "nic", "nic": "eth1"}
    with pytest.raises(inventory.InventoryError):
        inventory.validate_inventory(bad)
    with pytest.raises(inventory.InventoryError):
        inventory.load_inventory(Path("/no/such/inventory.json"))


def test_assign_roles_and_second_path():
    inv = filled_inventory()
    roles = inventory.assign_roles(inv, swap=False)
    assert roles["server_name"] == "desktop2"
    assert roles["client_impl"] == "octorsvpn"
    swapped = inventory.assign_roles(inv, swap=True)
    assert swapped["server_name"] == "core1"
    assert swapped["server_impl"] == "octorsvpn"
    assert inventory.second_path_ready(inv["hosts"]["desktop2"])
    nic_host = {"second_path": {"kind": "nic", "nic": "CHANGE_ME_NIC", "ipv4": "a", "ipv6": "b"}}
    assert not inventory.second_path_ready(nic_host)
    filled_nic = {"second_path": {"kind": "vlan", "nic": "eth0.10", "ipv4": "a", "ipv6": "b"}}
    assert inventory.second_path_ready(filled_nic)
    assert inventory.second_path_ready({})


def test_config_pretty_and_ipv6_brackets():
    local = {"ipv4": "a", "ipv6": "b", "port": 4500}
    remote = {"ipv4": "c", "ipv6": "d", "port": 4500}
    doc = config.daemon_config(
        site_id=200,
        peer_id=100,
        peer_name="core1",
        role="server",
        family="ipv6",
        local=local,
        remote=remote,
        state_dir="/tmp/state",
        endpoint="loop",
        api_port=9100,
        underlay="udp",
        fallback="tcp",
        multipath=True,
        second_port=4501,
    )
    text = config.dumps(doc)
    assert text.endswith("\n")
    parsed = json.loads(text)
    assert parsed["sites"][0]["paths"][0]["listen"] == "[b]:4500"
    assert parsed["sites"][0]["paths"][1]["name"] == "wan2"
    assert parsed["sites"][0]["scheduler"]["redundancy"] == "n+1"
    client = config.daemon_config(
        site_id=100,
        peer_id=200,
        peer_name="desktop2",
        role="client",
        family="ipv4",
        local=local,
        remote=remote,
        state_dir="/tmp/state",
        endpoint="generator",
        api_port=9100,
        underlay="tcp",
    )
    assert client["sites"][0]["paths"][0]["remote"] == "c:4500"
    assert client["endpoints"][0]["type"] == "generator"
    path = Path("/tmp/cross-host-config-test.json")
    config.write_config(path, client)
    assert path.read_text(encoding="utf-8") == config.dumps(client)
    path.unlink()


def test_impair_rules_use_meta_l4proto_and_netem():
    rules = impair.udp_drop_ruleset_cross_host()
    assert "meta l4proto udp drop" in rules
    assert "table inet ovpn_xh" in rules
    cmds = impair.netem_commands("eth0", 3, [4500], sudo=True, family="ipv4")
    flat = [" ".join(cmd) for cmd in cmds]
    assert any("netem loss 3%" in item for item in flat)
    assert any("dport 4500" in item for item in flat)
    v6 = impair.netem_commands("eth0", 0.4, [4500, 4501], sudo=False, family="ipv6")
    assert any("ip6" in cmd for cmd in v6)
    restore = impair.restore_commands("eth0", sudo=True)
    assert restore[0][:3] == ["sudo", "-n", "nft"]
    assert impair.drop_udp_commands(sudo=False)[0][0] == "nft"
    assert impair.allow_udp_commands(sudo=True)[0][2] == "nft"
    assert impair.clear_netem_commands("eth0", sudo=False)[0][0] == "tc"


def test_quality_bands_and_metric_helpers():
    assert metrics.quality_matches("up", 0.0, 0)
    assert metrics.quality_matches("minor", 0.004, 1)
    assert metrics.quality_matches("degraded", 0.012, 2)
    assert metrics.quality_matches("major", 0.03, 3)
    assert metrics.quality_matches("down", 0.10, 4)
    assert not metrics.quality_matches("up", 0.01, 0)
    with pytest.raises(ValueError):
        metrics.quality_matches("other", 0, 0)
    idle = fake.FakeCluster()
    snap = idle.snapshot("desktop2")
    metrics.parse_metrics(snap)
    idle.hosts["desktop2"]["running"] = True
    idle.hosts["core1"]["running"] = True
    metrics.handshake_ok(idle.snapshot("desktop2"))
    with pytest.raises(AssertionError):
        metrics.handshake_ok({"generated_at": "t", "version": "v", "series": [
            {"name": "path_state", "type": "gauge", "labels": {"path": "wan"}, "value": 0}
        ]})
    cluster = fake.FakeCluster()
    cluster.hosts["desktop2"]["running"] = True
    cluster.hosts["core1"]["running"] = True
    client = cluster.snapshot("core1")
    server = cluster.snapshot("desktop2")
    metrics.data_ok(client, server, "ipv4")
    metrics.multipath_ok(client, server, "ipv4")
    metrics.mtu_ok(client, "ipv4", 1500)
    metrics.underlay_is(client, "udp")
    with pytest.raises(AssertionError):
        metrics.underlay_is(client, "tcp")
    cluster.hosts["core1"]["running"] = False
    down = cluster.snapshot("core1")
    metrics.close_ok(down)
    with pytest.raises(AssertionError):
        metrics.close_ok(client)
    with pytest.raises(SnapshotError):
        metrics.client_site_name({"series": []})
    with pytest.raises(SnapshotError):
        metrics.server_site_name({"series": []})
    with pytest.raises(SnapshotError):
        metrics._site_label({"series": []}, "site_mtu_floor_bytes")


def test_mtu_floor_and_family_payload():
    cluster = fake.FakeCluster()
    cluster.hosts["desktop2"]["running"] = True
    cluster.hosts["core1"]["running"] = True
    cluster.family = "ipv6"
    snap = cluster.snapshot("core1")
    info = metrics.mtu_ok(snap, "ipv6", 1500)
    assert info["floor"] == 1280
    cluster.family = "ipv4"
    v4 = metrics.mtu_ok(cluster.snapshot("core1"), "ipv4", 1500)
    assert v4["payload"] - info["payload"] == 20


def test_manifest_loads_and_gates():
    data = manifest.load_manifest()
    selected = manifest.select_scenarios(data, "v1.0.0-draft.25", "v1.0.0-draft.25")
    assert all(item["gate"] == "run" for item in selected)
    names = {item["name"] for item in selected}
    assert "handshake-ipv4" in names and "handshake-ipv6" in names
    early = manifest.select_scenarios(data, "v1.0.0-draft.9", "v1.0.0-draft.9")
    assert any(item["gate"] == "skip" and item["kind"] == "fallback" for item in early)
    with pytest.raises(ValueError):
        manifest.load_manifest(Path("/no/such/scenarios.json"))


def test_manifest_rejects_bad_files(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text("[]\n", encoding="utf-8")
    with pytest.raises(ValueError):
        manifest.load_manifest(path)
    path.write_text(json.dumps({"scenarios": [{"name": ""}]}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        manifest.load_manifest(path)
    path.write_text(
        json.dumps({"scenarios": [{"name": "a", "kind": "handshake", "families": ["ipv4"], "min_draft": "v1.0.0-draft.9", "required": True}]})
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        manifest.load_manifest(path)
    good = json.loads((ROOT / "conformance" / "cross_host" / "scenarios.json").read_text())
    good["scenarios"].append(good["scenarios"][0])
    path.write_text(json.dumps(good) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        manifest.load_manifest(path)
    good = json.loads((ROOT / "conformance" / "cross_host" / "scenarios.json").read_text())
    del good["scenarios"][0]["kind"]
    path.write_text(json.dumps(good) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        manifest.load_manifest(path)
    good = json.loads((ROOT / "conformance" / "cross_host" / "scenarios.json").read_text())
    good["scenarios"] = [item for item in good["scenarios"] if item["kind"] != "tcp"]
    path.write_text(json.dumps(good) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        manifest.load_manifest(path)


def test_ssh_transport_success_and_failure():
    transport = ssh.SshTransport({"desktop2": "tester@desktop2"})
    ok = mock.Mock(returncode=0, stdout="ok\n", stderr="")
    with mock.patch("conformance.cross_host.ssh.subprocess.run", return_value=ok) as run:
        result = transport.run("desktop2", "true")
        assert result.stdout == "ok\n"
        run.assert_called_once()
    bad = mock.Mock(returncode=1, stdout="", stderr="boom")
    with mock.patch("conformance.cross_host.ssh.subprocess.run", return_value=bad):
        with pytest.raises(ssh.TransportError):
            transport.run("desktop2", "false")
        result = transport.run("desktop2", "false", check=False)
        assert result.returncode == 1
    base = ssh.Transport()
    with pytest.raises(NotImplementedError):
        base.run("desktop2", "true")
    rec = ssh.RecordingTransport(targets={"desktop2": "tester@desktop2"})
    rec.copy_text("desktop2", "/tmp/x", "hello")
    assert rec.commands[0]["stdin"] == "hello"
    dry = ssh.RecordingTransport(dry_run=True, targets={"desktop2": "x", "core1": "y"})
    version = dry.run("desktop2", "/bin/octovpn version --json")
    assert "octovpn" in version.stdout
    handled = ssh.RecordingTransport(
        dry_run=True,
        handler=lambda host, remote, stdin: {"stdout": "h", "returncode": 0},
    )
    assert handled.run("desktop2", "true").stdout == "h"
    failing = ssh.RecordingTransport(handler=lambda host, remote, stdin: {"returncode": 2, "stderr": "no"})
    with pytest.raises(ssh.TransportError):
        failing.run("desktop2", "false")


def test_session_metrics_fallback_and_errors():
    cluster = fake.FakeCluster()
    transport = make_transport(cluster)
    host = filled_inventory()["hosts"]["desktop2"]
    sess = session.HostSession(
        name="desktop2",
        host=host,
        transport=transport,
        workdir="/tmp/octovpn-cross-host",
        sudo=True,
        api_port=9100,
    )
    sess.prepare()
    sess.build()
    info = sess.version()
    assert info["implementation"] == "octovpn"
    sess.write_config("{}\n")
    sess.start()
    assert sess.pid() == cluster.hosts["desktop2"]["pid"]
    snap = sess.metrics()
    assert snap["series"]
    cluster.hosts["desktop2"]["running"] = True

    def curl_fail(host_name, remote, stdin):
        if "curl " in remote:
            return {"returncode": 1, "stdout": "", "stderr": "down"}
        return cluster.reply(host_name, remote, stdin)

    transport.handler = curl_fail
    snap = sess.metrics()
    assert snap["generated_at"]
    assert sess.link_mtu() == 1500
    sess.drop_udp()
    sess.allow_udp()
    sess.add_loss("eth-d2", 3, [4500], "ipv4")
    sess.clear_loss("eth-d2")
    sess.restore()

    rust = session.HostSession(
        name="core1",
        host=filled_inventory()["hosts"]["core1"],
        transport=make_transport(cluster),
        workdir="/tmp/octovpn-cross-host",
        sudo=False,
        api_port=9100,
    )
    rust.build()

    empty = ssh.RecordingTransport(handler=lambda h, r, s: {"stdout": ""})
    broken = session.HostSession(
        name="desktop2",
        host=host,
        transport=empty,
        workdir="/tmp/x",
        sudo=False,
        api_port=9100,
    )
    with pytest.raises(RuntimeError):
        broken.pid()
    with pytest.raises(Exception):
        broken.version()


def test_full_run_both_directions(tmp_path: Path):
    report, transport = run_fake(tmp_path)
    assert report["status"] == "pass"
    assert report["mode"] == "cross-host"
    assert report["roles"]["server"] == "desktop2"
    assert report["compatibility"]["decider"] in ("octovpn", "octorsvpn")
    assert (tmp_path / "cross-host-report.json").exists()
    assert any("meta l4proto udp drop" in (item.get("stdin") or "") or "nft" in item["remote"] for item in transport.commands)
    swapped, _ = run_fake(tmp_path, swap=True)
    assert swapped["status"] == "pass"
    assert swapped["roles"]["server"] == "core1"
    assert swapped["roles"]["server_impl"] == "octorsvpn"


def test_dry_run_prints_and_skips_placeholders(tmp_path: Path, capsys):
    inv_path = tmp_path / "inventory.json"
    inv_path.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    report_path = tmp_path / "cross-host-report.json"
    code = main(
        [
            "--inventory",
            str(inv_path),
            "--report",
            str(report_path),
            "--dry-run",
            "--swap",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "cross-host status: pass" in out
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["dry_run"] is True
    assert report["swap"] is True
    assert all(item["status"] == "n/a" for item in report["results"] if item["name"] != "mtu-family-gap")


def test_live_run_rejects_placeholders(tmp_path: Path):
    code = main(["--inventory", str(EXAMPLE), "--report", str(tmp_path / "r.json")])
    assert code == 2


def test_main_bad_inventory(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text("{}\n", encoding="utf-8")
    assert main(["--inventory", str(path)]) == 2


def test_scenario_failure_and_cleanup(tmp_path: Path):
    clock = FakeClock()

    def boom(scenario, ctx):
        ctx["client"].add_loss("eth-c1", 10, [4500], "ipv4")
        ctx["client"].drop_udp()
        raise RuntimeError("forced")

    transport = make_transport()
    report = runner.run_cross_host(
        inventory=filled_inventory(),
        transport=transport,
        report_path=tmp_path / "fail.json",
        clock=clock.time,
        sleeper=clock.sleep,
        execute=boom,
    )
    assert report["status"] == "fail"
    remotes = [item["remote"] for item in transport.commands]
    assert any("nft delete table" in item for item in remotes)
    assert any("tc qdisc del" in item for item in remotes)


def test_draft_skip_and_version_mismatch(tmp_path: Path):
    cluster = fake.FakeCluster()
    cluster.protocol = "v1.0.0-draft.9"
    clock = FakeClock()
    report = runner.run_cross_host(
        inventory=filled_inventory(),
        transport=make_transport(cluster),
        report_path=tmp_path / "skip.json",
        clock=clock.time,
        sleeper=clock.sleep,
    )
    assert any(item["status"] == "n/a" for item in report["results"])

    cluster = fake.FakeCluster()

    def wrong_impl(host, remote, stdin):
        reply = cluster.reply(host, remote, stdin)
        if "version --json" in remote:
            data = json.loads(reply["stdout"])
            data["implementation"] = "other"
            reply["stdout"] = json.dumps(data)
        return reply

    transport = ssh.RecordingTransport(
        targets={"desktop2": "a", "core1": "b"},
        handler=wrong_impl,
    )
    with pytest.raises(RuntimeError):
        runner.run_cross_host(
            inventory=filled_inventory(),
            transport=transport,
            report_path=tmp_path / "badver.json",
            clock=clock.time,
            sleeper=clock.sleep,
        )


def test_decide_compatibility_higher_draft():
    left = {"implementation": "octovpn", "protocol": "v1.0.0-draft.25"}
    right = {"implementation": "octorsvpn", "protocol": "v1.0.0-draft.24"}
    assert runner.decide_compatibility(left, right)["decider"] == "octovpn"
    assert runner.decide_compatibility(right, left)["decider"] == "octovpn"
    same = runner.decide_compatibility(left, {**right, "protocol": "v1.0.0-draft.25"})
    assert same["protocol"] == "v1.0.0-draft.25"


def test_wait_helpers_timeout():
    clock = FakeClock()
    with pytest.raises(TimeoutError):
        scenarios.wait_until(lambda: False, timeout=1, clock=clock.time, sleeper=clock.sleep)
    with pytest.raises(AssertionError):
        scenarios.wait_loss_band(
            sample=lambda: (0.0, 0, 0),
            band="up",
            settle_seconds=1,
            sample_seconds=2,
            clock=clock.time,
            sleeper=clock.sleep,
        )
    clock = FakeClock()
    with pytest.raises(AssertionError):
        scenarios.wait_loss_band(
            sample=lambda: (0.0, 0, 3),
            band="down",
            settle_seconds=0,
            sample_seconds=2,
            clock=clock.time,
            sleeper=clock.sleep,
        )


def test_second_path_nic_and_placeholder_error():
    inv = filled_inventory()
    inv["hosts"]["desktop2"]["second_path"] = {
        "kind": "nic",
        "nic": "eth-d2b",
        "ipv4": "b-v4",
        "ipv6": "b-v6",
    }
    inv["hosts"]["core1"]["second_path"] = {
        "kind": "nic",
        "nic": "eth-c1b",
        "ipv4": "c-v4",
        "ipv6": "c-v6",
    }
    roles = inventory.assign_roles(inv, swap=False)
    server, client, port = scenarios.second_endpoints(roles, inv)
    assert server["nic"] == "eth-d2b"
    assert port == inv["ports"]["udp"]
    inv["hosts"]["desktop2"]["second_path"]["nic"] = "CHANGE_ME_DESKTOP2_SECOND_NIC"
    with pytest.raises(RuntimeError):
        scenarios.second_endpoints(roles, inv)


def test_unknown_kind_and_close_exit(tmp_path: Path):
    clock = FakeClock()
    ctx_holder = {}

    def once(scenario, ctx):
        ctx_holder["ctx"] = ctx
        scenarios.write_pair(ctx, {**scenario, "kind": "handshake", "families": ["ipv4"]})
        raise ValueError("unknown scenario kind nope")

    report = runner.run_cross_host(
        inventory=filled_inventory(),
        transport=make_transport(),
        report_path=tmp_path / "x.json",
        clock=clock.time,
        sleeper=clock.sleep,
        execute=once,
    )
    assert report["status"] == "fail"
    ctx = ctx_holder["ctx"]
    with pytest.raises(ValueError):
        scenarios.run_scenario({"name": "nope", "kind": "nope", "families": ["ipv4"]}, ctx)


def test_main_live_with_injected_transport(tmp_path: Path):
    inv = filled_inventory()
    path = tmp_path / "inv.json"
    path.write_text(json.dumps(inv, indent=2) + "\n", encoding="utf-8")
    code = main(
        ["--inventory", str(path), "--report", str(tmp_path / "out.json")],
        transport=make_transport(),
    )
    assert code == 0


def test_metrics_negative_paths():
    cluster = fake.FakeCluster()
    cluster.hosts["desktop2"]["running"] = True
    cluster.hosts["core1"]["running"] = True
    client = cluster.snapshot("core1")
    server = cluster.snapshot("desktop2")
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "gen_sent_total":
            sample["value"] = 0
    with pytest.raises(AssertionError):
        metrics.data_ok(bad, server, "ipv4")
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "path_rtt_seconds":
            sample["value"] = 0
    with pytest.raises(AssertionError):
        metrics.data_ok(bad, server, "ipv4")
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "path_mtu_state" and sample["labels"].get("direction") == "tx":
            sample["value"] = 1
    with pytest.raises(AssertionError):
        metrics.mtu_ok(bad, "ipv4", 1500)
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "site_mtu_floor_bytes":
            sample["value"] = 1
    with pytest.raises(AssertionError):
        metrics.mtu_ok(bad, "ipv4", 1500)
    cluster.hosts["desktop2"]["running"] = True
    cluster.hosts["core1"]["running"] = True
    client = cluster.snapshot("core1")
    server = cluster.snapshot("desktop2")
    for name, value in (
        ("gen_received_total", 0),
        ("loop_bounced_total", 0),
        ("gen_rtt_seconds", 0),
    ):
        bad = json.loads(json.dumps(client if name != "loop_bounced_total" else server))
        for sample in bad["series"]:
            if sample["name"] == name:
                sample["value"] = value
        with pytest.raises(AssertionError):
            if name == "loop_bounced_total":
                metrics.data_ok(client, bad, "ipv4")
            else:
                metrics.data_ok(bad, server, "ipv4")
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "gen_received_total":
            sample["value"] = 0
    with pytest.raises(AssertionError):
        metrics.multipath_ok(bad, server, "ipv4")
    bad_server = json.loads(json.dumps(server))
    for sample in bad_server["series"]:
        if sample["name"] in ("sched_copies_sent_total",):
            sample["value"] = 0
        if sample["name"] == "dedup_duplicates_total":
            sample["value"] = 0
        if sample["name"] == "dedup_accepted_total":
            sample["value"] = 0
    bad_client = json.loads(json.dumps(client))
    for sample in bad_client["series"]:
        if sample["name"] == "sched_copies_sent_total":
            sample["value"] = 0
        if sample["name"] == "sched_redundancy_level":
            sample["value"] = 0
    with pytest.raises(AssertionError):
        metrics.multipath_ok(bad_client, bad_server, "ipv4")
    bad_server = json.loads(json.dumps(server))
    for sample in bad_server["series"]:
        if sample["name"] == "dedup_accepted_total":
            sample["value"] = 0
    with pytest.raises(AssertionError):
        metrics.multipath_ok(client, bad_server, "ipv4")
    bad_client = json.loads(json.dumps(client))
    for sample in bad_client["series"]:
        if sample["name"] == "sched_redundancy_level":
            sample["value"] = 0
    with pytest.raises(AssertionError):
        metrics.multipath_ok(bad_client, server, "ipv4")
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "path_mtu_state" and sample["labels"].get("direction") == "rx":
            sample["value"] = 1
    with pytest.raises(AssertionError):
        metrics.mtu_ok(bad, "ipv4", 1500)
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "path_tx_mtu_bytes":
            sample["value"] = 9999
    with pytest.raises(AssertionError):
        metrics.mtu_ok(bad, "ipv4", 1500)
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "path_rx_mtu_bytes":
            sample["value"] = 0
    with pytest.raises(AssertionError):
        metrics.mtu_ok(bad, "ipv4", 1500)
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "path_tx_payload_mtu_bytes":
            sample["value"] = 100
        if sample["name"] == "path_below_mtu_floor":
            sample["value"] = 0
    with pytest.raises(AssertionError):
        metrics.mtu_ok(bad, "ipv4", 1500)
    bad = json.loads(json.dumps(client))
    for sample in bad["series"]:
        if sample["name"] == "path_below_mtu_floor":
            sample["value"] = 1
    with pytest.raises(AssertionError):
        metrics.mtu_ok(bad, "ipv4", 1500)


def test_session_api_ipv6_and_bad_snapshot():
    host = filled_inventory()["hosts"]["desktop2"]
    cluster = fake.FakeCluster()
    cluster.hosts["desktop2"]["running"] = True
    cluster.hosts["core1"]["running"] = True
    assert cluster.reply("desktop2", "cat /tmp/octovpn-cross-host/daemon.pid", None)["stdout"].strip()

    def ipv6_only(h, remote, stdin):
        if "curl " in remote and "127.0.0.1" in remote:
            return {"returncode": 1, "stdout": ""}
        if "curl " in remote and "[::1]" in remote:
            return {"stdout": json.dumps(cluster.snapshot(h))}
        return cluster.reply(h, remote, stdin)

    sess = session.HostSession(
        name="desktop2",
        host=host,
        transport=ssh.RecordingTransport(handler=ipv6_only),
        workdir="/tmp/x",
        sudo=False,
        api_port=9100,
    )
    assert sess.metrics()["series"]

    def garbage(h, remote, stdin):
        if "curl " in remote:
            return {"returncode": 1, "stdout": ""}
        if "metrics.json" in remote:
            return {"stdout": "not-json"}
        return {"stdout": "1"}

    broken = session.HostSession(
        name="desktop2",
        host=host,
        transport=ssh.RecordingTransport(handler=garbage),
        workdir="/tmp/x",
        sudo=False,
        api_port=9100,
    )
    with pytest.raises(RuntimeError):
        broken.metrics()

    missing = session.HostSession(
        name="desktop2",
        host=host,
        transport=ssh.RecordingTransport(handler=lambda h, r, s: {"stdout": "missing\n"}),
        workdir="/tmp/x",
        sudo=False,
        api_port=9100,
    )
    assert missing.stop() is None

    def bad_api(h, remote, stdin):
        if "curl " in remote:
            return {"stdout": "{"}
        if "metrics.json" in remote:
            return {"stdout": json.dumps(cluster.snapshot("desktop2"))}
        return {"stdout": ""}

    weird = session.HostSession(
        name="desktop2",
        host=host,
        transport=ssh.RecordingTransport(handler=bad_api),
        workdir="/tmp/x",
        sudo=False,
        api_port=9100,
    )
    assert weird.metrics()["series"]
    host_nic = dict(host)
    host_nic["second_path"] = {"kind": "nic", "nic": "eth-d2b", "ipv4": "a", "ipv6": "b"}
    nic_sess = session.HostSession(
        name="desktop2",
        host=host_nic,
        transport=make_transport(cluster),
        workdir="/tmp/x",
        sudo=True,
        api_port=9100,
    )
    nic_sess.impaired = True
    nic_sess.restore()


def test_main_live_ssh_transport(tmp_path: Path, monkeypatch):
    inv = filled_inventory()
    path = tmp_path / "inv.json"
    path.write_text(json.dumps(inv, indent=2) + "\n", encoding="utf-8")

    class Dummy(ssh.SshTransport):
        def __init__(self, targets):
            self.targets = targets

    monkeypatch.setattr("conformance.cross_host.__main__.SshTransport", Dummy)
    monkeypatch.setattr(
        "conformance.cross_host.__main__.run_cross_host",
        lambda **kwargs: {"status": "pass", "results": []},
    )
    clock = FakeClock()
    assert (
        main(
            ["--inventory", str(path), "--report", str(tmp_path / "live.json")],
            clock=clock.time,
            sleeper=clock.sleep,
        )
        == 0
    )


def test_mtu_family_gap_fail(tmp_path: Path):
    clock = FakeClock()

    def fake_mtu(scenario, ctx):
        if scenario["kind"] == "mtu":
            ctx.setdefault("mtu_payload", {})[scenario["families"][0]] = 1000
            return
        scenarios.run_scenario(scenario, ctx)

    report = runner.run_cross_host(
        inventory=filled_inventory(),
        transport=make_transport(),
        report_path=tmp_path / "gap.json",
        clock=clock.time,
        sleeper=clock.sleep,
        execute=fake_mtu,
    )
    assert any(item["name"] == "mtu-family-gap" and item["status"] == "fail" for item in report["results"])


def test_dry_run_execute_error(tmp_path: Path):
    clock = FakeClock()

    def boom(scenario, ctx):
        raise RuntimeError("dry")

    report = runner.run_cross_host(
        inventory=inventory.load_inventory(EXAMPLE),
        transport=ssh.RecordingTransport(dry_run=True, targets={"desktop2": "a", "core1": "b"}),
        report_path=tmp_path / "dry.json",
        dry_run=True,
        clock=clock.time,
        sleeper=clock.sleep,
        execute=boom,
    )
    assert report["dry_run"] is True
    assert all(item["status"] == "n/a" for item in report["results"])

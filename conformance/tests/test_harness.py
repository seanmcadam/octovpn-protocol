# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests for the conformance harness."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest import mock

import pytest

from conformance import api_check, build, draft, invoke, manifest, netns, privilege, probe, report, snapshot
from conformance.config import daemon_config, listen_addr, write_config
from conformance.process import _shell_quote, read_pid, snapshot_now, stop_process
from conformance.modes import is_self_mode, resolve_run
from conformance.runner import run_harness
from conformance.scenarios import (
    loss_band_matches,
    path_labels,
    peer_command_example,
    run_live_scenario,
    wait_loss_band,
    wait_loss_restore,
)


def test_daemon_run_requires_config_flag():
    assert invoke.daemon_run("octovpn", "/tmp/a.json") == [
        "octovpn",
        "run",
        "--config",
        "/tmp/a.json",
    ]
    assert invoke.daemon_run("octovpn", "/tmp/a.json", "/tmp/m.json")[-2:] == [
        "--metrics",
        "/tmp/m.json",
    ]


def test_peer_run_and_version_command():
    cmd = invoke.peer_run(
        "octovpn-peer",
        mode="loop",
        site_id=1,
        peer_site_id=2,
        metrics="/tmp/m.json",
        listen="192.0.2.2:4500",
        family="ipv4",
    )
    assert "--metrics" in cmd and "--listen" in cmd
    with pytest.raises(ValueError):
        invoke.peer_run(
            "octovpn-peer",
            mode="loop",
            site_id=1,
            peer_site_id=2,
            metrics="/tmp/m.json",
        )
    assert invoke.daemon_version("octovpn") == ["octovpn", "version", "--json"]


def test_parse_version_json_and_errors():
    parsed = invoke.parse_version_json(
        '{"implementation":"octovpn","version":"v0.18.0","protocol":"v1.0.0-draft.21","commit":"abc"}'
    )
    assert parsed["protocol"] == "v1.0.0-draft.21"
    assert parsed["commit"] == "abc"
    with pytest.raises(ValueError):
        invoke.parse_version_json("[]")
    with pytest.raises(ValueError):
        invoke.parse_version_json('{"version":"v1"}')


def test_cli_contract_error_detects_current_gaps():
    assert invoke.cli_contract_error("octovpn run [-config FILE]", "daemon")
    assert invoke.cli_contract_error("run --config FILE", "daemon") is None
    assert invoke.cli_contract_error("peer without metrics", "peer")
    assert (
        invoke.cli_contract_error("--metrics FILE --site-id N --peer-site-id N", "peer")
        is None
    )
    assert invoke.cli_contract_error("x", "other")


def test_binaries_for_unknown():
    assert invoke.binaries_for("octovpn").peer == "octovpn-peer"
    with pytest.raises(ValueError):
        invoke.binaries_for("other")


def test_draft_ordering_and_bad_tag():
    assert draft.draft_number("v1.0.0-draft.21") == 21
    assert draft.supports("v1.0.0-draft.21", "v1.0.0-draft.9")
    assert not draft.both_support("v1.0.0-draft.8", "v1.0.0-draft.21", "v1.0.0-draft.9")
    with pytest.raises(ValueError):
        draft.draft_number("v1.0.0")


def test_manifest_loads_and_gates():
    data = manifest.load_manifest()
    selected = manifest.select_scenarios(
        data,
        mode="go-only",
        left_draft="v1.0.0-draft.21",
        right_draft="v1.0.0-draft.21",
    )
    names = {item["name"] for item in selected}
    assert "handshake-ipv4" in names
    assert "interop-handshake-go-server-rust-client-ipv4" not in names
    old = manifest.select_scenarios(
        data,
        mode="go-only",
        left_draft="v1.0.0-draft.8",
        right_draft="v1.0.0-draft.8",
    )
    assert any(item.get("gate") == "skip" for item in old)
    draft23 = manifest.select_scenarios(
        data,
        mode="go-only",
        left_draft="v1.0.0-draft.23",
        right_draft="v1.0.0-draft.23",
    )
    tcp = [item for item in draft23 if item["name"].startswith("tcp-") or item["name"].startswith("udp-blocked")]
    assert tcp and all(item.get("gate") == "skip" for item in tcp)
    draft24 = manifest.select_scenarios(
        data,
        mode="go-only",
        left_draft="v1.0.0-draft.24",
        right_draft="v1.0.0-draft.24",
    )
    names24 = {item["name"] for item in draft24 if item.get("gate") == "run"}
    assert "tcp-handshake-ipv4" in names24
    assert "udp-blocked-fallback-ipv6" in names24
    interop = manifest.select_scenarios(
        data,
        mode="interop",
        left_draft="v1.0.0-draft.21",
        right_draft="v1.0.0-draft.21",
    )
    assert any(item["name"].startswith("interop-handshake") for item in interop)
    early = manifest.select_scenarios(
        data,
        mode="interop",
        left_draft="v1.0.0-draft.9",
        right_draft="v1.0.0-draft.9",
    )
    assert not any(item["name"].startswith("interop-quality") for item in early)
    self_selected = manifest.select_scenarios(
        data,
        mode="self",
        left_draft="v1.0.0-draft.24",
        right_draft="v1.0.0-draft.24",
    )
    go_selected = manifest.select_scenarios(
        data,
        mode="go-only",
        left_draft="v1.0.0-draft.24",
        right_draft="v1.0.0-draft.24",
    )
    assert [item["name"] for item in self_selected] == [item["name"] for item in go_selected]
    assert [item.get("gate") for item in self_selected] == [item.get("gate") for item in go_selected]


def test_manifest_rejects_bad_documents(tmp_path: Path):
    bad = tmp_path / "bad.json"
    bad.write_text("[]\n", encoding="utf-8")
    with pytest.raises(ValueError):
        manifest.load_manifest(bad)
    bad.write_text('{"scenarios":[{"name":""}]}\n', encoding="utf-8")
    with pytest.raises(ValueError):
        manifest.load_manifest(bad)


def test_snapshot_labels_required_empty_object(tmp_path: Path):
    omitted = {
        "generated_at": "2026-12-31T00:00:00Z",
        "version": "v0",
        "series": [{"name": "path_state", "type": "gauge", "value": 3}],
    }
    empty = {
        "generated_at": "2026-12-31T00:00:00Z",
        "version": "v0",
        "series": [{"name": "path_state", "type": "gauge", "labels": {}, "value": 3}],
    }
    with pytest.raises(snapshot.SnapshotError, match="missing labels"):
        snapshot.validate_snapshot(omitted)
    assert snapshot.validate_snapshot(empty)["series"][0]["name"] == "path_state"
    assert snapshot.labels_of(empty["series"][0]) == {}
    path = tmp_path / "snap.json"
    path.write_text(json.dumps(empty), encoding="utf-8")
    loaded = snapshot.load_snapshot(path)
    assert snapshot.series_value(loaded, "path_state") == 3
    snapshot.counter_at_least(loaded, "path_state", 3)
    with pytest.raises(snapshot.SnapshotError):
        snapshot.counter_at_least(loaded, "path_state", 4)
    with pytest.raises(snapshot.SnapshotError):
        snapshot.series_value(loaded, "missing")


def test_snapshot_rejects_bad_shapes(tmp_path: Path):
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot([])
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot({"generated_at": "t", "version": "v"})
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot(
            {"generated_at": "", "version": "v", "series": []}
        )
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot(
            {"generated_at": "t", "version": "", "series": []}
        )
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot(
            {"generated_at": "t", "version": "v", "series": {}}
        )
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot(
            {"generated_at": "t", "version": "v", "series": ["x"]}
        )
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot(
            {"generated_at": "t", "version": "v", "series": [{"name": "a"}]}
        )
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot(
            {
                "generated_at": "t",
                "version": "v",
                "series": [{"name": "a", "type": "gauge", "value": 1, "labels": None}],
            }
        )
    with pytest.raises(snapshot.SnapshotError):
        snapshot.validate_snapshot(
            {
                "generated_at": "t",
                "version": "v",
                "series": [{"name": "a", "type": "gauge", "value": 1, "labels": []}],
            }
        )
    missing = tmp_path / "nope.json"
    with pytest.raises(snapshot.SnapshotError):
        snapshot.load_snapshot(missing)
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(snapshot.SnapshotError):
        snapshot.load_snapshot(bad)
    non_number = {
        "generated_at": "t",
        "version": "v",
        "series": [{"name": "a", "type": "gauge", "value": "x"}],
    }
    with pytest.raises(snapshot.SnapshotError):
        snapshot.series_value(non_number, "a")


def test_report_summary_and_write(tmp_path: Path):
    summary = report.summarize(
        [
            {"status": "pass"},
            {"status": "fail"},
            {"status": "expected_failure"},
            {"status": "n/a"},
        ]
    )
    assert summary["status"] == "fail"
    expected = report.summarize([{"status": "expected_failure"}])
    assert expected["status"] == "expected_failure"
    path = tmp_path / "report.json"
    report.write_report(path, expected)
    assert path.read_text(encoding="utf-8").endswith("\n")


def test_privilege_ci_fails_when_missing():
    with mock.patch("conformance.privilege.missing_privileges", return_value=["root"]):
        with pytest.raises(RuntimeError, match="CI must not skip"):
            privilege.require_privileges(ci=True)
        with pytest.raises(RuntimeError, match="missing root"):
            privilege.require_privileges(ci=False)
    with mock.patch("conformance.privilege.missing_privileges", return_value=[]):
        privilege.require_privileges(ci=True)


def test_missing_privileges_reports_tools():
    with mock.patch("conformance.privilege.os.geteuid", return_value=1), mock.patch(
        "conformance.privilege.shutil.which", return_value=None
    ):
        missing = privilege.missing_privileges()
    assert missing == ["root", "ip", "tc"]


def test_api_status_without_server():
    assert api_check.live_api_status(None) == "n/a"
    assert api_check.live_api_status("http://127.0.0.1:1") == "n/a"
    assert api_check.api_available("http://127.0.0.1:1", timeout=0.1) is False


def test_config_writer(tmp_path: Path):
    assert listen_addr("ipv6", "192.0.2.1", "2001:db8::1") == "[2001:db8::1]:4500"
    doc = daemon_config(
        site_id=100,
        peer_id=200,
        peer_name="peer",
        role="client",
        family="ipv4",
        local_v4="192.0.2.1",
        local_v6="2001:db8::1",
        remote_v4="192.0.2.2",
        remote_v6="2001:db8::2",
        state_dir=str(tmp_path),
        endpoint="generator",
        api_listen="127.0.0.1:9100",
    )
    assert doc["sites"][0]["paths"][0]["remote"] == "192.0.2.2:4500"
    server = daemon_config(
        site_id=200,
        peer_id=100,
        peer_name="peer",
        role="server",
        family="ipv6",
        local_v4="192.0.2.2",
        local_v6="2001:db8::2",
        remote_v4="192.0.2.1",
        remote_v6="2001:db8::1",
        state_dir=str(tmp_path),
        endpoint="sink",
        underlay="udp",
        fallback="tcp",
    )
    assert server["sites"][0]["paths"][0]["fallback"] == "tcp"
    assert server["endpoints"][0]["type"] == "sink"
    path = tmp_path / "cfg.json"
    write_config(path, doc)
    assert path.read_text(encoding="utf-8").endswith("\n")


def test_probe_binary_contract_failure(tmp_path: Path):
    daemon = tmp_path / "daemon"
    peer = tmp_path / "peer"
    daemon.write_text("#!/bin/sh\necho no\n", encoding="utf-8")
    peer.write_text("#!/bin/sh\necho no\n", encoding="utf-8")
    daemon.chmod(0o755)
    peer.chmod(0o755)
    result = probe.probe_binary(daemon, peer)
    assert result["ok"] is False
    assert result["reasons"]


def test_probe_binary_success(tmp_path: Path):
    daemon = tmp_path / "daemon"
    peer = tmp_path / "peer"
    daemon.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = version ]; then\n'
        '  echo \'{"implementation":"octovpn","version":"v0","protocol":"v1.0.0-draft.21","commit":"abc"}\'\n'
        "  exit 0\n"
        "fi\n"
        'echo "run --config FILE"\n',
        encoding="utf-8",
    )
    peer.write_text(
        "#!/bin/sh\necho '--metrics FILE --site-id N --peer-site-id N'\n",
        encoding="utf-8",
    )
    daemon.chmod(0o755)
    peer.chmod(0o755)
    result = probe.probe_binary(daemon, peer)
    assert result["ok"] is True
    assert result["version"]["implementation"] == "octovpn"


def test_runner_expected_failure(tmp_path: Path):
    bins = {
        "octovpn": {
            "daemon": tmp_path / "octovpn",
            "peer": tmp_path / "octovpn-peer",
        }
    }
    report_path = tmp_path / "report.json"

    def probe_fail(daemon, peer):
        return {"ok": False, "reasons": ["daemon help does not document --config"], "version": None}

    result = run_harness(
        mode="go-only",
        workdir=tmp_path,
        report_path=report_path,
        bins=bins,
        ci=True,
        implementation="octovpn",
        privilege_check=lambda ci: None,
        probe=probe_fail,
        execute=lambda scenario, ctx: None,
    )
    assert result["status"] == "expected_failure"
    assert result["implementation"] == "octovpn"
    assert report_path.is_file()


def test_runner_pass_and_scenario_failure(tmp_path: Path):
    bins = {
        "octovpn": {"daemon": tmp_path / "d", "peer": tmp_path / "p"},
    }

    def probe_ok(daemon, peer):
        return {
            "ok": True,
            "reasons": [],
            "version": {
                "implementation": "octovpn",
                "version": "v0",
                "protocol": "v1.0.0-draft.21",
            },
        }

    def execute_ok(scenario, ctx):
        return None

    result = run_harness(
        mode="go-only",
        workdir=tmp_path,
        report_path=tmp_path / "ok.json",
        bins=bins,
        ci=False,
        privilege_check=lambda ci: None,
        probe=probe_ok,
        execute=execute_ok,
    )
    assert result["status"] == "pass"
    assert any(item["name"] == "live-api" and item["status"] == "n/a" for item in result["results"])

    def execute_fail(scenario, ctx):
        raise RuntimeError("boom")

    failed = run_harness(
        mode="go-only",
        workdir=tmp_path,
        report_path=tmp_path / "fail.json",
        bins=bins,
        ci=False,
        privilege_check=lambda ci: None,
        probe=probe_ok,
        execute=execute_fail,
    )
    assert failed["status"] == "fail"


def test_runner_unsupported_required_draft(tmp_path: Path):
    bins = {"octovpn": {"daemon": tmp_path / "d", "peer": tmp_path / "p"}}

    def probe_old(daemon, peer):
        return {
            "ok": True,
            "reasons": [],
            "version": {
                "implementation": "octovpn",
                "version": "v0",
                "protocol": "v1.0.0-draft.8",
            },
        }

    result = run_harness(
        mode="go-only",
        workdir=tmp_path,
        report_path=tmp_path / "old.json",
        bins=bins,
        ci=False,
        privilege_check=lambda ci: None,
        probe=probe_old,
        execute=lambda scenario, ctx: None,
    )
    assert result["status"] == "pass"
    assert any(item["status"] == "n/a" and item["name"] == "handshake-ipv4" for item in result["results"])


def test_build_unknown_and_commands(tmp_path: Path):
    with pytest.raises(ValueError):
        build.build("other", tmp_path, tmp_path / "out")
    with mock.patch("conformance.build.subprocess.run") as run:
        run.return_value = mock.Mock(returncode=0)
        built = build.build("octovpn", tmp_path, tmp_path / "out")
        assert built["daemon"].name == "octovpn"
        assert built["daemon"].is_absolute()
        go_cmd = run.call_args_list[0].args[0]
        assert Path(go_cmd[3]).is_absolute()
        rust = build.build("octorsvpn", tmp_path, tmp_path / "rust")
        assert rust["peer"].name == "octorsvpn-peer"
        assert run.call_count >= 4


def test_netns_helpers_issue_commands():
    with mock.patch("conformance.netns.subprocess.run") as run:
        run.return_value = mock.Mock(returncode=0, stdout="", stderr="")
        netns.setup_veth("nsa", "nsb", "dual", mtu=1280)
        netns.add_delay("nsa", "veth-a", 80)
        netns.add_loss("nsa", "veth-a", 10)
        netns.delete_qdisc("nsa", "veth-a")
        netns.drop_udp("nsa")
        netns.allow_udp("nsa")
        netns.teardown("nsa", "nsb")
        netns.run_ip(["netns", "list"])
        assert run.call_count > 5
        ruleset = netns.udp_drop_ruleset()
        assert "meta l4proto udp drop" in ruleset
        assert "hook input" in ruleset
        assert "hook output" in ruleset
        assert "udp drop" not in ruleset.replace("meta l4proto udp drop", "")


def test_udp_drop_ruleset_passes_nft_check():
    import shutil
    import subprocess

    nft = shutil.which("nft")
    assert nft, "nftables is required to check the UDP drop ruleset"
    cmd = [nft, "-c", "-f", "-"]
    if os.geteuid() != 0:
        cmd = ["sudo", *cmd]
    proc = subprocess.run(
        cmd,
        input=netns.udp_drop_ruleset(),
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_nft_failure_includes_stderr():
    failed = mock.Mock(returncode=1, stdout="", stderr="syntax error, unexpected drop")
    with mock.patch("conformance.netns.subprocess.run", return_value=failed):
        with pytest.raises(RuntimeError, match="syntax error, unexpected drop"):
            netns.drop_udp("nsa")


def test_process_helpers(tmp_path: Path):
    assert _shell_quote("a'b") == "'a'\"'\"'b'"
    pid_path = tmp_path / "pid"
    pid_path.write_text("42\n", encoding="utf-8")
    assert read_pid(pid_path) == 42
    with pytest.raises(TimeoutError):
        read_pid(tmp_path / "missing", timeout=0.1)
    stop_process(None)
    proc = mock.Mock()
    proc.poll.return_value = 0
    stop_process(proc)
    proc.send_signal.assert_not_called()
    live = mock.Mock()
    live.poll.return_value = None
    live.wait.return_value = 0
    stop_process(live)
    live.send_signal.assert_called()
    snap = tmp_path / "snap.json"
    snap.write_text("{}", encoding="utf-8")
    with mock.patch("conformance.process.os.kill") as kill:
        def rewrite(pid, sig):
            snap.write_text('{"ok":true}\n', encoding="utf-8")
            os.utime(snap, None)

        kill.side_effect = rewrite
        # Force mtime change by rewriting after a tiny sleep via side effect.
        before = snap.stat().st_mtime
        snapshot_now(1, snap, timeout=1)
        assert snap.stat().st_mtime >= before


def test_scenario_helpers_and_unknown_kind(tmp_path: Path):
    assert path_labels("ipv6")["family"] == "ipv6"
    assert path_labels("dual")["family"] == "ipv4"
    cmd = peer_command_example()
    assert cmd[0] == "octovpn-peer"
    with mock.patch("conformance.scenarios.netns.setup_veth"), mock.patch(
        "conformance.scenarios.netns.teardown"
    ), mock.patch("conformance.scenarios.start_in_netns") as start, mock.patch(
        "conformance.scenarios.read_pid", return_value=11
    ), mock.patch("conformance.scenarios.wait_path_up", return_value={}), mock.patch(
        "conformance.scenarios.stop_process"
    ), mock.patch("conformance.scenarios.time.sleep"):
        proc = mock.Mock()
        proc.poll.return_value = None
        start.return_value = proc
        ctx = {
            "workdir": str(tmp_path),
            "bins": {
                "octovpn": {"daemon": Path("/bin/true"), "peer": Path("/bin/true")},
            },
            "left": "octovpn",
            "right": "octovpn",
        }
        run_live_scenario(
            {
                "name": "handshake-ipv4",
                "kind": "handshake",
                "families": ["ipv4"],
            },
            ctx,
        )
        with pytest.raises(ValueError):
            run_live_scenario(
                {"name": "weird-ipv4", "kind": "nope", "families": ["ipv4"]},
                ctx,
            )


def _scenario_ctx(tmp_path: Path) -> dict:
    return {
        "workdir": str(tmp_path),
        "bins": {
            "octovpn": {"daemon": Path("/bin/true"), "peer": Path("/bin/true")},
            "octorsvpn": {"daemon": Path("/bin/true"), "peer": Path("/bin/true")},
        },
        "left": "octovpn",
        "right": "octovpn",
    }


def _snap(values: dict, family: str = "ipv4") -> dict:
    series = []
    for name, value in values.items():
        labels = {"path": "wan"}
        if name in {
            "path_rtt_seconds",
            "path_loss_ratio",
            "path_tx_mtu_bytes",
            "path_tx_payload_mtu_bytes",
        }:
            labels["family"] = family
        if name == "site_packets_routed_total":
            labels = {"site": "server"}
        series.append({"name": name, "type": "gauge", "labels": labels, "value": value})
    return {"generated_at": "t", "version": "v", "series": series}


def test_loss_band_matches():
    assert loss_band_matches("major", 0.03, 3)
    assert not loss_band_matches("major", 0.016, 2)
    assert not loss_band_matches("major", 0.05, 4)
    assert loss_band_matches("down", 0.08, 4)
    assert not loss_band_matches("down", 0.04, 4)
    assert loss_band_matches("down", 0.01, 4, state=0)
    assert not loss_band_matches("down", 0.01, 0, state=0)
    with pytest.raises(ValueError):
        loss_band_matches("other", 0.03, 3)


def test_wait_loss_band_ignores_partial_window_then_accepts():
    now = {"t": 0.0}
    samples = [
        (0.016, 2, 3),
        (0.016, 2, 3),
        (0.031, 3, 3),
    ]

    def clock():
        return now["t"]

    def sleeper(seconds):
        now["t"] += seconds

    def sample():
        # Before 100 s the window still mixes pre-loss pings.
        if now["t"] < 100:
            return samples[0]
        if now["t"] < 102:
            return samples[1]
        return samples[2]

    loss, quality = wait_loss_band(
        sample=sample,
        band="major",
        settle_seconds=100,
        sample_seconds=180,
        clock=clock,
        sleeper=sleeper,
    )
    assert (loss, quality) == (0.031, 3)
    assert now["t"] >= 102


def test_wait_loss_band_rejects_in_band_sample_before_settle():
    now = {"t": 0.0}

    def clock():
        return now["t"]

    def sleeper(seconds):
        now["t"] += 50

    def sample():
        return (0.03, 3, 3)

    loss, quality = wait_loss_band(
        sample=sample,
        band="major",
        settle_seconds=100,
        sample_seconds=180,
        clock=clock,
        sleeper=sleeper,
    )
    assert (loss, quality) == (0.03, 3)
    assert now["t"] >= 100


def test_wait_loss_band_fails_when_window_never_settles():
    now = {"t": 0.0}

    def clock():
        return now["t"]

    def sleeper(seconds):
        now["t"] += 20

    with pytest.raises(AssertionError, match="not major"):
        wait_loss_band(
            sample=lambda: (0.016, 2, 3),
            band="major",
            settle_seconds=100,
            sample_seconds=180,
            clock=clock,
            sleeper=sleeper,
        )


def test_wait_loss_band_requires_path_up():
    with pytest.raises(AssertionError, match="path_state"):
        wait_loss_band(
            sample=lambda: (0.03, 3, 0),
            band="major",
            settle_seconds=0,
            sample_seconds=10,
            clock=lambda: 0.0,
            sleeper=lambda seconds: None,
        )


def test_wait_loss_band_down_allows_lifecycle_flap():
    now = {"t": 0.0}
    samples = [
        (0.08, 4, 3),
        (0.08, 4, 0),
        (0.00, 0, 3),
        (0.09, 4, 3),
    ]

    def clock():
        return now["t"]

    def sleeper(seconds):
        now["t"] += seconds

    def sample():
        index = min(int(now["t"]), len(samples) - 1)
        return samples[index]

    loss, quality = wait_loss_band(
        sample=sample,
        band="down",
        settle_seconds=0,
        sample_seconds=10,
        clock=clock,
        sleeper=sleeper,
    )
    assert quality == 4
    assert loss >= 0.050


def test_wait_loss_restore_fails_when_staying_down():
    now = {"t": 0.0}

    def clock():
        return now["t"]

    def sleeper(seconds):
        now["t"] += seconds

    with pytest.raises(AssertionError, match="after restore"):
        wait_loss_restore(
            sample=lambda: (0.10, 4, 0),
            timeout=5,
            clock=clock,
            sleeper=sleeper,
        )


def test_wait_loss_restore_accepts_up_and_band_up():
    now = {"t": 0.0}

    def clock():
        return now["t"]

    def sleeper(seconds):
        now["t"] += seconds

    def sample():
        if now["t"] < 2:
            return (0.10, 4, 0)
        return (0.00, 0, 3)

    state, quality = wait_loss_restore(
        sample=sample,
        timeout=5,
        clock=clock,
        sleeper=sleeper,
    )
    assert (state, quality) == (3, 0)


def test_wait_loss_restore_allows_quality_down_when_path_stayed_up():
    state, quality = wait_loss_restore(
        sample=lambda: (0.10, 4, 3),
        timeout=5,
        clock=lambda: 0.0,
        sleeper=lambda seconds: None,
    )
    assert (state, quality) == (3, 4)


def test_wait_loss_restore_fails_when_reconnect_stays_quality_down():
    now = {"t": 0.0}

    def clock():
        return now["t"]

    def sleeper(seconds):
        now["t"] += seconds

    def sample():
        if now["t"] < 1:
            return (0.10, 4, 0)
        return (0.10, 4, 3)

    with pytest.raises(AssertionError, match="band UP"):
        wait_loss_restore(
            sample=sample,
            timeout=5,
            clock=clock,
            sleeper=sleeper,
        )


def test_live_scenario_branches(tmp_path: Path):
    proc = mock.Mock()
    proc.poll.return_value = None
    snaps = {
        "data": _snap({"site_packets_routed_total": 12}),
        "delay": _snap({"path_rtt_seconds": 0.09}),
        "loss-down": _snap({"path_loss_ratio": 0.08, "path_quality": 4, "path_state": 3}),
        "loss-down-flap": _snap(
            {"path_loss_ratio": 0.02, "path_quality": 4, "path_state": 0},
            family="ipv6",
        ),
        "loss-restored": _snap({"path_loss_ratio": 0.0, "path_quality": 0, "path_state": 3}),
        "loss-restored-ipv6": _snap(
            {"path_loss_ratio": 0.0, "path_quality": 0, "path_state": 3},
            family="ipv6",
        ),
        "loss-major": _snap({"path_loss_ratio": 0.03, "path_quality": 3, "path_state": 3}),
        "restore-down": _snap({"path_state": 0}),
        "mtu": _snap({"path_tx_mtu_bytes": 1252, "path_tx_payload_mtu_bytes": 1220}),
            "mtu6": _snap(
                {"path_tx_mtu_bytes": 1232, "path_tx_payload_mtu_bytes": 1200},
                family="ipv6",
            ),
    }

    def load_for(kind):
        def _load(path):
            if kind == "restore":
                return snaps["restore-down"]
            return snaps[kind]

        return _load

    restored = {"done": False}
    patches = [
        mock.patch("conformance.scenarios.netns.setup_veth"),
        mock.patch("conformance.scenarios.netns.teardown"),
        mock.patch("conformance.scenarios.netns.add_delay"),
        mock.patch("conformance.scenarios.netns.add_loss"),
        mock.patch(
            "conformance.scenarios.netns.delete_qdisc",
            side_effect=lambda *args, **kwargs: restored.__setitem__("done", True),
        ),
        mock.patch("conformance.scenarios.netns.run_ip"),
        mock.patch("conformance.scenarios.start_in_netns", return_value=proc),
        mock.patch("conformance.scenarios.read_pid", return_value=11),
        mock.patch("conformance.scenarios.wait_path_up", return_value={}),
        mock.patch("conformance.scenarios.stop_process"),
        mock.patch("conformance.scenarios.snapshot_now"),
        mock.patch("conformance.scenarios.time.sleep"),
    ]
    for patcher in patches:
        patcher.start()
    try:
        ctx = _scenario_ctx(tmp_path)
        with mock.patch("conformance.scenarios.load_snapshot", side_effect=lambda path: snaps["data"]):
            run_live_scenario({"name": "data-ipv4", "kind": "data", "families": ["ipv4"]}, ctx)
        with mock.patch("conformance.scenarios.load_snapshot", side_effect=lambda path: snaps["delay"]):
            run_live_scenario({"name": "netns-delay-ipv4", "kind": "delay", "families": ["ipv4"]}, ctx)

        def load_loss_down(path):
            if restored["done"]:
                return snaps["loss-restored"]
            return snaps["loss-down"]

        restored["done"] = False
        with mock.patch("conformance.scenarios.load_snapshot", side_effect=load_loss_down):
            run_live_scenario(
                {
                    "name": "netns-loss-down-ipv4",
                    "kind": "loss",
                    "families": ["ipv4"],
                    "loss_percent": 10,
                    "band": "down",
                    "settle_seconds": 0,
                },
                ctx,
            )

        def load_loss_down_flap(path):
            if restored["done"]:
                return snaps["loss-restored-ipv6"]
            return snaps["loss-down-flap"]

        restored["done"] = False
        with mock.patch("conformance.scenarios.load_snapshot", side_effect=load_loss_down_flap):
            run_live_scenario(
                {
                    "name": "interop-quality-ipv6",
                    "kind": "loss",
                    "families": ["ipv6"],
                    "loss_percent": 10,
                    "band": "down",
                    "settle_seconds": 0,
                },
                ctx,
            )
        with mock.patch("conformance.scenarios.load_snapshot", side_effect=lambda path: snaps["loss-major"]):
            run_live_scenario(
                {
                    "name": "netns-loss-major-ipv4",
                    "kind": "loss",
                    "families": ["ipv4"],
                    "loss_percent": 3,
                    "band": "major",
                    "settle_seconds": 0,
                },
                ctx,
            )
        with mock.patch("conformance.scenarios.load_snapshot", side_effect=lambda path: snaps["restore-down"]):
            run_live_scenario({"name": "netns-restore-ipv4", "kind": "restore", "families": ["ipv4"]}, ctx)
        with mock.patch("conformance.scenarios.load_snapshot", side_effect=lambda path: snaps["mtu"]):
            run_live_scenario({"name": "mtu-1280-ipv4", "kind": "mtu", "families": ["ipv4"]}, ctx)
            run_live_scenario({"name": "mtu-drop-ipv4", "kind": "mtu", "families": ["ipv4"]}, ctx)

        def gap_load(path):
            text = str(path)
            if "ipv6" in text:
                return snaps["mtu6"]
            return snaps["mtu"]

        with mock.patch("conformance.scenarios.load_snapshot", side_effect=gap_load):
            run_live_scenario(
                {"name": "mtu-family-gap", "kind": "mtu", "families": ["ipv4", "ipv6"]},
                ctx,
            )
        with mock.patch("conformance.scenarios.load_snapshot", side_effect=lambda path: snaps["data"]):
            run_live_scenario(
                {"name": "tcp-handshake-ipv4", "kind": "tcp-handshake", "families": ["ipv4"]},
                ctx,
            )
            run_live_scenario(
                {"name": "tcp-single-path-data-ipv4", "kind": "tcp-data", "families": ["ipv4"]},
                ctx,
            )
        fallback_snaps = [
            _snap({"path_underlay_info": 1, "path_state": 3}),
            _snap({"path_underlay_info": 1, "path_state": 3, "path_quality": 0}),
        ]

        def fallback_load(path):
            return fallback_snaps.pop(0) if fallback_snaps else fallback_snaps

        # The first sample sees TCP, the second sees UDP return.
        calls = {"n": 0}

        def fallback_series(snap, name, labels=None):
            if name == "path_underlay_info":
                calls["n"] += 1
                return 1
            if name == "path_state":
                return 3
            if name == "path_quality":
                return 0
            raise AssertionError(name)

        with mock.patch("conformance.scenarios.netns.drop_udp"), mock.patch(
            "conformance.scenarios.netns.allow_udp"
        ), mock.patch("conformance.scenarios.load_snapshot", return_value={}), mock.patch(
            "conformance.scenarios.series_value", side_effect=fallback_series
        ):
            run_live_scenario(
                {"name": "udp-blocked-fallback-ipv4", "kind": "fallback", "families": ["ipv4"]},
                ctx,
            )
    finally:
        for patcher in patches:
            patcher.stop()


def test_live_scenario_assertion_failures(tmp_path: Path):
    proc = mock.Mock()
    proc.poll.return_value = None
    bad_delay = _snap({"path_rtt_seconds": 0.01})
    patches = [
        mock.patch("conformance.scenarios.netns.setup_veth"),
        mock.patch("conformance.scenarios.netns.teardown"),
        mock.patch("conformance.scenarios.netns.add_delay"),
        mock.patch("conformance.scenarios.start_in_netns", return_value=proc),
        mock.patch("conformance.scenarios.read_pid", return_value=11),
        mock.patch("conformance.scenarios.wait_path_up", return_value={}),
        mock.patch("conformance.scenarios.stop_process"),
        mock.patch("conformance.scenarios.snapshot_now"),
        mock.patch("conformance.scenarios.time.sleep"),
        mock.patch("conformance.scenarios.load_snapshot", return_value=bad_delay),
    ]
    for patcher in patches:
        patcher.start()
    try:
        with pytest.raises(AssertionError):
            run_live_scenario(
                {"name": "netns-delay-ipv4", "kind": "delay", "families": ["ipv4"]},
                _scenario_ctx(tmp_path),
            )
    finally:
        for patcher in patches:
            patcher.stop()


def test_main_usage_errors():
    from conformance.__main__ import main

    assert main(["--mode", "go-only"]) == 2
    assert main(["--mode", "interop", "--go-src", "/tmp"]) == 2
    assert main(["--mode", "self"]) == 2
    assert main(["--mode", "self", "--implementation", "octorsvpn"]) == 2
    assert main(["--mode", "go-only", "--implementation", "octorsvpn", "--go-src", "/tmp"]) == 2
    assert main(["--mode", "self", "--implementation", "octovpn", "--go-src", "/tmp", "--rust-src", "/tmp"]) == 2


def test_smoke_error_paths(tmp_path: Path, monkeypatch):
    from conformance import smoke

    monkeypatch.setattr(smoke, "probe_binary", lambda daemon, peer: {"ok": False, "reasons": ["bad"]})
    with pytest.raises(RuntimeError, match="stub probe failed"):
        smoke.run_smoke(tmp_path / "probe")

    monkeypatch.setattr(
        smoke,
        "probe_binary",
        lambda daemon, peer: {"ok": True, "reasons": [], "version": {}},
    )
    monkeypatch.setattr(smoke, "exercise_snapshot", lambda daemon, work: None)
    monkeypatch.setattr(
        smoke,
        "run_harness",
        lambda **kwargs: {"status": "fail", "results": []},
    )
    with pytest.raises(RuntimeError, match="smoke report status"):
        smoke.run_smoke(tmp_path / "status")

    calls = {"n": 0}

    def harness(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            Path(kwargs["report_path"]).write_text("{}\n", encoding="utf-8")
            return {"status": "pass", "results": []}
        return {"status": "pass", "results": []}

    monkeypatch.setattr(smoke, "run_harness", harness)
    with pytest.raises(RuntimeError, match="did not skip scenarios"):
        smoke.run_smoke(tmp_path / "gate")

    daemon = tmp_path / "daemon"
    daemon.write_text("#!/bin/sh\necho '{}'\n", encoding="utf-8")
    daemon.chmod(0o755)
    with pytest.raises(RuntimeError, match="omitted commit"):
        smoke.smoke_execute(
            {"name": "handshake-ipv4"},
            {"left": "octovpn", "bins": {"octovpn": {"daemon": daemon}}},
        )
    daemon.write_text("#!/bin/sh\necho '{\"commit\":\"unknown\"}'\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="missing name"):
        smoke.smoke_execute({}, {"left": "octovpn", "bins": {"octovpn": {"daemon": daemon}}})


def test_invoke_remote_and_help_edges():
    cmd = invoke.peer_run(
        "octovpn-peer",
        mode="generator",
        site_id=1,
        peer_site_id=2,
        metrics="/tmp/m.json",
        remote="192.0.2.2:4500",
    )
    assert "--remote" in cmd
    assert invoke.cli_contract_error("run and --config FILE", "daemon") is None
    assert invoke.cli_contract_error("run with no config flag here", "daemon")
    assert invoke.cli_contract_error("--metrics FILE", "peer")


def test_snapshot_timeout(tmp_path: Path):
    snap = tmp_path / "snap.json"
    snap.write_text("{}\n", encoding="utf-8")
    with mock.patch("conformance.process.os.kill"):
        with pytest.raises(TimeoutError):
            snapshot_now(1, snap, timeout=0.2)


def test_probe_missing_binary(tmp_path: Path):
    result = probe.probe_binary(tmp_path / "missing-daemon", tmp_path / "missing-peer")
    assert result["ok"] is False


def test_scenario_failure_branches(tmp_path: Path):
    proc = mock.Mock()
    proc.poll.return_value = 1
    with mock.patch("conformance.scenarios.netns.setup_veth"), mock.patch(
        "conformance.scenarios.netns.teardown"
    ), mock.patch("conformance.scenarios.start_in_netns", return_value=proc), mock.patch(
        "conformance.scenarios.stop_process"
    ), mock.patch("conformance.scenarios.time.sleep"):
        with pytest.raises(RuntimeError, match="exited"):
            run_live_scenario(
                {"name": "handshake-ipv4", "kind": "handshake", "families": ["ipv4"]},
                {
                    "workdir": str(tmp_path),
                    "bins": {"octovpn": {"daemon": Path("/bin/true"), "peer": Path("/bin/true")}},
                    "left": "octovpn",
                    "right": "octovpn",
                },
            )


def test_smoke_run(tmp_path: Path):
    from conformance.smoke import run_smoke

    report = run_smoke(tmp_path)
    assert report["status"] == "pass"
    assert (tmp_path / "octovpn-go-only" / "smoke-report.json").is_file()
    assert (tmp_path / "octovpn-go-only" / "smoke-gated.json").is_file()


def test_main_pass_and_fail(tmp_path: Path, monkeypatch, capsys):
    from conformance import __main__ as harness_main

    monkeypatch.setattr(
        harness_main,
        "build",
        lambda implementation, source, out: {
            "daemon": tmp_path / "d",
            "peer": tmp_path / "p",
            "config_tool": tmp_path / "c",
        },
    )
    monkeypatch.setattr(
        harness_main,
        "run_harness",
        lambda **kwargs: {"status": "pass", "results": [{"name": "handshake-ipv4", "status": "pass"}]},
    )
    assert harness_main.main(["--mode", "go-only", "--go-src", str(tmp_path), "--workdir", str(tmp_path / "w")]) == 0
    monkeypatch.setattr(
        harness_main,
        "run_harness",
        lambda **kwargs: {"status": "fail", "results": [{"name": "handshake-ipv4", "status": "fail", "detail": "boom"}]},
    )
    assert harness_main.main(["--mode", "go-only", "--go-src", str(tmp_path), "--workdir", str(tmp_path / "w2")]) == 1


def test_main_expected_failure(tmp_path: Path, monkeypatch):
    from conformance import __main__ as harness_main

    monkeypatch.setattr(
        harness_main,
        "build",
        lambda implementation, source, out: {
            "daemon": tmp_path / "d",
            "peer": tmp_path / "p",
            "config_tool": tmp_path / "c",
        },
    )
    monkeypatch.setattr(
        harness_main,
        "run_harness",
        lambda **kwargs: {
            "status": "expected_failure",
            "results": [{"name": "cli", "status": "expected_failure", "detail": "no --config"}],
        },
    )
    assert (
        harness_main.main(
            [
                "--mode",
                "go-only",
                "--go-src",
                str(tmp_path),
                "--workdir",
                str(tmp_path / "work"),
                "--report",
                str(tmp_path / "report.json"),
            ]
        )
        == 1
    )


def test_api_fetch_success():
    class Resp:
        status = 200

        def read(self):
            return b'{"ok":true}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with mock.patch("conformance.api_check.urllib.request.urlopen", return_value=Resp()):
        assert api_check.api_available("http://example.test") is True
        assert api_check.fetch_json("http://example.test") == {"ok": True}
        assert api_check.live_api_status("http://example.test") == "required"


def test_probe_version_command_errors(tmp_path: Path):
    daemon = tmp_path / "daemon"
    peer = tmp_path / "peer"
    daemon.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
    peer.write_text("#!/bin/sh\necho help\n", encoding="utf-8")
    daemon.chmod(0o755)
    peer.chmod(0o755)
    result = probe.probe_binary(daemon, peer)
    assert result["ok"] is False


def test_manifest_duplicate_and_missing_key(tmp_path: Path):
    path = tmp_path / "dup.json"
    path.write_text(
        json.dumps(
            {
                "scenarios": [
                    {
                        "name": "handshake-ipv4",
                        "min_draft": "v1.0.0-draft.9",
                        "families": ["ipv4"],
                        "phase1_go": True,
                        "phase1_interop": False,
                        "required": True,
                    },
                    {
                        "name": "handshake-ipv4",
                        "min_draft": "v1.0.0-draft.9",
                        "families": ["ipv4"],
                        "phase1_go": True,
                        "phase1_interop": False,
                        "required": True,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate"):
        manifest.load_manifest(path)
    path.write_text(json.dumps({"scenarios": [{"name": "handshake-ipv4"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="missing"):
        manifest.load_manifest(path)


def test_wait_path_up_success_and_timeout(tmp_path: Path):
    from conformance.scenarios import wait_path_up

    metrics = tmp_path / "m.json"
    metrics.write_text("{}", encoding="utf-8")
    good = _snap({"path_state": 3})
    with mock.patch("conformance.scenarios.snapshot_now"), mock.patch(
        "conformance.scenarios.load_snapshot", return_value=good
    ):
        assert wait_path_up(metrics, 1, "ipv4", timeout=1)["series"]
    bad = _snap({"path_state": 1})
    with mock.patch("conformance.scenarios.snapshot_now"), mock.patch(
        "conformance.scenarios.load_snapshot", return_value=bad
    ), mock.patch("conformance.scenarios.time.sleep"):
        with pytest.raises(TimeoutError):
            wait_path_up(metrics, 1, "ipv4", timeout=0.01)


def test_stop_process_kill_on_timeout():
    live = mock.Mock()
    live.poll.return_value = None
    live.wait.side_effect = [TimeoutError(), None]
    # subprocess.TimeoutExpired is required by stop_process
    import subprocess

    live.wait.side_effect = [subprocess.TimeoutExpired(cmd="x", timeout=1), None]
    stop_process(live)
    live.kill.assert_called()


def test_start_in_netns(tmp_path: Path):
    from conformance.process import start_in_netns

    with mock.patch("conformance.process.subprocess.Popen") as popen:
        popen.return_value = mock.Mock()
        start_in_netns("ns", ["octovpn", "run"], tmp_path / "log", tmp_path / "pid")
        popen.assert_called()


def test_runner_interop_declared_and_api_required(tmp_path: Path):
    bins = {
        "octovpn": {"daemon": tmp_path / "gd", "peer": tmp_path / "gp"},
        "octorsvpn": {"daemon": tmp_path / "rd", "peer": tmp_path / "rp"},
    }

    def probe_ok(daemon, peer):
        impl = "octovpn" if "g" in str(daemon) else "octorsvpn"
        return {
            "ok": True,
            "reasons": [],
            "version": {
                "implementation": impl,
                "version": "v0",
                "protocol": "v1.0.0-draft.21",
            },
        }

    with mock.patch("conformance.runner.live_api_status", return_value="required"):
        result = run_harness(
            mode="interop",
            workdir=tmp_path,
            report_path=tmp_path / "interop.json",
            bins=bins,
            ci=False,
            api_base="http://127.0.0.1:9100",
            privilege_check=lambda ci: None,
            probe=probe_ok,
            execute=lambda scenario, ctx: None,
        )
    assert result["status"] == "fail"
    assert any(item["name"] == "live-api" for item in result["results"])


def test_resolve_run_modes(tmp_path: Path):
    go_src = tmp_path / "go"
    rust_src = tmp_path / "rust"
    assert is_self_mode("go-only") and is_self_mode("self")
    assert not is_self_mode("interop")
    assert resolve_run(mode="go-only", implementation=None, go_src=go_src, rust_src=None) == (
        "octovpn",
        None,
    )
    assert resolve_run(mode="self", implementation=None, go_src=go_src, rust_src=None)[0] == "octovpn"
    assert resolve_run(mode="self", implementation=None, go_src=None, rust_src=rust_src)[0] == "octorsvpn"
    assert resolve_run(
        mode="self", implementation="octorsvpn", go_src=None, rust_src=rust_src
    ) == ("octorsvpn", None)
    assert resolve_run(mode="interop", implementation="octovpn", go_src=go_src, rust_src=rust_src) == (
        None,
        None,
    )
    assert resolve_run(mode="other", implementation=None, go_src=None, rust_src=None)[1]
    assert resolve_run(mode="self", implementation="other", go_src=go_src, rust_src=None)[1]
    assert resolve_run(mode="go-only", implementation="octorsvpn", go_src=go_src, rust_src=None)[1]
    assert resolve_run(mode="self", implementation=None, go_src=None, rust_src=None)[1]
    assert resolve_run(mode="self", implementation="octovpn", go_src=None, rust_src=None)[1]
    assert resolve_run(mode="self", implementation="octorsvpn", go_src=go_src, rust_src=rust_src)[1]
    assert resolve_run(mode="go-only", implementation=None, go_src=None, rust_src=None)[1]
    assert resolve_run(mode="self", implementation="octorsvpn", go_src=None, rust_src=None)[1]
    assert resolve_run(mode="interop", implementation=None, go_src=go_src, rust_src=None)[1]


def test_runner_self_octorsvpn(tmp_path: Path):
    bins = {"octorsvpn": {"daemon": tmp_path / "d", "peer": tmp_path / "p"}}

    def probe_ok(daemon, peer):
        return {
            "ok": True,
            "reasons": [],
            "version": {
                "implementation": "octorsvpn",
                "version": "v0",
                "protocol": "v1.0.0-draft.24",
            },
        }

    seen = {}

    def execute_ok(scenario, ctx):
        seen["left"] = ctx["left"]
        seen["right"] = ctx["right"]

    result = run_harness(
        mode="self",
        workdir=tmp_path,
        report_path=tmp_path / "self.json",
        bins=bins,
        ci=False,
        implementation="octorsvpn",
        privilege_check=lambda ci: None,
        probe=probe_ok,
        execute=execute_ok,
    )
    assert result["status"] == "pass"
    assert result["mode"] == "self"
    assert result["implementation"] == "octorsvpn"
    assert seen == {"left": "octorsvpn", "right": "octorsvpn"}
    assert any(item["name"] == "tcp-handshake-ipv4" and item["status"] == "pass" for item in result["results"])


def test_main_self_rust(tmp_path: Path, monkeypatch):
    from conformance import __main__ as harness_main

    built = {}

    def fake_build(implementation, source, out):
        built["implementation"] = implementation
        return {
            "daemon": tmp_path / "d",
            "peer": tmp_path / "p",
            "config_tool": tmp_path / "c",
        }

    captured = {}

    def fake_harness(**kwargs):
        captured.update(kwargs)
        return {"status": "pass", "results": [{"name": "handshake-ipv4", "status": "pass"}]}

    monkeypatch.setattr(harness_main, "build", fake_build)
    monkeypatch.setattr(harness_main, "run_harness", fake_harness)
    assert (
        harness_main.main(
            [
                "--mode",
                "self",
                "--implementation",
                "octorsvpn",
                "--rust-src",
                str(tmp_path),
                "--workdir",
                str(tmp_path / "w"),
            ]
        )
        == 0
    )
    assert built["implementation"] == "octorsvpn"
    assert captured["mode"] == "self"
    assert captured["implementation"] == "octorsvpn"
    assert "octorsvpn" in captured["bins"]
    assert "octovpn" not in captured["bins"]


def test_smoke_covers_both_implementations(tmp_path: Path):
    from conformance.smoke import run_smoke

    report = run_smoke(tmp_path)
    assert report["status"] == "pass"
    assert (tmp_path / "octovpn-go-only" / "smoke-report.json").is_file()
    assert (tmp_path / "octovpn-self" / "smoke-report.json").is_file()
    assert (tmp_path / "octorsvpn-self" / "smoke-report.json").is_file()
    rust = json.loads((tmp_path / "octorsvpn-self" / "smoke-report.json").read_text(encoding="utf-8"))
    assert rust["mode"] == "self"
    assert rust["implementation"] == "octorsvpn"


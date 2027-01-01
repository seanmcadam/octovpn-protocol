# SPDX-License-Identifier: GPL-2.0-only
"""Per-host remote operations over an SSH transport."""

from __future__ import annotations

import json
import shlex

from conformance.cross_host.impair import (
    allow_udp_commands,
    clear_netem_commands,
    drop_udp_commands,
    netem_commands,
    udp_drop_ruleset_cross_host,
)
from conformance.cross_host.metrics import parse_metrics
from conformance.invoke import daemon_run, daemon_version, parse_version_json
from conformance.snapshot import SnapshotError


def quote(value: str) -> str:
    return shlex.quote(value)


class HostSession:
    def __init__(
        self,
        *,
        name: str,
        host: dict,
        transport,
        workdir: str,
        sudo: bool,
        api_port: int,
    ):
        self.name = name
        self.host = host
        self.transport = transport
        self.workdir = workdir.rstrip("/")
        self.sudo = sudo
        self.api_port = api_port
        self.implementation = host["implementation"]
        self.bin_dir = f"{self.workdir}/bin"
        self.daemon = f"{self.bin_dir}/{self.implementation}"
        self.config_path = f"{self.workdir}/config.json"
        self.metrics_path = f"{self.workdir}/metrics.json"
        self.pid_path = f"{self.workdir}/daemon.pid"
        self.log_path = f"{self.workdir}/daemon.log"
        self.state_dir = f"{self.workdir}/state"
        self.impaired = False
        self.udp_dropped = False

    def run(self, remote: str, **kwargs):
        return self.transport.run(self.name, remote, **kwargs)

    def prepare(self) -> None:
        self.run(
            "mkdir -p "
            + " ".join(
                quote(path)
                for path in (self.workdir, self.bin_dir, self.state_dir)
            )
        )

    def build(self) -> None:
        src = quote(self.host["src"])
        ref = quote(self.host["ref"])
        self.run(f"git -C {src} fetch --tags --force && git -C {src} checkout {ref}")
        if self.implementation == "octovpn":
            self.run(
                f"cd {src} && go build -o {quote(self.daemon)} ./cmd/octovpn"
            )
        else:
            self.run(f"cd {src} && cargo build --release --bins")
            built = f"{self.host['src'].rstrip('/')}/target/release/octorsvpn"
            self.run(f"cp {quote(built)} {quote(self.daemon)}")

    def version(self) -> dict[str, str]:
        cmd = " ".join(quote(part) for part in daemon_version(self.daemon))
        result = self.run(cmd)
        return parse_version_json(result.stdout)

    def write_config(self, text: str) -> None:
        self.transport.copy_text(self.name, self.config_path, text)

    def start(self) -> None:
        argv = daemon_run(self.daemon, self.config_path, self.metrics_path)
        quoted = " ".join(quote(part) for part in argv)
        script = (
            f"rm -f {quote(self.pid_path)}; "
            f"nohup {quoted} > {quote(self.log_path)} 2>&1 & "
            f"echo $! > {quote(self.pid_path)}"
        )
        self.run(script)

    def pid(self) -> int:
        result = self.run(f"cat {quote(self.pid_path)}")
        text = result.stdout.strip()
        if not text.isdigit():
            raise RuntimeError(f"{self.name}: pid file is empty")
        return int(text)

    def stop(self) -> int | None:
        result = self.run(
            f"if [ -f {quote(self.pid_path)} ]; then "
            f"pid=$(cat {quote(self.pid_path)}); "
            f"kill -TERM \"$pid\" 2>/dev/null || true; "
            f"for i in 1 2 3 4 5 6 7 8; do "
            f"if kill -0 \"$pid\" 2>/dev/null; then sleep 1; else break; fi; "
            f"done; "
            f"if kill -0 \"$pid\" 2>/dev/null; then kill -KILL \"$pid\" 2>/dev/null || true; fi; "
            f"wait \"$pid\" 2>/dev/null; echo $?; "
            f"else echo missing; fi",
            check=False,
        )
        text = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else "missing"
        if text.isdigit():
            return int(text)
        return None

    def metrics(self) -> dict:
        family_local = "127.0.0.1" if self.api_port else "127.0.0.1"
        url = f"http://{family_local}:{self.api_port}/api/v1/metrics"
        api = self.run(f"curl -fsS --max-time 2 {quote(url)}", check=False)
        if api.returncode == 0 and api.stdout.strip():
            try:
                return parse_metrics(json.loads(api.stdout))
            except (json.JSONDecodeError, SnapshotError):
                pass
        url6 = f"http://[::1]:{self.api_port}/api/v1/metrics"
        api6 = self.run(f"curl -fsS --max-time 2 {quote(url6)}", check=False)
        if api6.returncode == 0 and api6.stdout.strip():
            try:
                return parse_metrics(json.loads(api6.stdout))
            except (json.JSONDecodeError, SnapshotError):
                pass
        self.run(
            f"pid=$(cat {quote(self.pid_path)}); kill -USR1 \"$pid\"; sleep 0.2; "
            f"cat {quote(self.metrics_path)}"
        )
        snap = self.run(f"cat {quote(self.metrics_path)}")
        try:
            return parse_metrics(json.loads(snap.stdout))
        except (json.JSONDecodeError, SnapshotError) as exc:
            raise RuntimeError(f"{self.name}: metrics snapshot unreadable: {exc}") from exc

    def link_mtu(self, nic: str | None = None) -> int:
        dev = nic or self.host["nic"]
        result = self.run(f"cat /sys/class/net/{quote(dev)}/mtu")
        return int(result.stdout.strip())

    def drop_udp(self) -> None:
        cmd = drop_udp_commands(sudo=self.sudo)[0]
        remote = " ".join(quote(part) for part in cmd)
        self.run(remote, stdin=udp_drop_ruleset_cross_host())
        self.udp_dropped = True

    def allow_udp(self) -> None:
        cmd = allow_udp_commands(sudo=self.sudo)[0]
        remote = " ".join(quote(part) for part in cmd)
        self.run(remote, check=False)
        self.udp_dropped = False

    def add_loss(self, nic: str, loss_percent: float, ports: list[int], family: str) -> None:
        for cmd in netem_commands(
            nic, loss_percent, ports, sudo=self.sudo, family=family
        ):
            self.run(" ".join(quote(part) for part in cmd))
        self.impaired = True

    def clear_loss(self, nic: str) -> None:
        cmd = clear_netem_commands(nic, sudo=self.sudo)[0]
        self.run(" ".join(quote(part) for part in cmd), check=False)
        self.impaired = False

    def restore(self) -> None:
        if self.udp_dropped:
            self.allow_udp()
        if self.impaired:
            self.clear_loss(self.host["nic"])
            second = self.host.get("second_path") or {}
            if second.get("kind") in ("nic", "vlan") and second.get("nic"):
                self.clear_loss(second["nic"])
        self.stop()

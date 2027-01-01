# SPDX-License-Identifier: GPL-2.0-only
"""Linux network namespace helpers."""

from __future__ import annotations

import subprocess


def run_ip(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["ip", *args], check=check, text=True, capture_output=True)


def setup_veth(ns_a: str, ns_b: str, family: str, mtu: int = 1500) -> None:
    run_ip(["netns", "add", ns_a])
    run_ip(["netns", "add", ns_b])
    run_ip(["link", "add", "veth-a", "type", "veth", "peer", "name", "veth-b"])
    run_ip(["link", "set", "veth-a", "netns", ns_a])
    run_ip(["link", "set", "veth-b", "netns", ns_b])
    for ns, dev in ((ns_a, "veth-a"), (ns_b, "veth-b")):
        run_ip(["-n", ns, "link", "set", "lo", "up"])
        run_ip(["-n", ns, "link", "set", dev, "up"])
        run_ip(["-n", ns, "link", "set", dev, "mtu", str(mtu)])
    if family in ("ipv4", "dual"):
        run_ip(["-n", ns_a, "addr", "add", "192.0.2.1/24", "dev", "veth-a"])
        run_ip(["-n", ns_b, "addr", "add", "192.0.2.2/24", "dev", "veth-b"])
    if family in ("ipv6", "dual"):
        run_ip(["-n", ns_a, "addr", "add", "2001:db8::1/64", "dev", "veth-a"])
        run_ip(["-n", ns_b, "addr", "add", "2001:db8::2/64", "dev", "veth-b"])


def teardown(ns_a: str, ns_b: str) -> None:
    run_ip(["netns", "del", ns_a], check=False)
    run_ip(["netns", "del", ns_b], check=False)


def add_delay(ns: str, dev: str, delay_ms: int) -> None:
    subprocess.run(
        ["ip", "netns", "exec", ns, "tc", "qdisc", "add", "dev", dev, "root", "netem", "delay", f"{delay_ms}ms"],
        check=True,
        text=True,
        capture_output=True,
    )


def add_loss(ns: str, dev: str, percent: int) -> None:
    subprocess.run(
        ["ip", "netns", "exec", ns, "tc", "qdisc", "add", "dev", dev, "root", "netem", "loss", f"{percent}%"],
        check=True,
        text=True,
        capture_output=True,
    )


def udp_drop_ruleset() -> str:
    """Ruleset that drops UDP on both the input and output hooks.

    `udp drop` is invalid nft syntax. The inet family needs
    `meta l4proto udp` so IPv4 and IPv6 are both blocked.
    """
    return (
        "table inet ovpn {\n"
        "  chain input {\n"
        "    type filter hook input priority 0; policy accept;\n"
        "    meta l4proto udp drop\n"
        "  }\n"
        "  chain output {\n"
        "    type filter hook output priority 0; policy accept;\n"
        "    meta l4proto udp drop\n"
        "  }\n"
        "}\n"
    )


def run_nft(ns: str, args: list[str], *, stdin: str | None = None) -> None:
    proc = subprocess.run(
        ["ip", "netns", "exec", ns, "nft", *args],
        input=stdin,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"nft {' '.join(args)} failed in {ns}: {detail}")


def drop_udp(ns: str) -> None:
    run_nft(ns, ["-f", "-"], stdin=udp_drop_ruleset())


def allow_udp(ns: str) -> None:
    run_nft(ns, ["delete", "table", "inet", "ovpn"])


def delete_qdisc(ns: str, dev: str) -> None:
    subprocess.run(
        ["ip", "netns", "exec", ns, "tc", "qdisc", "del", "dev", dev, "root"],
        check=True,
        text=True,
        capture_output=True,
    )

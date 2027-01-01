# Cross-host interoperability test

This document is the protocol-side contract for a manual Go/Rust
interoperability run on two physical Linux systems. The netns harness in
[`docs/CONFORMANCE.md`](CONFORMANCE.md) stays the CI gate. This run uses
real NICs, kernels, and clocks.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

The runner lives in [`conformance/cross_host/`](../conformance/cross_host/).
It is not a CI job. Public CI runs only the runner unit tests.

## Purpose

A netns run proves the wire protocol on one kernel with veth pairs. A
cross-host run proves the same contract across two machines: independent
clocks, real NIC MTU and offload, LAN RTT, and host firewalls.

Pass criteria come from the JSON API, or from the `--metrics FILE`
snapshot until an implementation serves the API. The runner MUST NOT
scrape logs. Latency MUST be read from RTT series
(`path_rtt_seconds`, `gen_rtt_seconds`). One-way generator timestamps
MUST NOT be used: the two hosts do not share a clock.

## Topology

Host A is `desktop2`. Host B is `core1`. Both are Sean's LAN machines.
Their addresses, SSH targets, and NIC names are not stored in this
repository. Fill
[`conformance/cross_host/inventory.example.json`](../conformance/cross_host/inventory.example.json)
locally. Do not invent addresses in that file's committed form.

Default roles: `desktop2` is the server and `core1` is the client.
`--swap` reverses those roles. Each host keeps the implementation named
in the inventory, so a default run is Go server with Rust client when
`desktop2` is `octovpn` and `core1` is `octorsvpn`, and `--swap` is Rust
server with Go client. Both directions MUST be run.

Each scenario runs on IPv4 and on IPv6. A missing family MUST fail the
run.

The data path uses a generator on the client and a loop on the server.
Generator payloads carry the `OVG1` measurement header in
[`docs/ENDPOINTS.md`](ENDPOINTS.md).

## Prerequisites

Both hosts MUST be Linux. The control machine needs SSH access to both
inventory targets. Each host needs `nft`, `tc`, `curl`, and the
toolchain for its implementation (`go` or `cargo`).

The scenarios use loop and generator endpoints, so `CAP_NET_ADMIN` is
not required for TUN creation. Listener ports in the example inventory
are above 1024, so `CAP_NET_BIND_SERVICE` is not required. Privilege
commands from [`docs/OPERATIONS.md`](OPERATIONS.md) still apply when a
later TUN run or a port below 1024 is used:

```bash
sudo setcap 'cap_net_admin+ep' /usr/local/bin/octovpn
sudo setcap 'cap_net_admin+ep' /usr/local/bin/octorsvpn
getcap /usr/local/bin/octovpn
getcap /usr/local/bin/octorsvpn
```

Add `cap_net_bind_service` when a listener port is below 1024. Reapply
`setcap` after replacing the binary.

systemd ambient capabilities:

```ini
AmbientCapabilities=CAP_NET_ADMIN
CapabilityBoundingSet=CAP_NET_ADMIN
NoNewPrivileges=yes
```

The LAN firewall MUST allow the underlay ports between the two hosts:
UDP and TCP 4500, and the second-path port when multipath uses a second
port. API listeners bind loopback; the runner queries them over SSH.

`tc netem` is required for quality and liveness scenarios. The runner
installs a `prio` qdisc on the real NIC and steers only the underlay
ports into a netem band, so the SSH control session stays up. Cleanup
MUST delete that root qdisc and the `inet ovpn_xh` nft table.

## Build and deploy

Each host builds its implementation from source at the inventory `ref`.
Pin a tag or a commit. Do not pin a moving branch for a recorded pass.

octovpn:

```bash
git -C "$SRC" fetch --tags --force
git -C "$SRC" checkout "$REF"
cd "$SRC" && go build -o "$WORKDIR/bin/octovpn" ./cmd/octovpn
```

octorsvpn:

```bash
git -C "$SRC" fetch --tags --force
git -C "$SRC" checkout "$REF"
cd "$SRC" && cargo build --release --bins
cp "$SRC/target/release/octorsvpn" "$WORKDIR/bin/octorsvpn"
```

The runner always passes `--config FILE`. It does not rely on
`/etc/<implementation id>/config.json`. The test `state_dir` is under
the work directory so a non-root run does not need
`/var/lib/<implementation id>`. A system install still defaults to
`/var/lib/octovpn` or `/var/lib/octorsvpn`. See
[`docs/CLI.md`](CLI.md) and [`docs/CONFIG.md`](CONFIG.md).

## Version handshake

Before any scenario, the runner executes `version --json` on both
hosts. The object MUST contain `implementation`, `version`, `protocol`,
and `commit`. The higher `protocol` draft decides compatibility, using
the same rule as Hello: the end with the higher declared protocol
release is the decision maker. A scenario runs only when both pins are
at least `min_draft` in
[`conformance/cross_host/scenarios.json`](../conformance/cross_host/scenarios.json).

## Configuration examples

Addresses below are inventory placeholders. Replace them with the
values from the filled inventory. Documents MUST be pretty-printed JSON.

Server on `desktop2`, IPv4, UDP with TCP fallback:

```json
{
  "site_id": 200,
  "state_dir": "/tmp/octovpn-cross-host/state",
  "sites": [
    {
      "name": "core1",
      "id": 100,
      "paths": [
        {
          "name": "wan",
          "role": "server",
          "underlay": "udp",
          "fallback": "tcp",
          "listen": "CHANGE_ME_DESKTOP2_IPV4:4500"
        }
      ]
    }
  ],
  "endpoints": [
    {
      "name": "loop0",
      "type": "loop"
    }
  ],
  "log": {
    "level": "ERR",
    "format": "text"
  },
  "api": {
    "listeners": [
      {
        "address": "127.0.0.1:9100"
      }
    ],
    "allow": []
  }
}
```

Client on `core1`, IPv6:

```json
{
  "site_id": 100,
  "state_dir": "/tmp/octovpn-cross-host/state",
  "sites": [
    {
      "name": "desktop2",
      "id": 200,
      "paths": [
        {
          "name": "wan",
          "role": "client",
          "underlay": "udp",
          "remote": "[CHANGE_ME_DESKTOP2_IPV6]:4500"
        }
      ]
    }
  ],
  "endpoints": [
    {
      "name": "gen0",
      "type": "generator",
      "family": "ipv6",
      "packet_size": 128,
      "rate_pps": 50,
      "count": 0
    }
  ],
  "log": {
    "level": "ERR",
    "format": "text"
  },
  "api": {
    "listeners": [
      {
        "address": "[::1]:9100"
      }
    ],
    "allow": []
  }
}
```

N+1 multipath adds a second path `wan2`. The default second path is UDP
port 4501 on the same NIC as the primary path. Each host MAY instead set
`second_path.kind` to `nic` or `vlan` in the inventory and fill that
host's second NIC name and addresses.

## Scenario matrix

Every row runs on IPv4 and IPv6, then again with `--swap`.

| Scenario | Minimum draft | Setup | Required observation |
| --- | --- | --- | --- |
| Handshake | `v1.0.0-draft.9` | UDP path, generator and loop | `path_state{path=wan}` is Up (3) on both sides |
| Single-path data | `v1.0.0-draft.9` | `OVG1` generator to loop | `gen_sent_total`, `gen_received_total`, and `loop_bounced_total` at least 10; `path_rtt_seconds` and `gen_rtt_seconds` positive |
| Multipath N+1 | `v1.0.0-draft.18` | Second path; `scheduler.redundancy` `n+1` | Both paths Up; `sched_redundancy_level` at least 1; `sched_copies_sent_total` or `dedup_duplicates_total` shows the extra copy; `dedup_accepted_total` shows first-copy-wins |
| MTU discovery | `v1.0.0-draft.21` | Live NIC MTU | `path_mtu_state` Confirmed (2) for `tx` and `rx`; `path_tx_mtu_bytes` and `path_rx_mtu_bytes` learned; `site_mtu_floor_bytes` is 1280 on IPv6 and 576 on IPv4; `path_below_mtu_floor` matches the floor; IPv6 payload MTU is 20 bytes below IPv4 |
| Quality UP | `v1.0.0-draft.20` | No extra loss | After the 1000-ping window, `path_loss_ratio` `L <= 0.002` and `path_quality` UP (0); path stays Up |
| Quality MINOR_LOSS | `v1.0.0-draft.20` | `tc netem` 0.4% loss | `0.002 < L < 0.007` and `path_quality` MINOR_LOSS (1) |
| Quality DEGRADED | `v1.0.0-draft.20` | `tc netem` 1.2% loss | `0.007 <= L < 0.020` and `path_quality` DEGRADED (2) |
| Quality MAJOR_LOSS | `v1.0.0-draft.20` | `tc netem` 3% loss | `0.020 <= L < 0.050` and `path_quality` MAJOR_LOSS (3) |
| Quality DOWN | `v1.0.0-draft.20` | `tc netem` 10% loss | `L >= 0.050` and `path_quality` DOWN (4); lifecycle stays Up |
| Liveness Down | `v1.0.0-draft.19` | `tc netem` 100% loss | `path_state` becomes Down (0) under the 3 s silence rule, then Up after the qdisc is removed |
| UDP blocked fallback | `v1.0.0-draft.24` | nft `meta l4proto udp drop` on both hosts | Path falls back to TCP (`path_underlay_info{kind=tcp}` = 1, `path_fallbacks_total` increments) after 3 unanswered UDP Hellos or 10 s Down; after UDP is restored, return completes after UDP is Up and UP for 30 s, with a UDP Hello attempt every 60 s; `path_udp_returns_total` increments |
| TCP-only | `v1.0.0-draft.24` | `underlay: tcp` | Handshake and data on TCP; `path_underlay_info{kind=tcp}` = 1. Loss bands MUST NOT be asserted on TCP |
| Graceful Close | `v1.0.0-draft.11` | `SIGTERM` the server | Server exits 0; peer `path_state` becomes Down (0) on Close code 0 |
| Restart | `v1.0.0-draft.9` | Stop and start the client | Path returns to Up; generator data resumes; `underlay_reconnects_total` is present |

Quality waits match the netns harness: wait at least 100 s for the
1000-ping window, then sample until the band matches or 180 s have
passed. The harness MUST NOT use 5% loss as a band assertion.

Fallback timings are the draft.24 rules in
[`spec/octovpn-wire-v1.md`](../spec/octovpn-wire-v1.md#841-tcp-underlay-and-fallback).

## Running

Copy the example inventory, replace every placeholder, then:

```sh
python3 -m conformance.cross_host --inventory inventory.local.json --dry-run
python3 -m conformance.cross_host --inventory inventory.local.json
python3 -m conformance.cross_host --inventory inventory.local.json --swap
```

`--dry-run` prints the remote commands and does not require filled
placeholders. A live run refuses leftover `CHANGE_ME` values.

The report is `cross-host-report.json`, in the same shape as
`conformance-report.json`: `status`, `passed`, `failed`,
`expected_failure`, `not_applicable`, and `results`. Cleanup always
restores nft and tc state.

A cross-host pass is recorded separately from the compatibility table
and from a green netns interop run. See
[`docs/COMPATIBILITY.md`](COMPATIBILITY.md).

## Second path

The committed inventory defaults `second_path.kind` to `port` and
`udp_port` to 4501 on the same NIC as the primary path. That default
does not invent a second NIC. A host that should carry `wan2` on a
second NIC or VLAN sets `second_path.kind` to `nic` or `vlan` and fills
`nic`, `ipv4`, and `ipv6` for that host.

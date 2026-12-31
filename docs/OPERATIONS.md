# Operations

This document is informative. The normative command line is
[`docs/CLI.md`](CLI.md). Both implementations SHOULD follow the systemd,
capability, and `state_dir` notes below. Flag spelling in this document
is historical. New code MUST follow `docs/CLI.md`.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

## `run`

```text
DAEMON run [--config FILE] [--metrics FILE] [--log-level LEVEL]
```

| Flag | Meaning |
| --- | --- |
| `--config FILE` | Config file. When omitted, the daemon reads `/etc/<implementation id>/config.json` |
| `--metrics FILE` | Write the metrics snapshot JSON to `FILE` |
| `--log-level LEVEL` | Syslog log level. Overrides config `log.level` |
| `--foreground` | Accepted. The process always runs in the foreground |

`--metrics` has no default path. The snapshot is written only when
`--metrics` is given. The file is never placed in `state_dir` by default.
The write is atomic: a sibling temp file is written, synced, and renamed
over the destination. The file mode is `0644`.

## Metrics snapshot

The snapshot JSON has `generated_at`, `version`, and `series`. The
normative field rules, including empty `labels`, are in
[`docs/CLI.md`](CLI.md#snapshot-file). Series names, types, and labels
follow [`registry/metrics.json`](../registry/metrics.json). `version` is
the software version string. See also the API snapshot shape in
[`docs/API.md`](API.md#metrics-snapshot).

Until an implementation serves `GET /api/v1/metrics`, process-level
tests MAY assert on this file. A fresh sample needs `SIGUSR1` first,
because the file is not rewritten on a timer. Once the HTTP API exists,
those tests MUST use the API. See
[`docs/TESTING.md`](TESTING.md#metrics-driven-assertions).

The snapshot is written:

- at READY, after `sd_notify` `READY=1`
- on `SIGUSR1`
- at shutdown, after the drain

There is no periodic snapshot timer. A snapshot write failure is logged.
At READY and on `SIGUSR1` the process keeps running. At shutdown the
process still exits 0.

## Signals

| Signal | Behaviour |
| --- | --- |
| `SIGHUP` | Reload the config file. Log settings apply live. TLS and allowlist changes are logged. Other restart-required changes are logged. A bad config is logged and the process keeps running |
| `SIGUSR1` | Write the metrics snapshot when `--metrics` was given |
| `SIGTERM`, `SIGINT` | Send `STOPPING=1`, send graceful Close code 0 on paths that are Up, Hello, or Connecting, drain for up to 5 s, write the snapshot, and exit 0 |
| `SIGUSR2` | Unused. Reserved |

`SIGHUP` with no config file logs that there is nothing to reload and
keeps running. See [`docs/CONFIG.md`](CONFIG.md#reload) for the shared
reload contract.

## systemd

The unit SHOULD use `Type=notify`. The daemon sends `READY=1` when
startup has finished and `STOPPING=1` on `SIGTERM` or `SIGINT`. A
missing `NOTIFY_SOCKET` makes those notifications a no-op, so the same
binary runs outside systemd.

Logs go to stderr. Under systemd, stderr is the journal, and `log.format`
`auto` writes journal lines with a syslog priority prefix. A CLI run
writes text on a terminal and JSON otherwise.

The sample octovpn unit also sets `WatchdogSec=30`. When systemd sets
`WATCHDOG_USEC`, the daemon sends `WATCHDOG=1` at half that interval.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success, including a clean `SIGTERM` or `SIGINT` shutdown |
| 1 | Runtime, config load, privilege preflight, or startup failure |
| 2 | Usage error, flag parse error, unknown command, or a bad `--log-level` at startup |

## Linux capabilities

Startup runs a capability preflight from the loaded config.

- `CAP_NET_ADMIN` is required to create TUN or TAP endpoints.
- `CAP_NET_BIND_SERVICE` is required when a configured listener port is
  below 1024.
- `CAP_NET_RAW` is optional. A missing optional capability is a warning.

A pre-created TUN or TAP can start in degraded mode without
`CAP_NET_ADMIN` when the named device exists and is accessible. Runtime
MTU or address changes then warn and keep the current values.

File capabilities:

```bash
sudo setcap 'cap_net_admin+ep' /usr/local/bin/octovpn
getcap /usr/local/bin/octovpn
```

Add `cap_net_bind_service` when a listener port is below 1024. Reapply
`setcap` after replacing the binary.

systemd ambient capabilities:

```ini
AmbientCapabilities=CAP_NET_ADMIN
CapabilityBoundingSet=CAP_NET_ADMIN
NoNewPrivileges=yes
```

Check a config without starting the daemon:

```bash
DAEMON check-privileges --config FILE
```

A failed required-capability preflight exits 1.

## `state_dir`

The default `/var/lib/<implementation id>` applies when the process runs
at system level: as root, or under systemd. octovpn uses
`/var/lib/octovpn`. octorsvpn uses `/var/lib/octorsvpn`. systemd
detection uses `INVOCATION_ID`, `NOTIFY_SOCKET`, or `JOURNAL_STREAM`.

When the process is a non-root user outside systemd, `state_dir` MUST be
set. A missing `state_dir` in that case is `OVPN-E2012`. That check runs
at startup, after the privilege preflight. It is not a load or schema
validation error, so `check-config` does not apply it. See
[`docs/CONFIG.md`](CONFIG.md#state_dir).

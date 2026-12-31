# Command line

This document is a **draft proposal** for `v1.0.0-draft.22`. It is not
final until reviewed. It makes the daemon, peer, and config-tool command
lines identical across octovpn and octorsvpn, except for the binary name.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

Help text is not normative. Implementations MAY word help differently.
The flags, subcommands, exit codes, and output rules below are normative.

## Binary roles

Binary names stay implementation-specific. The role is what the harness
and operators share.

| Role | octovpn | octorsvpn | Purpose |
| --- | --- | --- | --- |
| daemon | `octovpn` | `octorsvpn` | Long-running process that opens configured paths and endpoints |
| peer | `octovpn-peer` | `octorsvpn-peer` | Standalone loop, sink, or generator used by tests |
| config tool | `octovpncfg` | `octorsvpncfg` | Create, validate, and format a config file |

A conforming implementation MUST ship all three roles. The config-tool
name MUST end in `cfg`. The peer name MUST end in `-peer`. The daemon
name is the implementation id.

## Option syntax

Implementations MUST accept GNU-style long options:

- `--flag value`
- `--flag=value`

Both forms are equivalent. A boolean flag is written `--flag` with no
value, or `--flag=true` and `--flag=false`.

Single-dash forms such as `-config` and short flags such as `-h` MUST be
rejected with exit code 2, except that `-h` and `--help` MAY both print
help. `--help` MUST print help and exit 0.

`run` MUST NOT take a positional config path. The config file is
`--config FILE`.

No environment variable changes these flags. `NOTIFY_SOCKET` and
`WATCHDOG_USEC` keep the systemd meaning in
[`docs/OPERATIONS.md`](OPERATIONS.md).

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success, including a clean `SIGTERM` or `SIGINT` shutdown, and successful `version`, `help`, `config validate`, and `check-privileges` |
| 1 | Runtime failure, config load or validation failure, privilege preflight failure, or startup failure |
| 2 | Usage error: unknown command, unknown flag, missing flag value, missing required flag, or a positional argument where none is allowed |

## Daemon

```text
DAEMON run --config FILE [--metrics FILE] [--log-level LEVEL]
DAEMON check-config --config FILE
DAEMON check-privileges --config FILE
DAEMON version [--json]
DAEMON help
```

| Item | Rule |
| --- | --- |
| `run` | Start the daemon in the foreground. `--config FILE` is required. The process MUST NOT daemonize |
| `--config FILE` | Config file. See [`docs/CONFIG.md`](CONFIG.md) |
| `--metrics FILE` | Write the metrics snapshot to `FILE`. Omitted means no snapshot file. There is no default path |
| `--log-level LEVEL` | Syslog level. Overrides `log.level`. One of `EMERG`, `ALERT`, `CRIT`, `ERR`, `WARNING`, `NOTICE`, `INFO`, `DEBUG` |
| `--foreground` | Accepted and ignored. The process always runs in the foreground |
| `check-config` | Load and validate `--config FILE` without starting the data path. `OVPN-E2012` is not applied |
| `check-privileges` | Report whether the process holds the capabilities the config needs |
| `version` | Print the machine-readable version record |
| `help` | Print help. Wording is not normative |

`run` with no `--config` MUST exit 2. A missing config file MUST exit 1.

### Signals

| Signal | Behaviour |
| --- | --- |
| `SIGUSR1` | Write the metrics snapshot when `--metrics FILE` was given |
| `SIGTERM`, `SIGINT` | Graceful shutdown: `STOPPING=1`, Close code 0, drain up to 5 s, write the snapshot when `--metrics` was given, exit 0 |
| `SIGHUP` | Reload `log`, API TLS, and the API allowlist. Other changes are logged as restart-required. See [`docs/CONFIG.md`](CONFIG.md#reload) |
| `SIGUSR2` | Unused. Reserved |

### Logs

Logs go to stderr. The format follows `log.format` in
[`docs/LOGGING.md`](LOGGING.md). `version --json` writes one JSON object
to stdout and nothing else. Human `version` output is not normative.
Errors that stop the process MUST be written to stderr.

## Peer

The peer MUST accept `--metrics FILE`. The conformance harness reads that
snapshot.

```text
PEER --mode loop|sink|generator --site-id N --peer-site-id N (--listen ADDR | --remote ADDR) [--metrics FILE] [--log-level LEVEL] [--path NAME] [--path-role server|client] [--state-dir DIR]
PEER version [--json]
PEER help
```

| Flag | Rule |
| --- | --- |
| `--mode` | Required. `loop`, `sink`, or `generator` |
| `--site-id` | Required. Local site id |
| `--peer-site-id` | Required. Remote site id |
| `--listen` | Server bind address. Mutually exclusive with `--remote` |
| `--remote` | Client remote address. Mutually exclusive with `--listen` |
| `--metrics FILE` | Write the snapshot. Same rules as the daemon |
| `--log-level` | Same as the daemon |
| `--path` | Path name. Default `wan` |
| `--path-role` | `server` or `client`. Default `server` when `--listen` is set, otherwise `client` |
| `--state-dir` | Directory for `node.id`. Required when the process is not at system level |

Generator flags `--family`, `--packet-size`, `--rate-pps`, and `--count`
MAY be accepted. Their defaults match the config keys in
[`docs/CONFIG.md`](CONFIG.md). `--stdio` MAY be accepted for local tests.
Those optional flags MUST NOT change the required flags above.

The peer uses the same exit codes, signals, and log rules as the daemon.
`--config` on the peer is not required. A peer that accepts `--config`
MUST still accept the flag form above.

## Config tool

```text
CFG init [--site-id N] [--out FILE]
CFG validate --config FILE
CFG fmt --config FILE
CFG cert --cert FILE --key FILE [--host HOST]...
CFG help
```

| Command | Rule |
| --- | --- |
| `init` | Write a minimal valid document. `--site-id` is a non-zero `u32`. If omitted, generate a random non-zero id and write it. Without `--out`, write the document to stdout. With `--out FILE`, write the file |
| `validate` | Load and validate `--config FILE`. Exit 0 on success, 1 on validation failure, 2 on usage error |
| `fmt` | Read `--config FILE` and write pretty-printed JSON to stdout |
| `cert` | Write a self-signed certificate and key |
| `help` | Print help |

`show`, `set`, and `check-privileges` on the config tool are optional
extensions. The harness MUST NOT require them. Privilege checks required
of every implementation are `DAEMON check-privileges`.

## `version --json`

`version --json` MUST write one JSON object to stdout:

```json
{
  "implementation": "octovpn",
  "version": "v0.18.0",
  "protocol": "v1.0.0-draft.22"
}
```

| Field | Rule |
| --- | --- |
| `implementation` | Implementation id: `octovpn` or `octorsvpn` |
| `version` | Software version string |
| `protocol` | Pinned protocol tag, including the draft suffix, for example `v1.0.0-draft.22` |

The object MUST NOT contain other required fields. Extra fields MAY be
present and MUST be ignored by the harness. The conformance harness
parses this object. `version` without `--json` is not the harness
interface.

## Snapshot file

The snapshot written by `--metrics FILE` is UTF-8 JSON with a trailing
newline. Top-level fields MUST be `generated_at`, `version`, and
`series`.

| Field | Rule |
| --- | --- |
| `generated_at` | RFC 3339 UTC timestamp |
| `version` | Software version string |
| `series` | Array of series objects |

Each series MUST have `name`, `type`, and `value`. `type` is `counter`,
`gauge`, or `histogram`. `labels` is an object of string values. An
empty label set MAY be omitted or written as `{}`. Readers MUST treat a
missing `labels` and `{}` as the same empty set.

The snapshot MUST contain every series the process has registered. It
MUST NOT be required to contain a registry series the running build has
not registered. Names, types, and label keys MUST match
[`registry/metrics.json`](../registry/metrics.json).

The file is written at READY, on `SIGUSR1`, and at shutdown. The write
MUST be atomic. The file mode MUST be `0644`. A fresh sample needs
`SIGUSR1` first, because the file is not rewritten on a timer.

The shape matches `GET /api/v1/metrics` in [`docs/API.md`](API.md).
Until an implementation serves that endpoint, process tests MAY read
this file. See [`docs/TESTING.md`](TESTING.md).

## Migration

Current command lines, surveyed at octovpn `v0.18.0` and octorsvpn
`dev` after `v0.14.0`:

| Item | Go today | Rust today | Proposed |
| --- | --- | --- | --- |
| Daemon `run` config | `-config FILE`, optional; empty starts with defaults | positional `[PATH]`, optional | `--config FILE`, required |
| Daemon metrics | `-metrics FILE` | `--metrics FILE` | `--metrics FILE` |
| Daemon log level | `-log-level LEVEL` | not accepted on `run` | `--log-level LEVEL` |
| Daemon foreground | `-foreground` accepted and ignored | always foreground, no flag | `--foreground` accepted and ignored |
| `check-config` | `check-config -config FILE` | `check-config PATH` | `check-config --config FILE` |
| `check-privileges` | `check-privileges -config FILE` | `check-privileges [PATH]` | `check-privileges --config FILE` |
| `version` | prints software version; `--json` prints version and commit | prints software version only | `version --json` prints implementation, version, and pinned protocol tag |
| Single-dash flags | Go `flag` accepts `-config` and `--config` | long flags only; unknown `-` args fail | `--flag` and `--flag=value` only |
| Peer metrics | `--metrics FILE` | no `--metrics` flag | `--metrics FILE` required to be accepted |
| Peer config | flag form, no `--config` | `--config PATH` or flag form | flag form required; `--config` optional |
| Config `init` output | stdout, no path | optional positional `PATH` | stdout, or `--out FILE` |
| Config `validate` / `fmt` | positional `FILE` | positional `PATH` | `--config FILE` |
| Config `cert` | `-cert`, `-key`, `-hosts` | `--cert`, `--key`, repeated `--host` | `--cert`, `--key`, repeated `--host` |
| Config tool extras | `show`, `set`, `check-privileges` | none | optional, not required by the harness |
| Go-only daemon commands | `connect`, `debug-dump` | absent | optional, not required by the harness |

## Open questions

1. Commands that only one implementation has today (`connect`,
   `debug-dump`, config `show` and `set`).
   - A. Require the union, so both implementations add the missing commands.
   - B. Require only the intersection.
   - C. Require the intersection, and allow the extra commands as optional extensions the harness does not call.
   - Recommendation: C. The harness can drive both daemons without waiting for every operator convenience command.
2. `run` without a config file.
   - A. `--config FILE` is required.
   - B. Omitting `--config` starts a built-in document and generates a site id.
   - C. Keep each implementation's current default.
   - Recommendation: A. The harness always writes a config, and a generated site id is not stable across restarts.
3. Single-dash aliases during migration.
   - A. Reject `-config` as soon as this draft is tagged.
   - B. Accept `-config` as an alias of `--config` for one implementation release, then reject it.
   - C. Keep accepting single-dash forms indefinitely.
   - Recommendation: B. Go already accepts both, and a one-release alias avoids breaking current scripts.
4. Empty snapshot `labels`.
   - A. Writers MUST omit empty labels.
   - B. Writers MUST emit `"labels": {}`.
   - C. Writers MAY do either, and readers MUST accept both.
   - Recommendation: C. Go emits `{}` and Rust omits the field today, and both already match the metrics schema.
5. Whether `version --json` must include the git commit.
   - A. Require `commit`.
   - B. Require only `implementation`, `version`, and `protocol`.
   - C. Require `commit` only when the build has one.
   - Recommendation: B. The harness needs the pinned protocol tag. The commit is useful and MAY be an extra field.

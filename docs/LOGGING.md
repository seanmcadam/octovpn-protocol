# Logging

Logging semantics shared by octovpn (Go) and octorsvpn (Rust). Level names
and required record fields MUST match so operators and tests can read
either implementation.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

## Syslog levels

Eight levels, most severe first. Each configured level includes everything
above it.

| Level | Meaning |
| --- | --- |
| `EMERG` | The process cannot continue |
| `ALERT` | Immediate operator action is required |
| `CRIT` | Critical failure, including a recovered panic |
| `ERR` | An operation failed |
| `WARNING` | Unexpected but handled condition |
| `NOTICE` | Normal but significant event |
| `INFO` | Routine operational message. Default `log.level` |
| `DEBUG` | Verbose diagnostics. Per-packet events MUST appear only at `DEBUG` and only when that level is enabled |

The default level is `INFO`. Per-subsystem overrides are set in
`log.subsystems`. The project is Linux-only. `SIGHUP` MUST apply log
setting changes. There is no non-Unix reload signal. `SIGHUP` also
reloads the API TLS certificate and key and the API allowlist. Changes
to paths, sites, or endpoints need a restart for now. See
[`docs/CONFIG.md`](CONFIG.md#reload).

Subsystem names used in this Draft: `core`, `config`, `wire`, `path`,
`underlay`, `site`, `sched`, `mtu`, `frag`, `priv`, `hello`, `api`,
`endpoint`. **Open:** the closed set of subsystem names.

## Required record fields

Every record MUST carry:

| Field | Meaning |
| --- | --- |
| `level` | One of the eight syslog levels |
| `code` | Catalog code from [`registry/messages.json`](../registry/messages.json) |
| `msg` | Message text, matching or expanding the catalog template |
| `subsystem` | Subsystem name |
| `reason` | Short reason when the event has one |
| `version` | Software version string |
| source location | File and line, and function |

Where relevant, the record MUST also carry site, path, peer, endpoint, and
address-family identifiers.

Records at `ERR` and above MUST include a stack trace. Panics MUST be
recovered at worker boundaries, logged at `CRIT` with the stack, and then
handled. The process exits only when recovery is impossible.

Generic messages MUST carry context attributes: subsystem, operation, and
the relevant IDs.

## Output formats

- Text on a terminal.
- JSON when not a terminal, or when `log.format` is `json`.
- Journal format with syslog priority prefixes under systemd.

A bounded in-memory ring keeps recent records for a debug dump. Secrets in
config MUST be redacted in that dump.

## Message catalog

Codes use the scheme `OVPN-` plus a severity letter and a four-digit
number:

- `E` error, `W` warning, `N` notice
- First digit of the number is the subsystem: 1 core and startup, 2
  config, 3 wire, 4 path and underlay, 5 site, scheduler, MTU,
  fragmentation, 6 privileges, 7 handshake and version, 8 API and web, 9
  endpoint and TUN

Examples: `OVPN-E6001` missing capabilities, `OVPN-E7001` incompatible
peer version, `OVPN-W5001` path MTU below floor, `OVPN-N5007` path MTU
changed, `OVPN-W5008` path MTU probe failed.

Each catalog entry has a `severity` from the catalog vocabulary
`error`, `warning`, `notice`, and `crit`. Those values map to syslog
levels `ERR`, `WARNING`, `NOTICE`, and `CRIT`. The letter in the code
is historical and MUST NOT change. The `severity` field is the level
implementations MUST use when they emit the record. A recovered panic
MUST use catalog severity `crit` (`OVPN-E1003`) and MUST be logged at
`CRIT`.

The catalog is append-only. A code never changes number or meaning and is
never reused. Each entry records `introduced_in` and, when deprecated,
`deprecated_in`. Those fields are release labels and follow
[`docs/VERSIONING.md`](VERSIONING.md#conformance-vector-labels).

Logs, CLI errors, API error responses, and handshake reject codes all use
catalog codes.

### Mapping to `registry/error-codes.json`

[`registry/error-codes.json`](../registry/error-codes.json) remains the
wire-facing registry. It stays append-only. Its codes and names MUST NOT
change.

[`registry/messages.json`](../registry/messages.json) is the full
operational catalog. Every code in `error-codes.json` appears in
`messages.json` with the same `code` and `name`:

| Code | Name | In error-codes.json |
| --- | --- | --- |
| `OVPN-E7001` | `incompatible-peer-version` | yes |
| `OVPN-E7002` | `unknown-required-feature-bit` | yes |
| `OVPN-E7003` | `wire-version-unsupported` | yes |
| `OVPN-E7004` | `hello-timeout` | yes |
| `OVPN-E7005` | `known-bad-build` | yes |
| `OVPN-E7006` | `incompatible-protocol-release` | yes |
| `OVPN-E7007` | `verdict-unadvertised-feature` | yes |
| `OVPN-W3001` | `malformed-frame-dropped` | yes |
| `OVPN-W3002` | `unknown-frame-type-dropped` | yes |
| `OVPN-W3003` | `data-received-before-hello` | yes |
| `OVPN-E3004` | `unknown-critical-extension` | yes |
| `OVPN-W3005` | `unsupported-auth-ext-scheme` | yes |
| `OVPN-E7008` | `site-id-loop` | yes |

New wire codes MUST be appended to both registries. Operational codes that
never appear on the wire live only in `messages.json`.

**Open:** mapping from a catalog code such as `OVPN-E7001` to the `u16`
value carried in HelloAck and Close. The wire spec records this as
undecided.

## Metrics

Implementations MUST export:

- `log_messages_total` with labels `level` and `code`

The design plan names `log_messages_total{level}` and
`log_messages_total{code}`. This Draft registers one series with both
labels. **Open:** confirm that choice versus two series that share a name.

## Open questions

- Closed set of subsystem names.
- `u16` encoding of catalog codes on the wire.
- One `log_messages_total` series versus two label sets.
- Journal priority mapping for `NOTICE` versus `INFO` if a platform
  collapses those levels. **TODO.**

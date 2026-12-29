# Shared configuration

This document describes the language-neutral configuration file shared by
octovpn (Go) and octorsvpn (Rust). The JSON Schema is
[`schema/config.schema.json`](../schema/config.schema.json) (JSON Schema
draft 2020-12). Valid and invalid fixtures live in
[`schema/examples/`](../schema/examples/).

Both implementations **MUST** accept the same configuration documents and
**MUST** apply the same defaults. Unknown fields **MUST** be rejected.
Pretty-printed JSON with a 2-space indent is the on-disk form.

Keys and structures that the design plan did not settle are marked **TODO**
or **Open**. Implementations **MUST NOT** treat a TODO as decided behavior.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 [RFC2119] [RFC8174] when they appear in all capitals.

## File shape

The root object MAY contain `sites`, `endpoints`, `scheduler`, `mtu`,
`frag`, `log`, `api`, and `protect`. Every key is optional; omitted keys
take the defaults below.

A minimal valid document is an empty object `{}`, or a document that only
names local endpoints. See
[`schema/examples/valid-minimal.json`](../schema/examples/valid-minimal.json).

**Open:** Node identity (`NodeID`) format and whether the config file
carries a node name or id.

## Addresses and prefixes

Implementations MUST accept IPv4 and IPv6.

| Form | Rule |
| --- | --- |
| IPv4 address | Dotted quad, for example `192.0.2.10` |
| IPv6 address | Colon-hex without brackets, for example `2001:db8::10` |
| Listen or remote socket | IPv4 `host:port`; IPv6 MUST be bracketed `[addr]:port` |
| Prefix | IPv4 or IPv6 CIDR, for example `10.77.0.0/24` or `fd77::/64` |

An unbracketed IPv6 socket address such as `::1:9100` MUST be rejected.

The schema uses regular expressions that are slightly looser than a full
address parser. Implementations MUST still reject strings that are not
valid addresses or prefixes in the named family.

## `sites`

Each site is a remote peer group.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name` | string | required | Site name |
| `id` | integer 0–4294967295 | omitted | Optional numeric site id. **Open:** assignment rules |
| `prefixes` | array of CIDR | `[]` | Inner IPv4 and IPv6 prefixes reached through the site |
| `paths` | array of path objects | `[]` | Underlay connections to the site. A site MAY mix IPv4 and IPv6 paths |
| `endpoints` | array of endpoint objects | `[]` | Local endpoints attached to this site |
| `scheduler` | object | omitted | Per-site scheduler override. **Open:** whether redundancy is global, per-site, or both |

## Paths (connections)

A path is one underlay connection.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name` | string | required | Path name. **Open:** Path ID assignment versus this name |
| `underlay` | `udp` or `tcp` | `udp` | UDP is primary. TCP is the fallback underlay. QUIC is post-1.0 and MUST be rejected |
| `fallback` | `""` or `tcp` | `""` | When `underlay` is `udp`, optional TCP fallback |
| `listen` | socket address | omitted | Optional local bind. **Open:** listen versus connect-only |
| `remote` | socket address | required | Peer address |

## Endpoints

Local packet sources and sinks. Types: `loop`, `sink`, `generator`, `tun`,
`tap`, `proxy`.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name` | string | required | Endpoint name |
| `type` | enum | required | Endpoint type |
| `addresses` | array of CIDR | `[]` | Local interface addresses for `tun` and `tap` |
| `device` | string | `""` | OS device name for `tun` or `tap` |
| `precreated` | boolean | `false` | TUN or TAP already exists and is owned by the process user |
| `listen` | socket address | omitted | Proxy listen address. **TODO:** proxy protocol and remaining proxy keys |

`loop`, `sink`, and `generator` exist so the data path is measurable before
a TUN exists. They are also the modes of the standalone test peer.

When `precreated` is true, the process MAY start without `CAP_NET_ADMIN`.
Address, routes, and MTU MUST already have been set by an administrator.
A runtime MTU change that fails MUST keep the current MTU, log
`OVPN-W9002`, and increment `tun_mtu_change_failed_total`. Per-path
fragmentation still covers packets that exceed a path payload MTU.

**TODO:** generator packet size, interval, and payload family keys.
**TODO:** TAP versus TUN route installation keys.

Top-level `endpoints` holds local endpoints that are not attached to one
site.

## `scheduler`

N sends on the lowest-latency usable path. N+1 sends on the two lowest.
N+m sends on the m+1 lowest. The first complete copy to land wins.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `redundancy` | `n`, `n+1`, or `n+m` | `n` | Redundancy mode |
| `m` | integer ≥ 0 | `0` | Extra copies beyond the first. `n` requires `m` 0. `n+1` requires `m` 1. `n+m` requires `m` ≥ 2 |
| `adaptive` | boolean | `true` | Demote lossy paths and raise `m` automatically, with a hold time |

**TODO:** adaptive loss thresholds, hold time, and hysteresis values.

## `mtu`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `max` | integer ≥ 576 | `1500` | Cap on the underlay datagram size a path may use. Each path settles at min(probed MTU, `mtu.max`) |
| `probe_interval` | duration | `10m` | Periodic re-probe interval |
| `change_min_interval` | duration | `10s` | Minimum interval between interface MTU decreases |
| `increase_hold` | duration | `60s` | Hold time before an interface MTU increase |
| `floor_ipv6` | `1280` | `1280` | Floor when the local endpoint carries IPv6. The value is fixed |
| `floor_ipv4` | `576` | `576` | Floor when the local endpoint carries IPv4 only. The value is fixed |

Floor rules:

1. The interface MTU MUST NOT go below 1280 for an IPv6-capable endpoint,
   or 576 for IPv4 only.
2. The floor follows the inner traffic, not the underlay family. A TUN
   that carries IPv6 uses 1280 even when the underlay path is IPv4.
3. A path whose send payload MTU is below the floor MUST be marked
   unusable, excluded from site MTU and scheduling, and counted
   (`path_below_mtu_floor`, `site_paths_below_floor_total`).
4. The path becomes usable again when a re-probe shows it at or above the
   floor.
5. Probe search starts at a 1200-byte datagram so a path under the floor
   is still measured.

Each direction is probed separately. Payload MTU is Path MTU minus
protector overhead, the 32-byte header, and extensions.

## `frag`

Fragmentation is the last resort: a path fragments an inner packet only
when the packet is larger than its own send payload MTU.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `reassembly_timeout` | duration | `5s` | Incomplete copies expire after this timeout |
| `reassembly_max_bytes` | integer ≥ 1 | `8388608` | Reassembly memory cap (8 MiB). Over the cap, the oldest incomplete copies are dropped |

## `log`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `level` | syslog level | `INFO` | Minimum level. One of `EMERG`, `ALERT`, `CRIT`, `ERR`, `WARNING`, `NOTICE`, `INFO`, `DEBUG` |
| `format` | `auto`, `text`, `json`, `journal` | `auto` | `auto` is text on a terminal and JSON otherwise |
| `ring_size` | integer ≥ 1 | `10000` | In-memory ring of recent records |
| `subsystems` | object of level values | `{}` | Per-subsystem overrides, for example `"path": "DEBUG"` |

See [`docs/LOGGING.md`](LOGGING.md).

## `api`

The API serves JSON. The same process MAY serve the web UI.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `listeners` | array | one HTTP listener on `127.0.0.1:9100` | Listen addresses, including a tunnel-internal IP |
| `allow` | array of CIDR | `[]` | Allowlist for API and web. Empty means loopback only (`127.0.0.0/8` and `::1`) |
| `tls` | object | empty cert and key | Certificate material or self-signed generation |
| `history` | object | 1h window, memory only | History depth and optional disk persistence |

### Listeners

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `address` | socket address | required | Bind address. IPv6 MUST be bracketed. A listener MAY bind the tunnel IP so a remote system reaches the API across the VPN |
| `tls` | boolean | `false` | `false` is HTTP. `true` is HTTPS |

### TLS

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `cert_file` | string | `""` | PEM certificate. Empty with empty `key_file` means the self-signed pair in `state_dir` |
| `key_file` | string | `""` | PEM private key |
| `state_dir` | string | `/var/lib/octovpn` | Directory for the generated pair |
| `self_signed_hosts` | array of string | `[]` | Names and addresses on a generated certificate |

`cert_file` and `key_file` MUST both be set or both be empty. When both
are empty and a listener has `tls` true, the implementation MUST use the
self-signed pair in `state_dir`. If none exists, it MUST generate one on
first start, write the key with mode `0600`, and reuse the pair across
restarts until the files are removed. Certificate reload on hangup is
required; the signal name on non-Unix platforms is **TODO**.

### History

History depth is a time window **or** a memory cap. Setting `window` and a
nonzero `max_bytes` together MUST be rejected (`OVPN-E2003`).

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `interval` | duration | `1s` | Sample period |
| `window` | duration | `1h` | Time-based depth. Used when `max_bytes` is 0 |
| `max_bytes` | integer ≥ 0 | `0` | Memory cap. `0` means the time window applies |
| `persist` | boolean | `false` | Memory only by default |
| `disk_dir` | string | `/var/lib/octovpn/metrics` | Directory used when `persist` is true |
| `disk_max_bytes` | integer ≥ 1 | `268435456` | Disk size limit (256 MiB). Oldest samples dropped first |

Disk persistence writes metric samples only, never packet data.

## `protect`

Auth and crypto plug-in placeholders. Plain frames are the default.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `auth.enabled` | boolean | `false` | Auth plug-in placeholder |
| `auth.scheme` | string | `""` | **TODO:** assigned scheme names |
| `crypto.enabled` | boolean | `false` | Crypto plug-in placeholder |
| `crypto.scheme` | string | `""` | **TODO:** assigned scheme names |

**TODO:** key material, identity, and handshake policy for both plug-ins.

## Semantic checks beyond the schema

Implementations MUST also reject:

1. Addresses or prefixes that the schema regex accepts but that are not
   valid in the named family.
2. Duplicate site, path, or endpoint names. **Open:** uniqueness scope.
3. A `tun` or `tap` endpoint with `precreated` true and no `device`, if
   the implementation cannot open an unnamed pre-created device.
   **Open.**

## Examples

Valid:

- [`valid-minimal.json`](../schema/examples/valid-minimal.json)
- [`valid-dual-stack.json`](../schema/examples/valid-dual-stack.json)
- [`valid-endpoints.json`](../schema/examples/valid-endpoints.json)
- [`valid-history-memory-cap.json`](../schema/examples/valid-history-memory-cap.json)
- [`valid-supplied-tls.json`](../schema/examples/valid-supplied-tls.json)

Invalid:

- [`invalid-unknown-field.json`](../schema/examples/invalid-unknown-field.json)
- [`invalid-log-level.json`](../schema/examples/invalid-log-level.json)
- [`invalid-history-window-and-cap.json`](../schema/examples/invalid-history-window-and-cap.json)
- [`invalid-bad-cidr.json`](../schema/examples/invalid-bad-cidr.json)
- [`invalid-unbracketed-ipv6-listen.json`](../schema/examples/invalid-unbracketed-ipv6-listen.json)
- [`invalid-redundancy-n-with-m.json`](../schema/examples/invalid-redundancy-n-with-m.json)
- [`invalid-tls-cert-without-key.json`](../schema/examples/invalid-tls-cert-without-key.json)
- [`invalid-quic-underlay.json`](../schema/examples/invalid-quic-underlay.json)
- [`invalid-mtu-floor-override.json`](../schema/examples/invalid-mtu-floor-override.json)
- [`invalid-bad-ipv6-prefix.json`](../schema/examples/invalid-bad-ipv6-prefix.json)

## Open questions

- Node ID format and whether it appears in the config file.
- Path ID assignment versus path `name`.
- Whether scheduler redundancy is global, per-site, or both.
- Adaptive loss thresholds and hold times.
- Underlay listen versus connect-only.
- Proxy endpoint protocol and keys.
- Generator traffic parameters.
- Auth and crypto scheme names and key material.
- Exact default for `api.listeners` when the key is omitted: this Draft
  uses HTTP on `127.0.0.1:9100`. Confirm, and confirm whether `[::1]:9100`
  is also a default listener.
- Certificate reload signal on non-Unix platforms.

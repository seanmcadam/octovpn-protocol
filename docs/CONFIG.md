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

The project is Linux-only.

## Loading and validation

Implementations MUST load the configuration document, apply the schema
defaults, and run the schema and semantic checks before using it.
`octovpn check-config` loads and validates without starting the data
path.

Every load attempt MUST increment `config_loads_total{result}`, with
`result` `ok` or `error`. Each validation error MUST increment
`config_validation_errors_total{code}`, where `code` is the catalog code
for that error, for example `OVPN-E2001`. See
[`registry/metrics.json`](../registry/metrics.json).

## File shape

The root object MAY contain `sites`, `endpoints`, `scheduler`, `mtu`,
`frag`, `log`, `api`, and `protect`. Every key is optional; omitted keys
take the defaults below.

A minimal valid document is an empty object `{}`, or a document that only
names local endpoints. See
[`schema/examples/valid-minimal.json`](../schema/examples/valid-minimal.json).

Node identity (`NodeID`) format and any config key for a node name or id
are added in the milestone that needs Node ID. This Draft does not add
those keys.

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
| `name` | string | required | Site name. Site names MUST be globally unique |
| `id` | integer 0–4294967295 | omitted | Optional numeric site id. **Open:** assignment rules |
| `prefixes` | array of CIDR | `[]` | Inner IPv4 and IPv6 prefixes reached through the site |
| `paths` | array of path objects | `[]` | Underlay connections to the site. A site MAY mix IPv4 and IPv6 paths |
| `endpoints` | array of endpoint objects | `[]` | Local endpoints attached to this site |
| `scheduler` | object | omitted | Per-site scheduler. When present, this block replaces the global `scheduler` block as a whole |

Site `name` values MUST be unique across the `sites` array.

## Paths (connections)

A path is one underlay connection.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name` | string | required | Path name. Path names MUST be unique within a site. The same path name MAY appear on two different sites. Path ID assignment versus this name is added in the milestone that needs Path ID |
| `underlay` | `udp` or `tcp` | `udp` | UDP is primary. TCP is the fallback underlay. QUIC is post-1.0 and MUST be rejected |
| `fallback` | `""` or `tcp` | `""` | When `underlay` is `udp`, optional TCP fallback. `fallback: tcp` on a path whose underlay is already `tcp` MUST be rejected |
| `listen` | socket address | omitted | Optional local bind. **Open:** listen versus connect-only |
| `remote` | socket address | required | Peer address |

## Endpoints

Local packet sources and sinks. Types: `loop`, `sink`, `generator`, `tun`,
`tap`, `proxy`.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name` | string | required | Endpoint name. Endpoint names MUST be unique within a site. Top-level endpoint names MUST be unique among themselves |
| `type` | enum | required | Endpoint type |
| `addresses` | array of CIDR | `[]` | Local interface addresses for `tun` and `tap` |
| `device` | string | `""` | OS device name for `tun` or `tap`. Required and non-empty when `precreated` is true |
| `precreated` | boolean | `false` | TUN or TAP already exists and is owned by the process user |
| `listen` | socket address | omitted | Proxy listen address. Proxy protocol and remaining proxy keys are added in milestone M22 |

`loop`, `sink`, and `generator` exist so the data path is measurable before
a TUN exists. They are also the modes of the standalone test peer.

When `precreated` is true, the process MAY start without `CAP_NET_ADMIN`.
Address, routes, and MTU MUST already have been set by an administrator.
A runtime MTU change that fails MUST keep the current MTU, log
`OVPN-W9002`, and increment `tun_mtu_change_failed_total`. Per-path
fragmentation still covers packets that exceed a path payload MTU.

A `tun` or `tap` endpoint with `precreated: true` and no `device`, or with
an empty `device`, is invalid. A pre-created device MUST be named. The
schema and the semantic checks both enforce this.

Generator packet size, interval, and payload family keys are added in
milestone M6. This Draft does not add those keys.

**TODO:** TAP versus TUN route installation keys.

Top-level `endpoints` holds local endpoints that are not attached to one
site. Those names MUST be unique among themselves.

## `scheduler`

N sends on the lowest-latency usable path. N+1 sends on the two lowest.
N+m sends on the m+1 lowest. The first complete copy to land wins.

A global `scheduler` block and a per-site `scheduler` block MAY both
appear. When a site includes `scheduler`, that block replaces the global
block as a whole. There is no field-level merge. Fields omitted from the
per-site block take the schema defaults, not the corresponding global
values. A site that omits `scheduler` uses the global block, or the
schema defaults when the global block is also omitted.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `redundancy` | `n`, `n+1`, or `n+m` | `n` | Redundancy mode |
| `m` | integer ≥ 2 | omitted | Extra copies beyond the first. Allowed only with redundancy `n+m`, where it is required and MUST be ≥ 2. `n` implies `m` 0. `n+1` implies `m` 1. Supplying `m` with `n` or `n+1` is an error |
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

See [`docs/LOGGING.md`](LOGGING.md). `SIGHUP` reloads log settings. See
[Reload](#reload).

## `api`

The API serves JSON. The same process MAY serve the web UI.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `listeners` | array | HTTP on `127.0.0.1:9100` and `[::1]:9100` | Dual-stack loopback listeners. A document MAY also name a tunnel-internal IP |
| `allow` | array of CIDR | `[]` | Allowlist for API and web. Empty means loopback only (`127.0.0.0/8` and `::1`) |
| `tls` | object | empty cert and key | Certificate material or self-signed generation |
| `history` | object | 1h window, memory only | History depth and optional disk persistence |

When `listeners` is omitted, implementations MUST bind both
`127.0.0.1:9100` and `[::1]:9100` as HTTP. An empty `allow` array means
loopback only.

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
restarts until the files are removed. `SIGHUP` reloads the API TLS
certificate and key. See [Reload](#reload).

### History

History depth is a time window **or** a memory cap. Exactly one of
`window` or `max_bytes` MAY be set. Setting both MUST be rejected
(`OVPN-E2003`). If neither is set, the default is `window` of `1h`.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `interval` | duration | `1s` | Sample period |
| `window` | duration | `1h` when neither `window` nor `max_bytes` is set | Time-based depth |
| `max_bytes` | integer ≥ 1 | omitted | Memory cap. Used only when `window` is omitted |
| `persist` | boolean | `false` | Memory only by default |
| `disk_dir` | string | `/var/lib/octovpn/metrics` | Directory used when `persist` is true |
| `disk_max_bytes` | integer ≥ 1 | `268435456` | Disk size limit (256 MiB). Oldest samples dropped first |

Disk persistence writes metric samples only, never packet data.

## `protect`

Auth and crypto plug-in placeholders. Plain frames are the default.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `auth.enabled` | boolean | `false` | Auth plug-in placeholder |
| `auth.scheme` | string | `""` | Assigned scheme names are added on the auth/crypto X track |
| `crypto.enabled` | boolean | `false` | Crypto plug-in placeholder |
| `crypto.scheme` | string | `""` | Assigned scheme names are added on the auth/crypto X track |

Key material, identity, and handshake policy for both plug-ins are added
on the auth/crypto X track. This Draft does not add those keys.

## Reload

The project is Linux-only. The reload signal is `SIGHUP`. There is no
non-Unix reload signal.

On `SIGHUP`, implementations MUST reload:

- `log` settings
- API TLS certificate and key (`api.tls.cert_file` and `api.tls.key_file`)
- API allowlist (`api.allow`)

Changes to `paths`, `sites`, or `endpoints` need a restart for now.

Each `SIGHUP` reload attempt MUST increment `config_reloads_total{result}`,
with `result` `ok` or `error`. A reload that finds changes to `paths`,
`sites`, or `endpoints` MUST increment
`config_reload_restart_required_total`. A successful reload MUST set
`config_last_reload_success_timestamp_seconds` to the Unix time of that
reload. A `SIGHUP` load also counts in `config_loads_total{result}`.
Validation failures during reload MUST increment
`config_validation_errors_total{code}`. See
[`registry/metrics.json`](../registry/metrics.json).

## Semantic checks beyond the schema

Implementations MUST also reject:

1. Addresses or prefixes that the schema regex accepts but that are not
   valid in the named family.
2. Duplicate names in these scopes:
   - site `name` values MUST be globally unique
   - path `name` values MUST be unique within a site
   - endpoint `name` values MUST be unique within a site
   - top-level endpoint `name` values MUST be unique among themselves
   - the same path name MAY appear on two different sites
3. A `tun` or `tap` endpoint with `precreated` true and no `device`, or
   with an empty `device`. A pre-created device MUST be named.
4. `fallback: tcp` on a path whose `underlay` is `tcp`.
5. `scheduler.m` supplied unless `redundancy` is `n+m`, and `n+m` without
   `m`.
6. `api.history` with both `window` and `max_bytes` set.

The schema already rejects items 3–6. Implementations MUST still apply
those checks.

## Examples

Valid:

- [`valid-minimal.json`](../schema/examples/valid-minimal.json)
- [`valid-dual-stack.json`](../schema/examples/valid-dual-stack.json)
- [`valid-endpoints.json`](../schema/examples/valid-endpoints.json)
- [`valid-history-memory-cap.json`](../schema/examples/valid-history-memory-cap.json)
- [`valid-supplied-tls.json`](../schema/examples/valid-supplied-tls.json)
- [`valid-api-default-listeners.json`](../schema/examples/valid-api-default-listeners.json)
- [`valid-same-path-name-two-sites.json`](../schema/examples/valid-same-path-name-two-sites.json)
- [`valid-precreated-named-device.json`](../schema/examples/valid-precreated-named-device.json)
- [`valid-per-site-scheduler-replace.json`](../schema/examples/valid-per-site-scheduler-replace.json)
- [`valid-scheduler-n1.json`](../schema/examples/valid-scheduler-n1.json)
- [`valid-history-window.json`](../schema/examples/valid-history-window.json)
- [`valid-history-default.json`](../schema/examples/valid-history-default.json)
- [`valid-tcp-underlay.json`](../schema/examples/valid-tcp-underlay.json)

Invalid:

- [`invalid-unknown-field.json`](../schema/examples/invalid-unknown-field.json)
- [`invalid-log-level.json`](../schema/examples/invalid-log-level.json)
- [`invalid-history-window-and-cap.json`](../schema/examples/invalid-history-window-and-cap.json)
- [`invalid-history-window-and-zero-cap.json`](../schema/examples/invalid-history-window-and-zero-cap.json)
- [`invalid-bad-cidr.json`](../schema/examples/invalid-bad-cidr.json)
- [`invalid-unbracketed-ipv6-listen.json`](../schema/examples/invalid-unbracketed-ipv6-listen.json)
- [`invalid-redundancy-n-with-m.json`](../schema/examples/invalid-redundancy-n-with-m.json)
- [`invalid-redundancy-n1-with-m.json`](../schema/examples/invalid-redundancy-n1-with-m.json)
- [`invalid-redundancy-nm-without-m.json`](../schema/examples/invalid-redundancy-nm-without-m.json)
- [`invalid-tls-cert-without-key.json`](../schema/examples/invalid-tls-cert-without-key.json)
- [`invalid-quic-underlay.json`](../schema/examples/invalid-quic-underlay.json)
- [`invalid-mtu-floor-override.json`](../schema/examples/invalid-mtu-floor-override.json)
- [`invalid-bad-ipv6-prefix.json`](../schema/examples/invalid-bad-ipv6-prefix.json)
- [`invalid-duplicate-site-name.json`](../schema/examples/invalid-duplicate-site-name.json)
- [`invalid-duplicate-path-name-in-site.json`](../schema/examples/invalid-duplicate-path-name-in-site.json)
- [`invalid-duplicate-endpoint-name-in-site.json`](../schema/examples/invalid-duplicate-endpoint-name-in-site.json)
- [`invalid-duplicate-top-level-endpoint.json`](../schema/examples/invalid-duplicate-top-level-endpoint.json)
- [`invalid-precreated-tun-without-device.json`](../schema/examples/invalid-precreated-tun-without-device.json)
- [`invalid-precreated-tap-empty-device.json`](../schema/examples/invalid-precreated-tap-empty-device.json)
- [`invalid-tcp-fallback-on-tcp.json`](../schema/examples/invalid-tcp-fallback-on-tcp.json)
- [`invalid-node-id-key.json`](../schema/examples/invalid-node-id-key.json)
- [`invalid-path-id-key.json`](../schema/examples/invalid-path-id-key.json)
- [`invalid-generator-keys.json`](../schema/examples/invalid-generator-keys.json)
- [`invalid-proxy-protocol-key.json`](../schema/examples/invalid-proxy-protocol-key.json)

## Open questions

- Site `id` assignment rules.
- Adaptive loss thresholds and hold times.
- Underlay listen versus connect-only.
- TAP versus TUN route installation keys.

Deferred, not open for this Draft:

- Node ID format and config keys: added in the milestone that needs Node ID.
- Path ID assignment versus path `name`: added in the milestone that needs Path ID.
- Proxy endpoint protocol and keys: milestone M22.
- Generator traffic parameters: milestone M6.
- Auth and crypto scheme names and key material: auth/crypto X track.

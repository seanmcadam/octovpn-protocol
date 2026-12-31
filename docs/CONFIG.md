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
path. `OVPN-E2012` is a startup check, not a load or schema validation
error, so `check-config` does not apply it.

Every load attempt MUST increment `config_loads_total{result}`, with
`result` `ok` or `error`. Each validation error MUST increment
`config_validation_errors_total{code}`, where `code` is the catalog code
for that error, for example `OVPN-E2001`. See
[`registry/metrics.json`](../registry/metrics.json).

## File shape

The root object MUST contain `site_id`. It MAY contain `sites`,
`endpoints`, `scheduler`, `mtu`, `frag`, `log`, `api`, `protect`,
`compat`, and `state_dir`. Omitted optional keys take the defaults below.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `site_id` | integer 1–4294967295 | required | Local site id sent in Hello offset 12 and HelloAck offset 20. `0` is reserved and invalid. Every `sites[].id` MUST differ from `site_id` |

A minimal valid document names `site_id`. See
[`schema/examples/valid-minimal.json`](../schema/examples/valid-minimal.json).

Node ID is 16 random bytes, generated on first start, stored as `node.id`
in `state_dir`, and stable across restarts. The file is 16 raw bytes,
mode `0600`, and MUST be written atomically. An all-zero value or a
wrong length is corrupt. All-zero Node ID is invalid on the wire.

## `state_dir`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `state_dir` | string | `/var/lib/octovpn` at system level | Directory for `node.id` and other persistent state. Shared by both implementations |

The default `/var/lib/octovpn` applies when the process runs at system
level: as root, or under systemd. When the process runs as a non-root
user outside systemd, `state_dir` MUST be set. `OVPN-E2012` is a startup
check that resolves the effective `state_dir` from privilege and systemd
context. It is not a load or schema validation error. Valid fixtures MAY
omit `state_dir` for that reason.

`api.tls.state_dir` defaults to the top-level `state_dir` when unset.

## Config init

`octovpncfg init` and `octorsvpncfg init` accept `--site-id` with a
non-zero `u32`. If `--site-id` is omitted, `init` MUST generate a random
non-zero `u32` and write it into the config as `site_id` so the value
persists. There is no fixed default site id.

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
| `id` | integer 1–4294967295 | required | Unsigned 32-bit site id for connection management and loop detection. `0` is reserved and invalid. Site `id` values MUST be unique across all sites |
| `prefixes` | array of CIDR | `[]` | Inner IPv4 and IPv6 prefixes reached through the site |
| `paths` | array of path objects | `[]` | Underlay connections to the site. A site MAY mix IPv4 and IPv6 paths |
| `endpoints` | array of endpoint objects | `[]` | Local endpoints attached to this site |
| `scheduler` | object | omitted | Per-site scheduler. When present, this block replaces the global `scheduler` block as a whole |

Site `name` values MUST be unique across the `sites` array. Site `id`
values MUST be unique across the `sites` array. A missing `id`, `id` `0`,
or a duplicate `id` MUST be rejected (`OVPN-E2006`).

The handshake carries the local `site_id` for loop detection. Every
`sites[].id` MUST differ from `site_id` (`OVPN-E2011`). See the wire
spec Hello and HelloAck layouts.

## Paths (connections)

A path is one underlay connection.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name` | string | required | Path name. Path names MUST be unique within a site. The same path name MAY appear on two different sites. Path ID assignment versus this name is added in the milestone that needs Path ID |
| `role` | `server` or `client` | required | Path role as given in config. `server` binds `listen` and accepts only. `client` dials `remote` only |
| `underlay` | `udp` or `tcp` | `udp` | UDP is primary. TCP is the fallback underlay. QUIC is post-1.0 and MUST be rejected |
| `fallback` | `""` or `tcp` | `""` | When `underlay` is `udp`, optional TCP fallback. `fallback: tcp` on a path whose underlay is already `tcp` MUST be rejected |
| `listen` | socket address | omitted | Local bind. Required when `role` is `server`. MUST be omitted when `role` is `client` |
| `remote` | socket address | omitted | Peer address. Required when `role` is `client`. MUST be omitted when `role` is `server` |

A path with no `role`, a `server` path with no `listen`, or a `client`
path with no `remote` MUST be rejected (`OVPN-E2008`). A `server` path
MUST NOT set `remote`. A `client` path MUST NOT set `listen`.

## Endpoints

Local packet sources and sinks. Types: `loop`, `sink`, `generator`, `tun`,
`tap`, `proxy`.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name` | string | required | Endpoint name. Endpoint names MUST be unique within a site. Top-level endpoint names MUST be unique among themselves |
| `type` | enum | required | Endpoint type |
| `addresses` | array of CIDR | `[]` | Local interface addresses for `tun` and `tap` |
| `device` | string or object | `""` | OS device name for `tun` or `tap`, or a faux device object. Required and non-empty when `precreated` is true. A faux device MUST NOT set `precreated` |
| `precreated` | boolean | `false` | TUN or TAP already exists and is owned by the process user |
| `listen` | socket address | omitted | Proxy listen address. Proxy protocol and remaining proxy keys are added in milestone M22 |
| `route_table` | Linux table name or number | `main` | Routing table used when a `tun` installs site prefix routes. Only a `tun` endpoint MAY set this key |
| `packet_size` | integer | `128` | Generator only. Inner packet bytes including the IP header. Minimum is the IP header plus the 20-byte generator header. Maximum is the endpoint MTU |
| `rate_pps` | integer ≥ 1 | `100` | Generator only. Packets per second |
| `family` | `ipv4`, `ipv6`, or `both` | `both` | Generator only. `both` alternates IPv4 and IPv6, starting with IPv4 |
| `count` | unsigned 64-bit integer | `0` | Generator only. Total packets to send. `0` means unlimited |

`loop`, `sink`, and `generator` exist so the data path is measurable before
a TUN exists. They are also the modes of the standalone test peer.
Inner packet formats, loop bounce, and generator measurement are specified
in [`docs/ENDPOINTS.md`](ENDPOINTS.md).

A faux device object has `type` `fauxtun` or `fauxtap`, required
`inject` and `capture` paths, optional `expect` and `match` (`ordered`
or `set`, default `ordered`), `mtu` (default 1500, floor 576), and, for
`fauxtap` only, optional `mac`. `fauxtun` belongs on a `tun` endpoint.
`fauxtap` belongs on a `tap` endpoint. See the wire spec section 14.
Relative `inject`, `capture`, and `expect` paths resolve against the
directory that contains the config file. Absolute paths are used as
written. The process working directory is never consulted. A missing
`inject` file is a startup config error (`OVPN-E2001`).
A decreasing `t_us` in an inject script is a config error
(`OVPN-E2013`). Equal consecutive `t_us` values are allowed. On a
loopback replay, capture `t_us` is the inject offset. A live capture
uses microseconds since the device started.

When `precreated` is true, the process MAY start without `CAP_NET_ADMIN`.
Address, routes, and MTU MUST already have been set by an administrator.
A runtime MTU change that fails MUST keep the current MTU, log
`OVPN-W9002`, and increment `tun_mtu_change_failed_total`. Per-path
fragmentation still covers packets that exceed a path payload MTU.

A `tun` or `tap` endpoint with `precreated: true` and no `device`, or with
an empty `device`, is invalid. A pre-created device MUST be named. The
schema and the semantic checks both enforce this.

Generator keys `packet_size`, `rate_pps`, `family`, and `count` are
allowed only on `generator` endpoints. On any other endpoint type they
MUST be rejected (`OVPN-E2010`). An out-of-range `packet_size`,
`rate_pps` `0`, or an unknown `family` MUST be rejected (`OVPN-E2010`).

For `family` `ipv4`, `packet_size` MUST be at least 40. For `ipv6` or
`both`, `packet_size` MUST be at least 60. Loop, sink, and generator
endpoints use MTU 1500 in this Draft, so `packet_size` MUST NOT exceed
1500.

A `tun` installs an IP route for each `prefixes` entry of its site into
`route_table` (default `main`). A top-level `tun` installs an IP route
for each prefix of every site. When `precreated` is true, those routes
MUST already have been set by an administrator.

A `tap` adds no IP routes. TAP uses a MAC route table: MAC addresses per
site. TAP MAC keys are deferred to milestone M22. This Draft documents
that model and does not add those keys.

An invalid `route_table`, or `route_table` on a non-`tun` endpoint, MUST be
rejected (`OVPN-E2009`).

Top-level `endpoints` holds local endpoints that are not attached to one
site. Those names MUST be unique among themselves.

## `scheduler`

Implementations MUST map `redundancy` to an extra-copy count `m_extra`:
`n` is 0, `n+1` is 1, and `n+m` is `m`. The scheduler MUST select
`1+m_extra` paths. N sends on the lowest-latency usable path. N+1 sends
on the two lowest. N+m sends on the m+1 lowest. The first complete copy
to land wins. Ranking, hysteresis, and shortfall are specified in
[`spec/octovpn-wire-v1.md`](../spec/octovpn-wire-v1.md#87-scheduler-selection).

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
| `adaptive` | boolean | `true` | When true, quality bands affect selection. When false, bands are still measured and reported, eligibility is lifecycle Up only, and ranking is the draft.18 SRTT order. `m` stays fixed |

Path quality bands, the 1000-ping window, and ping rates are fixed spec
constants in [`spec/octovpn-wire-v1.md`](../spec/octovpn-wire-v1.md#88-path-quality).

| Parameter | Default | Meaning |
| --- | --- | --- |
| `adapt_hold` | unused | Reserved and unused in this Draft. Adaptive raise and lower of `m` is deferred |
| `rank_hysteresis` | `max(10% of incumbent SRTT, 2 ms)` for 3 consecutive samples | A sampled challenger replaces a sampled incumbent in the same band only when faster by this margin. A difference equal to the margin counts |

`demote_loss_ratio`, `recover_loss_ratio`, `target_loss_ratio`,
`adapt_hold`, and `rank_hysteresis` stay rejected (`OVPN-E2007`).
The first three are no longer shared defaults.

## `mtu`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `max` | integer ≥ 576 | `1500` | Underlay IP MTU, the value an operator gives `ip link`. Frame cap is `mtu.max` minus 28 on IPv4 plus UDP and minus 48 on IPv6 plus UDP. The search upper bound is the minimum of that frame cap and the local link MTU minus the same overhead |
| `probe_interval` | duration | `10m` | Periodic re-probe interval. A confirmed path also heartbeats its current send MTU every 30 s |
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
5. Probe search starts at a 1200-byte octovpn frame so a path under the
   floor is still measured. If that base cannot be confirmed, the path
   stays unselectable and retries every 30 s.

Only the send MTU is searched. Receive MTU is the largest MTUProbe this
side received from the peer and acknowledged. Probed size is the octovpn
frame length, with IP and UDP headers excluded. Payload MTU is the
confirmed frame MTU minus protector overhead, the 32-byte header, and
extensions.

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

The API serves JSON. The same process MAY serve the web UI. Branding
assets for that UI are specified in [`docs/WEB.md`](WEB.md). The JSON
API MUST NOT serve them.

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
| `state_dir` | string | top-level `state_dir` | Directory for the generated pair. When unset, defaults to the top-level `state_dir` |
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

## `compat`

Local compatibility overrides.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `deny` | array of objects | `[]` | Additional deny-list rows. Each row has `implementation` and `software_version`. Matching is exact string equality. These rows add to the embedded compatibility table and MUST NOT remove table entries |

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
3. Site `id` missing, `0`, or duplicated across sites (`OVPN-E2006`).
    Local `site_id` missing or `0` is a schema error (`OVPN-E2001`).
    A `sites[].id` equal to local `site_id` MUST be rejected
    (`OVPN-E2011`).
4. A `tun` or `tap` endpoint with `precreated` true and no `device`, or
   with an empty `device`. A pre-created device MUST be named.
5. `fallback: tcp` on a path whose `underlay` is `tcp`.
6. `scheduler.m` supplied unless `redundancy` is `n+m`, and `n+m` without
   `m`.
7. `api.history` with both `window` and `max_bytes` set.
8. Reserved adaptive keys `demote_loss_ratio`, `recover_loss_ratio`,
   `adapt_hold`, `rank_hysteresis`, and `target_loss_ratio`
   (`OVPN-E2007`).
9. Path `role` missing, `server` without `listen`, `client` without
   `remote`, `server` with `remote`, or `client` with `listen`
   (`OVPN-E2008`).
10. Invalid `route_table`, or `route_table` on a non-`tun` endpoint
    (`OVPN-E2009`).
11. Generator keys on a non-generator endpoint, `packet_size` outside
    the family minimum and endpoint MTU, `rate_pps` less than 1, or
    `family` other than `ipv4`, `ipv6`, or `both` (`OVPN-E2010`).

The schema already rejects items 3–11 except duplicate site `id` values
and a `sites[].id` equal to local `site_id`. Implementations MUST still
apply those checks.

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
- [`valid-path-server.json`](../schema/examples/valid-path-server.json)
- [`valid-tun-route-table.json`](../schema/examples/valid-tun-route-table.json)
- [`valid-state-dir.json`](../schema/examples/valid-state-dir.json)
- [`valid-tap-no-route-table.json`](../schema/examples/valid-tap-no-route-table.json)
- [`valid-generator.json`](../schema/examples/valid-generator.json)
- [`valid-compat-deny.json`](../schema/examples/valid-compat-deny.json)
- [`valid-fauxtun.json`](../schema/examples/valid-fauxtun.json)
- [`valid-fauxtap.json`](../schema/examples/valid-fauxtap.json)

Invalid fixtures and the catalog code each MUST produce are listed in
[`schema/config-invalid-codes.json`](../schema/config-invalid-codes.json).

- [`invalid-unknown-field.json`](../schema/examples/invalid-unknown-field.json) (`OVPN-E2002`)
- [`invalid-log-level.json`](../schema/examples/invalid-log-level.json) (`OVPN-E2001`)
- [`invalid-history-window-and-cap.json`](../schema/examples/invalid-history-window-and-cap.json) (`OVPN-E2003`)
- [`invalid-history-window-and-zero-cap.json`](../schema/examples/invalid-history-window-and-zero-cap.json) (`OVPN-E2003`)
- [`invalid-bad-cidr.json`](../schema/examples/invalid-bad-cidr.json) (`OVPN-E2004`)
- [`invalid-unbracketed-ipv6-listen.json`](../schema/examples/invalid-unbracketed-ipv6-listen.json) (`OVPN-E2004`)
- [`invalid-redundancy-n-with-m.json`](../schema/examples/invalid-redundancy-n-with-m.json) (`OVPN-E2001`)
- [`invalid-redundancy-n1-with-m.json`](../schema/examples/invalid-redundancy-n1-with-m.json) (`OVPN-E2001`)
- [`invalid-redundancy-nm-without-m.json`](../schema/examples/invalid-redundancy-nm-without-m.json) (`OVPN-E2001`)
- [`invalid-tls-cert-without-key.json`](../schema/examples/invalid-tls-cert-without-key.json) (`OVPN-E2005`)
- [`invalid-quic-underlay.json`](../schema/examples/invalid-quic-underlay.json) (`OVPN-E2001`)
- [`invalid-mtu-floor-override.json`](../schema/examples/invalid-mtu-floor-override.json) (`OVPN-E2001`)
- [`invalid-bad-ipv6-prefix.json`](../schema/examples/invalid-bad-ipv6-prefix.json) (`OVPN-E2004`)
- [`invalid-duplicate-site-name.json`](../schema/examples/invalid-duplicate-site-name.json) (`OVPN-E2001`)
- [`invalid-duplicate-path-name-in-site.json`](../schema/examples/invalid-duplicate-path-name-in-site.json) (`OVPN-E2001`)
- [`invalid-duplicate-endpoint-name-in-site.json`](../schema/examples/invalid-duplicate-endpoint-name-in-site.json) (`OVPN-E2001`)
- [`invalid-duplicate-top-level-endpoint.json`](../schema/examples/invalid-duplicate-top-level-endpoint.json) (`OVPN-E2001`)
- [`invalid-precreated-tun-without-device.json`](../schema/examples/invalid-precreated-tun-without-device.json) (`OVPN-E2001`)
- [`invalid-precreated-tap-empty-device.json`](../schema/examples/invalid-precreated-tap-empty-device.json) (`OVPN-E2001`)
- [`invalid-tcp-fallback-on-tcp.json`](../schema/examples/invalid-tcp-fallback-on-tcp.json) (`OVPN-E2001`)
- [`invalid-node-id-key.json`](../schema/examples/invalid-node-id-key.json) (`OVPN-E2002`)
- [`invalid-path-id-key.json`](../schema/examples/invalid-path-id-key.json) (`OVPN-E2002`)
- [`invalid-generator-packet-size.json`](../schema/examples/invalid-generator-packet-size.json) (`OVPN-E2010`)
- [`invalid-generator-packet-size-ipv6.json`](../schema/examples/invalid-generator-packet-size-ipv6.json) (`OVPN-E2010`)
- [`invalid-generator-rate-pps.json`](../schema/examples/invalid-generator-rate-pps.json) (`OVPN-E2010`)
- [`invalid-generator-family.json`](../schema/examples/invalid-generator-family.json) (`OVPN-E2010`)
- [`invalid-generator-keys-on-loop.json`](../schema/examples/invalid-generator-keys-on-loop.json) (`OVPN-E2010`)
- [`invalid-proxy-protocol-key.json`](../schema/examples/invalid-proxy-protocol-key.json) (`OVPN-E2002`)
- [`invalid-site-id-missing.json`](../schema/examples/invalid-site-id-missing.json) (`OVPN-E2006`)
- [`invalid-site-id-zero.json`](../schema/examples/invalid-site-id-zero.json) (`OVPN-E2006`)
- [`invalid-duplicate-site-id.json`](../schema/examples/invalid-duplicate-site-id.json) (`OVPN-E2006`)
- [`invalid-reserved-adapt-hold.json`](../schema/examples/invalid-reserved-adapt-hold.json) (`OVPN-E2007`)
- [`invalid-reserved-demote-loss-ratio.json`](../schema/examples/invalid-reserved-demote-loss-ratio.json) (`OVPN-E2007`)
- [`invalid-path-role-missing.json`](../schema/examples/invalid-path-role-missing.json) (`OVPN-E2008`)
- [`invalid-server-without-listen.json`](../schema/examples/invalid-server-without-listen.json) (`OVPN-E2008`)
- [`invalid-client-without-remote.json`](../schema/examples/invalid-client-without-remote.json) (`OVPN-E2008`)
- [`invalid-server-with-remote.json`](../schema/examples/invalid-server-with-remote.json) (`OVPN-E2008`)
- [`invalid-client-with-listen.json`](../schema/examples/invalid-client-with-listen.json) (`OVPN-E2008`)
- [`invalid-route-table.json`](../schema/examples/invalid-route-table.json) (`OVPN-E2009`)
- [`invalid-route-table-name.json`](../schema/examples/invalid-route-table-name.json) (`OVPN-E2009`)
- [`invalid-tap-route-table.json`](../schema/examples/invalid-tap-route-table.json) (`OVPN-E2009`)
- [`invalid-compat-deny-missing-version.json`](../schema/examples/invalid-compat-deny-missing-version.json) (`OVPN-E2001`)
- [`invalid-local-site-id-missing.json`](../schema/examples/invalid-local-site-id-missing.json) (`OVPN-E2001`)
- [`invalid-local-site-id-zero.json`](../schema/examples/invalid-local-site-id-zero.json) (`OVPN-E2001`)
- [`invalid-local-site-id-equals-remote.json`](../schema/examples/invalid-local-site-id-equals-remote.json) (`OVPN-E2011`)
- [`invalid-state-dir-empty.json`](../schema/examples/invalid-state-dir-empty.json) (`OVPN-E2001`)
- [`invalid-fauxtun-on-tap.json`](../schema/examples/invalid-fauxtun-on-tap.json) (`OVPN-E2001`)

## Open questions

The four earlier config questions are closed: site `id` assignment,
adaptive scheduler defaults, path `role`, and TUN versus TAP routes.

Deferred, not open for this Draft:

- Path ID assignment versus path `name`: added in the milestone that needs Path ID.
- Proxy endpoint protocol and keys: milestone M22.
- Generator destination selection beyond the `addresses` list and the
  defaults in [`docs/ENDPOINTS.md`](ENDPOINTS.md).
- Auth and crypto scheme names and key material: auth/crypto X track.
- Adaptive threshold config keys: reserved; later release MAY accept them.
- TAP MAC route keys: milestone M22.

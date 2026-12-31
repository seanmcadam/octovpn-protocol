# Shared configuration

This document is the normative configuration reference for octovpn and
octorsvpn. The JSON Schema is
[`schema/config.schema.json`](../schema/config.schema.json). If this
document and the schema disagree, this document wins and the schema MUST
be updated in the same change. Fixtures live in
[`schema/examples/`](../schema/examples/).

Both implementations MUST accept the same documents and MUST apply the
same defaults, except where a default path includes the implementation
id.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

The project is Linux-only.

## File encoding

The file MUST be UTF-8 JSON. The on-disk form written by the config tool
MUST be pretty-printed with a 2-space indent and a trailing newline.
A loader MUST accept any valid JSON encoding of the same document,
including compact JSON. A loader MUST reject a byte-order mark, invalid
UTF-8, trailing data after the JSON value, and a root value that is not
an object. Those failures are `OVPN-E2001`.

Duplicate object keys MUST be rejected (`OVPN-E2001`). Unknown keys MUST
be rejected (`OVPN-E2002`). `log.subsystems` keys are subsystem names and
are not unknown keys.

## Loading

Implementations MUST load the document, apply schema defaults, and run
the semantic checks before using it. `check-config` and the config tool
`validate` command do that without starting the data path.
`OVPN-E2012` is a startup check, not a load error, so those commands do
not apply it.

Every load attempt MUST increment `config_loads_total{result}` with
`result` `ok` or `error`. Each validation error MUST increment
`config_validation_errors_total{code}`.

## Loader differences to close

Surveyed loaders already agree on unknown-key rejection, schema
validation, and relative faux paths. They still differ in these places.
The proposed single rule is the rule in this document.

| Topic | Go today | Rust today | Proposed rule |
| --- | --- | --- | --- |
| Daemon config argument | `-config`, optional | positional path, optional | `--config FILE` overrides. Omitted reads `/etc/<implementation id>/config.json`. See [`docs/CLI.md`](CLI.md) |
| Encoding | JSON bytes | `read_to_string`, so invalid UTF-8 fails | UTF-8 JSON. Invalid UTF-8 is `OVPN-E2001` |
| Defaults | `Load` returns the document; `LoadEffective` applies defaults | `load_path` applies defaults | Load applies defaults before the process uses the document |
| Missing file | load error | load error | `OVPN-E2001`, exit 1 |
| Relative faux paths | resolved against the config file directory | same | same. The working directory MUST NOT be consulted |
| `state_dir` default | resolved at startup | resolved at startup | `/var/lib/<implementation id>`. See [`state_dir`](#state_dir) |

## Root object

The root MUST contain `site_id`. Every other root key is optional.

| Key | Type | Required | Default | Milestone | Meaning |
| --- | --- | --- | --- | --- | --- |
| `site_id` | integer 1–4294967295 | yes | none | handshake | Local site id sent in Hello and HelloAck. `0` is invalid |
| `sites` | array of site objects | no | `[]` | handshake, site loop | Remote sites |
| `endpoints` | array of endpoint objects | no | `[]` | loop, sink, generator, later TUN | Local endpoints not attached to one site |
| `scheduler` | object | no | schema defaults | scheduler | Global scheduler |
| `mtu` | object | no | schema defaults | MTU discovery | Path MTU limits |
| `frag` | object | no | schema defaults | fragmentation | Reassembly limits |
| `log` | object | no | schema defaults | logging | Log level and format |
| `api` | object | no | schema defaults | HTTP API | Listeners, allowlist, TLS, history |
| `protect` | object | no | disabled placeholders | auth/crypto track | Plug-in placeholders |
| `compat` | object | no | empty deny list | handshake | Local deny-list additions |
| `state_dir` | non-empty string | no | see below | startup | Persistent state directory |

## `site_id` and Node ID

`site_id` is required. Missing or `0` is `OVPN-E2001`. Every
`sites[].id` MUST differ from `site_id` (`OVPN-E2011`).

Node ID is 16 random bytes, generated on first start, stored as
`node.id` in `state_dir`, mode `0600`, written atomically. An all-zero
value or a wrong length is corrupt. A `node_id` config key is unknown
(`OVPN-E2002`).

## `state_dir`

| Key | Type | Required | Default | Unit | Meaning |
| --- | --- | --- | --- | --- | --- |
| `state_dir` | string | no | `/var/lib/<implementation id>` at system level | path | Directory for `node.id` and other persistent state |

The default is `/var/lib/octovpn` for octovpn and `/var/lib/octorsvpn`
for octorsvpn, so both implementations can run side by side. The default
applies when the process runs as root or under systemd. A non-root
process outside systemd MUST set `state_dir` (`OVPN-E2012`). An empty
string is `OVPN-E2001`. `api.tls.state_dir` defaults to the top-level
`state_dir` when unset.

## Addresses and prefixes

| Form | Rule |
| --- | --- |
| IPv4 address | Dotted quad, for example `192.0.2.10` |
| IPv6 address | Colon-hex without brackets, for example `2001:db8::10` |
| Socket | IPv4 `host:port`. IPv6 MUST be `[addr]:port`. Port is 1–65535 |
| Prefix | IPv4 or IPv6 CIDR |

An unbracketed IPv6 socket MUST be rejected (`OVPN-E2004`). The schema
regexes are slightly loose. Implementations MUST still reject strings
that are not valid addresses or prefixes in the named family
(`OVPN-E2004`).

## `sites`

| Key | Type | Required | Default | Range | Meaning |
| --- | --- | --- | --- | --- | --- |
| `name` | string | yes | none | length ≥ 1 | Site name. Globally unique |
| `id` | integer | yes | none | 1–4294967295 | Site id. Unique across sites. Missing, `0`, or duplicate is `OVPN-E2006` |
| `prefixes` | array of CIDR | no | `[]` | | Inner prefixes reached through the site |
| `paths` | array of path objects | no | `[]` | | Underlay connections. A site MAY mix IPv4 and IPv6 |
| `endpoints` | array of endpoint objects | no | `[]` | | Endpoints attached to this site |
| `scheduler` | object | no | omitted | | Replaces the global scheduler block as a whole. No field-level merge |

Duplicate site names are `OVPN-E2001`.

## Paths

| Key | Type | Required | Default | Range | Meaning |
| --- | --- | --- | --- | --- | --- |
| `name` | string | yes | none | length ≥ 1 | Unique within a site. The same name MAY appear on two sites |
| `role` | string | yes | none | `server` or `client` | `server` binds `listen`. `client` dials `remote` |
| `underlay` | string | no | `udp` | `udp` or `tcp` | QUIC MUST be rejected (`OVPN-E2001`) |
| `fallback` | string | no | `""` | `""` or `tcp` | `tcp` fallback is allowed only when `underlay` is `udp` |
| `listen` | socket | when `role` is `server` | omitted | | MUST be omitted when `role` is `client` |
| `remote` | socket | when `role` is `client` | omitted | | MUST be omitted when `role` is `server` |

A missing `role`, a server without `listen`, a client without `remote`,
a server with `remote`, or a client with `listen` is `OVPN-E2008`.
`fallback: tcp` on a TCP underlay is `OVPN-E2001`. A `path_id` key is
unknown (`OVPN-E2002`). Path names MUST be unique within a site
(`OVPN-E2001`).

TCP underlay and fallback follow [`spec/octovpn-wire-v1.md`](../spec/octovpn-wire-v1.md#841-tcp-underlay-and-fallback).
A server path with `fallback: tcp` listens for TCP on the same address
and port as UDP. Fallback starts after 3 unanswered UDP Hello attempts,
or after an established UDP path stays Down for 10 s. Return to UDP is
attempted every 60 s and completes only after UDP has been Up and in the
UP quality band for 30 s.

## Endpoints

| Key | Type | Required | Default | Range | Meaning |
| --- | --- | --- | --- | --- | --- |
| `name` | string | yes | none | length ≥ 1 | Unique within a site. Top-level names are unique among themselves |
| `type` | string | yes | none | `loop`, `sink`, `generator`, `tun`, `tap`, `proxy` | Endpoint type |
| `addresses` | array of CIDR | no | `[]` | | Local addresses for `tun` and `tap` |
| `device` | string or faux object | no | `""` | | OS device name, or a faux device. Required and non-empty when `precreated` is true |
| `precreated` | boolean | no | `false` | | Device already exists. A faux device MUST NOT set this |
| `listen` | socket | no | omitted | | Proxy listen address. Remaining proxy keys are milestone M22 |
| `route_table` | name or integer | no | `main` | name `^[A-Za-z_][A-Za-z0-9_.-]*$` or integer 0–4294967295 | TUN only |
| `packet_size` | integer | no | `128` | 40–1500, and at least 60 for IPv6 or both | Generator only. Bytes, including the IP header |
| `rate_pps` | integer | no | `100` | ≥ 1 | Generator only. Packets per second |
| `family` | string | no | `both` | `ipv4`, `ipv6`, `both` | Generator only |
| `count` | integer | no | `0` | 0–18446744073709551615 | Generator only. `0` means unlimited |

Generator keys on any other endpoint type, or out of range, are
`OVPN-E2010`. Invalid `route_table`, or `route_table` on a non-`tun`
endpoint, is `OVPN-E2009`. A pre-created TUN or TAP with a missing or
empty `device` is `OVPN-E2001`. A faux device on the wrong endpoint type
is `OVPN-E2001`. Duplicate endpoint names are `OVPN-E2001`.

A faux device object:

| Key | Type | Required | Default | Meaning |
| --- | --- | --- | --- | --- |
| `type` | string | yes | none | `fauxtun` or `fauxtap` |
| `inject` | string | yes | none | JSON-lines inject script |
| `capture` | string | yes | none | JSON-lines capture file |
| `expect` | string | no | omitted | Expected capture |
| `match` | string | no | `ordered` | `ordered` or `set` |
| `mtu` | integer | no | `1500` | Device MTU, minimum 576 |
| `mac` | string | no | generated | `fauxtap` only |

Relative `inject`, `capture`, and `expect` paths MUST resolve against
the directory that contains the config file. Absolute paths are used as
written. The process working directory MUST NOT be consulted. A missing
`inject` file is `OVPN-E2001`. A decreasing inject `t_us` is
`OVPN-E2013`.

## `scheduler`

| Key | Type | Required | Default | Range | Meaning |
| --- | --- | --- | --- | --- | --- |
| `redundancy` | string | no | `n` | `n`, `n+1`, `n+m` | Extra copies: `n` is 0, `n+1` is 1, `n+m` is `m` |
| `m` | integer | when `redundancy` is `n+m` | omitted | ≥ 2 | Required with `n+m`. MUST NOT be set with `n` or `n+1` (`OVPN-E2001`) |
| `adaptive` | boolean | no | `true` | | When false, ranking stays the draft.18 SRTT order |

Reserved and rejected (`OVPN-E2007`): `demote_loss_ratio`,
`recover_loss_ratio`, `target_loss_ratio`, `adapt_hold`,
`rank_hysteresis`.

A site `scheduler` block replaces the global block as a whole. Omitted
fields in that block take schema defaults, not the global values.

## `mtu`

| Key | Type | Required | Default | Range | Unit | Meaning |
| --- | --- | --- | --- | --- | --- | --- |
| `max` | integer | no | `1500` | ≥ 576 | bytes | Underlay IP MTU. Frame cap is this value minus 28 on IPv4 plus UDP and minus 48 on IPv6 plus UDP |
| `probe_interval` | duration | no | `10m` | | time | Periodic re-probe interval |
| `change_min_interval` | duration | no | `10s` | | time | Minimum interval between interface MTU decreases |
| `increase_hold` | duration | no | `60s` | | time | Hold before an interface MTU increase |
| `floor_ipv6` | integer | no | `1280` | exactly 1280 | bytes | Floor when the endpoint carries IPv6 |
| `floor_ipv4` | integer | no | `576` | exactly 576 | bytes | Floor when the endpoint carries IPv4 only |

A floor override is `OVPN-E2001`. A duration MUST match
`^[0-9]+(ns|us|ms|s|m|h)$`. Any other duration is `OVPN-E2001`.

## `frag`

| Key | Type | Required | Default | Range | Unit | Meaning |
| --- | --- | --- | --- | --- | --- | --- |
| `reassembly_timeout` | duration | no | `5s` | | time | Incomplete copies expire after this timeout |
| `reassembly_max_bytes` | integer | no | `8388608` | ≥ 1 | bytes | Reassembly memory cap. Over the cap, the oldest incomplete copies are dropped |

## `log`

| Key | Type | Required | Default | Range | Meaning |
| --- | --- | --- | --- | --- | --- |
| `level` | string | no | `INFO` | syslog level | Minimum level |
| `format` | string | no | `auto` | `auto`, `text`, `json`, `journal` | `auto` is text on a terminal and JSON otherwise |
| `ring_size` | integer | no | `10000` | ≥ 1 | In-memory ring of recent records |
| `subsystems` | object | no | `{}` | values are syslog levels | Per-subsystem overrides |

An unknown level is `OVPN-E2001`. See [`docs/LOGGING.md`](LOGGING.md).

## `api`

| Key | Type | Required | Default | Meaning |
| --- | --- | --- | --- | --- |
| `listeners` | array | no | HTTP on `127.0.0.1:9100` and `[::1]:9100` | Each item has `address` and optional `tls` (default false) |
| `allow` | array of CIDR | no | `[]` | Empty means loopback only |
| `tls` | object | no | empty cert and key | Certificate material |
| `history` | object | no | `window` `1h` | History depth |

### `api.tls`

| Key | Type | Required | Default | Meaning |
| --- | --- | --- | --- | --- |
| `cert_file` | string | no | `""` | PEM certificate |
| `key_file` | string | no | `""` | PEM private key |
| `state_dir` | string | no | top-level `state_dir` | Directory for a generated pair |
| `self_signed_hosts` | array of string | no | `[]` | Names on a generated certificate |

`cert_file` and `key_file` MUST both be set or both be empty
(`OVPN-E2005`).

### `api.history`

| Key | Type | Required | Default | Unit | Meaning |
| --- | --- | --- | --- | --- | --- |
| `interval` | duration | no | `1s` | time | Sample period |
| `window` | duration | no | `1h` when `max_bytes` is omitted | time | Time depth |
| `max_bytes` | integer ≥ 1 | no | omitted | bytes | Memory cap, used only when `window` is omitted |
| `persist` | boolean | no | `false` | | Memory only by default |
| `disk_dir` | string | no | `/var/lib/<implementation id>/metrics` | path | Used when `persist` is true |
| `disk_max_bytes` | integer ≥ 1 | no | `268435456` | bytes | Disk limit. Oldest samples dropped first |

Setting both `window` and `max_bytes` is `OVPN-E2003`.

## `protect`

| Key | Type | Required | Default | Meaning |
| --- | --- | --- | --- | --- |
| `auth.enabled` | boolean | no | `false` | Auth plug-in placeholder |
| `auth.scheme` | string | no | `""` | Scheme name. Empty means none |
| `crypto.enabled` | boolean | no | `false` | Crypto plug-in placeholder |
| `crypto.scheme` | string | no | `""` | Scheme name. Empty means none |

## `compat`

| Key | Type | Required | Default | Meaning |
| --- | --- | --- | --- | --- |
| `deny` | array | no | `[]` | Extra deny rows. Each row requires `implementation` and `software_version`. Matching is exact string equality. Rows add to the embedded table and MUST NOT remove table entries |

A deny row missing either field is `OVPN-E2001`.

## Reload

The reload signal is `SIGHUP`. On `SIGHUP`, implementations MUST reload
`log`, `api.tls.cert_file`, `api.tls.key_file`, and `api.allow`.
Changes to paths, sites, or endpoints need a restart.

Each reload attempt MUST increment `config_reloads_total{result}`. A
reload that finds restart-required changes MUST increment
`config_reload_restart_required_total`. A successful reload MUST set
`config_last_reload_success_timestamp_seconds`.

## Semantic checks

Implementations MUST also reject:

1. Addresses or prefixes the schema regex accepts but that are invalid in the named family (`OVPN-E2004`).
2. Duplicate names in the scopes listed above (`OVPN-E2001`).
3. Site `id` missing, `0`, or duplicated (`OVPN-E2006`).
4. A `sites[].id` equal to local `site_id` (`OVPN-E2011`).
5. The path, device, scheduler, history, route-table, and generator rules above.

## Examples

Minimal document:

```json
{
  "site_id": 100
}
```

[`valid-minimal.json`](../schema/examples/valid-minimal.json) is the
fixture form, with a loop endpoint.

Complete annotated document. Comments are not allowed in a real file.
The keys below are the ones an operator usually sets:

```json
{
  "site_id": 100,
  "state_dir": "/var/lib/octovpn",
  "sites": [
    {
      "name": "lab",
      "id": 1,
      "prefixes": ["10.77.1.0/24", "fd77:1::/64"],
      "paths": [
        {
          "name": "wan-v4",
          "role": "server",
          "underlay": "udp",
          "listen": "0.0.0.0:4500"
        },
        {
          "name": "wan-v6",
          "role": "client",
          "underlay": "udp",
          "remote": "[2001:db8::10]:4500"
        }
      ]
    }
  ],
  "mtu": {
    "max": 1500,
    "probe_interval": "10m"
  },
  "log": {
    "level": "INFO",
    "format": "auto"
  }
}
```

A larger dual-stack fixture is
[`valid-dual-stack.json`](../schema/examples/valid-dual-stack.json).
Invalid fixtures and the catalog code each MUST produce are listed in
[`schema/config-invalid-codes.json`](../schema/config-invalid-codes.json).

## Deferred

- Path ID assignment versus path `name`.
- Proxy endpoint keys: milestone M22.
- Auth and crypto scheme names and key material.
- Adaptive threshold config keys: reserved.
- TAP MAC route keys: milestone M22.

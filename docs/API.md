# HTTP metrics API

The API serves JSON only. One web UI MUST work against either octovpn or
octorsvpn. Response schemas live in [`schema/api/`](../schema/api/).
API responses MUST stay asset-free: the JSON API MUST NOT serve, embed,
or reference the branding artwork in [`art/`](../art/). Those files are
for the HTML statistics web pages only. See [`docs/WEB.md`](WEB.md).

The design plan names `GET /api/v1/metrics`. The other paths in this
document are the shared Draft contract so both implementations can serve
the same UI. Confirm them before `v1.0.0` is tagged. See Open
questions.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

## Access rules

- Listeners are HTTP, with HTTPS optional per listener. When
  `api.listeners` is omitted, implementations MUST bind HTTP on both
  `127.0.0.1:9100` and `[::1]:9100`. See [`docs/CONFIG.md`](CONFIG.md).
- An IP allowlist of CIDRs applies to API and web alike. An empty
  allowlist permits loopback only (`127.0.0.0/8` and `::1`). A denied
  client MUST receive HTTP 403 and an error envelope with code
  `OVPN-E8001`.
- Listeners MUST be testable on IPv4 and IPv6, including a listener on
  the tunnel-internal IP.
- The project is Linux-only. `SIGHUP` reloads the API TLS certificate
  and key and the API allowlist. Changes to paths, sites, or endpoints
  need a restart for now. There is no non-Unix reload signal.

## Endpoints

| Method | Path | Response schema | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/metrics` | [`metrics.schema.json`](../schema/api/metrics.schema.json) | Full registry snapshot. Every registered series MUST appear |
| `GET` | `/api/v1/summary` | [`summary.schema.json`](../schema/api/summary.schema.json) | Home-page summary: network bandwidth, interface bandwidth, latency, loss |
| `GET` | `/api/v1/interfaces/{name}` | [`interface.schema.json`](../schema/api/interface.schema.json) | Drill-down for one local interface |
| `GET` | `/api/v1/sites/{name}` | [`site.schema.json`](../schema/api/site.schema.json) | Drill-down for one remote site |
| `GET` | `/api/v1/paths/{name}` | [`path.schema.json`](../schema/api/path.schema.json) | Drill-down for one network interface (path) |
| `GET` | `/api/v1/history` | [`history.schema.json`](../schema/api/history.schema.json) | History series. Query parameters: `metric` (required), optional label filters, optional `window` |

`{name}` is the configured site, endpoint, or path name.

A missing resource MUST return HTTP 404 and an error envelope.
A malformed query MUST return HTTP 400 and an error envelope.

## Home page summary

The graphical home page graphs:

1. Network bandwidth (underlay paths): `network_bandwidth.tx_bits_per_second` and `rx_bits_per_second`
2. Interface bandwidth (local endpoints): `interface_bandwidth.tx_bits_per_second` and `rx_bits_per_second`
3. Latency: `latency.seconds`
4. Loss: `loss.ratio`

**TODO:** how latency and loss are aggregated when several paths or sites
exist (minimum, maximum, or primary path).

The summary also lists site, interface, and path names so the UI can link
to the drill-downs.

## Drill-downs

- Per local interface: type, MTU, bandwidth, packet and byte counters.
- Per remote site: site MTU, floor, redundancy, routed packets, path list.
- Per network interface (path): family, state, underlay, RTT, loss,
  bandwidth, per-direction MTU, floor flag.

## History

History is sampled in the API process. Exactly one of `api.history.window`
or `api.history.max_bytes` MAY be set. If neither is set, the default
depth is a 1 hour window. See [`docs/CONFIG.md`](CONFIG.md). Each response
is one series named in [`registry/metrics.json`](../registry/metrics.json).

## Error envelope

Every error response body MUST match
[`schema/api/error.schema.json`](../schema/api/error.schema.json):

```json
{
  "error": {
    "code": "OVPN-E8001",
    "message": "client address is not on the API allowlist",
    "severity": "error",
    "subsystem": "api",
    "reason": "allowlist",
    "context": {
      "client": "192.0.2.50",
      "family": "ipv4"
    }
  }
}
```

`code` MUST be a catalog code from
[`registry/messages.json`](../registry/messages.json).

## Metrics snapshot

`GET /api/v1/metrics` returns `generated_at`, `version`, and `series`.
Each series has `name`, `type` (`counter`, `gauge`, or `histogram`),
`labels`, and `value`. A series with no labels MUST use `"labels": {}`.
Names, types, and labels MUST match
[`registry/metrics.json`](../registry/metrics.json).

Process-level tests MUST read this endpoint once the implementation
serves it. Until then, those tests MAY read the `--metrics FILE`
snapshot described in [`docs/OPERATIONS.md`](OPERATIONS.md#metrics-snapshot).
See [`docs/TESTING.md`](TESTING.md#metrics-driven-assertions).

**TODO:** histogram bucket defaults. The snapshot schema allows a
histogram object; no histogram metric is registered yet.

## Examples

Valid request and response examples are under
[`schema/api/examples/`](../schema/api/examples/). Request examples use
[`schema/api/request.schema.json`](../schema/api/request.schema.json).
`valid-metrics.json` MUST contain every series in
[`registry/metrics.json`](../registry/metrics.json). Invalid fixtures in
that directory MUST fail schema validation or the API semantic checks.

## Open questions

- Confirm paths other than `/api/v1/metrics`.
- Site drill-down keyed by `name` or numeric `id`.
- History query parameter names and whether one request MAY return
  several series.
- Aggregation of home-page latency and loss.
- Histogram encoding and whether any current metric is a histogram.
- Pagination: none is defined; snapshots are assumed to fit in one
  response.

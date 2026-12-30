# Cross-implementation testing

Test requirements shared by octovpn (Go) and octorsvpn (Rust). Both
implementations MUST meet these rules so a single harness and one web UI
can exercise either daemon.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

Tests SHOULD assert through metrics wherever the value is a metric. That
validates the system and the metrics reporting together.

## Dual-stack rule

Every test that touches the network, addresses, MTU, or ICMP MUST run as a
table or as subtests named `ipv4` and `ipv6`. A missing family MUST fail
the run.

Tests with no family, such as pure codec or dedup logic, MUST be marked
family-independent in the coverage list. Any network-facing part of those
areas still runs on both families.

Coverage:

- Underlay sockets over IPv4 and IPv6, UDP and TCP, including a site whose
  paths mix both families.
- Inner IPv4 and IPv6 packets through loop, sink, generator, and later
  TUN, including IPv6 inner packets over an IPv4 underlay and the reverse.
- API and web listeners on IPv4 and IPv6, allowlist entries in both
  families, and the default loopback-only allowlist covering `127.0.0.0/8`
  and `::1`.
- Config: IPv4 and IPv6 addresses, prefixes, and `[v6]:port` listeners
  accepted; invalid forms in either family rejected. Site `id` is
  required and unique. Path `role` is `server` or `client`.
- MTU floor 1280 when IPv6 is carried and 576 for IPv4 only. Underlay
  overhead is 28 bytes for IPv4 plus UDP and 48 bytes for IPv6 plus UDP.
  IPv6 routers never fragment, so an oversize IPv6 datagram is dropped and
  MAY return ICMPv6 Packet Too Big.
- Too-big: ICMP Fragmentation Needed on IPv4 and ICMPv6 Packet Too Big on
  IPv6, both from TUN to the local sender and both as underlay feedback to
  MTU discovery.
- Metrics carry a `family` label where relevant, for example
  `path_tx_frames_total{path,family}` and
  `endpoint_packets_read_total{endpoint,family}`.

A coverage check MUST record which family subtests ran for each test
listed as dual-stack, and MUST fail when `ipv4` or `ipv6` is missing.

## Metrics-driven assertions

- Unit tests SHOULD read the registry snapshot, or its JSON encoding,
  instead of internal fields wherever the value is a metric.
- Process-level tests (loopback, netns, peer) MUST query the JSON API over
  HTTP and assert on the returned series. See [`docs/API.md`](API.md).
- Each milestone lists the metrics it adds. Acceptance MUST check those
  series by name. A missing or misnamed metric MUST fail the test.
- A coverage test MUST compare the set of registered series with
  [`registry/metrics.json`](../registry/metrics.json) for the functions
  the build claims.
- Internal state MAY still be checked where no metric exists, such as
  decoded frame contents.

A test that sleeps and checks nothing does not count.

## Network namespace harness

Remote tests use Linux network namespaces joined by veth pairs.

Topology:

1. Two namespaces, each running a daemon or a daemon and a test peer.
2. One or more veth pairs. Dual-stack links carry IPv4 and IPv6 addresses
   on each end. v4-only and v6-only variants MUST also exist.
3. IPv6 link-local addresses are enough for a v6-only path. Global IPv6
   addresses are added where routing across namespaces needs them.
4. `tc netem` qdiscs apply delay, loss, and related impairment.
5. Per-link MTU is set on the veth devices.

The harness MUST be skipped when the process is unprivileged. CI runs
netns tests in a separate job or locally with the required privileges.
Both families still apply.

### Scenarios

| Scenario | Setup | Required observation |
| --- | --- | --- |
| Baseline | Dual-stack veth, generator to loop or sink | Packets delivered; counters match on both families |
| Delay | netem delay 80 ms | RTT metric rises by about 80 ms |
| Loss | netem loss 5%; 100% loss then restore | Loss metric rises; path goes Down then Up |
| Failover | N+1 or N+m; primary path 100% loss | Traffic continues on the other path; `sched_failovers_total` increments |
| MTU mismatch | Two veth pairs at MTU 1500 and 1280 | Each path and direction reports its own MTU; site MTU follows the smallest usable send payload MTU |
| Floor | One veth at MTU 1200 and another at 1500 | The 1200 path is unusable (`path_below_mtu_floor` = 1); traffic continues on the 1500 path; interface MTU stays at the 1500 path payload MTU |
| Mid-run MTU change | Lower one veth MTU below the interface MTU during the run | Fragments appear in metrics; generator reports no loss; after the interface MTU is lowered, fragmentation stops |
| Mixed family | One site with IPv4 and IPv6 paths | Both paths carry traffic; family labels are present |
| API on tunnel IP | Listener on the tunnel address, query from the far namespace | HTTP succeeds on IPv4 and IPv6 tunnel addresses |

Asymmetric MTU MAY be produced by setting the two ends of a veth
differently where the kernel allows, otherwise by a directional
impairment shim.

## MTU and fragmentation checks

- Probe search is per direction. Config `mtu.max` caps the result.
- A new path joins as usable only after its MTU probe finishes.
- Floor tests MUST place a path just below and just at 1280 (IPv6-capable)
  and 576 (IPv4 only).
- Fragmentation tests MUST cover inner IPv4 and IPv6 packets.
- TUN tests MUST include `ping -M do` and `ping -6` around the MTU, and
  ICMP or ICMPv6 Packet Too Big for packets above the TUN MTU.

## Conformance vectors

Wire conformance uses [`testdata/wire/manifest.json`](../testdata/wire/manifest.json)
and the hex vectors in that directory.

A vector's `protocol` label is the exact release tag where the vector was
introduced or last changed its expected bytes. The same tag-exact rule
applies to registry release labels such as `introduced_in`. Labels and
claimed releases are compared by SemVer 2.0.0 precedence, ignoring the
leading `v`, so `v1.0.0-draft.1` < `v1.0.0-draft.2` < `v1.0.0-draft.3` <
`v1.0.0-draft.4` < `v1.0.0-draft.5` < `v1.0.0-draft.6` < `v1.0.0-draft.7` < `v1.0.0-draft.8` < `v1.0.0-draft.9` < `v1.0.0-draft.10` < `v1.0.0-draft.11` < `v1.0.0-draft.12` < `v1.0.0-draft.13` < `v1.0.0-draft.14` < `v1.0.0-draft.15` < `v1.0.0-draft.16` < `v1.0.0-draft.17` < `v1.0.0-draft.18` < `v1.0.0-draft.19` < `v1.0.0` < `v1.0.1`. An implementation claiming release `R` MUST run
every vector whose label is
less than or equal to `R`: valid vectors decode to the listed JSON, and
rejection vectors fail with the listed error code. A label MUST be valid
SemVer, MUST NOT be greater than the manifest `protocol`, and MUST be
either a tag that already exists or the manifest's own `protocol` value
(the release being prepared). Bare pre-releases such as `v1.0.0-draft`
are not valid labels. See
[`docs/VERSIONING.md`](VERSIONING.md#conformance-vector-labels).

Worked example: the original vectors are labelled `v1.0.0-draft.1`. A
claim of `v1.0.0-draft.1` runs all of them. A claim of `v1.0.0-draft.19`
also runs them. A vector labelled `v1.0.0-draft.19` is skipped by a claim
of `v1.0.0-draft.1`, and a claim of `v1.0.0` runs it.

Inner packet conformance for loop and generator endpoints uses
[`testdata/inner/manifest.json`](../testdata/inner/manifest.json). See
[`docs/ENDPOINTS.md`](ENDPOINTS.md).

Scheduler selection conformance uses
[`testdata/sched/manifest.json`](../testdata/sched/manifest.json).
`python3 tools/check_sched.py` checks those vectors.

Dedup conformance uses
[`testdata/dedup/manifest.json`](../testdata/dedup/manifest.json).
`python3 tools/check_dedup.py` checks those vectors.

Path quality conformance uses
[`testdata/quality/manifest.json`](../testdata/quality/manifest.json).
`python3 tools/check_quality.py` checks those vectors.

A foreign implementation runs the same files. An optional conformance
peer answers Hello, Ping, MTUProbe, and loop traffic as the spec
requires, over IPv4 and IPv6.

Config conformance uses [`schema/config.schema.json`](../schema/config.schema.json),
the semantic checks in [`docs/CONFIG.md`](CONFIG.md), and
[`schema/examples/`](../schema/examples/): valid examples MUST be
accepted, invalid examples MUST be rejected. Each invalid example MUST
produce the catalog code listed in
[`schema/config-invalid-codes.json`](../schema/config-invalid-codes.json).
CI validates each config example against the schema and those semantic
checks.

API conformance uses [`schema/api/`](../schema/api/): live responses from
either implementation MUST validate against those schemas.

## Future Go to Rust interop matrix

When octorsvpn exists, interoperability tests MUST cover at least:

| Case | Families | Notes |
| --- | --- | --- |
| Handshake accept | ipv4, ipv6 | Compatible protocol releases |
| Handshake reject | ipv4, ipv6 | Wire version mismatch, unknown required feature, table miss |
| Lower end adopts HelloAck verdict | ipv4, ipv6 | Accept and reject |
| Equal protocol release tie-break | ipv4, ipv6 | A reject from either side stands |
| Data path, one path | ipv4, ipv6 | Inner packets of both families |
| N+1 redundancy and dedup | ipv4, ipv6 | First complete copy wins |
| MTU probe and floor | ipv4, ipv6 | Including a 1200-byte veth |
| Mid-run MTU change and fragmentation | ipv4, ipv6 | No generator loss |
| TCP fallback | ipv4, ipv6 | UDP blocked |
| API summary and drill-downs | ipv4, ipv6 | Same UI against either daemon |
| Conformance vectors | family-independent codec, then v4 and v6 peers | Same manifest |

Each cell MUST run in both directions: Go initiator to Rust responder, and
Rust initiator to Go responder.

**Open:** which software versions of each implementation enter the
compatibility table `implementations` list.

## Privilege and config tests that both implementations share

- Config fixtures for IPv4 and IPv6, including invalid forms.
- Empty API allowlist denies a non-loopback client in each family.
- History window plus memory cap is rejected.
- Capability preflight: TUN or TAP requires `CAP_NET_ADMIN` unless
  pre-created; a listener below port 1024 requires `CAP_NET_BIND_SERVICE`.

## Open questions

- Exact family-coverage helper interface in each implementation.
- Whether netns tests are mandatory in public CI for both repositories.
- Interop matrix software-version rows.
- Histogram assertions: no histogram metric is registered yet.

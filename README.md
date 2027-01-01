# octovpn-protocol

Language-neutral wire protocol specification, versioning rules, registries, and
conformance test vectors shared by two independent implementations:

- [octovpn](https://github.com/seanmcadam/octovpn) (Go)
- octorsvpn (Rust, not yet created)

This repository is the source of truth for the on-wire format. If an
implementation and this specification disagree, the specification wins and the
implementation is fixed.

## Purpose

octovpn carries inner packets over one or more underlay paths (UDP primary, TCP
fallback; QUIC is post-1.0). Compatibility uses the **wire version** and a
**compatibility table** of protocol releases. Each implementation declares the
protocol release it implements, its implementation id, its software version,
and its feature bits in Hello. The end with the higher declared protocol
release decides, using the table embedded from its pinned spec tag. The lower
end MUST adopt that verdict.

The current document is a **Draft** of wire version 1. The current
protocol document is `v1.0.0-draft.25`. The first pre-release tag is
`v1.0.0-draft.1`, a pinnable snapshot of that Draft with no stability
guarantee. It precedes `v1.0.0`. See
[`spec/octovpn-wire-v1.md`](spec/octovpn-wire-v1.md).

## Repository map

| Path | Contents |
| --- | --- |
| [`README.md`](README.md) | This file |
| [`CHANGES.md`](CHANGES.md) | Accumulated release notes, newest tag first, Unreleased at the top |
| [`LICENSE`](LICENSE) | GNU General Public License version 2 (GPL-2.0-only), full text |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | How to change the wire protocol |
| [`docs/VERSIONING.md`](docs/VERSIONING.md) | Protocol release model, feature-bit allocation, deprecation |
| [`docs/COMPATIBILITY.md`](docs/COMPATIBILITY.md) | Human-readable view of the compatibility table |
| [`docs/CONFIG.md`](docs/CONFIG.md) | Shared configuration keys, defaults, and dual-stack address rules |
| [`docs/CLI.md`](docs/CLI.md) | Shared daemon, peer, and config-tool command line |
| [`docs/ENDPOINTS.md`](docs/ENDPOINTS.md) | Loop bounce and generator inner-packet rules |
| [`docs/API.md`](docs/API.md) | HTTP metrics API endpoints and error envelope |
| [`docs/WEB.md`](docs/WEB.md) | HTML statistics UI branding and serving rules |
| [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | Daemon flags, signals, systemd, capabilities, and state_dir |
| [`docs/LOGGING.md`](docs/LOGGING.md) | Syslog levels, required log fields, and message-code mapping |
| [`docs/TESTING.md`](docs/TESTING.md) | Dual-stack, netns (required public CI job), metrics, vector, and interop test requirements |
| [`docs/CONFORMANCE.md`](docs/CONFORMANCE.md) | Black-box conformance harness, pass rules, and scenario gates |
| [`docs/CROSS-HOST.md`](docs/CROSS-HOST.md) | Manual Go/Rust cross-host interoperability test on desktop2 and core1 |
| [`conformance/`](conformance/) | Python conformance harness and scenario manifest |
| [`conformance/cross_host/`](conformance/cross_host/) | Cross-host runner, inventory example, and scenario manifest |
| [`spec/octovpn-wire-v1.md`](spec/octovpn-wire-v1.md) | Normative Draft specification for wire version 1 |
| [`schema/config.schema.json`](schema/config.schema.json) | JSON Schema for the shared configuration file |
| [`schema/examples/`](schema/examples/) | Valid and invalid configuration examples |
| [`schema/api/`](schema/api/) | JSON Schemas for HTTP metrics API responses |
| [`schema/registry/feature-bits.schema.json`](schema/registry/feature-bits.schema.json) | JSON Schema for the feature-bit registry, including `planned_for` |
| [`registry/`](registry/) | Append-only JSON registries (frame types, feature bits, extension types, error codes, messages, metrics, compatibility) |
| [`testdata/wire/`](testdata/wire/) | Language-neutral conformance vectors and `manifest.json` |
| [`testdata/inner/`](testdata/inner/) | Loop and generator inner-packet vectors |
| [`testdata/sched/`](testdata/sched/) | Scheduler selection conformance vectors |
| [`testdata/dedup/`](testdata/dedup/) | Dedup window conformance vectors |
| [`testdata/quality/`](testdata/quality/) | Path quality band conformance vectors |
| [`testdata/mtu/`](testdata/mtu/) | MTU discovery conformance vectors |
| [`vectors/faux/`](vectors/faux/) | fauxtun and fauxtap conformance scripts |
| [`tools/`](tools/) | JSON pretty-print, schema, registry, vector, and changelog checks |
| [`.github/workflows/`](.github/workflows/) | CI |

## How implementations consume this repository

Each implementation vendors this repository as a **git submodule** and pins
that submodule to an annotated protocol tag (`vMAJOR.MINOR.PATCH` or
`vMAJOR.MINOR.PATCH-draft.N`).

```bash
# from an implementation repository
git submodule add https://github.com/seanmcadam/octovpn-protocol.git third_party/octovpn-protocol
cd third_party/octovpn-protocol
git fetch --tags
git checkout v1.0.0-draft.1   # replace with the protocol tag this build implements
cd ../..
git add third_party/octovpn-protocol
git commit -m "Pin octovpn-protocol to v1.0.0-draft.1"
```

Rules:

1. Pin to a tag, never to a moving branch, in a release build.
2. The codec, handshake, and state machines MUST be implemented from the spec
   at that tag. The registries and vectors at that tag are the conformance
   corpus.
3. At build time, embed `registry/compatibility.json` from the pinned tag.
   The protocol release declared in Hello MUST be the `MAJOR.MINOR.PATCH`
   of that tag.
4. A software release of octovpn or octorsvpn MAY ship a newer protocol MINOR
   than its peer. Interoperability is decided on the wire (see
   [`docs/VERSIONING.md`](docs/VERSIONING.md) and
   [`docs/COMPATIBILITY.md`](docs/COMPATIBILITY.md)).
5. A `-draft.N` pre-release tag is a valid pin. Hello still declares the
   matching `MAJOR.MINOR.PATCH`. Until a build pins a tag, it MAY pin to a
   commit on `main` and MUST record that commit in its own release notes.

## Conformance statement

An implementation **conforms to protocol version `vMAJOR.MINOR`** when all of
the following hold:

1. It encodes and decodes every frame type, extension, and Hello field that
   [`docs/VERSIONING.md`](docs/VERSIONING.md) lists as included in that
   release, as specified in [`spec/octovpn-wire-v1.md`](spec/octovpn-wire-v1.md).
2. It runs every vector in [`testdata/wire/manifest.json`](testdata/wire/manifest.json)
   whose `protocol` label is less than or equal to that release under SemVer
   2.0.0 precedence, ignoring the leading `v`: valid vectors decode to the
   listed JSON, and rejection vectors fail with the listed error code. See
   [`docs/VERSIONING.md`](docs/VERSIONING.md#conformance-vector-labels).
3. It applies the handshake in the spec: wire version check, compatibility
   table lookup, higher protocol release decides, lower end adopts the
   HelloAck verdict, agreed features are a subset of both advertisements.
   Software version is used only for logging, implementation-row matching,
   and the table deny list.
4. It implements the normative state machines it claims (handshake, and, when
   the corresponding frames are in the claimed release, liveness, MTU probing,
   fragmentation/reassembly, and dedup) with the timers and defaults in the
   spec, or with documented local overrides that still interoperate.
5. It treats the specification as authoritative when its own code disagrees.
6. It accepts the shared configuration documents allowed by
   [`schema/config.schema.json`](schema/config.schema.json) and
   [`docs/CONFIG.md`](docs/CONFIG.md), and applies the same defaults.
7. It serves the HTTP metrics API described in [`docs/API.md`](docs/API.md)
   so one web UI can run against either implementation.
8. It emits catalog codes from [`registry/messages.json`](registry/messages.json)
   and metric names from [`registry/metrics.json`](registry/metrics.json).

Conformance is per protocol release, not per software version. Two conforming
implementations with unrelated software versions interoperate when the
compatibility table and the handshake verdict allow it.

The decided spec format is Markdown with byte tables, plus a JSON manifest
and hex vectors.

`v1.0.0-draft.1` snapshots this Draft. A claim of conformance to stable
`v1.0` is meaningful only after `v1.0.0` is tagged.

## License

SPDX-License-Identifier: `GPL-2.0-only`

Copyright (C) 2026 Sean McAdam

This repository is licensed under the GNU General Public License, version 2
only. The full license text is in [`LICENSE`](LICENSE). Do not interpret the
license as `GPL-2.0-or-later`.

Source files that carry an SPDX tag use:

```
SPDX-License-Identifier: GPL-2.0-only
```

The specification text, registries, and test vectors are covered by the same
license.

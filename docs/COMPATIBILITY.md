# Compatibility table

Human-readable view of [`registry/compatibility.json`](../registry/compatibility.json).
The JSON registry is authoritative. This document MUST be updated in the same
change as the registry.

The table is append-only history. A published snapshot is never rewritten.
A new protocol release appends a new snapshot.

## `recorded_in`

`current.recorded_in` is the protocol tag where the current table content
last changed. Table content is the snapshot's `protocol_releases`,
`implementations`, and `deny_list`. `recorded_in` itself is metadata for
that content, not a field that advances merely because a later tag exists.

The current table content last changed in `v1.0.0-draft.1`. The later
pre-releases `v1.0.0-draft.2`, `v1.0.0-draft.3`, `v1.0.0-draft.4`,
`v1.0.0-draft.5`, `v1.0.0-draft.6`, `v1.0.0-draft.7`,
`v1.0.0-draft.8`, `v1.0.0-draft.9`, `v1.0.0-draft.10`,
`v1.0.0-draft.11`, `v1.0.0-draft.12`, `v1.0.0-draft.13`,
`v1.0.0-draft.14`, `v1.0.0-draft.15`, `v1.0.0-draft.16`,
`v1.0.0-draft.17`, `v1.0.0-draft.18`, `v1.0.0-draft.19`,
`v1.0.0-draft.20`, `v1.0.0-draft.21`, `v1.0.0-draft.22`,
`v1.0.0-draft.23`, `v1.0.0-draft.24`,
`v1.0.0-draft.25`, `v1.0.0-draft.26`, `v1.0.0-draft.27`, and
`v1.0.0-draft.28` left
`protocol_releases`, `implementations`, and `deny_list` unchanged, so
`current.recorded_in` remains `v1.0.0-draft.1`.

## How the table is used

1. Each implementation declares the protocol release it implements
   (`vMAJOR.MINOR.PATCH` of this repository) in Hello.
2. The end with the higher declared protocol release decides compatibility,
   using the table snapshot embedded from its pinned spec tag.
   "Higher version" means the higher protocol release.
3. The decision uses the wire version **and** the table. Software versions
   are inputs only when a per-implementation row or a deny-list row matches.
4. The lower end MUST adopt the higher end's HelloAck verdict.
5. When both ends implement the same protocol release, a reject from
   either side stands.
6. A peer protocol release missing from the deciding end's table is
   rejected.

See [`spec/octovpn-wire-v1.md`](../spec/octovpn-wire-v1.md) Section 7 and
[`docs/VERSIONING.md`](VERSIONING.md).

## Current snapshot (`v1.0.0-draft.1`)

### Protocol releases

| Protocol release | Wire version | Minimum compatible protocol | Status |
| --- | --- | --- | --- |
| `v1.0.0` | 1 | `v1.0.0` | draft |

Until `v1.0.0` is tagged, implementations that pin this Draft, including
the `v1.0.0-draft.1` pre-release, declare protocol release `1.0.0` on the
wire. The table lists that release as `v1.0.0` with status `draft`.
`v1.0.0-draft.1` is a pinnable snapshot of this Draft. It is not a
separate Hello protocol release.

### History

| Snapshot | Notes |
| --- | --- |
| `v1.0.0-draft` | Initial Draft table, recorded before the first tag |
| `v1.0.0-draft.1` | First pre-release snapshot. Same `v1.0.0` draft row. |

Two declared protocol releases `A` and `B` are compatible when both appear
in the decision maker's table and:

- `A >= B.min_compatible_protocol`
- `B >= A.min_compatible_protocol`
- `A.wire_version` and `B.wire_version` are both implemented by the
  decision maker, and each side's wire version is at least the other side's
  minimum wire version

Comparison of protocol releases is numeric by MAJOR, then MINOR, then PATCH.

### Implementation builds

No implementation builds are listed yet. octovpn and octorsvpn have not
published releases that pin a protocol tag. When a build is published, add
a row:

| Implementation | Software version | Implements protocol |
| --- | --- | --- |
| `octovpn` | `vA.B.C` | `vX.Y.Z` |
| `octorsvpn` | `vD.E.F` | `vX.Y.Z` |

If Hello names an `(implementation, software_version)` pair that is listed,
the declared protocol release MUST equal that row's `implements_protocol`.
A pair that is not listed is judged by the protocol-release rows alone, so
a new build can connect before its row is added.

A green netns interop run is what adds a version pair to this table. A
cross-host pass on `desktop2` and `core1` is recorded separately and
MUST NOT by itself append a table row. See
[`docs/CROSS-HOST.md`](CROSS-HOST.md).

### Known-bad deny list

The deny list is empty in this Draft.

| Implementation | Software version | Reason | Added in |
| --- | --- | --- | --- |
| — | — | — | — |

A match on `(implementation, software_version)` MUST be rejected with
`OVPN-E7005`. Matching is exact string equality on both fields.

## Embedding a snapshot

A release build pins this repository as a git submodule at a protocol tag,
including a `-draft.N` pre-release tag, and embeds
`registry/compatibility.json` from that tag at build time. The declared
protocol release in Hello MUST be the `vMAJOR.MINOR.PATCH` of that tag.
See [`docs/VERSIONING.md`](VERSIONING.md).

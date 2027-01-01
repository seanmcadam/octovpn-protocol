# Protocol versioning

This document defines how the octovpn wire protocol is released and how two
implementations decide whether they can speak. Software versions of
[octovpn](https://github.com/seanmcadam/octovpn) (Go) and octorsvpn (Rust)
are independent of each other and of the protocol release.

## Version spaces

| Space | Who owns it | What it is for |
| --- | --- | --- |
| Protocol release `vMAJOR.MINOR.PATCH` | This repository | Spec tags, registries, vectors, and the value each implementation declares in Hello |
| On-wire Version | The 1-byte header field | Wire format generation. Protocol `v1.x.y` uses Version 1 |
| Software version | Each implementation | That implementation's own releases, logs, and deny-list matching |
| Implementation id | Each implementation | Stable name: `octovpn` or `octorsvpn` |

Compatibility uses the **wire version** and the **compatibility table**.
The table confirms that the protocol releases declared by both ends are
compatible. The higher declared protocol release makes the decision,
because that end has the backward-looking table. The lower end MUST adopt
the higher end's verdict.

The table lives in [`registry/compatibility.json`](../registry/compatibility.json).
The human-readable view is [`docs/COMPATIBILITY.md`](COMPATIBILITY.md).

## Protocol tags

Stable protocol releases are annotated git tags of the form
`vMAJOR.MINOR.PATCH`, following [Semantic Versioning 2.0.0](https://semver.org/).

| Component | Meaning |
| --- | --- |
| **MAJOR** | Wire-incompatible change. The on-wire Version field takes a new number. |
| **MINOR** | Backward-compatible addition, negotiated by feature bits: new optional frame types, extensions, or feature bits. |
| **PATCH** | Editorial or clarification change only. No wire change. |

Tags are annotated (`git tag -a`). Lightweight tags are not protocol releases.

Pre-release tags of the form `vMAJOR.MINOR.PATCH-draft.N` are pinnable
snapshots of the Draft spec. They carry no stability guarantee and precede
the matching stable `vMAJOR.MINOR.PATCH` tag. The first such tag is
`v1.0.0-draft.1`, which precedes `v1.0.0`.

The first intended stable protocol release is `v1.0.0`. Until that tag
exists, the documents in this repository are a Draft of wire version 1.
Hello still carries protocol release `1.0.0` for this Draft, including when
an implementation pins a `-draft.N` tag. Hello has no pre-release field.

Every protocol release MUST update the compatibility table: append a
history snapshot, set `current` to that snapshot, and update
`docs/COMPATIBILITY.md`.

Documentation MUST be updated with every tag update. Release notes
accumulate in the root [`CHANGES.md`](../CHANGES.md): newest tag first,
one section per tag, with `Unreleased` at the top. Each note belongs in
the release whose tag first contained it. The release step MUST move
`Unreleased` into that tag section before the tag is created.

## Conformance vector labels

A release label is the exact protocol tag. That rule covers a vector's
`protocol` field and every registry release-label field, including
`introduced_in`, `deprecated_in` when set, compatibility `recorded_in`
on the current snapshot, and each registry or manifest `protocol` value.
Compatibility `current.recorded_in` is the tag where the current table
content last changed; see
[`docs/COMPATIBILITY.md`](COMPATIBILITY.md#recorded_in).

A vector's `protocol` label is the exact release tag where the vector was
introduced or last changed its expected bytes. A registry `introduced_in`
label is the exact release tag where that registry row first appeared.
Feature-bit `planned_for` is separate: it is the plain protocol release
that activates the bit, and it MAY exceed the manifest `protocol`.
Labels and claimed releases are compared by [SemVer 2.0.0](https://semver.org/)
precedence, ignoring the leading `v`. The order is:

`v1.0.0-draft.1` < `v1.0.0-draft.2` < `v1.0.0-draft.3` < `v1.0.0-draft.4` < `v1.0.0-draft.5` < `v1.0.0-draft.6` < `v1.0.0-draft.7` < `v1.0.0-draft.8` < `v1.0.0-draft.9` < `v1.0.0-draft.10` < `v1.0.0-draft.11` < `v1.0.0-draft.12` < `v1.0.0-draft.13` < `v1.0.0-draft.14` < `v1.0.0-draft.15` < `v1.0.0-draft.16` < `v1.0.0-draft.17` < `v1.0.0-draft.18` < `v1.0.0-draft.19` < `v1.0.0-draft.20` < `v1.0.0-draft.21` < `v1.0.0-draft.22` < `v1.0.0-draft.23` < `v1.0.0-draft.24` < `v1.0.0-draft.25` < `v1.0.0-draft.26` < `v1.0.0-draft.27` < `v1.0.0-draft.28` < `v1.0.0` < `v1.0.1`

An implementation claiming release `R` runs every vector whose label is
less than or equal to `R`. A label MUST be valid SemVer, MUST NOT be
greater than the manifest `protocol`, and MUST be either a tag that
already exists or the manifest's own `protocol` value (the release being
prepared). Bare pre-releases such as `v1.0.0-draft`, with no numeric
part after the pre-release identifier, are not valid labels.

Worked example: the original vectors and every existing registry entry
are labelled `v1.0.0-draft.1`. An implementation claiming
`v1.0.0-draft.1` runs those vectors, because each label equals the
claimed release. An implementation claiming `v1.0.0-draft.28` also runs
them, because `v1.0.0-draft.1` < `v1.0.0-draft.28`. A vector labelled
`v1.0.0-draft.28` is skipped by a claim of `v1.0.0-draft.1`. A claim of
`v1.0.0` runs both labels, because `v1.0.0-draft.28` < `v1.0.0`.

## Release checklist

Before creating the annotated tag:

1. Update documentation for the release.
2. Update the compatibility table.
3. Update registries as needed.
4. Update vectors as needed.
5. Move `CHANGES.md` `Unreleased` into a new section named for the tag,
   and leave a new empty `Unreleased` section at the top. Do this before
   creating the tag.
6. Create the annotated tag `vMAJOR.MINOR.PATCH`, or
   `vMAJOR.MINOR.PATCH-draft.N` for a Draft pre-release.

## MAJOR and the on-wire Version field

- Protocol `v1.MINOR.PATCH` uses on-wire Version **1**.
- Protocol `v2.0.0` uses on-wire Version **2**, and so on.
- MINOR and PATCH never change the on-wire Version field.

A receiver that sees a Version other than one it implements MUST reject the
frame, except that a Hello frame with an unsupported Version MUST still be
processed far enough to send HelloAck with a reject code.

## Who decides

The value compared to decide who is higher is the **protocol release**
`vMAJOR.MINOR.PATCH` that each implementation declares it implements. That
triple is carried in Hello as three `u16` fields, alongside the
implementation id, software version, wire version, and feature bits.

1. Compare MAJOR, then MINOR, then PATCH. The higher protocol release is
   the decision maker. "Higher version" means this higher protocol release.
2. If the protocol releases are equal, the side with the numerically larger
   Hello nonce is the decision maker.
3. If the nonces are also equal, the side with the lexicographically larger
   16-byte Node ID is the decision maker.
4. If Node IDs are also equal, both sides MUST compute the verdict from the
   table. The verdicts MUST match. A mismatch MUST refuse the path. A full
   tie-break needs no new catalog code: under the rule that a reject from
   either side stands, the rejecting end's own code stands.

The decision maker sends HelloAck with a Verdict: accept, with the agreed
protocol release and agreed feature bits, or reject, with an error code and
reason. The other side MUST adopt that verdict.

When both ends implement the same protocol release, a reject from either
side stands. An accept is effective only if neither side rejects.

An unknown peer protocol release missing from the deciding end's table is
rejected (`OVPN-E7006`).

## Compatibility table

Each snapshot lists:

- **protocol_releases**: each protocol release, its wire version, and the
  minimum compatible protocol release.
- **implementations** (optional rows): an implementation id, a software
  version, and the protocol release that build implements. Example:
  octovpn `vA.B.C` implementing protocol `vX.Y.Z`.
- **deny_list**: known-bad builds, keyed by implementation id and software
  version.

The decision maker MUST:

1. Check wire versions and minima.
2. Reject a site-id loop (`OVPN-E7008`).
3. Reject a deny-list match (`OVPN-E7005`). Apply this to both ends'
   `(implementation id, software version)` pairs, peer first, then local.
   A local `compat.deny` list MAY add entries and MUST NOT remove table
   entries.
4. If an implementation build is listed, require that the declared
   protocol release matches that row. Apply this to both ends, peer
   first, then local.
5. Require both declared protocol releases to be present and mutually
   compatible under `min_compatible_protocol`. A peer protocol release
   missing from the deciding end's table is rejected.
6. Select agreed features as the intersection of the two advertised
   bitmaps, limited to features defined for the agreed protocol release.
   The decision maker MUST only select features the other side advertised.

A listed implementation row is optional. An unlisted build is judged by
protocol release alone.

## Feature bits

Hello carries a 64-bit feature bitmap of what the sender supports. The
accept verdict carries the agreed bitmap.

| Bits | Class | Unknown bit at the decision maker |
| --- | --- | --- |
| 0–7 | Required | If the peer set a required bit the decision maker does not know, reject with `OVPN-E7002`. |
| 8–63 | Optional | Unknown optional bits MUST NOT be selected. They do not by themselves refuse the path. |

Allocation rules:

1. Bits are allocated in [`registry/feature-bits.json`](../registry/feature-bits.json).
2. Allocation is append-only. A bit number is never reused.
3. A required bit is allocated only when every implementation of that
   protocol MINOR MUST support the feature. Until `v1.0.0` is tagged, no
   required bits are allocated.
4. A MINOR addition that an older peer can ignore is an optional bit.
5. Baseline functions of a MAJOR release (for `v1.0`: Hello/HelloAck, Data,
   Ping/Pong, Close, dedup semantics, MTU probe) do not need a feature bit.
6. Each entry records `introduced_in`, the tag where the registry row first
   appeared, and `planned_for`, the plain release that activates the
   feature. `planned_for` MUST be SemVer `vMAJOR.MINOR.PATCH` with no
   pre-release, and MUST be greater than or equal to the
   `MAJOR.MINOR.PATCH` of `introduced_in`. It MAY exceed the manifest
   `protocol`. A bit active in `v1.0` uses `planned_for` `v1.0.0`.

### Unknown feature after the verdict

The decision maker MUST only select features the other side advertised.
The lower side therefore already knows every selected feature.

If a verdict nevertheless selects a feature the lower side did not
advertise or does not implement, the lower side MUST refuse the path
(`OVPN-E7007`). After accept, neither side MUST send frames or extensions
that require a bit outside the agreed set.

Unknown frame types MUST be dropped and counted (`OVPN-W3002`) and MUST
NOT close the path. An unknown critical extension MUST reject the frame
(`OVPN-E3004`).

## Software version and implementation id

1. Hello and HelloAck carry the implementation id and the software version
   as UTF-8 strings.
2. Both MUST be logged.
3. Software version MUST NOT decide compatibility except through a matching
   implementation row or deny-list row in the table.
4. Two different software versions interoperate when the table and the
   verdict allow it.

## Embedding the table at build time

Each implementation vendors this repository as a git submodule pinned to a
protocol tag, including a `-draft.N` pre-release tag. At build time it
embeds `registry/compatibility.json` from that pinned tree. The protocol
release declared in Hello MUST be the `vMAJOR.MINOR.PATCH` of that tag.
A `-draft.N` pin still declares the matching `MAJOR.MINOR.PATCH`.

A newer implementation can speak to an older one because the newer table
still lists the older protocol release and its minimum compatible release.
The older implementation does not need the newer table: it adopts the
newer end's verdict.

## Release contents

**Draft for Sean to adjust.** The table below is proposed from the octovpn
design-plan milestones and from the instruction that `v1.0` includes
Hello/HelloAck, Data, Ping/Pong, Close, dedup semantics, and MTU probe.
Later MINOR numbers are placeholders, not a release commitment.

| Protocol release | On-wire Version | Included functionality | Feature bits |
| --- | --- | --- | --- |
| `v1.0.0-draft.1` | 1 | First pinnable snapshot of the Draft `v1.0.0` contents below. No stability guarantee. Precedes `v1.0.0`. | none required; optional bits unused |
| `v1.0.0` (draft) | 1 | Hello/HelloAck with protocol release, implementation id, software version, feature bits, and HelloAck verdict; Data; Ping/Pong; Close; dedup semantics (4096-ID window, 64-bit Packet ID, Session reset); MTU probe (MTUProbe/MTUProbeAck, send search); compatibility table | none required; optional bits unused |
| `v1.1.0` (draft) | 1 | Fragment frames, fragment extension, per-copy reassembly joined with dedup | optional bit 8 `fragmentation` |
| `v1.2.0` (draft) | 1 | LoopProbe/LoopReply for generator and loop endpoints | optional bit 9 `loop-endpoints` |
| `v1.3.0` (draft) | 1 | RouteAdv (payload still unspecified) | optional bit 10 `route-adv` |
| `v1.4.0` (draft) | 1 | Auth plug-in: Auth handshake frames, identity | optional bit 11 `auth-plugin` |
| `v1.5.0` (draft) | 1 | Crypto plug-in: Auth/ext slot and AEAD overhead | optional bit 12 `crypto-plugin` |

TCP length framing is an underlay encoding of the same frames, not a
separate protocol MINOR.

### Release history

| Tag | Date | Notes |
| --- | --- | --- |
| `v1.0.0-draft.1` | 2026-12-29 | First protocol pre-release. Pinnable snapshot of the Draft spec. No stability guarantee. Precedes `v1.0.0`. |
| `v1.0.0-draft.2` | 2026-12-29 | Relabel conformance vectors and define vector label ordering. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.3` | 2026-12-29 | Correct panic-recovered catalog severity, relabel registry `introduced_in` values, and add feature-bit `planned_for`. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.4` | 2026-12-29 | Settle shared configuration decisions for listeners, names, devices, scheduler, history, and reload. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.5` | 2026-12-29 | Config load, validate, and reload metrics. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.6` | 2026-12-29 | Close wire-codec open questions and expand conformance vectors. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.7` | 2026-12-29 | Loop and generator interop, generator config keys, and wire-codec clarifications. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.8` | 2026-12-29 | Close handshake open questions, carry site id in Hello and HelloAck, and add local deny-list config. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.9` | 2026-12-29 | Required local site_id, early HelloAck hold, and per-Session Data Packet ID. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.10` | 2026-12-30 | Handshake hold window, both-end deny-list checks, state_dir, and normative dedup. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.11` | 2026-12-30 | Fauxtun and fauxtap test devices, path_state mapping, and graceful Close. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.12` | 2026-12-30 | Add dedup_invalid_total and clarify OVPN-E2012 as a startup check. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.13` | 2026-12-30 | Canonical web branding art for the HTML statistics UI. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.14` | 2026-12-30 | Informative operations document for daemon flags, signals, systemd, capabilities, and state_dir. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.15` | 2026-12-30 | M12 scheduler selection, SRTT ranking, and hysteresis. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.16` | 2026-12-30 | Close OQ-40: loopback capture t_us is the inject offset; live capture uses microseconds since device start. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.17` | 2026-12-30 | Relative faux script paths resolve against the config file directory. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.18` | 2026-12-30 | M13 Session and Packet ID per remote site, peer-scoped dedup, and site-labeled metrics. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.19` | 2026-12-30 | Path quality bands, window loss ratio, and site state. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.20` | 2026-12-30 | Required netns CI, metrics snapshot fallback, and netns delay, loss, and restore assertions. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.21` | 2026-12-31 | MTU discovery rules, frame-size probe search, and receive MTU learning. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.22` | 2026-12-31 | Shared CLI and config rules, required snapshot labels, and the protocol conformance harness. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.23` | 2026-12-31 | Conformance workflow checkout, required go-only gate, and loss-window settle. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.24` | 2026-12-31 | TCP underlay and fallback, and implementation-owned branding. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.25` | 2027-01-01 | UDP-block conformance ruleset fix. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.26` | 2027-01-01 | Conformance `mode: self` for any implementation, with the `go-only` alias, and abbreviated `protocol_ref` resolution. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.27` | 2027-01-01 | Cross-host interoperability test, DOWN-band loss settle fix, and path-quality 100-ping minimum sample with reconnect window reset. Pinnable Draft snapshot. No stability guarantee. |
| `v1.0.0-draft.28` | 2027-01-01 | Path quality keeps the usable ping rate until 1000 pings have completed. Pinnable Draft snapshot. No stability guarantee. |

### Future / post-1.0

| Item | Notes |
| --- | --- |
| QUIC underlay | Post-1.0. One frame per QUIC datagram when specified. Not part of `v1.0`. |
| TAP and proxy endpoints | Implementation feature; no new wire type identified yet. |
| Further auth/crypto schemes | After the `auth-plugin` and `crypto-plugin` MINORs. |

## PATCH, MINOR, and MAJOR examples

- Clarifying that reserved Flag bits are ignored: PATCH. Still update the
  compatibility table snapshot (`recorded_in` the new PATCH).
- Adding Fragment as an optional feature: MINOR, new optional bit, new
  vectors, new table snapshot with the new `min_compatible_protocol` if
  older releases remain compatible.
- Changing the 32-byte header layout: MAJOR, on-wire Version 2, new spec
  document `octovpn-wire-v2.md`, new table rows.

## Deprecation policy

1. A frame type, feature bit, extension type, or error code that is no
   longer recommended is marked deprecated in its registry with
   `deprecated_in` set to the protocol release tag that deprecated it. The
   original `code`, `name`, `introduced_in`, and `description` stay
   unchanged. `introduced_in` and `deprecated_in` are release labels; see
   [Conformance vector labels](#conformance-vector-labels).
2. Deprecated items are never reused for a new meaning.
3. A deprecated optional feature remains decodable for at least one further
   MINOR release of the same MAJOR, unless a security issue requires faster
   removal. Removal of a feature that a conforming peer may still send is a
   MAJOR change if old peers would mis-parse remaining frames; otherwise it
   is a MINOR change that stops setting the feature bit.
4. Implementations SHOULD log when they receive a deprecated frame type or
   feature bit, once the deprecation is published.
5. Error codes follow the same append-only rule: a code never changes number
   or meaning.
6. A PATCH release MUST NOT deprecate a wire feature. Deprecation is a MINOR
   (or MAJOR) change because it changes interoperability expectations.
7. Compatibility history is append-only. A published snapshot is never
   edited. Raising `min_compatible_protocol` so that an older release is no
   longer accepted is a new snapshot and MUST be called out in the
   [`CHANGES.md`](../CHANGES.md).

## Changes

Every protocol change, including PATCH clarifications, adds an entry to
the Unreleased section of [`CHANGES.md`](../CHANGES.md). Documentation
MUST be updated with every tag.

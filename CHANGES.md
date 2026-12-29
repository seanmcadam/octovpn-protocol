# Changes

Newest tagged release first. The **Unreleased** section at the top collects
changes that will ship in the next tag. Documentation MUST be updated with
every tag. A pull request that touches `spec/`, `registry/`, or `testdata/`
MUST update the Unreleased section.

## Unreleased

Draft of wire version 1. No protocol tag exists yet.

- Common 32-byte header, encoding rules, and reserved-bit rules.
- Frame types for Data, Ping, Pong, LoopProbe, LoopReply, Close, MTUProbe,
  MTUProbeAck, Fragment, Hello, and HelloAck. Types 7 and 8 reserved.
- Extension TLV format and the Auth / ext slot (plain mode: Auth / ext = 0).
- Hello/HelloAck negotiation by wire version and the compatibility table.
  Hello carries protocol release, implementation id, software version, and
  feature bits. Proposed: the higher protocol release decides; when both
  ends implement the same protocol release, a reject from either side
  stands; a peer protocol release missing from the deciding end's table is
  rejected. Those three points are pending Sean's confirmation.
- State machines and default timers for path lifecycle, handshake, liveness,
  MTU probing, fragmentation/reassembly, and dedup.
- Wire error codes `OVPN-E7001`–`OVPN-E7007`, `OVPN-W3001`–`OVPN-W3003`,
  `OVPN-E3004`.
- Append-only registries, including `registry/compatibility.json`, and the
  first conformance vectors (Hello, HelloAck accept, HelloAck reject, Ping,
  reserved flag bit, truncated frame, unknown type).
- Spec format decided: Markdown byte tables plus JSON manifest and hex
  vectors. QUIC listed as post-1.0.
- Root `CHANGES.md` records each tagged release. Documentation MUST be
  updated with every tag.
- Open questions listed in the spec; several layouts remain TODO.

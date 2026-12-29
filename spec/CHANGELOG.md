# Protocol changelog

All notable changes to the octovpn wire protocol are recorded here.

The format follows the protocol versions in [`docs/VERSIONING.md`](../docs/VERSIONING.md).
On-wire Version is the 1-byte header field.

## [Unreleased] — v1.0.0-draft — on-wire Version 1 — 2026-12-29

Initial Draft of the language-neutral specification.

- Common 32-byte header, encoding rules, and reserved-bit rules.
- Frame types for Data, Ping, Pong, LoopProbe, LoopReply, Close, MTUProbe,
  MTUProbeAck, Fragment, Hello, and HelloAck. Types 7 and 8 reserved.
- Extension TLV format and the Auth / ext slot (plain mode: Auth / ext = 0).
- Hello/HelloAck negotiation by wire version and the compatibility table.
  Hello carries protocol release, implementation id, software version, and
  feature bits. The higher protocol release decides. HelloAck carries an
  accept or reject verdict; the lower end MUST adopt it. This replaces both
  the design-plan software-version rule and the earlier draft rule that
  used only wire version and feature bits.
- State machines and default timers for path lifecycle, handshake, liveness,
  MTU probing, fragmentation/reassembly, and dedup.
- Wire error codes `OVPN-E7001`–`OVPN-E7007`, `OVPN-W3001`–`OVPN-W3003`,
  `OVPN-E3004`.
- Append-only registries, including `registry/compatibility.json`, and the
  first conformance vectors (Hello, HelloAck accept, HelloAck reject, Ping,
  reserved flag bit, truncated frame, unknown type).
- Spec format decided: Markdown byte tables plus JSON manifest and hex
  vectors. QUIC listed as post-1.0.
- Open questions listed in the spec; several layouts remain TODO.

No protocol tag exists yet.

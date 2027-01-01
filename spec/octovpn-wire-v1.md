# octovpn wire protocol, version 1

| Field | Value |
| --- | --- |
| Status | **Draft** |
| On-wire Version | 1 |
| Protocol document | `v1.0.0-draft.27` |
| Date | 2027-01-01 |

This document is the normative, language-neutral specification of the octovpn
wire protocol. It is shared by octovpn (Go) and octorsvpn (Rust). If an
implementation and this document disagree, this document wins.

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD",
"SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY", and "OPTIONAL" in this
document are to be interpreted as described in BCP 14 [RFC2119] [RFC8174] when,
and only when, they appear in all capitals, as shown here.

Sections marked **TODO** or **Open** are undecided. Implementations MUST NOT
treat a TODO as settled behavior. Open questions are listed at the end.

## 1. Overview

A path carries frames between two peers over an underlay (UDP datagrams or a
TCP byte stream with length prefixes). QUIC is a post-1.0 underlay. Each
frame has a 32-byte common header, an optional extension area, and a payload.

The first frames on each path are Hello and HelloAck. Compatibility uses the
wire version and the compatibility table in
[`registry/compatibility.json`](../registry/compatibility.json). The end that
declares the higher protocol release decides. The other end MUST adopt that
HelloAck verdict. The decision rules in [Section 7](#7-hello--helloack-negotiation)
are normative.

The decided specification format is this Markdown document with byte tables,
plus the JSON manifest and hex vectors under [`testdata/wire/`](../testdata/wire/).

Plain, unauthenticated frames are the version 1 starting point. Bytes 30–31
of the header and the extension area are reserved for a later auth or crypto
scheme. WireGuard or another encrypting underlay MAY run underneath the
paths; see [Section 12](#12-security-considerations).

## 2. Encoding rules

### 2.1 Byte order and integers

All multi-byte integers in this protocol are unsigned and encoded in network
byte order (big-endian). Fields are packed with no implicit padding.
Explicit padding and reserved bytes are listed in the byte tables.

Integers have the width given in the tables: `u8`, `u16`, `u32`, `u64`.

### 2.2 Timestamps

The header Timestamp field is a `u64` count of **microseconds** from the
sender's monotonic clock. The origin of that clock is arbitrary and local to
the sender. The value is **not** a Unix time, **not** a TAI or UTC time, and
**not** an epoch timestamp.

The Timestamp is opaque to the receiver. When a rule in this document says
that a reply echoes a Timestamp, the receiver of the request MUST copy the
64-bit value unchanged into the reply. The receiver MUST NOT interpret the
value as a wall clock.

On control frames that start an exchange or stand alone (Hello, HelloAck,
Ping, Close, MTUProbe, LoopProbe), Timestamp is the sender's monotonic
send time in microseconds. On reply frames (Pong, MTUProbeAck, LoopReply),
the Timestamp field MUST echo the request's Timestamp unchanged, as
specified in [Section 5](#5-frame-types). The echoed value is the
requester's send time, so the requester can compute RTT.

LoopProbe and LoopReply also carry a `u64` send timestamp in microseconds
with the same monotonic, arbitrary-origin meaning.

### 2.3 Packet ID

Packet ID is a `u64` assigned by the origin. A sender keeps one Packet ID
counter per remote site. The counter starts at 1 and increases by 1 for
each new inner packet sent to that site, regardless of endpoint type.
Packet IDs are contiguous per (sender, remote site, Session). The value
is never reused within that Session. All paths to the same remote site
share that counter. Every copy of an inner packet, on any path to that
site, carries the same Session and the same Packet ID. All fragments of
one copy carry that same Packet ID. Wrap-around is not expected within a
Session. Dedup keys on Session plus Packet ID; see
[Section 8.6](#86-dedup-window).

Control frames (Hello, HelloAck, Ping, Pong, Close, MTUProbe, MTUProbeAck,
LoopProbe, LoopReply) MUST carry Packet ID 0. A receiver MUST ignore
Packet ID on control frames.

### 2.4 Session

A sender chooses one Session per remote site at sender start. Session is
a `u32` and MUST be a random nonzero value. All paths to that remote
site use that same Session. A changed Session from the same peer resets
the receiver's dedup window and reassembly state for that peer.

A frame with Session 0 MUST be rejected as malformed (`OVPN-W3001`).

### 2.5 Underlay mapping

- UDP: one frame per datagram. The UDP payload is exactly one frame.
- TCP: each frame is preceded by a 2-byte big-endian length of the frame in
  bytes. The length counts only the frame bytes, not the two prefix bytes.
  The same prefix is used for every frame type, including Hello, HelloAck,
  Ping, Pong, Data, and Close. MTUProbe and MTUProbeAck are not used on
  TCP. A TCP frame is therefore at most 65535 bytes. A sender MUST NOT emit
  a larger frame. A receiver that sees length 0, a length greater than the
  local TCP frame cap, or EOF in the middle of a frame MUST close the
  connection, log `OVPN-E4005`, and reconnect.
- QUIC: post-1.0. When specified, one frame per datagram ([RFC9221]).

UDP senders SHOULD set the Don't Fragment behavior of the local stack so
that an oversize datagram fails locally rather than being fragmented by IP.

### 2.6 Frame length

Frame length MUST equal Header length plus Payload length. A frame that is
shorter or longer than that sum MUST be rejected as malformed
(`OVPN-W3001`).

Header length MUST be at least 32. Header length greater than 32 means an
extension area occupies the bytes between the 32-byte header and the
payload. A Fragment frame has Header length at least 44; see
[Section 5.11](#511-type-11--fragment).

### 2.7 Reserved bits and reserved bytes

Unless a table says otherwise:

- The sender MUST set every reserved bit and every reserved byte to zero.
- For reserved Flag bits 3–15 of the common header, a nonzero value MUST
  be ignored (wire version 1). The receiver SHOULD count it in
  `wire_reserved_nonzero_total{field}` with `field` `header_flags`.
- Nonzero reserved payload bytes (Ping, Pong, Close, MTUProbe, MTUProbeAck,
  Fragment, Hello payload Flags, HelloAck Flags bits 3–7, and any other
  reserved payload fields) MUST be ignored. The receiver SHOULD count them
  in `wire_reserved_nonzero_total{field}` with a `field` label naming the
  reserved payload field. Hello payload Flags use `hello_flags`. HelloAck
  reserved Flags bits use `helloack_flags`.

## 3. Common header (32 bytes)

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 1 | Version | Wire version. This document specifies version 1. |
| 1 | 1 | Type | Frame type. See [Section 5](#5-frame-types) and [`registry/frame-types.json`](../registry/frame-types.json). |
| 2 | 2 | Flags | Bit 0: extension present. Bit 1: extension critical. Bit 2: redundant copy. Bits 3–15: reserved, sender MUST zero, receiver MUST ignore and SHOULD count in version 1. |
| 4 | 2 | Path ID | Sender-local path identifier. The two ends need not agree on the value. A receiver identifies the path by the underlay socket the frame arrived on. Path ID values MUST be unique within a Session. Used for per-path loss, duplicate, and fragment accounting. |
| 6 | 2 | Header length | 32 plus extension bytes. Lets a reader skip unknown extensions. |
| 8 | 8 | Packet ID | Origin-assigned packet identifier. Dedup and reassembly key, together with Session. |
| 16 | 8 | Timestamp | Sender monotonic microseconds. Echoed unchanged in Pong, LoopReply, and MTUProbeAck. |
| 24 | 4 | Session | Per remote site nonce chosen at sender start. A changed value resets dedup and reassembly for that peer. |
| 28 | 2 | Payload length | Payload bytes after the extension. For Fragment, the fragment bytes. |
| 30 | 2 | Auth / ext | 0 = none (plain). A nonzero value names an auth or crypto scheme whose data sits in the extension area. |

There is no per-path sequence number. With redundant copies a path carries a
subset of Packet IDs, so gaps in Packet ID on one path are not loss.
Per-path loss comes from Ping/Pong.

### 3.1 Flag rules

- If Header length is greater than 32, the sender MUST set Flags bit 0.
- If Header length is 32, the sender MUST clear Flags bit 0.
- If Flags bit 0 disagrees with Header length (bit set with Header length
  32, or bit clear with Header length greater than 32), the receiver MUST
  reject the frame as malformed (`OVPN-W3001`).
- Flags bit 1 (extension critical) applies to the extension area as a whole
  when a more specific per-TLV rule is absent. See [Section 6](#6-extensions).
- Flags bit 2 (redundant copy) MUST be set on every copy when the sender
  transmits an inner packet on more than one path, and MUST be clear when
  the sender transmits that inner packet on exactly one path. Bit 2 is
  valid only on Data and Fragment frames. The sender MUST clear bit 2 on
  control frames, and the receiver MUST ignore bit 2 on control frames.
  The receiver MUST NOT use bit 2 for dedup or delivery. Dedup keys on
  Session plus Packet ID. Bit 2 is used only for metrics.

### 3.2 Version rules

- Version equal to 1: process according to this document.
- Version not equal to 1: reject, except Hello, which MUST be processed far
  enough to report the mismatch in HelloAck (`OVPN-E7003`).
- If the common-header Version disagrees with the Hello or HelloAck
  payload Wire version, the frame is malformed (`OVPN-W3001`).

### 3.3 Auth / ext slot

Bytes 30–31 are 0 for plain frames. A later specification will assign
nonzero scheme numbers.

A receiver that does not support the named scheme MUST reject the frame if
the scheme is required by negotiation; otherwise it MUST drop and count the
frame.

Scheme numbers, the layout of scheme data in the extension area, and the
interaction with Flags bits 0 and 1 are **TODO** ([OQ-9](#oq-9)). Until that
work lands, a version 1 sender MUST set Auth / ext to 0. A version 1
receiver that sees a nonzero Auth / ext value with no negotiated scheme
MUST drop the frame and count it as `OVPN-W3005` (unsupported auth/ext
scheme). The `auth-ext-nonzero` vector records that drop.

## 4. Unknown types and decode failures

- Unknown frame types MUST be dropped and counted (`OVPN-W3002`) and MUST
  NOT close the path. Types 7 and 8 are reserved and MUST be treated as
  unknown types (`OVPN-W3002`) until a later revision defines them.
- A truncated frame, a length mismatch, a Version/length failure, Session
  0, or Flags bit 0 disagreeing with Header length is malformed
  (`OVPN-W3001`).
- Data, Ping, MTUProbe, Fragment, LoopProbe, and other frames that are
  neither Hello nor HelloAck, received before a completed Hello, MUST be
  dropped and counted (`OVPN-W3003`). A HelloAck received before the
  peer Hello on that path MUST NOT be dropped; see
  [Section 8.2](#82-handshake).

## 5. Frame types

Assigned types are listed in [`registry/frame-types.json`](../registry/frame-types.json).
Types 7 and 8 are reserved. Until those types are defined, a receiver MUST
treat a frame of type 7 or type 8 as an unknown type: drop and count it
(`OVPN-W3002`) and MUST NOT close the path.

Protocol `v1.0` (draft) includes types 1, 2, 3, 6, 9, 10, 12, and 13.
Types 4, 5, and 11 are specified here so the codec can be written, and are
proposed for later MINOR releases. See [`docs/VERSIONING.md`](../docs/VERSIONING.md).

### 5.1 Type 1 — Data

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | Payload length | Inner packet | Inner packet bytes, opaque to this protocol. |

Payload length equals the inner packet length. The sender assigns Packet
ID from the per remote site counter in [Section 2.3](#23-packet-id), for
every endpoint type. Packet ID and Session identify the packet. A
completed Data frame (or a reassembled Fragment copy) is the unit of
dedup.

### 5.2 Type 2 — Ping

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 4 | Ping sequence | `u32` sequence chosen by the sender. |
| 4 | 4 | Reserved | Sender MUST zero. Receiver MUST ignore a nonzero value and SHOULD count it. |

The header Timestamp is the send time used for RTT.

### 5.3 Type 3 — Pong

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 4 | Ping sequence | Echo of the Ping sequence. |
| 4 | 4 | Reserved | Sender MUST zero. Receiver MUST ignore a nonzero value and SHOULD count it. |

The header Timestamp MUST equal the Ping Timestamp, unchanged.

### 5.4 Type 4 — LoopProbe

Proposed for a later MINOR (`loop-endpoints`). Not required for `v1.0`.
The release that ships LoopProbe stays open ([OQ-20](#oq-20)). The
`loopprobe-valid` vector records this layout.

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 8 | Generator sequence | `u64` sequence from the generator endpoint. |
| 8 | 8 | Send timestamp | `u64` sender monotonic microseconds. |

### 5.5 Type 5 — LoopReply

Proposed for a later MINOR (`loop-endpoints`). The `loopreply-valid`
vector records this layout. [OQ-20](#oq-20) stays open.

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 8 | Generator sequence | Echo of the LoopProbe generator sequence. |
| 8 | 8 | Send timestamp | Echo of the LoopProbe send timestamp, unchanged. |

The header Timestamp MUST also echo the LoopProbe Timestamp, unchanged.

### 5.6 Type 6 — Close

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 2 | Catalog code | `u16` four-digit catalog number. 0 means graceful close, no error. Catalog numbers are unique across `W` and `E` severities. |
| 2 | 2 | Reserved | Sender MUST zero. Receiver MUST ignore a nonzero value and SHOULD count it. |

The sender closes the path after sending Close.

Catalog code 0 is graceful close, no error. It is not a catalog entry.
On a local graceful shutdown — daemon stop, SIGTERM, or a path removed
by config or API — an implementation MUST send a Close with catalog code
0 on every path that is Up or in Hello or Connecting, best-effort and
once per path, before closing the transport.

A receiver of a valid Close with catalog code 0 MUST treat the path as
Down immediately, including when the Close arrives during the handshake
(Connecting or Hello). The receiver MUST NOT wait for a Pong timeout.
The scheduler MUST fail over at once. A Close sent on an unreliable
underlay MAY be lost; if no Close arrives, the Pong timeout remains the
fallback that takes the path Down.

A Close with a nonzero catalog code keeps the existing semantics: the
receiver, on a valid Close after Hello, MUST treat the path as closed.
A nonzero Close received before Hello completes is dropped as specified
in [Section 7.1](#71-order).

The `u16` value is the four-digit catalog number, for example 7001 for
`OVPN-E7001`. Catalog numbers are unique across `W` and `E` severities
for every code introduced after `v1.0.0-draft.7`. Earlier collisions keep
their published numbers.

### 5.7 Type 7 — Auth handshake

Reserved for the auth plug-in. Payload layout is **TODO** ([OQ-10](#oq-10)).
Defined by a later spec revision and feature bit `auth-plugin`. Until that
definition, receivers MUST treat type 7 as an unknown type (`OVPN-W3002`).

### 5.8 Type 8 — RouteAdv

Reserved. Payload layout is **TODO** ([OQ-10](#oq-10)). Defined when route
advertisements are specified, with feature bit `route-adv`. Until that
definition, receivers MUST treat type 8 as an unknown type (`OVPN-W3002`).

### 5.9 Type 9 — MTUProbe

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 4 | Probe sequence | `u32` sequence chosen by the sender. |
| 4 | 1 | Direction | 0 = send. 1 is reserved. |
| 5 | 1 | Reserved | Sender MUST zero. Receiver MUST ignore a nonzero value and SHOULD count it. |
| 6 | 2 | Probed frame size | `u16` octovpn frame length being tested, in bytes. IP and UDP headers are excluded. |
| 8 | rest | Padding | Zero padding. |

The frame is padded with zeros so that the octovpn frame length equals the
probed frame size. The underlay IP and UDP headers are not part of that
size. Probes are sent with DF set, in the style of DPLPMTUD ([RFC8899]),
so discovery does not depend on ICMP.

A sender MUST set Direction to 0. Direction 1 is reserved and MUST NOT be
sent. A receiver MUST ignore an MTUProbe or MTUProbeAck whose Direction is
1 and SHOULD count it. There is no receive probe search. See
[Section 8.4](#84-mtu-probing) and closed [OQ-28](#oq-28).

The `mtuprobe-valid` and `mtuprobeack-valid` vectors keep their existing
bytes. Those vectors already set probed size to the octovpn frame length.

The header Timestamp is echoed unchanged in MTUProbeAck.

### 5.10 Type 10 — MTUProbeAck

Same payload layout as MTUProbe. The Ack MUST echo probe sequence,
direction, and probed datagram size. The header Timestamp MUST echo the
probe Timestamp, unchanged.

### 5.11 Type 11 — Fragment

Proposed for a later MINOR (`fragmentation`).

The payload is fragment bytes. A Fragment frame MUST carry the fragment
extension as a TLV: type 1, critical flag set, 8-byte value. The TLV
header is 4 bytes, so a Fragment frame has Header length at least 44.
Session, Packet ID, and Path ID in the common header identify the copy
being reassembled.

Fragment extension value (8 bytes), offsets relative to the start of that
value:

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 2 | Fragment offset | Byte offset of this fragment in the original inner packet. Multiple of 8 except the last fragment. |
| 2 | 2 | Original length | Inner packet length before fragmentation. |
| 4 | 1 | Fragment flags | Bit 0: more fragments. Bits 1–7: reserved, sender MUST zero, receiver MUST ignore a nonzero value and SHOULD count it. |
| 5 | 1 | Reserved | Sender MUST zero. Receiver MUST ignore a nonzero value and SHOULD count it. |
| 6 | 2 | Reserved | Sender MUST zero. Pads the value to 8 bytes. Receiver MUST ignore a nonzero value and SHOULD count it. |

A receiver that does not support fragments and receives a critical unknown
extension MUST reject the frame (`OVPN-E3004`).

### 5.12 Type 12 — Hello

Hello is the first frame a sender emits on a path. Payload layout:

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 1 | Wire version | Sender's on-wire Version. |
| 1 | 1 | Min wire version | Lowest wire version this sender accepts. |
| 2 | 1 | Flags | All bits reserved. Sender MUST zero. Receiver MUST ignore a nonzero value, accept the frame, and MUST NOT act on the bits. Receiver SHOULD count a nonzero value in `wire_reserved_nonzero_total{field}` with `field` `hello_flags`. |
| 3 | 1 | Implementation id length | `I`, length of the implementation id. |
| 4 | 1 | Software version length | `S`, length of the software version string. |
| 5 | 1 | Reserved | Sender MUST zero. |
| 6 | 2 | Protocol MAJOR | Protocol release MAJOR this sender implements. |
| 8 | 2 | Protocol MINOR | Protocol release MINOR this sender implements. |
| 10 | 2 | Protocol PATCH | Protocol release PATCH this sender implements. |
| 12 | 4 | Site ID | `u32` local site id from config `site_id`. 0 is invalid. |
| 16 | 8 | Features | 64-bit feature bitmap of features this sender supports. |
| 24 | 16 | Node ID | Sender node identifier. 16 random bytes, generated on first start, stored as `node.id` in config `state_dir` (16 raw bytes, mode 0600, written atomically), and stable across restarts. All-zero is invalid. A `node.id` that is all-zero or not 16 bytes is corrupt. |
| 40 | 8 | Nonce | Hello nonce. HelloAck echoes this value. |
| 48 | I | Implementation id | UTF-8 implementation name, not NUL-terminated. `octovpn` or `octorsvpn`. |
| 48+I | S | Software version | UTF-8 software version string, not NUL-terminated. |

Payload length MUST equal 48 + I + S.

The protocol release triple is the `vMAJOR.MINOR.PATCH` of this
specification that the sender implements. This Draft declares `1.0.0`.

The implementation id MUST be well-formed UTF-8. This document requires
`1 <= I <= 32`. The software version string MUST be well-formed UTF-8 and
MUST be sent without build metadata: the sender MUST strip anything from
`+` onward. Pre-release suffixes are kept, for example `v0.1.0` or
`v0.1.0-dev`. This document requires `1 <= S <= 64`. A receiver that sees
`+` in the software version MUST reject the frame as malformed
(`OVPN-W3001`). A frame over a bound is rejected as malformed
(`OVPN-W3001`). Site ID 0 and an all-zero Node ID are malformed
(`OVPN-W3001`). If the common-header Version disagrees with the Hello
payload Wire version, the frame is malformed (`OVPN-W3001`).

The Hello nonce is independent of the header Session field. Session is the
per remote site nonce used for dedup. The Hello nonce matches a HelloAck to a
Hello and is the first tie-break when both ends declare the same protocol
release.

### 5.13 Type 13 — HelloAck

HelloAck payload layout:

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 1 | Wire version | Sender's on-wire Version. |
| 1 | 1 | Min wire version | Lowest wire version this sender accepts. |
| 2 | 1 | Flags | Bit 0: reject. Bit 1: verdict present. Bit 2: defer. Bits 3–7: reserved payload bits. Sender MUST zero. Receiver MUST ignore a nonzero value, accept the frame, and MUST NOT act on the bits. Receiver SHOULD count a nonzero value in `wire_reserved_nonzero_total{field}` with `field` `helloack_flags`. |
| 3 | 1 | Implementation id length | `I`. |
| 4 | 1 | Software version length | `S`. |
| 5 | 1 | Reason length | `R`. MUST be 0 unless reject is set. |
| 6 | 2 | Protocol MAJOR | Protocol release MAJOR this sender implements. |
| 8 | 2 | Protocol MINOR | Protocol release MINOR. |
| 10 | 2 | Protocol PATCH | Protocol release PATCH. |
| 12 | 2 | Agreed MAJOR | Agreed protocol release MAJOR. MUST be 0 on reject or defer. |
| 14 | 2 | Agreed MINOR | Agreed protocol release MINOR. MUST be 0 on reject or defer. |
| 16 | 2 | Agreed PATCH | Agreed protocol release PATCH. MUST be 0 on reject or defer. |
| 18 | 2 | Reject code | Four-digit catalog number. MUST be 0 unless reject is set. Catalog numbers are unique across `W` and `E` severities. |
| 20 | 4 | Site ID | `u32` local site id from config `site_id`. 0 is invalid. |
| 24 | 8 | Features | Features this sender supports. |
| 32 | 8 | Agreed features | Features selected for the path. MUST be 0 on reject or defer. |
| 40 | 16 | Node ID | HelloAck sender's node identifier. Same rules as Hello Node ID, including `node.id` in `state_dir`. All-zero is invalid. |
| 56 | 8 | Nonce | Echo of the Hello nonce being answered. |
| 64 | I | Implementation id | UTF-8 implementation name. |
| 64+I | S | Software version | UTF-8 software version. |
| 64+I+S | R | Reason | UTF-8 reject reason. Empty unless reject is set. |

Payload length MUST equal 64 + I + S + R.

Flag rules:

- Verdict present (bit 1) MUST be set when this HelloAck carries the
  decision. Defer (bit 2) MUST be clear.
- Defer MUST be set when the sender is not the decision maker. Verdict
  present and reject MUST be clear. Agreed fields, reject code, and reason
  MUST be zero or empty.
- Reject (bit 0) MAY be set only together with verdict present.
- On accept, reject MUST be clear, reject code MUST be 0, and agreed
  protocol release MUST be set. Agreed features MAY be 0, meaning no
  optional features were agreed. Agreed features 0 is valid.
- On reject, reject MUST be set, reject code MUST be the catalog number,
  and reason SHOULD be a short UTF-8 explanation.
- Nonce MUST equal the Nonce of the Hello being answered.

This document requires `R <= 128` when reject is set. HelloAck `I` and
`S` bounds, UTF-8, software-version `+` handling, Site ID, and Node ID
rules are the same as Hello. A frame over a bound, with Site ID 0, or
with an all-zero Node ID is rejected as malformed (`OVPN-W3001`). If the
common-header Version disagrees with the HelloAck payload Wire version,
the frame is malformed (`OVPN-W3001`).

## 6. Extensions

When Header length is greater than 32, the extension area occupies
`Header length - 32` bytes immediately after the 32-byte header.

### 6.1 TLV format

Each TLV:

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 1 | Type | Extension type. See [`registry/extension-types.json`](../registry/extension-types.json). |
| 1 | 1 | Flags | Bit 0: critical. Bits 1–7: reserved, sender MUST zero. |
| 2 | 2 | Length | Length of Value in bytes, **not** including padding. Length is the unpadded value length. |
| 4 | Length | Value | Extension value. |
| 4+Length | P | Padding | Zero padding so that `4 + Length + P` is a multiple of 4. `P` is 0, 1, 2, or 3. |

A reader that does not know a non-critical extension skips it. If Header
length covers the area, a reader MAY skip the whole area by Header length
when no critical unknown TLV is present.

If a TLV has the critical flag set and the Type is unknown, the frame MUST
be rejected (`OVPN-E3004`).

If the common-header Flags bit 1 is set and the receiver cannot parse the
extension area, the frame MUST be rejected.

### 6.2 Fragment extension

Type 1, critical flag set, 8-byte value. The TLV occupies 12 bytes, so a
Fragment frame has Header length at least 44. See
[Section 5.11](#511-type-11--fragment).

### 6.3 Auth / crypto slot

When Auth / ext is nonzero, scheme data sits in the extension area. The
TLV types and layout for that data are **TODO** ([OQ-9](#oq-9)).

## 7. Hello / HelloAck negotiation

### 7.1 Order

On each path, the first frames MUST be Hello and HelloAck, before any Data,
Ping, MTUProbe, or other type, and before auth when auth exists. Hello is
sent once per path (handshake scope: once per path). Each side sends Hello
and answers the peer Hello with HelloAck.

A path that receives a frame that is neither Hello nor HelloAck before a
completed Hello MUST drop it and count it (`OVPN-W3003`), except a valid
Close with catalog code 0. That Close is processed as specified in
[Section 5.6](#56-type-6--close) and takes the path Down immediately. A
HelloAck received before the peer Hello is held as specified in
[Section 8.2](#82-handshake).

### 7.2 Who decides

The value compared to decide who is higher is the protocol release
`(MAJOR, MINOR, PATCH)` declared in Hello.

1. The end with the higher protocol release is the decision maker.
   "Higher version" means the higher protocol release declared in Hello.
2. If the protocol releases are equal, the end with the numerically larger
   Hello nonce is the decision maker.
3. If the nonces are also equal, the end with the lexicographically larger
   Node ID is the decision maker.
4. If the Node IDs are also equal, both ends MUST compute the verdict from
   the table. The verdicts MUST match. A full tie-break (equal protocol
   release, equal Hello nonce, and equal Node ID) needs no new catalog
   code: under the rule that a reject from either side stands, the
   rejecting end's own code stands.

The decision maker MUST send HelloAck with verdict present. The other end
MUST send HelloAck with defer, wait for the decision maker's HelloAck, and
MUST adopt that verdict. The lower end MUST NOT replace the verdict with a
local accept or reject, except as specified in [Section 7.5](#75-adopting-the-verdict).

When both ends implement the same protocol release, a reject from either
side stands. Either end MAY send HelloAck with a reject verdict. If either
reject is received, the path MUST be refused, even if the other end
accepted. An accept is effective only when neither end rejects.

### 7.3 Decision procedure

The decision maker MUST use the compatibility table snapshot embedded from
its pinned spec tag. It MUST apply these checks in order:

1. **Wire version.** The peer wire version MUST be implemented locally.
   Each side's wire version MUST be at least the other side's min wire
   version. Failure: `OVPN-E7003` if a wire version is unsupported,
   otherwise `OVPN-E7001`.
2. **Site id loop.** If the peer Site ID equals the local site id, reject
   with `OVPN-E7008`.
3. **Deny list.** Apply this check to both ends' `(implementation id,
   software version)` pairs, peer first, then local. If a pair matches a
   table `deny_list` row or a local `compat.deny` row by exact string
   equality, reject with `OVPN-E7005`. A local deny list MAY add entries
   beyond the table snapshot. It MUST NOT remove table entries.
4. **Implementation row.** Apply this check to both ends' pairs, peer
   first, then local. If a pair matches an `implementations` row, the
   declared protocol release MUST equal the row's `implements_protocol`.
   Failure: `OVPN-E7001`. An unlisted build is judged by protocol release
   alone. A listed build MUST declare the protocol release in its table
   row.
5. **Protocol releases.** Both declared protocol releases MUST appear in
   `protocol_releases`. Each MUST be greater than or equal to the other's
   `min_compatible_protocol`. Failure: `OVPN-E7006` if a release is absent
   or below the minimum; `OVPN-E7001` if the wire minima fail after the
   releases are known. An unknown peer protocol release missing from the
   deciding end's table MUST be rejected (`OVPN-E7006`).
6. **Required features.** If the peer set a required bit (0–7) that the
   decision maker does not know, reject with `OVPN-E7002`.
7. **Agreed release and features.** On accept, the agreed protocol release
   MUST be the lower of the two declared protocol releases. Agreed features
   MUST be the intersection of the two advertised bitmaps, restricted to
   bits defined for the agreed protocol release. The decision maker MUST
   NOT select a feature the other side did not advertise.

Unknown optional bits that the decision maker does not know MUST NOT be
selected. They do not by themselves cause a reject.

### 7.4 Verdict contents

Accept: verdict present, reject clear, agreed protocol release set, agreed
features set, reject code 0, reason empty.

Reject: verdict present, reject set, reject code set, reason present,
agreed fields zero.

Both ends MUST log both protocol releases, both implementation ids, both
software versions, both wire versions, and the verdict.

### 7.5 Adopting the verdict

The lower end MUST adopt the decision maker's verdict:

- Accept: the path uses the agreed protocol release and agreed features.
- Reject: the path is refused.

If an accept verdict selects a feature bit the lower end did not advertise
or does not implement, the lower end MUST refuse the path (`OVPN-E7007`).
The decision maker MUST only select features the lower end advertised, so
this case is a protocol violation by the decision maker.

After accept, neither end MUST send a frame or extension that requires a
feature bit outside the agreed set.

### 7.6 Software version and implementation id

Both strings MUST be logged. Software version decides compatibility only
through a matching implementation row or deny-list row. Two different
software versions interoperate when the table and the verdict allow it.

### 7.7 Embedding the table

A release build pins this repository as a git submodule at a protocol tag
and embeds `registry/compatibility.json` from that tag. The protocol
release declared in Hello MUST be the release of that tag. The human
readable view of the table is [`docs/COMPATIBILITY.md`](../docs/COMPATIBILITY.md).

## 8. State machines

Timer defaults below are normative defaults. A later revision MAY change a
default; that change is a protocol change if interoperability depends on
it, and MUST update this spec, the vectors if affected, and the Unreleased
section of [`CHANGES.md`](../CHANGES.md) in the same pull request.

### 8.1 Path lifecycle

States: Down, Connecting, Hello, Up, Probing, Closing.

The `path_state` metric encodes these values: Down=0, Connecting=1,
Hello=2, Up=3, Closing=4. Probing is an MTU-search phase of a path that
is otherwise Up; this mapping does not assign Probing a separate
`path_state` value.

| Event | Next state |
| --- | --- |
| Local start or retry | Connecting |
| Underlay connected | Hello |
| HelloAck accepted | Up |
| MTU search running | Probing |
| MTU search finished | Up |
| Ping timeout or Close with a nonzero code received or sent | Closing, then Down |
| Close with catalog code 0 received | Down |
| Local graceful shutdown | Send Close code 0 once, best-effort, then Down |
| Hello retries exhausted | Down |

Connect retry backoff starts at 1 s and doubles to a cap of 30 s.

Probing is entered after HelloAck when MTU probe is in use. `v1.0` includes
MTU probe, so a conforming `v1.0` path probes after the handshake.
A Probing path MUST report `path_state` 3, the same value as Up. Probing
is not a separate `path_state` value. A path in Probing MUST NOT be
selected by the scheduler until its first probe search completes. See
[Section 8.4](#84-mtu-probing) and [Section 8.7](#87-scheduler-selection).

Path quality is a separate dimension from lifecycle `path_state`. Quality
applies only while lifecycle is Up or Probing. A path that is neither Up
nor Probing reports quality DOWN. See [Section 8.8](#88-path-quality).

### 8.2 Handshake

1. Send Hello.
2. Receive the peer Hello. Determine the decision maker.
3. If local is the decision maker, compute the verdict from the embedded
   table and send HelloAck with verdict present.
4. If local is not the decision maker, send HelloAck with defer and wait
   for the peer HelloAck verdict.
5. Adopt an accept or refuse a reject. A missing HelloAck after the retry
   budget takes the path Down.

A HelloAck received on a path before the peer Hello MUST NOT be dropped.
The receiver MUST hold at most one such HelloAck; a later HelloAck
replaces the held one. The held HelloAck is kept for the whole current
handshake attempt. Hello retries MUST NOT discard it, because the Hello
nonce is fixed for the attempt. When the peer Hello arrives, the receiver
MUST process the held HelloAck. The held HelloAck is discarded when the
Hello retry budget is exhausted (`OVPN-E7004`) or the path reconnects.
This covers reordering on the underlay, including a TCP or UDP path where
the peer HelloAck is delivered before the peer Hello.

Defaults: Hello timeout 1 s, 5 retries, then Down. Hello timeout is logged
as `OVPN-E7004`.

### 8.3 Liveness

While lifecycle is Up, the ping rate follows the path quality band in
[Section 8.8](#88-path-quality): 10 per second while the band is usable,
20 per second in MAJOR_LOSS, and 1 every 5 s in quality DOWN. Until 1000
pings have completed since the path last came Up, the path MUST ping at
the usable rate of 10 per second. That rate replaces the earlier 1 s
ping interval while the path is Up.

A Ping is lost when its own Pong does not arrive within the 3 s Pong
timeout. A Pong that arrives at exactly 3 s is on time. An in-flight
Ping whose timeout has not expired is not yet lost. The path goes
lifecycle Down when every Ping sent in the 3 s span that has fully
timed out is lost, at least 3 such Pings were sent, and no Pong arrived
in the last 3 s. At 10 per second or 20 per second, that is 3 s of
total silence. At the quality DOWN rate of 1 Ping every 5 s, fewer than
3 Pings fit in that span, so the path goes lifecycle Down after 3
consecutive lost Pings, about 15 s. The quality DOWN rate, and that
3-consecutive-lost-Ping rule, apply only after 1000 pings have completed
since the path last came Up. Until then the path pings at 10 per second,
so the 3 s total-silence rule applies even when the reported band is
MAJOR_LOSS or DOWN. Fewer than 3 timed-out Pings in the span does not
take the path Down.

A received Close with catalog code 0 takes the path Down immediately and
does not wait for this Pong timeout. If that Close is lost, the Pong
timeout remains the fallback. See [Section 5.6](#56-type-6--close).

The loss EWMA with weight 1/8 is no longer used for classification.
`path_loss_ratio` is the sliding-window ratio in
[Section 8.8](#88-path-quality).

Informative, current octovpn behaviour, not a protocol requirement:
Pong timeout is a fixed 3 s default. The in-flight ping cap is an
implementation option, default 32, minimum 3. The ping sequence starts
at 1 and wraps as a `u32` without skipping 0. Late or unknown Pongs are
dropped silently.

### 8.4 MTU probing

Probed size is the octovpn frame length. IP and UDP headers are excluded.
Underlay overhead is 28 bytes for IPv4 plus UDP and 48 bytes for IPv6 plus
UDP.

`mtu.max` is the underlay IP MTU, the value an operator gives `ip link`.
The default is 1500. The frame cap is `mtu.max` minus 28 on an IPv4 path
and `mtu.max` minus 48 on an IPv6 path. The search upper bound is the
minimum of that frame cap and the local link MTU minus the same overhead.

After HelloAck, a UDP path enters Probing and binary-searches its send
MTU. The base size is 1200 frame bytes. A size is confirmed when its
MTUProbeAck returns within 1 s. Each size is tried at most 3 times. A
size that fails all 3 tries is too big.

The search is:

1. If the upper bound is below 1200, the base cannot be confirmed. Do not
   send a probe larger than the upper bound.
2. Otherwise probe 1200. On success, set `low` to 1200 and `high` to the
   upper bound.
3. While `low` is less than `high`, probe
   `low + ceil((high - low) / 2)`, which is `(low + high + 1) // 2`.
   On success set `low` to that size. On failure set `high` to that size
   minus 1.
4. The confirmed send MTU is `low`.

If the 1200-byte base cannot be confirmed, the path emits the
`MTUProbeFailed` event, logs `OVPN-W5008`, sets send `path_mtu_state` to
Failed, stays unselectable, and retries the search every 30 s.

Receive MTU is the largest MTUProbe frame size this side has received
from the peer and acknowledged. A side MUST NOT run a Direction 1 receive
search. Until the first such probe is acknowledged, receive
`path_mtu_state` is Unknown. After that it is Confirmed. Send and receive
MTU are tracked separately. Fragmentation, when present, uses the send
payload MTU.

A path in Probing reports `path_state` 3 and MUST NOT be selected until
its first probe search completes. When that search confirms a send MTU,
the path becomes Up and MAY be selected if the other scheduler rules
allow it. A Failed path stays unselectable.

Lost MTUProbes MUST NOT count toward ping loss, `path_loss_ratio`, or
quality bands. Only Ping and Pong update that window.

Once send MTU is confirmed, the path sends one probe at the current send
MTU every 30 s. If 3 consecutive heartbeat probes are lost while normal
Pings succeed, the path emits no separate loss event for those probes,
sets send `path_mtu_state` to Revalidating, and re-runs the search. The
path stays selectable at the last confirmed send MTU while Revalidating.
The path MUST also re-run the search at once on a local `EMSGSIZE` send
error or a local link MTU change, and when `mtu.probe_interval` elapses.
The default `mtu.probe_interval` is 10 min. Those re-probes use
Revalidating after the first search has confirmed a send MTU.

`path_mtu_state{direction}` values are Unknown=0, Probing=1, Confirmed=2,
Revalidating=3, Failed=4. The `direction` label is `tx` or `rx`.

A confirmed send or receive MTU change emits the `MTUChanged` event, logs
`OVPN-N5007`, and increments `path_mtu_changes_total`.

Payload MTU per path equals the confirmed frame MTU minus protector
overhead, the 32-byte header, and extensions. A Fragment adds the fragment
extension. A later auth or crypto plug-in lowers payload MTU without
changing the frame MTU. For the same link MTU and the same `mtu.max`, an
IPv6 path payload MTU is 20 bytes smaller than an IPv4 path payload MTU.

TCP frame cap: the stream has no datagram size, so a TCP path uses the
same frame cap the UDP path would have used. That cap is
`min(mtu.max, link MTU)` minus the UDP/IP overhead, 28 bytes on IPv4 and
48 bytes on IPv6. The local interface MTU therefore does not change when
a path falls back to TCP. TCP relies on TCP segmentation. TCP paths do
not run the UDP probe search and MAY be selected when lifecycle is Up.

### 8.4.1 TCP underlay and fallback

A path with `underlay: tcp` uses one TCP connection. The implementation
MUST set `TCP_NODELAY`. TCP keepalive is not required. A server path with
`fallback: tcp` MUST listen for TCP on the same address and port as UDP.

Fallback applies only when the path sets `fallback: tcp`. It starts when
a UDP Hello is unanswered after 3 attempts, or when an established UDP
path stays Down for 10 s. The implementation MUST log `OVPN-W4003` and
increment `path_fallbacks_total`.

While the path is on TCP, it MUST attempt a UDP Hello every 60 s. It
returns to UDP only after that UDP path has been Up and in the UP quality
band for 30 s. The return MUST log `OVPN-N4006` and increment
`path_udp_returns_total`.

Fallback and return keep the same path name, Path ID, Session, and Packet
ID counter. Only the underlay changes. Dedup absorbs frames duplicated
across the two underlays.

A TCP path that is Up counts toward N+m and is ranked by SRTT like any
other path. Ping, Pong, and the liveness rule are unchanged on TCP.
Tests MUST NOT assert loss bands on a TCP path.

A TCP reconnect uses the Hello timeout and the connect retry backoff.
Each reconnect attempt increments `underlay_reconnects_total`.

`path_underlay_info{path,kind}` uses `kind` `udp` or `tcp`. The series
for the current kind is 1.

Interface MTU floors (1280 for IPv6-capable tunnels, 576 for IPv4-only) and
site-wide MTU selection are implementation policy above this protocol. A
path whose send payload MTU is below the floor is marked unusable by that
policy. The floor values are recorded here so both implementations apply
the same numbers.

### 8.5 Fragmentation and reassembly

Last resort: a path fragments an inner packet only when the packet is
larger than its own send payload MTU.

Send: split the inner packet into fragments that fit the payload MTU
including the fragment extension. Each fragment is a Type 11 frame with
the same Session and Packet ID and this path's Path ID. Fragment offsets
are multiples of 8, except that the last fragment MAY have a length that
is not a multiple of 8; its offset MUST still be a multiple of 8.

Receive: collect fragments per copy, keyed by Session, Packet ID, and Path
ID, because different paths may split the same packet differently. A copy
is complete when its byte ranges cover Original length.

Loss: if any fragment of a copy is lost, that copy never completes; another
path's copy can still win. Incomplete copies expire after the reassembly
timeout.

Limits: reassembly memory is capped; over the cap, the oldest incomplete
copies are dropped.

Defaults: reassembly timeout 5 s, memory cap 8 MiB.

The fragment extension is the type 1 TLV in
[Section 5.11](#511-type-11--fragment). **Open:** overlapping fragments
and minimum fragment size. See [OQ-17](#oq-17) and [OQ-18](#oq-18).

### 8.6 Dedup window

The receiver keeps one sliding window of 4096 Packet IDs per configured
remote site, across paths to that site. The window tracks that peer's
current Session. The window is not keyed by Hello Node ID. Node ID is
not authenticated yet; that key MAY change when auth is specified.
Packet ID values come from the sender's counter for that remote site in
[Section 2.3](#23-packet-id). Dedup keys on Session plus Packet ID.

A Data or Fragment frame with Packet ID 0 is invalid and MUST be rejected
as malformed (`OVPN-W3001`).

A completed copy, whole or reassembled, goes to the dedup window. The first
complete copy wins. Later complete copies of the same Packet ID are
duplicates. Fragments of a packet already delivered are dropped and
counted.

Results: New, Duplicate, TooOld, SessionReset.

A changed Session from the same peer resets the window.

Window size: 4096. This scope and these results are normative.

Dedup metrics carry a `site` label naming the configured remote site:

- `dedup_accepted_total{site}`: complete packets accepted by the dedup window.
- `dedup_duplicates_total{site}`: complete copies dropped as duplicates.
- `dedup_too_old_total{site}`: packets dropped because the Packet ID was older
  than the dedup window.
- `dedup_session_resets_total{site}`: dedup window resets caused by a Session
  change.
- `dedup_invalid_total{site}`: packets with Packet ID 0 dropped as invalid.

### 8.7 Scheduler selection

When `scheduler.adaptive` is true, an eligible path is one whose
lifecycle is Up and whose quality band is usable: UP, MINOR_LOSS, or
DEGRADED. MAJOR_LOSS and quality DOWN are not eligible. A path in
Probing, or whose first probe search has not completed, is not eligible.
When `adaptive` is false, bands are still measured and reported, but
eligibility is lifecycle Up only, and ranking stays the draft.18 SRTT
order. `m` stays fixed in this Draft either way. A TCP path that does
not probe is eligible when lifecycle is Up.

Implementations MUST map `scheduler.redundancy` to an extra-copy count
`m_extra`:

| `redundancy` | `m_extra` | Paths selected |
| --- | --- | --- |
| `n` | 0 | 1 |
| `n+1` | 1 | 2 |
| `n+m` | `m` | `1+m` |

The schema enum, the `n+m` rule that `m` MUST be at least 2, and the
default `n` stay as specified in
[`schema/config.schema.json`](../schema/config.schema.json). The
scheduler MUST select `1+m_extra` paths.

Ranking when `adaptive` is true:

- Usable band first: UP, then MINOR_LOSS, then DEGRADED.
- Within a band, a sampled path ranks before every unsampled path.
- Within a band, among sampled paths, lower SRTT ranks first.
- Equal SRTT, and unsampled paths among themselves, rank by lower path
  id.
- A path with zero completed pings is unsampled. It ranks last within
  its band, and therefore after every sampled path in a better or equal
  band.

N+0 takes the best ranked path. N+m fills top-down, so a lossier path is
used only when no better usable path is available.

Ranking when `adaptive` is false is the draft.18 order: sampled before
unsampled, then lower SRTT, then lower path id.

The first selection, and every vacancy, MUST fill immediately from the
current rank. There is no hysteresis on an empty slot.

A sampled challenger replaces a sampled incumbent only when both are in
the same quality band and the challenger is faster by at least
`max(10% of the incumbent SRTT, 2 ms)` on 3 consecutive RTT samples.
A difference equal to that margin counts. The SRTT hysteresis rule
applies within a band only. A better band replaces a worse band
immediately. The incumbent is the worst currently selected path. The
challenger is the best eligible path that is not selected. Two
consecutive samples that meet the margin MUST NOT replace. A sample
that does not meet the margin resets the consecutive count. When
`adaptive` is false, hysteresis uses the draft.18 rule with no band
check.

A sampled path MUST replace an unsampled incumbent immediately.

When fewer eligible paths exist than `1+m_extra`, the scheduler MUST
select every eligible path and MUST increment `sched_shortfall_total`.

The scheduler MUST re-rank on every RTT sample. It MUST NOT use a
periodic ticker for ranking. It MUST also recompute selection when a
path enters or leaves the eligible set.

If a selected path cannot accept a copy because its write queue is full,
the sender MUST skip that copy, MUST count a drop in
`site_drops_total{site,reason}`, and MUST still send the remaining
copies.

`sched_failovers_total{site}` increments when the rank-0 selected path
changes after the first selection.

The reserved key `rank_hysteresis` keeps this selection hysteresis as
its shared default. This Draft still rejects the key (`OVPN-E2007`).

Scheduler metrics:

- `sched_shortfall_total{site}`: times fewer eligible paths existed than
  `1+m_extra`.
- `sched_reselect_total{site}`: times the selected path set changed after
  the first selection.
- `sched_selected_paths{site}`: number of paths currently selected.
- `sched_wasted_copies_total{site}`: redundant copies that arrived after
  the first complete copy.
- `sched_failovers_total{site}`: times the rank-0 selected path changed
  after the first selection.

`sched_redundancy_level` and `sched_redundancy_changes_total` stay
defined. Adaptive raise and lower of `m` from end-to-end loss is
deferred. The `direction` label of `sched_redundancy_changes_total`
MUST be `raise` or `lower`.

### 8.8 Path quality

Loss ratio `L` is an exact count over a sliding window of the last 1000
completed pings: lost divided by completed. A ping completes when its
Pong arrives or its Pong timeout expires. In-flight pings are excluded
from the loss window until they complete. Until 1000 pings have
completed since the path last came Up, classify on the pings completed
so far. A path with zero completed pings is unsampled. Lost MTUProbes
MUST NOT enter this window and MUST NOT change `L`.

When a path's lifecycle goes Down and later comes Up again, the loss
window MUST reset. Completed pings, lost pings, the minimum-sample
count, and the count that selects the ping rate all start again at
zero. In-flight pings from the previous Up period MUST NOT enter the
new window.

Bands are half-open on `L`:

| Band | `path_quality` | Loss ratio | Usable |
| --- | --- | --- | --- |
| UP | 0 | `L <= 0.002` | yes |
| MINOR_LOSS | 1 | `0.002 < L < 0.007` | yes |
| DEGRADED | 2 | `0.007 <= L < 0.020` | yes |
| MAJOR_LOSS | 3 | `0.020 <= L < 0.050` | no |
| DOWN | 4 | `L >= 0.050` | no |

Until at least 100 pings have completed since the path last came Up, the
path MUST NOT be classified MAJOR_LOSS or DOWN from `L`. Classify
UP, MINOR_LOSS, or DEGRADED from the pings completed so far when that
band's half-open range matches. If `L` would be `>= 0.020`, report
DEGRADED. DEGRADED remains usable. After 100 completed pings, bands
follow the table above.

A path whose lifecycle is neither Up nor Probing reports quality DOWN.
A Probing path MAY report a quality band, and that path is still not
usable for selection or `site_state` until its first probe search
completes and lifecycle is Up. Band transitions apply immediately in
both directions. There is no hold. A MAJOR_LOSS or quality DOWN path
becomes usable again as soon as `L < 0.020`.

Ping rate while lifecycle is Up:

| Band | Ping rate |
| --- | --- |
| UP, MINOR_LOSS, DEGRADED | 10 per second |
| MAJOR_LOSS | 20 per second |
| DOWN | 1 every 5 s |

A path with zero completed pings uses the usable ping rate. Until at
least 1000 pings have completed since the path last came Up, the path
MUST ping at the usable rate of 10 per second, including when the
reported band is MAJOR_LOSS or DOWN. An unlucky early window, for
example 13 lost of 221 at a true loss near 3%, MUST keep sampling at
that rate so the window can self-correct. A rate of 1 Ping every 5 s
on a short window would freeze that sample. After 1000 completed
pings, the ping rate follows the table above.

`site_state{site}` is OK=0 when usable paths are at least `1+m_extra`,
DEGRADED=1 when usable paths are fewer than `1+m_extra` but at least
one usable path remains, and DOWN=2 when no usable path remains. Each
`site_state` transition MUST be logged as `OVPN-W5006` with `site`,
`from`, and `to`. `sched_shortfall_total` stays.

Quality metrics:

- `path_quality{path}`: UP=0, MINOR_LOSS=1, DEGRADED=2, MAJOR_LOSS=3,
  DOWN=4.
- `path_quality_changes_total{path,from,to}`: quality band transitions.
- `path_loss_ratio{path,family}`: the window loss ratio.
- `site_state{site}`: OK=0, DEGRADED=1, DOWN=2.

Thresholds in this section are fixed spec constants. The reserved keys
`demote_loss_ratio`, `recover_loss_ratio`, and `target_loss_ratio` are
not defaults in this Draft and stay rejected (`OVPN-E2007`).
`adapt_hold` stays reserved and unused. `rank_hysteresis` stays
reserved; its shared default is the SRTT margin in
[Section 8.7](#87-scheduler-selection).

## 9. Wire error codes

Codes are listed in [`registry/error-codes.json`](../registry/error-codes.json).
Numbers are proposals until the catalog is frozen; once assigned they are
append-only. A code never changes number or meaning and is never reused.

| Code | Meaning | Where |
| --- | --- | --- |
| `OVPN-E7001` | Incompatible peer version | HelloAck reject |
| `OVPN-E7002` | Unknown required feature bit | HelloAck reject |
| `OVPN-E7003` | Wire version unsupported | HelloAck reject |
| `OVPN-E7004` | Hello timeout | Local log |
| `OVPN-E7005` | Known-bad build | HelloAck reject |
| `OVPN-E7006` | Incompatible protocol release | HelloAck reject |
| `OVPN-E7007` | Verdict selected unadvertised feature | Local refuse |
| `OVPN-E7008` | Site id loop | HelloAck reject |
| `OVPN-W3001` | Malformed frame dropped | Local log |
| `OVPN-W3002` | Unknown frame type dropped | Local log |
| `OVPN-W3003` | Data received before Hello | Local log |
| `OVPN-E3004` | Unknown critical extension | Local log |
| `OVPN-W3005` | Unsupported auth/ext scheme | Local log |

The scheme is `OVPN-` plus a severity letter and a four-digit number. E is
an error, W a warning. The first digit of the number is the subsystem: 3
wire, 7 handshake and version.

## 10. Conformance vectors

[`testdata/wire/`](../testdata/wire/) holds golden frames and
[`manifest.json`](../testdata/wire/manifest.json). Each vector names the
input as hex or as a file, and gives either the expected decoded fields as
JSON or an expected rejection with an error code.

A vector's `protocol` label is the exact release tag where the vector was
introduced or last changed its expected bytes. Registry release labels
such as `introduced_in` follow the same tag-exact rule. Labels and
claimed releases are compared by SemVer 2.0.0 precedence, ignoring the
leading `v`. An implementation claiming release `R` MUST pass every
vector whose label is less than or equal to `R`. A label MUST be valid
SemVer, MUST NOT be greater than the manifest `protocol`, and MUST be
either a tag that already exists or the manifest's own `protocol` value.
Bare pre-releases such as `v1.0.0-draft` are not valid labels. See
[`docs/VERSIONING.md`](../docs/VERSIONING.md#conformance-vector-labels).

A fuzz corpus MAY be added under `testdata/wire/corpus/`. New crashers
SHOULD be added as rejection vectors.

Scheduler selection vectors are under
[`testdata/sched/`](../testdata/sched/). They cover redundancy mapping,
rank ties, unsampled paths, the hysteresis margin, two versus three
samples, and shortfall.

Dedup vectors are under [`testdata/dedup/`](../testdata/dedup/). They
cover the same Session and Packet ID arriving on two paths, a Session
change, and Packet ID 0.

Path quality vectors are under [`testdata/quality/`](../testdata/quality/).
They cover band boundaries, the sliding window, the 100-ping minimum
sample, the 1000-ping usable ping rate, reconnect window reset,
ranking with mixed bands, and `site_state` transitions.

## 11. Change policy

- An incompatible wire change bumps the wire version (MAJOR).
- A compatible addition uses a new frame type, extension, or feature bit
  (MINOR).
- Every change adds an entry to the Unreleased section of
  [`CHANGES.md`](../CHANGES.md). Documentation MUST be updated with every
  tag.
- The spec's wire version, the registries, and the manifest's protocol
  version MUST match.
- Every frame type that a release includes MUST have at least one vector
  before that release is tagged. This Draft includes vectors for Hello,
  HelloAck accept, HelloAck reject, Ping, Pong, Data, Close, Close code 0,
  Close during Hello, MTUProbe,
  MTUProbeAck, LoopProbe, LoopReply, Fragment, reserved fields, TLV skip
  and reject, Hello and HelloAck draft length bounds, Flags bit 0
  disagreeing with Header length, Session 0, nonzero Auth / ext with no
  negotiated scheme, reserved types 7 and 8, Hello and HelloAck site id,
  Node ID, software-version `+`, and Version mismatch. LoopProbe and LoopReply
  vectors record the layout only; [OQ-20](#oq-20) stays open. Further
  types need vectors before `v1.0.0` is tagged. Every protocol release
  MUST also update the compatibility table.

## 12. Security considerations

### 12.1 Unauthenticated mode

Version 1 starts with plain frames. There is no integrity check, no
authentication, and no confidentiality in the octovpn header or payload.
An on-path attacker can read inner packets, inject frames, replay frames,
and modify Packet ID, Session, or payload.

Dedup and Session values are not a security mechanism. A forged Session
change resets receiver state.

Hello Node ID is an identifier, not a proof of identity, until an auth
plug-in is specified.

Implementations MUST NOT treat a successful Hello as authentication.

### 12.2 Encryption underneath

WireGuard, IPsec, or another encrypting tunnel MAY run underneath the
paths. TLS would apply to a post-1.0 QUIC underlay. In that deployment the
underlay supplies confidentiality and integrity for the octovpn frames.
MTU probing sees the underlay overhead. This protocol does not replace
that underlay.

### 12.3 Later auth and crypto plug-ins

Auth and crypto plug-ins are planned at the underlay boundary: seal and
open frames there, report overhead so payload MTU accounts for it, and
seal each fragment on its own. Inner layers never compute or verify
integrity. The header Auth / ext field and the extension area are reserved
for that work. Until those plug-ins are specified, deployments that need
protection MUST use an encrypting underlay or an equivalent external
control.

### 12.4 Denial of service

Reassembly memory is capped. Implementations SHOULD bound handshake
retries, ping state, and decode work per path. A flood of unknown types
MUST NOT close a path by itself; it is dropped and counted.

## 14. Faux test devices

Both implementations MUST build these unprivileged in-process devices
identically. They need no `CAP_NET_ADMIN`.

`fauxtun` is a TUN stand-in. It carries raw IPv4 and IPv6 packets.
`fauxtap` is a TAP stand-in. It carries Ethernet II frames, with or
without 802.1Q tags.

A faux device is configured as an endpoint `device` object whose `type`
is `fauxtun` or `fauxtap`. `fauxtun` is allowed only on a `tun`
endpoint. `fauxtap` is allowed only on a `tap` endpoint.

Relative `inject`, `capture`, and `expect` paths MUST resolve against
the directory that contains the config file. An absolute path is used
as written. The process working directory MUST NOT be consulted. A
missing `inject` file is a startup config error (`OVPN-E2001`).

### 14.1 Inject, capture, and expect

Inject reads a JSON-lines script. Each line is one object:
`{"t_us": <u64 offset from start>, "hex": "<frame>"}`. `t_us` is
microseconds from the start of the inject script. `t_us` MUST NOT
decrease. Equal consecutive `t_us` values are allowed. A decrease is a
config error (`OVPN-E2013`). `hex` MUST be lowercase hexadecimal of the
frame bytes, with no `0x` prefix.

An accepted inject frame is delivered to the site as a read from the
device. An invalid inject frame is dropped and MUST NOT be captured.

Capture records every frame the site writes, as JSON lines
`{"t_us":..., "hex":...}`, to the capture file and in memory. Capture
`hex` MUST also be lowercase hexadecimal.

Capture `t_us` depends on the run:

- On a loopback replay, including the conformance scripts and a two-site
  replay of an inject script, capture `t_us` MUST be the inject `t_us`
  of the frame that produced that write.
- A live capture MUST use microseconds since the device started.

Expect is optional. It is a file in the same format. `match` is
`ordered` or `set`. `ordered` compares each capture line with the
expect line at the same index, including `t_us` and `hex`. `set`
compares the multiset of `hex` values and ignores `t_us`. A mismatch
reports the frame index, the expected hex, and the got hex, and
increments the device `mismatch_total` metric.

### 14.2 MTU and validation

The `mtu` key has floors 1280 when IPv6 is carried and 576 for IPv4.
**Proposed:** default `mtu` is 1500.

On inject, `fauxtun` checks IP version, total or payload length, and the
IPv4 header checksum. IPv6 has no header checksum. The `reason` label
MUST be one of `empty`, `short`, `header`, `length`, `ipv4_checksum`,
`version`, `mtu_floor`, or `oversize`. `mtu_floor` applies when the
device `mtu` is below 576 for an IPv4 packet or below 1280 for an IPv6
packet. `fauxtap` checks a minimum of 14 bytes, a valid
EtherType or length, and a size no more than `mtu` plus the header, plus
4 if the frame is VLAN-tagged. An invalid frame is counted in
`invalid_total{reason}`, logged (`OVPN-W9004` or `OVPN-W9005`), and
dropped. An invalid frame MUST NOT be fatal.

### 14.3 fauxtap MAC and forwarding

If `mac` is absent, the implementation generates a random locally
administered unicast MAC and persists it in `state_dir`, like `node.id`.
The MAC MUST NOT be multicast.

`fauxtap` passes through broadcast, multicast, VLAN, ARP, and NDP
frames. It feeds the MAC route table.

### 14.4 Metrics

Each device exports `injected_total`, `captured_total`,
`mismatch_total`, and `invalid_total{reason}`, prefixed `fauxtun_` or
`fauxtap_`.

### 14.5 Vectors and milestones

Conformance scripts live under [`vectors/faux/`](../vectors/faux/).

Informative milestones: octovpn builds `fauxtun` between M12 and M13 and
`fauxtap` before M18. octorsvpn builds them at the matching points.

## 13. Open questions

These items are unresolved. This Draft does not invent answers beyond the
proposals marked as such.

### OQ-1

Closed. The fragment extension is a TLV, type 1, critical flag set, 8-byte
value (layout as in [Section 5.11](#511-type-11--fragment)). A Fragment
frame has Header length at least 44.

### OQ-2

Closed. The Hello and HelloAck payload layouts in
[Section 5.12](#512-type-12--hello) and [Section 5.13](#513-type-13--helloack)
are confirmed, with the Site ID field in the former reserved bytes.

### OQ-3

Closed. Node ID is 16 random bytes, generated on first start, stored as
`node.id` in config `state_dir`, and stable across restarts. The file is
16 raw bytes, mode 0600, written atomically. All-zero or wrong length is
corrupt. All-zero Node ID is invalid.

### OQ-4

Closed. Control frames (Hello, HelloAck, Ping, Pong, Close, MTUProbe,
MTUProbeAck, LoopProbe, LoopReply) MUST carry Packet ID 0. A receiver MUST
ignore Packet ID on control frames. On control frames that start an
exchange or stand alone (Hello, HelloAck, Ping, Close, MTUProbe,
LoopProbe), Timestamp is the sender's monotonic send time in microseconds.
On reply frames (Pong, MTUProbeAck, LoopReply), Timestamp MUST echo the
request's Timestamp unchanged.

### OQ-5

Closed. Implementation id, software version, and reject reason are UTF-8.
`1 <= I <= 32`, `1 <= S <= 64`, and `R <= 128`.

### OQ-6

Closed. Deny-list matching is exact string equality. A local deny list in
config MAY add entries beyond the table snapshot. It MUST NOT remove table
entries. See `compat.deny` in [`docs/CONFIG.md`](../docs/CONFIG.md).

### OQ-7

Closed. MTU probing is mandatory in `v1.0` and has no feature bit.

### OQ-8

Closed. Optional feature bits 8–12 in
[`registry/feature-bits.json`](../registry/feature-bits.json) are confirmed.

### OQ-9

Auth/crypto scheme numbers for the Auth / ext field, and the extension
layout of scheme data.

### OQ-10

Payload layouts for type 7 Auth handshake and type 8 RouteAdv.

### OQ-11

Closed. A frame with Session 0 MUST be rejected as malformed
(`OVPN-W3001`).

### OQ-12

Closed. Nonzero reserved payload bytes (Ping, Close, MTUProbe, Fragment,
Hello payload Flags, HelloAck Flags bits 3–7, and any other reserved
payload fields) MUST be ignored and SHOULD be counted in
`wire_reserved_nonzero_total{field}`. Hello payload Flags use `field`
`hello_flags`. HelloAck reserved Flags bits use `field` `helloack_flags`.
See [Section 2.7](#27-reserved-bits-and-reserved-bytes).

### OQ-13

Closed. A nonzero reserved header Flag bit (3–15) MUST be ignored. The
receiver SHOULD count it in `wire_reserved_nonzero_total{field}` with
`field` `header_flags`. The reserved-bit vector expects a successful
decode with the bits ignored.

### OQ-14

Closed. HelloAck and Close `u16` fields carry the four-digit catalog
number. Catalog numbers are unique across `W` and `E` severities. Codes
published through `v1.0.0-draft.7` that already share a four-digit number
keep those numbers, because a code is never renumbered. Every code
introduced after that release MUST use a four-digit number that no other
catalog code uses.

### OQ-15

Closed. The TCP length prefix counts only the frame bytes, not the 2
prefix bytes, so a frame is at most 65535 bytes. A sender MUST NOT emit a
larger frame. Length 0, a length above the local TCP frame cap, or EOF
mid-frame closes the connection. See [Section 2.5](#25-underlay-mapping).

### OQ-16

QUIC is post-1.0. Mapping details beyond "one frame per datagram" remain
open until that work starts.

### OQ-17

Overlapping fragment policy: reject the copy, accept identical overlap, or
accept if bytes match.

### OQ-18

Minimum fragment size.

### OQ-19

Closed. If the common-header Version disagrees with the Hello or HelloAck
payload Wire version, the frame is malformed (`OVPN-W3001`).

### OQ-20

LoopProbe/LoopReply: later MINOR (this Draft) or part of `v1.0`?

### OQ-21

Closed. Path ID is sender-local. The two ends need not agree. A receiver
identifies the path by the underlay socket the frame arrived on. Path ID
values MUST be unique within a Session.

### OQ-22

Closed. The 4096-ID sliding window is per configured remote site across
paths to that site, and tracks that peer's current Session. A Session
change resets the window. The window is not keyed by Hello Node ID.
Results are New, Duplicate, TooOld, and SessionReset. Packet ID 0 on a
Data or Fragment frame is invalid (`OVPN-W3001`).

### OQ-23

Error-code numbers remain proposals until the catalog is frozen.

### OQ-24

Closed. Spec format is Markdown with byte tables plus a JSON manifest and
hex vectors. No Kaitai.

### OQ-25

Closed. TLV Length is the unpadded value length.

### OQ-26

Closed. If Flags bit 0 disagrees with Header length (bit set with Header
length 32, or bit clear with Header length greater than 32), the receiver
MUST reject the frame as malformed (`OVPN-W3001`).

### OQ-27

Closed. Flags bit 2 (redundant copy) MUST be set on every copy when the
sender transmits an inner packet on more than one path, and clear when it
sends on exactly one. The receiver MUST NOT use bit 2 for dedup or
delivery; dedup keys on Session plus Packet ID. Bit 2 is used only for
metrics. It is valid only on Data and Fragment frames. The sender MUST
clear it on control frames, and the receiver ignores it there.

### OQ-28

Closed. Probed size is the octovpn frame length. IP and UDP headers are
excluded. Direction 1 is reserved. There is no receive probe search.
Receive MTU is the largest MTUProbe this side received from the peer and
acknowledged. See [Section 5.9](#59-type-9--mtuprobe) and
[Section 8.4](#84-mtu-probing).

### OQ-29

Closed. The software version is sent without build metadata: the sender
strips anything from `+` onward. Pre-release suffixes are kept. A receiver
that sees `+` MUST reject the frame as malformed (`OVPN-W3001`).

### OQ-30

Closed. The `OVPN-E7001` / `OVPN-E7003` / `OVPN-E7006` split in
[Section 7.3](#73-decision-procedure) is confirmed.

### OQ-31

Closed. A receiver of reserved header Flag bits that are nonzero SHOULD
count them in `wire_reserved_nonzero_total{field}` with `field`
`header_flags`.

### OQ-32

Closed. Timer defaults are normative: Hello timeout 1 s and 5 retries;
connect backoff 1 s doubling to 30 s; Pong timeout 3 s; lifecycle Down
after 3 s of silence with at least 3 Pings sent, or after 3 consecutive
lost Pings at the quality DOWN rate; MTU probe timeout 1 s, 3 tries per
size, heartbeat every 30 s, failed-base retry every 30 s, re-probe every
10 min. Ping rate while Up follows
[Section 8.8](#88-path-quality).

### OQ-33

Closed. Decision-maker tie-break: equal protocol release, then larger
Hello nonce, then larger Node ID, then both compute from the table.

### OQ-35

Closed. "Higher version" means the higher protocol release.

### OQ-36

Closed. When both ends implement the same protocol release, a reject from
either side stands.

### OQ-37

Closed. An unknown peer protocol release missing from the deciding end's
table is rejected (`OVPN-E7006`).

### OQ-34

Closed. An unlisted implementation build is judged by protocol release
alone. A listed build MUST declare the protocol release in its table row.

### OQ-38

Closed. Hello offset 12 and HelloAck offset 20 carry the site id as a
`u32`. The value is the local config `site_id`. Site id 0 is malformed
(`OVPN-W3001`). If the peer site id equals the local site id, the
decision maker rejects with `OVPN-E7008`.

### OQ-39

**Proposed:** faux device default `mtu` is 1500. The floors remain 1280
when IPv6 is carried and 576 for IPv4.

### OQ-40

Closed. On a loopback replay, faux capture `t_us` is the inject script
offset of the frame that produced the write. A live capture uses
microseconds since the device started. See
[Section 14.1](#141-inject-capture-and-expect).

### OQ-41

Closed. On a local graceful shutdown, an implementation MUST send Close
with catalog code 0 on every path that is Up or in Hello or Connecting,
best-effort and once per path, before closing the transport. Catalog
code 0 means graceful close, no error. The receiver MUST treat that
Close as an immediate path Down, including during the handshake, with
no Pong timeout wait, and the scheduler MUST fail over at once. A Close
lost on an unreliable underlay leaves the Pong timeout as the fallback.
A Close with a nonzero catalog code keeps the existing semantics.

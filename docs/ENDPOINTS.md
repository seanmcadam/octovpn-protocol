# Loop, sink, and generator endpoints

Normative inner-packet rules shared by octovpn (Go) and octorsvpn (Rust)
so a generator on one implementation can measure a loop or sink on the
other. Configuration keys live in [`docs/CONFIG.md`](CONFIG.md). Inner
packet vectors live in [`testdata/inner/`](../testdata/inner/).

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 [RFC2119] [RFC8174] when they appear in all capitals.

These endpoints exist so the data path is measurable before a TUN exists.
They carry inner IPv4 and IPv6 packets. The octovpn Data payload remains
opaque to the wire codec; these rules apply at the endpoint.

## Loop endpoint

A loop endpoint MUST accept any inner IPv4 or IPv6 packet and bounce it:

1. Swap the inner IP source and destination addresses.
2. For IPv4, recompute the IPv4 header checksum.
3. Leave every other byte, including TTL or hop limit, the rest of the
   header, and the payload, unchanged.

A loop endpoint MUST NOT write a reply marker into a generator payload
and MUST NOT otherwise modify generator payloads. The bounced packet is
the reply. A generator matches a reply by generator sequence plus the
swapped addresses: the reply source MUST equal the original destination,
and the reply destination MUST equal the original source.

IPv4 checksum recomputation is required even when swapping addresses
alone would leave the checksum unchanged.

## Generator payload

A generator builds an inner IP packet and places a 20-byte measurement
header immediately after the inner IP header. This Draft does not define
a UDP or other transport header for generator packets, so the measurement
header starts at the first payload byte after the IP header (IPv4 IHL 5,
or the IPv6 40-byte header).

The 20-byte header is big-endian:

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| 0 | 4 | Magic | ASCII `OVG1` (`4f 56 47 31`) |
| 4 | 8 | Sequence | `u64`. Starts at 1 and increases by 1 per generated packet |
| 12 | 8 | Send timestamp | `u64` sender monotonic microseconds. Origin is arbitrary and local to the sender |

Remaining bytes up to `packet_size` MUST be zero padding. `packet_size`
is the inner packet length in bytes, including the IP header.

A sink or generator receiver identifies a generator packet by the magic
`OVG1` at that offset. Packets without that magic MUST be ignored for
generator measurement. Loss, reorder, and duplicates are measured from
the sequence. RTT is measured from the send timestamp when a looped
reply returns to the generator. One-way latency MAY be measured from the
same timestamp at a sink; because the timestamp origin is local to the
sender, a sink one-way sample is meaningful only when the two clocks are
comparable.

A generator matches replies by sequence plus swapped addresses, as
specified above.

## Inner IP header built by the generator

Only the fields needed for interop are fixed here.

| Field | IPv4 | IPv6 |
| --- | --- | --- |
| Version | 4 | 6 |
| Header length | IHL 5, no options | 40-byte fixed header, no extension headers |
| Protocol / Next Header | 253 | 253 |
| TTL / Hop Limit | 64 | 64 |
| Source | first configured IPv4 `addresses` entry, host bits as given, else `192.0.2.1` | first configured IPv6 `addresses` entry, else `2001:db8::1` |
| Destination | second configured IPv4 `addresses` entry, else `192.0.2.2` | second configured IPv6 `addresses` entry, else `2001:db8::2` |

IPv4 TOS, Identification, Flags, and Fragment Offset MUST be 0. The IPv4
header checksum MUST be computed. IPv6 Traffic Class and Flow Label MUST
be 0. Payload Length MUST equal `packet_size` minus 40.

Protocol 253 is the IANA experimental protocol number used so a receiver
can parse the IP header without a transport header. Addresses use the
documentation prefixes from RFC 5737 and RFC 3849 when config does not
supply them.

When `family` is `both`, the generator MUST alternate IPv4 and IPv6,
starting with IPv4. Sequence numbers are shared across families: the
first packet is sequence 1, the next is sequence 2, and so on.

## Endpoint MTU

Loop, sink, and generator endpoints use MTU 1500 unless a later Draft
adds an endpoint MTU key. `packet_size` MUST NOT exceed that MTU.

## Conformance vectors

[`testdata/inner/manifest.json`](../testdata/inner/manifest.json) records
one IPv4 generator packet, one IPv6 generator packet, and a loop-bounce
pair for each family. Each vector `protocol` label is the exact release
tag where the vector was introduced. See
[`docs/VERSIONING.md`](VERSIONING.md#conformance-vector-labels).

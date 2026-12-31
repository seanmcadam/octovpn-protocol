# Web UI branding

Each implementation ships its own branding from that implementation
repository's `art/` directory. This protocol repository does not carry
branding artwork. octovpn and octorsvpn MAY display different branding.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

## Serving rules

Branding appears only on the HTML statistics pages.

- The JSON API MUST NOT serve, embed, or reference branding. API responses
  stay asset-free. See [`docs/API.md`](API.md).
- Implementations MUST serve branding assets from the web listener only,
  with a suitable `Content-Type` and caching headers.
- The same allowlist that applies to the API and web also applies to
  these assets. See [`docs/CONFIG.md`](CONFIG.md).

## Size-optimized derivatives

Implementations MAY ship size-optimized derivatives generated from the
masters in that implementation's own `art/` directory, for example a
32 px or 64 px favicon and a scaled logo. A derivative MUST be generated
from the matching master in that implementation repository.

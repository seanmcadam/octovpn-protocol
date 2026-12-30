# Web UI branding

The HTML statistics web pages use the canonical artwork in
[`art/`](../art/). octovpn and octorsvpn display the same branding.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

## Assets

| File | Use on the HTML statistics UI |
| --- | --- |
| [`art/octovpn-favicon.png`](../art/octovpn-favicon.png) | Favicon |
| [`art/octovpn-logo.png`](../art/octovpn-logo.png) | Header logo |
| [`art/octovpn-logo-wordmark.png`](../art/octovpn-logo-wordmark.png) | Header wordmark |

[`art/manifest.json`](../art/manifest.json) records the SHA-256 of each
canonical file. The files were copied byte for byte from
`seanmcadam/octovpn` `dev`.

## Serving rules

These assets are for display on the HTML statistics web pages only.

- The JSON API MUST NOT serve, embed, or reference them. API responses
  stay asset-free. See [`docs/API.md`](API.md).
- Implementations MUST serve the branding assets from the web listener
  only, with a suitable `Content-Type` (`image/png` for the PNG files)
  and caching headers.
- The same allowlist that applies to the API and web also applies to
  these assets. See [`docs/CONFIG.md`](CONFIG.md).

## Size-optimized derivatives

The master PNGs are large: the favicon is 731422 bytes, the logo is
723197 bytes, and the wordmark is 938562 bytes. Implementations MAY ship
size-optimized derivatives generated from these masters, for example a
32 px or 64 px favicon and a scaled logo. A derivative MUST be generated
from the matching master in `art/`. The masters remain the canonical
source.

This repository does not include derived files.

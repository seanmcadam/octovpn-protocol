# Protocol conformance harness

This document is the protocol-side contract for the black-box conformance
harness in [`conformance/`](../conformance/). The harness lives outside both
implementations. It builds binaries from source, runs them in Linux network
namespaces, and writes a JSON report.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" are to be interpreted
as described in BCP 14 when they appear in all capitals.

The harness invokes binaries with [`docs/CLI.md`](CLI.md):
`run --config FILE [--metrics FILE]`, peer flags including
`--metrics FILE`, `SIGUSR1` snapshot writes, and `version --json` with
`implementation`, `version`, `protocol`, and `commit`. The harness always
passes `--config FILE`. It does not rely on the default
`/etc/<implementation id>/config.json`. It uses GNU long options, not the
single-dash aliases. Invocation lives in
[`conformance/invoke.py`](../conformance/invoke.py).

## Pass rules

A conformance run PASSES only when every required scenario passes on both
address families, IPv4 and IPv6.

- Missing privilege in CI is a FAIL. The CI job MUST have root, `ip`, and
  `tc`. CI MUST NOT skip the harness.
- An unimplemented required scenario is a FAIL.
- A scenario runs only when both binaries pin a protocol draft at least as
  new as the scenario `min_draft`. The harness reads that pin from
  `version --json`. There is no wire change for this gate.
- Live HTTP API checks report N/A until the implementation serves the API
  (octovpn milestone O2). After that, those checks are required.
- Every snapshot series MUST include `labels`. An unlabeled series MUST
  be written as `"labels": {}`. A snapshot lists only series the process
  registered. Names MUST match
  [`registry/metrics.json`](../registry/metrics.json).

The job timeout is 45 minutes.

## Scenario list

The machine-readable list is
[`conformance/scenarios.json`](../conformance/scenarios.json).

### Phase 1, self

These scenarios are required for a self run once the binary implements
the CLI contract. A self run builds one implementation and runs it
against itself. `go-only` is an alias of `self` with
`implementation=octovpn`. Both modes use the same scenario list and the
same `min_draft` gate.

| Scenario | Minimum draft | Families |
| --- | --- | --- |
| Handshake | `v1.0.0-draft.9` | IPv4, IPv6 |
| Single-path UDP data | `v1.0.0-draft.9` | IPv4, IPv6 |
| Netns baseline | `v1.0.0-draft.20` | IPv4, IPv6, dual-stack |
| Netns delay 80 ms | `v1.0.0-draft.20` | IPv4, IPv6 |
| Netns loss DOWN at 10% | `v1.0.0-draft.20` | IPv4, IPv6 |
| Netns loss MAJOR_LOSS at 3% | `v1.0.0-draft.20` | IPv4, IPv6 |
| Netns restore after 100% loss | `v1.0.0-draft.20` | IPv4, IPv6 |
| MTU 1280, family gap, mid-run drop | `v1.0.0-draft.21` | IPv4, IPv6 |

TCP scenarios `tcp-handshake`, `tcp-single-path-data`, and
`udp-blocked-fallback` are required for a self run once the candidate pins
`v1.0.0-draft.24`, and for interop once both sides pin that draft. Each
runs on IPv4 and IPv6. A candidate pinned below draft.24 skips them.
Loss-band assertions MUST NOT be applied to a TCP path.

Loss band checks use 10% for DOWN and 3% for MAJOR_LOSS. The harness MUST
NOT use 5% loss as a band assertion. The harness waits at least 100 s for
the 1000-ping window, then keeps sampling until the band matches or 180 s
have passed. A single sample at 100 s can still include pre-loss pings.

Until 1000 pings have completed since the path last came Up, the path
pings at 10 per second even when the reported band is MAJOR_LOSS or
DOWN. The 100 s settle is the time to fill that window at the usable
rate, so MAJOR_LOSS checks rely on the window filling. After the window
is full, quality DOWN pings at 1 Ping every 5 s. Spec
[§8.3](../spec/octovpn-wire-v1.md#83-liveness) then takes lifecycle Down
after 3 consecutive lost Pings, about 15 s, and the path reconnects.
At 10% loss that flap happens in about 3% of 100–180 s runs. DOWN-band
scenarios (`netns-loss-down-*`, `interop-quality-*`) therefore MUST NOT
require lifecycle Up during settle. The pass condition is reported
quality DOWN. A path that is neither Up nor Probing reports quality
DOWN. After netem is removed, the path MUST return to lifecycle Up
within the restore timeout. If the path went Down, reconnect resets the
loss window and quality MUST be UP. If the path stayed Up, the
1000-ping window still holds the 10% losses and quality DOWN pings once
every 5 s, so band UP is not required inside that restore timeout.

MAJOR_LOSS keeps the lifecycle Up requirement. Until the window is full
the path pings at 10 per second; after that, MAJOR_LOSS pings at 20 per
second. At either rate, Down needs 3 s of total silence. At 3% loss
that silence is negligible, so the path MUST stay Up.

### Phase 1, Go and Rust interop

Required interop scenarios are handshake and single-path UDP data, in both
directions: Go server with Rust client, and Rust server with Go client.
Each direction runs on IPv4 and IPv6.

Quality, MTU, and multipath interop scenarios are declared in the manifest.
They join the required set when both pinned drafts support them and the
implementations have tagged that behaviour.

## How implementations call the gate

The reusable workflow is
[`.github/workflows/conformance.yml`](../.github/workflows/conformance.yml).
It accepts `implementation`, `candidate_ref`, and `mode`. It checks out
`seanmcadam/octovpn-protocol` itself. Callers do not fetch the harness.

`mode` is `self`, `go-only`, or `interop`. The default remains `go-only`
so the current octovpn caller keeps working.

- `self` builds the candidate named by `implementation` (`octovpn` or
  `octorsvpn`) from `candidate_ref` and runs that binary against itself.
- `go-only` is an alias of `self` with `implementation=octovpn`. A
  `go-only` call with `implementation=octorsvpn` is rejected.
- `interop` builds both implementations.

```yaml
jobs:
  conformance:
    uses: seanmcadam/octovpn-protocol/.github/workflows/conformance.yml@v1.0.0-draft.27
    with:
      implementation: octovpn
      candidate_ref: ${{ github.sha }}
      mode: go-only
      protocol_ref: v1.0.0-draft.27
```

```yaml
jobs:
  conformance:
    uses: seanmcadam/octovpn-protocol/.github/workflows/conformance.yml@v1.0.0-draft.27
    with:
      implementation: octorsvpn
      candidate_ref: ${{ github.sha }}
      mode: self
      protocol_ref: v1.0.0-draft.27
```

`protocol_ref` defaults to the pinned tag `v1.0.0-draft.27`. When that
input is empty, the workflow checks out `job.workflow_sha`, the commit of
the called workflow. A caller MUST NOT rely on `actions/checkout` of the
caller repository to provide the harness.

The workflow builds the candidate ref from source. A self run builds
only that candidate. An interop run also
builds the other implementation's latest `v*` tag from source. Both
repositories are public, so the workflow needs no secret. If a repository
later becomes private, give the workflow a read-only deploy key and keep
the same clone steps.

After a green interop run, a bot opens a pull request that adds the
passing version pair to
[`registry/compatibility.json`](../registry/compatibility.json). That pull
request follows the normal merge rules.

## Protocol CI trigger

The protocol workflow `.github/workflows/conformance-go.yml` runs on
`pull_request` and on `push` to `main`. The go-only job is required and
builds octovpn `dev`. That job still passes `mode: go-only`. The interop
job stays non-required until octorsvpn adopts the draft.22 CLI. Until
then, interop runs only on `workflow_dispatch`.

Pull request and push CI also runs the harness unit tests and an
unprivileged smoke run against stub daemon and peer binaries that
implement the draft.22 CLI. That smoke run covers octovpn `go-only` and
`self`, and octorsvpn `self`. It checks probing, draft gating, snapshot
`labels`, and the JSON report. It does not replace the live netns gate.

## Current CLI gap

octovpn `dev` implements [`docs/CLI.md`](CLI.md). octorsvpn `v0.15.0`
still takes a positional config path, has no `version --json`, and the
peer has no `--metrics` flag.

Until octorsvpn implements [`docs/CLI.md`](CLI.md), a manual interop run
reports an expected failure and exits non-zero. The adopting release may
still accept `-config` as an alias, but the harness calls `--config`.

## Cross-host run

The netns harness is the CI gate. A separate manual run on two physical
hosts is specified in [`docs/CROSS-HOST.md`](CROSS-HOST.md). That run
uses real NICs, kernels, and clocks on `desktop2` and `core1`. It is
not part of CI. Unit tests for the cross-host runner run in the
protocol `validate` job with the rest of `conformance/tests`. A
cross-host pass is recorded separately from the compatibility table.

## Local unit tests

```sh
python3 -m pip install 'pytest>=8' 'pytest-cov>=5'
python3 -m pytest conformance/tests --cov=conformance --cov-report=term-missing
```

A live run needs root:

```sh
sudo python3 -m conformance --mode go-only --go-src /path/to/octovpn --ci
sudo python3 -m conformance --mode self --implementation octovpn --go-src /path/to/octovpn --ci
sudo python3 -m conformance --mode self --implementation octorsvpn --rust-src /path/to/octorsvpn --ci
```

`--mode self` may omit `--implementation` when exactly one of `--go-src`
or `--rust-src` is present. `--mode go-only` still requires `--go-src`.

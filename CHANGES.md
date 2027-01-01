# Changes

Newest tagged release first. The **Unreleased** section at the top collects
changes that will ship in the next tag. Documentation MUST be updated with
every tag. A pull request that touches `spec/`, `registry/`, `testdata/`,
`schema/`, or `docs/` MUST update the Unreleased section. The release step
moves Unreleased into a section named for the new tag before that tag is
created. Each note belongs in the release whose tag first contained it.

## Unreleased

## v1.0.0-draft.28 — 2027-01-01

- Path quality still uses the 100-ping minimum sample for
  classification: MAJOR_LOSS and DOWN from `L` are allowed once at
  least 100 pings have completed since the path last came Up. The ping
  rate MUST stay at the usable rate of 10 per second until 1000 pings
  have completed since the path last came Up. Only after that full
  window does the rate follow the band table: MAJOR_LOSS 20 per second,
  DOWN 1 every 5 s. An unlucky early window, for example 13 lost of 221
  at a true loss near 3%, MUST keep sampling so it can self-correct. A
  rate of 1 Ping every 5 s on a short window froze that sample. Until
  the window is full, liveness uses the 3 s total-silence rule. The
  3-consecutive-lost-Ping rule applies only at the DOWN rate. Quality
  trace vectors cover 13 lost of 221, a full window near 3% loss, a
  full window at `L >= 0.050`, and reconnect resetting both counts.
- Usable ping rate until 1000 completed pings (#60).
- Manifest `protocol` is `v1.0.0-draft.28`. The spec protocol document
  and registry `protocol` fields match that value. The reusable workflow
  `protocol_ref` default is `v1.0.0-draft.28`. TCP and fallback scenario
  `min_draft` stays `v1.0.0-draft.24`. Wire format and compatibility
  table content are unchanged. This change does not create a tag.

## v1.0.0-draft.27 — 2027-01-01

- Path quality resets the 1000-ping loss window when a path goes Down
  and comes Up again. Until 100 pings have completed since the path last
  came Up, the path MUST NOT be classified MAJOR_LOSS or DOWN from `L`.
  It classifies UP, MINOR_LOSS, or DEGRADED from the pings completed so
  far, or reports DEGRADED when `L` would be `>= 0.020`, and it pings at
  the usable rate of 10 per second. After 100 completed pings, bands and
  ping rate follow the existing tables. Quality trace vectors cover 5
  lost of the first 91, the 100th completion at `L >= 0.050`, and
  reconnect reset. No new metric.
- Add a manual cross-host interoperability test for octovpn and
  octorsvpn on `desktop2` and `core1`. The runner lives in
  `conformance/cross_host/`, reads a placeholder inventory, and writes
  `cross-host-report.json`. `--swap` reverses roles and `--dry-run`
  prints commands only. The live run is not a CI job. Unit tests use a
  fake SSH transport. A cross-host pass is recorded separately from the
  compatibility table. The default second path is UDP port 4501 on the
  same NIC; a second NIC or VLAN MAY be set per host in the inventory.
- DOWN-band loss scenarios (`netns-loss-down-*`, `interop-quality-*`) no
  longer require lifecycle Up during settle. Quality DOWN is the pass
  condition, including when a path that is not Up reports DOWN. After
  netem is removed, the path MUST return to Up and band UP within the
  restore timeout. If the path went Down, quality MUST also be UP after
  reconnect. If the path stayed Up, band UP is not required inside that
  timeout: the 1000-ping window still holds the 10% losses, and quality
  DOWN pings once every 5 s. MAJOR_LOSS at 3% still requires lifecycle
  Up: at 20 Ping/s, 3 s of total silence is negligible.
- Cross-host interoperability test (#56). DOWN-band settle fix (#57).
  Path-quality 100-ping minimum sample and reconnect window reset (#58).
- Manifest `protocol` is `v1.0.0-draft.27`. The spec protocol document
  and registry `protocol` fields match that value. The reusable workflow
  `protocol_ref` default is `v1.0.0-draft.27`. TCP and fallback scenario
  `min_draft` stays `v1.0.0-draft.24`. Wire format and compatibility
  table content are unchanged. This change does not create a tag.

## v1.0.0-draft.26 — 2027-01-01

- The conformance workflow resolves `protocol_ref` to a full commit SHA
  before checkout, so an abbreviated SHA is accepted.
- The conformance harness and reusable workflow add `mode: self`. A self
  run builds the candidate named by `implementation` (`octovpn` or
  `octorsvpn`) and runs it against itself, with the same scenarios and
  `min_draft` gating as `go-only`. `go-only` remains an alias of `self`
  with `implementation=octovpn`, so the current octovpn caller keeps
  working. Stub smoke covers both implementations.
- Conformance `mode: self` is available for any implementation, with the
  `go-only` alias (#54). Abbreviated `protocol_ref` resolution landed in
  #52.
- Manifest `protocol` is `v1.0.0-draft.26`. The spec protocol document
  and registry `protocol` fields match that value. The reusable workflow
  `protocol_ref` default is `v1.0.0-draft.26`. TCP and fallback scenario
  `min_draft` stays `v1.0.0-draft.24`. Wire format and compatibility
  table content are unchanged. This change does not create a tag.

## v1.0.0-draft.25 — 2027-01-01

- The UDP-block conformance helper uses `meta l4proto udp drop` on the
  inet input and output hooks. The previous `udp drop` rule was invalid
  nft syntax. A failed nft command records its stderr in the harness
  report. CI checks the generated ruleset with `nft -c -f`.
- Manifest `protocol` is `v1.0.0-draft.25`. The spec protocol document
  and registry `protocol` fields match that value. The reusable workflow
  `protocol_ref` default is `v1.0.0-draft.25`. TCP and fallback scenario
  `min_draft` stays `v1.0.0-draft.24`. Wire format and compatibility
  table content are unchanged. This change does not create a tag.

## v1.0.0-draft.24 — 2026-12-31

- TCP underlay framing uses a 2-byte big-endian length prefix for every
  frame type. Length 0, a length above the local frame cap, or EOF
  mid-frame closes the connection, logs `OVPN-E4005`, and reconnects.
- `fallback: tcp` starts after 3 unanswered UDP Hello attempts, or after
  an established UDP path stays Down for 10 s. The path logs `OVPN-W4003`
  and increments `path_fallbacks_total`. Return to UDP is attempted every
  60 s and completes after UDP has been Up and in the UP quality band for
  30 s, logging `OVPN-N4006` and incrementing `path_udp_returns_total`.
- The TCP frame cap matches the UDP cap, so the local interface MTU does
  not change on fallback. `path_underlay_info` kind values are `udp` and
  `tcp`.
- Conformance scenarios `tcp-handshake`, `tcp-single-path-data`, and
  `udp-blocked-fallback` are gated on `v1.0.0-draft.24`. A candidate
  pinned to an older draft skips them.
- Branding artwork is no longer stored in this protocol repository. Each
  implementation ships its own branding from its own `art/` directory.
  Branding appears only on the HTML statistics pages. The JSON API never
  serves or references it. The art hash check is removed.
- Manifest `protocol` is `v1.0.0-draft.24`. The spec protocol document
  and registry `protocol` fields match that value. The reusable workflow
  `protocol_ref` default is `v1.0.0-draft.24`. Wire format and
  compatibility table content are unchanged. This change does not create
  a tag.

## v1.0.0-draft.23 — 2026-12-31

- Loss-band scenarios wait at least 100 s for the 1000-ping window, then
  sample until the DOWN or MAJOR_LOSS band matches or 180 s have passed.
  The path must stay Up. A single snapshot at 100 s could still mix
  pre-loss pings and miss the band.
- The reusable conformance workflow checks out `seanmcadam/octovpn-protocol`
  at `protocol_ref`, default `v1.0.0-draft.22`, or at `job.workflow_sha`
  when that input is empty. Callers no longer bootstrap the harness from
  the caller repository.
- `conformance-go.yml` runs on pull requests and on pushes to `main`.
  The go-only job is required against octovpn `dev`. Interop stays
  non-required and runs on `workflow_dispatch` until octorsvpn adopts the
  draft.22 CLI.
- Manifest `protocol` is `v1.0.0-draft.23`. The spec protocol document
  and registry `protocol` fields match that value. The reusable workflow
  `protocol_ref` default is `v1.0.0-draft.23`. Wire format and
  compatibility table content are unchanged. This change does not create
  a tag.

## v1.0.0-draft.22 — 2026-12-31

- Add the black-box conformance harness under `conformance/`. It builds
  candidate binaries from source, runs phase 1 scenarios in network
  namespaces, and writes a JSON report. Pass means every required scenario
  passes on IPv4 and IPv6. Missing privilege in CI is a FAIL. An
  unimplemented required scenario is a FAIL. Live API checks report N/A
  until the HTTP API is served.
- Scenario gating reads each binary's pinned draft from `version --json`
  and runs only scenarios both drafts support. The scenario list is
  `conformance/scenarios.json`.
- The harness invokes `docs/CLI.md`: `--config FILE`, `version --json`
  with `implementation`, `version`, `protocol`, and `commit`, and snapshot
  series that always include `labels`. An unlabeled series is
  `"labels": {}`.
- Add static request and response examples for every `docs/API.md`
  endpoint. `valid-metrics.json` covers all 145 registered series.
  Protocol CI validates those examples and the harness unit tests.
- Document the harness, pass rules, and reusable workflow in
  `docs/CONFORMANCE.md`. Pull request CI runs harness unit tests at 95%
  coverage and an unprivileged smoke run against draft.22 CLI stubs.
  The live Go-only and interop workflow stays on `workflow_dispatch`
  until octovpn `v0.19.0` adopts the CLI.
- Specify the shared command line in `docs/CLI.md` for draft.22.
  Required commands are the intersection both implementations share.
  `connect`, `debug-dump`, and config-tool `show`, `set`, and
  `check-privileges` are optional extensions the harness never calls.
  A later draft may list supported extensions in `version --json` for
  non-gating harness tests.
- `--config FILE` overrides the daemon config path. If it is omitted,
  `run`, `check-config`, and `check-privileges` read
  `/etc/<implementation id>/config.json`. A missing file exits 1 with
  `OVPN-E2001` and names the path. The peer stays flag-driven.
- The release that adopts draft.22 accepts single-dash long-flag aliases
  such as `-config` and SHOULD warn. The next implementation release
  rejects those aliases with exit 2. `-h` remains a help alias.
- Snapshot and API series MUST include `labels`. An unlabeled series is
  written as `"labels": {}`. The metrics schema requires `labels`.
- `version --json` MUST include `implementation`, `version`, `protocol`,
  and `commit`. `commit` is the git hash, or `unknown` when the build
  has no git info.
- The default `state_dir` is `/var/lib/<implementation id>`, so octovpn
  and octorsvpn can run side by side.
- Rewrite `docs/CONFIG.md` as a full key reference consistent with
  `schema/config.schema.json`, including encoding, unknown keys,
  relative paths, reserved keys, and the loader differences between the
  current Go and Rust implementations.
- Manifest `protocol` is `v1.0.0-draft.22`. The spec protocol document
  and registry `protocol` fields match that value. Wire format and
  compatibility table content are unchanged. This change does not create
  a tag.

## v1.0.0-draft.21 — 2026-12-31

- Close OQ-28. MTUProbe probed size is the octovpn frame length. IP and
  UDP headers are excluded. The existing `mtuprobe-valid` and
  `mtuprobeack-valid` vectors keep their bytes. Direction 1 is reserved.
  There is no receive search. Receive MTU is the largest MTUProbe this
  side received from the peer and acknowledged.
- `mtu.max` is the underlay IP MTU, default 1500. Frame cap is
  `mtu.max` minus 28 on IPv4 plus UDP and minus 48 on IPv6 plus UDP.
  The search upper bound is the minimum of that frame cap and the local
  link MTU minus the same overhead. `path_tx_mtu_bytes` is the confirmed
  send frame size.
- A Probing path reports `path_state` 3 and is not selectable until its
  first probe search completes. If the 1200-byte base cannot be confirmed
  after 3 tries of 1 s, the path emits `MTUProbeFailed`, logs
  `OVPN-W5008`, stays unselectable, and retries every 30 s.
- Lost MTUProbes do not count toward ping loss or quality bands. After
  confirmation, one probe at the current send MTU is sent every 30 s.
  Three consecutive lost heartbeats while Pings succeed re-run the search
  in Revalidating. A local `EMSGSIZE`, a link MTU change, and
  `mtu.probe_interval` also re-probe.
- `path_mtu_state` is Unknown=0, Probing=1, Confirmed=2, Revalidating=3,
  Failed=4. A confirmed MTU change emits `MTUChanged` and logs
  `OVPN-N5007`.
- The required netns CI job runs Netns and MTU tests on IPv4 and IPv6.
  M16 checks discover a 1280-byte veth, detect a mid-run MTU drop within
  one heartbeat or re-probe or on the first too-big send, and require the
  IPv6 payload MTU to be 20 bytes smaller than IPv4 for the same link
  MTU. MTU vectors and `tools/check_mtu.py` are in CI.
- Manifest `protocol` is `v1.0.0-draft.21`. The spec protocol document
  and registry `protocol` fields match that value. Compatibility table
  content is unchanged. This change does not create a tag.

## v1.0.0-draft.20 — 2026-12-30

- Netns integration tests are required in each implementation's public
  CI, as a separate job that runs with `sudo`. A local run skips the
  harness when root, `ip`, or `tc` is missing. CI must provide those, so
  CI does not skip. The harness covers dual-stack, IPv4-only, and
  IPv6-only veth variants.
- Until the HTTP JSON API exists (octovpn milestone O2), process-level
  tests MAY assert on the `-metrics FILE` snapshot. Once an
  implementation has the API, those tests MUST use it.
- Netns delay uses `tc netem` 80 ms one way. `path_rtt_seconds` MUST be
  within `[0.060, 0.150]`. Loss band checks use 10% loss for
  `path_quality` DOWN and 3% loss for MAJOR_LOSS, each after the
  1000-ping window settles, and also assert `path_loss_ratio`. The 5%
  loss case is dropped because it straddles the MAJOR_LOSS/DOWN
  boundary. 100% loss on the client veth egress, then deletion of that
  qdisc, MUST move `path_state` from Down to Up.
- Manifest `protocol` is `v1.0.0-draft.20`. The spec protocol document
  and registry `protocol` fields match that value. Wire format, registry
  series, and conformance vectors are unchanged. Compatibility table
  content is unchanged. This change does not create a tag.

## v1.0.0-draft.19 — 2026-12-30

Changes after `v1.0.0-draft.18`.

- Path quality is separate from lifecycle `path_state`. Quality applies
  only while lifecycle is Up. Probing reports `path_state` 3. A path
  that is not Up reports quality DOWN.
- Classify loss from a sliding window of the last 1000 completed pings.
  Bands: UP `L <= 0.002`, MINOR_LOSS `0.002 < L < 0.007`, DEGRADED
  `0.007 <= L < 0.020`, MAJOR_LOSS `0.020 <= L < 0.050`, DOWN
  `L >= 0.050`. UP, MINOR_LOSS, and DEGRADED are usable. Transitions
  apply immediately. The EWMA is no longer used for classification.
- Ping rate is 10/s while usable, 20/s in MAJOR_LOSS, and 1 every 5 s
  in quality DOWN. A Ping is lost when its Pong misses the 3 s timeout.
  Lifecycle Down when every Ping sent in the last 3 s is lost and at
  least 3 Pings were sent in that span. At the quality DOWN rate, 3
  consecutive lost Pings take the path Down. In-flight Pings stay out
  of the loss window until they complete.
- When `adaptive` is true, rank usable paths by band, then SRTT, then
  path id. SRTT hysteresis applies within a band only. When `adaptive`
  is false, bands are reported but selection stays the draft.18 rule.
- Add `path_quality`, `path_quality_changes_total`, and `site_state`.
  `path_loss_ratio` is the window ratio. Log site-state transitions as
  `OVPN-W5006`. `sched_redundancy_changes_total` direction is `raise`
  or `lower`. Adaptive `m` stays deferred.
- Add path quality vectors and `tools/check_quality.py`, including
  lifecycle liveness cases for 10/s silence, an answered Pong, 20/s,
  the quality DOWN rate, the 3 s boundary, and fewer than 3 Pings.
- Manifest `protocol` is `v1.0.0-draft.19`. The spec protocol document
  and registry `protocol` fields match that value. Compatibility table
  content is unchanged: this release does not change the wire format.
  This change does not create a tag.

## v1.0.0-draft.18 — 2026-12-30

Changes after `v1.0.0-draft.17`.

- A sender uses one random nonzero Session and one Packet ID counter per
  remote site, shared by every path to that site and chosen at sender
  start. Every copy of an inner packet carries the same Session and
  Packet ID. Packet IDs are contiguous per (sender, remote site,
  Session).
- The receiver keeps one dedup window per configured remote site and
  tracks that peer's current Session. The window is not keyed by Hello
  Node ID.
- Add the `site` label to the five `dedup_*` counters and to
  `sched_wasted_copies_total`. Remove the unlabeled-until-M13 allowances
  for the `dedup_*` and `sched_*` site series.
  `sched_failovers_total` increments when the rank-0 selected path
  changes after the first selection.
- If a selected path cannot accept a copy because its write queue is
  full, the sender skips that copy, counts a drop, and still sends the
  remaining copies.
- Add dedup vectors under `testdata/dedup/` and `tools/check_dedup.py`.
- Manifest `protocol` is `v1.0.0-draft.18`. The spec protocol document
  and registry `protocol` fields match that value. Compatibility table
  content is unchanged: this release does not change the wire format.
  This change does not create a tag.

## v1.0.0-draft.17 — 2026-12-30

Changes after `v1.0.0-draft.16`.

- Relative faux `inject`, `capture`, and `expect` paths resolve against
  the directory that contains the config file. Absolute paths are used
  as written. The process working directory is never consulted. A
  missing `inject` file is a startup config error (`OVPN-E2001`).
- Rewrite `valid-fauxtun.json` and `valid-fauxtap.json` so those script
  paths are relative to the fixture directory. Add
  `tools/check_faux_paths.py` so CI fails when a valid fixture's
  relative inject or expect path does not resolve from that directory.
- Manifest `protocol` is `v1.0.0-draft.17`. The spec protocol document
  and registry `protocol` fields match that value. Compatibility table
  content is unchanged: this release does not change the wire format.
  This change does not create a tag.

## v1.0.0-draft.16 — 2026-12-30

Changes after `v1.0.0-draft.15`.

- Close OQ-40. On a loopback replay, faux capture `t_us` is the inject
  script offset of the frame that produced the write. A live capture
  uses microseconds since the device started.
- Clarify other fauxtun inject and capture rules: equal consecutive
  `t_us` values are allowed, `hex` is lowercase, an accepted inject
  frame is delivered as a device read, an invalid inject frame is not
  captured, `ordered` match compares `t_us` and `hex`, `set` match
  ignores `t_us`, and fauxtun `invalid_total` reason names are listed.
- Add faux vectors for nonzero loopback inject offsets and equal
  `t_us`, and check lowercase hex plus loopback capture offsets in
  `tools/check_faux.py`.
- Manifest `protocol` is `v1.0.0-draft.16`. The spec protocol document
  and registry `protocol` fields match that value. Compatibility table
  content is unchanged: this release does not change the wire format.
  This change does not create a tag.

## v1.0.0-draft.15 — 2026-12-30

Changes after `v1.0.0-draft.14`.

- Specify M12 scheduler selection. `scheduler.redundancy` stays the
  enum `n` | `n+1` | `n+m`, with `m` ≥ 2 when `n+m` and default `n`.
  Implementations map it to `m_extra`: `n` = 0, `n+1` = 1, `n+m` = `m`,
  and select `1+m_extra` paths.
- Rank eligible paths by SRTT only. Eligible means `path_state` Up;
  Probing counts as Up. Unsampled paths rank after sampled paths. Ties
  use the lower path id. The first selection and vacancies fill
  immediately. A sampled challenger replaces a sampled incumbent only
  when faster by `max(10% of incumbent SRTT, 2 ms)` for 3 consecutive
  samples; a difference equal to the margin counts. A sampled path
  replaces an unsampled incumbent immediately. Shortfall selects every
  eligible path and increments `sched_shortfall_total`. Re-rank on every
  RTT sample, with no ticker. The reserved `rank_hysteresis` default is
  this margin, replacing the earlier 5 ms gap.
- Register `sched_reselect_total` and `sched_selected_paths` with the
  same `site` label as `sched_shortfall_total`. Implementations MAY emit
  them unlabeled until site wiring exists.
- Add scheduler selection vectors under `testdata/sched/` and
  `tools/check_sched.py`.
- Manifest `protocol` is `v1.0.0-draft.15`. The spec protocol document
  and registry `protocol` fields match that value. Compatibility table
  content is unchanged: this release does not change the wire format.
  This change does not create a tag.

## v1.0.0-draft.14 — 2026-12-30

Changes after `v1.0.0-draft.13`.

- Add informative `docs/OPERATIONS.md`. Both implementations SHOULD
  follow it so systemd units and the netns harness can drive either
  daemon the same way. It covers `run` flags and the `-metrics`
  snapshot, signals, systemd notify and journal logging, exit codes,
  the Linux capability preflight, and the `state_dir` / `OVPN-E2012`
  startup rule.
- Manifest `protocol` is `v1.0.0-draft.14`. The spec protocol document
  and registry `protocol` fields match that value. Compatibility table
  content is unchanged. This change does not create a tag.

## v1.0.0-draft.13 — 2026-12-30


Changes after `v1.0.0-draft.12`.

- Copy the canonical web branding masters into `art/`: `README.md`,
  `octovpn-favicon.png`, `octovpn-logo.png`, and
  `octovpn-logo-wordmark.png`. Record each SHA-256 in
  `art/manifest.json`.
- The HTML statistics web pages use those assets for the favicon, header
  logo, and wordmark. The JSON API MUST NOT serve, embed, or reference
  them. Implementations serve them from the web listener only. octovpn
  and octorsvpn display the same branding. See `docs/WEB.md`.
- Implementations MAY ship size-optimized derivatives generated from
  the masters. This change does not add derived files.
- Add `tools/check_art.py` so CI fails when a manifest hash does not
  match the file.
- Manifest `protocol` is `v1.0.0-draft.13`. The spec protocol document
  and registry `protocol` fields match that value. Compatibility table
  content is unchanged. This change does not create a tag.

## v1.0.0-draft.12 — 2026-12-30


Changes after `v1.0.0-draft.11`.

- Add unlabeled counter `dedup_invalid_total` for packets with Packet ID
  0 dropped as invalid. The other dedup counters
  `dedup_accepted_total`, `dedup_duplicates_total`,
  `dedup_too_old_total`, and `dedup_session_resets_total` were already
  present and remain unlabeled until M13.
- `OVPN-E2012` is a startup check that resolves the effective
  `state_dir` from privilege and systemd context. It is not a load or
  schema validation error. Valid fixtures MAY omit `state_dir`.
- Manifest `protocol` is `v1.0.0-draft.12`. The spec protocol document
  and registry `protocol` fields match that value. New registry labels
  are `v1.0.0-draft.12`. Compatibility table content is unchanged. This
  change does not create a tag.

## v1.0.0-draft.11 — 2026-12-30

Changes after `v1.0.0-draft.10`.

- Specify unprivileged in-process `fauxtun` and `fauxtap` devices.
  Endpoint `device` MAY be an object with `type` `fauxtun` or
  `fauxtap`, inject and capture scripts, optional expect matching, and
  `mtu`. `fauxtap` MAY set `mac`.
- Invalid injected frames are counted and dropped (`OVPN-W9004`,
  `OVPN-W9005`). A decreasing inject `t_us` is a config error
  (`OVPN-E2013`).
- Add faux metrics and conformance scripts under `vectors/faux/`.
- Fill the `path_state` mapping confirmed from octovpn: Down=0,
  Connecting=1, Hello=2, Up=3, Closing=4. This is a pre-`v1.0.0`
  description correction.
- Record informative octovpn liveness notes: fixed 3 s Pong timeout
  default, loss EWMA weight 1/8, in-flight ping cap default 32 and
  minimum 3, ping sequence starts at 1 and wraps as `u32` without
  skipping 0, and late or unknown Pongs are dropped silently.
- On local graceful shutdown, send Close with catalog code 0 on every
  path that is Up or in Hello or Connecting, best-effort and once per
  path. Code 0 means graceful close, no error. The receiver treats that
  Close as an immediate path Down, including during the handshake, and
  the scheduler fails over at once. A lost Close leaves the Pong
  timeout as the fallback. A nonzero Close code keeps the existing
  semantics. Close OQ-41. Add the `close-code-0` and
  `close-during-hello` vectors.
- Manifest `protocol` is `v1.0.0-draft.11`. The spec protocol document
  and registry `protocol` fields match that value. New registry labels
  are `v1.0.0-draft.11`. Compatibility table content is unchanged. This
  change does not create a tag.

## v1.0.0-draft.10 — 2026-12-30

Changes after `v1.0.0-draft.9`.

- A HelloAck that arrives before the peer Hello is held for the whole
  current handshake attempt. Hello retries do not discard it, because
  the Hello nonce is fixed for the attempt. It is processed when the
  peer Hello arrives, and discarded when the Hello retry budget is
  exhausted (`OVPN-E7004`) or the path reconnects.
- Deny-list and implementation-row checks apply to both ends'
  `(implementation id, software version)` pairs, peer first, then local.
  A full tie-break needs no new catalog code: the rejecting end's own
  code stands.
- Add top-level config key `state_dir`. It holds `node.id` (16 raw
  bytes, mode 0600, written atomically). Default `/var/lib/octovpn` at
  system level. A non-root process outside systemd MUST set `state_dir`
  (`OVPN-E2012`). `api.tls.state_dir` defaults to the top-level
  `state_dir` when unset.
- `octovpncfg init` and `octorsvpncfg init` accept `--site-id`. If
  omitted, init generates a random non-zero u32 and writes it into the
  config.
- The 4096-ID dedup window per origin Session is normative, including
  New, Duplicate, TooOld, SessionReset, and Packet ID 0 invalid. Close
  OQ-22. Add the `data-packet-id-zero` vector.
- Manifest `protocol` is `v1.0.0-draft.10`. The spec protocol document
  and registry `protocol` fields match that value. New vector and
  catalog labels are `v1.0.0-draft.10`. Compatibility table content is
  unchanged. This change does not create a tag.

## v1.0.0-draft.9 — 2026-12-29

Changes after `v1.0.0-draft.8`.

- Add required top-level config key `site_id` (u32 1..4294967295, 0
  reserved). The handshake sends this value in Hello offset 12 and
  HelloAck offset 20. Every `sites[].id` MUST differ from `site_id`
  (`OVPN-E2011`). `sites[].id` values stay unique.
- A HelloAck received before the peer Hello on that path MUST NOT be
  dropped. The receiver holds at most one, a later one replaces it, and
  processes it when the peer Hello arrives within the Hello timeout.
- Data Packet ID is assigned from a per-Session counter starting at 1,
  for every endpoint type, and is never reused within a Session. Dedup
  still keys on Session plus Packet ID. OQ-22 stays open.
- Manifest `protocol` is `v1.0.0-draft.9`. The spec protocol document
  and registry `protocol` fields match that value. New catalog label is
  `v1.0.0-draft.9`. Compatibility table content is unchanged. This
  change does not create a tag.

## v1.0.0-draft.8 — 2026-12-29

Changes after `v1.0.0-draft.7`.

- Close handshake open questions OQ-2, OQ-3, OQ-5, OQ-6, OQ-7, OQ-8,
  OQ-14, OQ-19, OQ-21, OQ-29, OQ-30, OQ-32, OQ-33, OQ-34, OQ-35, OQ-36,
  OQ-37, and OQ-38.
- Hello offset 12 and HelloAck offset 20 carry the site id as a `u32`.
  Site id 0 is malformed (`OVPN-W3001`). A peer site id equal to the
  local site id is rejected with `OVPN-E7008` site-id-loop. Existing
  Hello and HelloAck vectors now carry site id 1.
- Node ID is 16 random bytes, persisted in the state directory, and
  stable across restarts. All-zero is invalid.
- Software version is sent without build metadata. A receiver that sees
  `+` rejects the frame as malformed (`OVPN-W3001`).
- Header Version disagreeing with Hello or HelloAck payload Wire version
  is malformed (`OVPN-W3001`).
- Add top-level config object `compat` with `deny` rows of
  `implementation` and `software_version`. Local deny rows add to the
  table and cannot remove table entries.
- Schema `packet_size` minimum is 40 for `ipv4` and 60 for `ipv6` or
  `both`.
- Correct `OVPN-E2009` description to say a non-tun endpoint MUST NOT
  set `route_table`.
- HelloAck and Close carry the four-digit catalog number. New codes MUST
  use a four-digit number unused by any other catalog code. Codes
  published through `v1.0.0-draft.7` that already share a number keep
  those numbers, because a code is never renumbered.
- Manifest `protocol` is `v1.0.0-draft.8`. The spec protocol document
  and registry `protocol` fields match that value. New and changed
  vector and catalog labels are `v1.0.0-draft.8`. Compatibility table
  content is unchanged. This change does not create a tag.

## v1.0.0-draft.7 — 2026-12-29

Changes after `v1.0.0-draft.6`.

- Specify loop and generator interop so both implementations can measure
  each other. A loop endpoint swaps inner IP source and destination
  addresses, recomputes the IPv4 header checksum, and leaves every other
  byte unchanged, including generator payloads. A generator writes a
  20-byte `OVG1` header immediately after the inner IP header: magic,
  `u64` sequence starting at 1, and `u64` send timestamp in sender
  monotonic microseconds, then zero padding to `packet_size`. See
  `docs/ENDPOINTS.md`.
- Add generator config keys `packet_size` (default 128), `rate_pps`
  (default 100, minimum 1), `family` (`ipv4`, `ipv6`, or `both`; default
  `both`), and `count` (default 0, unlimited). Those keys are rejected on
  non-generator endpoints. Add catalog code `OVPN-E2010` invalid
  generator config.
- Add inner packet vectors `generator-ipv4`, `generator-ipv6`,
  `loop-bounce-ipv4`, and `loop-bounce-ipv6`.
- Schema `$defs.endpoint.properties.route_table` now says `route_table`
  is allowed only on `tun` endpoints.
- Closed OQ-12 text names Hello payload Flags and HelloAck Flags bits
  3–7 with labels `hello_flags` and `helloack_flags`, matching section
  2.7.
- A nonzero Auth / ext value with no negotiated scheme is dropped and
  counted as `OVPN-W3005` unsupported auth/ext scheme. Add the
  `auth-ext-nonzero` vector.
- Reserved types 7 and 8 are treated as unknown types (`OVPN-W3002`)
  until defined. Add `reserved-type-7` and `reserved-type-8`.
- Keep unprefixed metric names. Append `wire_decode_errors_total{reason}`
  and deprecate `octovpn_wire_decode_errors_total` in
  `v1.0.0-draft.7`. `wire_reserved_nonzero_total` is unchanged. Add
  `wire_unknown_type_total{type}`.
- On HelloAck accept, Agreed features MAY be 0. That value is valid and
  means no optional features were agreed.
- Manifest `protocol` is `v1.0.0-draft.7`. The spec protocol document
  and registry `protocol` fields match that value. New vector, metric,
  and catalog labels are `v1.0.0-draft.7`. Existing labels stay
  unchanged. Compatibility table content is unchanged, so
  `current.recorded_in` stays `v1.0.0-draft.1`. This change does not
  create a tag.

## v1.0.0-draft.6 — 2026-12-29

Changes after `v1.0.0-draft.5`.

- Align CONFIG.md `route_table` wording with the schema, enforce the
  schema `route_table` name pattern in the config checker, add an
  invalid fixture for a bad `route_table` name, and list
  `v1.0.0-draft.2` through `v1.0.0-draft.4` in the VERSIONING.md
  release history.
- Close wire-codec open questions OQ-1, OQ-4, OQ-11, OQ-12, OQ-13,
  OQ-15, OQ-25, OQ-26, OQ-27, and OQ-31 as normative rules. Handshake
  open questions stay open.
- The fragment extension is a TLV, type 1, critical flag set, 8-byte
  value. A Fragment frame has Header length at least 44. The raw 8-byte
  block alternative is removed. Add the `fragment-valid` vector.
- TLV Length is the unpadded value length.
- If Flags bit 0 disagrees with Header length, the receiver MUST reject
  the frame as malformed (`OVPN-W3001`). Add vectors for bit set with
  Header length 32 and bit clear with Header length greater than 32.
- A nonzero reserved header Flag bit (3–15) MUST be ignored and SHOULD
  be counted. Nonzero reserved payload bytes MUST be ignored and SHOULD
  be counted. Add `wire_reserved_nonzero_total{field}`.
- Control frames MUST carry Packet ID 0, and a receiver MUST ignore
  Packet ID on control frames. On control frames that start an exchange
  or stand alone, Timestamp is the sender's monotonic send time in
  microseconds. On Pong, MTUProbeAck, and LoopReply, Timestamp MUST echo
  the request Timestamp unchanged.
- A frame with Session 0 MUST be rejected as malformed (`OVPN-W3001`).
  Add the `session-zero` vector.
- The TCP length prefix counts only the frame bytes, so a frame is at
  most 65535 bytes. A sender MUST NOT emit a larger frame.
- Flags bit 2 MUST be set on every copy when an inner packet is sent on
  more than one path, and clear when it is sent on exactly one. The
  receiver MUST NOT use bit 2 for dedup or delivery. Bit 2 is valid only
  on Data and Fragment frames.
- Manifest `protocol` is `v1.0.0-draft.6`. The spec protocol document
  and registry `protocol` fields match that value. New vector and metric
  labels are `v1.0.0-draft.6`. Existing vector and registry
  `introduced_in` labels stay unchanged. Compatibility table content is
  unchanged, so `current.recorded_in` stays `v1.0.0-draft.1`.
- Expand wire conformance vectors for Data, redundant-copy Data, Close,
  MTUProbe, MTUProbeAck, Pong, TLV skip and critical reject, TLV padding,
  nonzero reserved payload, Hello and HelloAck draft length bounds,
  LoopProbe, and LoopReply. Hello and HelloAck bound vectors follow the
  OQ-5 proposals and will move if OQ-5 changes. MTUProbe vectors encode
  the payload table while OQ-28 stays open. LoopProbe and LoopReply
  vectors record the layout while OQ-20 stays open.
- Hello payload Flags and HelloAck Flags bits 3–7 are reserved payload
  fields. The sender MUST zero them. The receiver MUST ignore nonzero
  values, accept the frame, and SHOULD count them as `hello_flags` or
  `helloack_flags`.

## v1.0.0-draft.5 — 2026-12-29

Changes after `v1.0.0-draft.4`.

- Add config load, validate, and reload metrics:
  `config_loads_total{result}`, `config_validation_errors_total{code}`,
  `config_reloads_total{result}`, `config_reload_restart_required_total`,
  and `config_last_reload_success_timestamp_seconds`. `result` is `ok` or
  `error`. `code` is the catalog code for the validation error.
- Document those metrics in `docs/CONFIG.md` where loading and `SIGHUP`
  reload are described. A `SIGHUP` load counts in `config_loads_total`.
  Changes to paths, sites, or endpoints still need a restart and
  increment `config_reload_restart_required_total`.
- Site `id` is required. It is an unsigned 32-bit integer, `0` is
  reserved and invalid, and values MUST be unique across all sites. The
  id is for connection management and loop detection. Carrying it on the
  wire is not part of this release; the wire spec records that the
  handshake will carry the site id for loop detection.
- Adaptive scheduler defaults are normative: `demote_loss_ratio` 0.05,
  `recover_loss_ratio` 0.02 (MUST be less than `demote_loss_ratio`),
  `adapt_hold` 30s, `rank_hysteresis` 5ms, and `target_loss_ratio` 0.01.
  Those config keys are reserved and MUST be rejected in this Draft.
- Path `role` is required and is `server` or `client`. A server binds
  `listen` and accepts only. A client dials `remote` only. A server
  without `listen`, or a client without `remote`, is a validation error.
- A TUN installs an IP route for each site `prefixes` entry into
  `route_table` (Linux table name or number, default `main`). A TAP adds
  no IP routes and uses a MAC route table. TAP MAC keys are deferred to
  M22.
- Add catalog codes `OVPN-E2006` invalid site id, `OVPN-E2007` reserved
  config key, `OVPN-E2008` invalid path role, and `OVPN-E2009` invalid
  route table. Invalid config fixtures list the catalog code they MUST
  produce.
- Manifest `protocol` is `v1.0.0-draft.5`. The spec protocol document
  and registry `protocol` fields match that value. New metric and
  catalog `introduced_in` labels are `v1.0.0-draft.5`. Existing vector
  and registry `introduced_in` labels stay `v1.0.0-draft.1`.
  Compatibility table content is unchanged, so `current.recorded_in`
  stays `v1.0.0-draft.1`.

## v1.0.0-draft.4 — 2026-12-29

Changes after `v1.0.0-draft.3`.

- Keep the rule that an existing catalog `severity` does not change, and
  add the pre-`v1.0.0` exception: a severity MAY be corrected to match a
  normative `docs/LOGGING.md` requirement, and that correction MUST be
  noted in `CHANGES.md`. After `v1.0.0` the rule is absolute.
- Move the `v1.0.0-draft.3` notes out of Unreleased into their own
  section. `v1.0.0-draft.2` notes were already in their tag section.
  Document that the release step moves Unreleased into a tag section
  before tagging.
- Define compatibility `current.recorded_in` as the tag where the current
  table content last changed. That content has not changed since
  `v1.0.0-draft.1`, so the recorded value stays `v1.0.0-draft.1`.
- Allow an empty `CHANGES.md` Unreleased section immediately after a
  release move, and still require Unreleased notes when a pull request
  changes `spec/`, `registry/`, `testdata/`, `schema/`, or `docs/`.
- Default `api.listeners` is dual-stack HTTP on `127.0.0.1:9100` and
  `[::1]:9100`. An empty `api.allow` list means loopback only
  (`127.0.0.0/8` and `::1`).
- Name uniqueness: site names are globally unique; path names and
  endpoint names are unique within a site; top-level endpoints are unique
  among themselves; the same path name MAY appear on two different sites.
- A `tun` or `tap` endpoint with `precreated: true` and no `device`, or
  with an empty `device`, is invalid. The schema and the semantic checks
  both reject it.
- A per-site `scheduler` block replaces the global `scheduler` block as a
  whole. There is no field-level merge.
- Scheduler `m` is allowed only with redundancy `n+m`, where it is
  required and MUST be at least 2. `n` implies `m` 0. `n+1` implies
  `m` 1. Supplying `m` with `n` or `n+1` is an error.
- `api.history` MAY set exactly one of `window` or `max_bytes`. If
  neither is set, the default is `window` of `1h`.
- `fallback: tcp` on a path whose underlay is already `tcp` is rejected.
- `SIGHUP` reloads log settings, the API TLS certificate and key, and the
  API allowlist. Changes to paths, sites, or endpoints need a restart for
  now. The project is Linux-only, so there is no non-Unix reload signal.
- Node ID, Path ID, proxy, generator, and auth/crypto keys are not added
  in this Draft. Each is added in the milestone that needs it: generator
  M6, proxy M22, auth/crypto X track, and Node ID or Path ID in the
  milestone that needs that identifier.
- Config examples covering these decisions live under `schema/examples/`.
  CI checks them against the schema and the CONFIG.md semantic checks.
- Closed CONFIG.md questions: default `api.listeners`, name uniqueness
  scope, pre-created TUN/TAP without a device, global versus per-site
  scheduler, and the non-Unix certificate reload signal. Deferred Node
  ID, Path ID, proxy, generator, and auth/crypto keys to the milestones
  named above.
- Manifest `protocol` is `v1.0.0-draft.4`. The spec protocol document
  and registry `protocol` fields match that value. Existing vector and
  registry `introduced_in` labels stay `v1.0.0-draft.1`. Compatibility
  table content is unchanged, so `current.recorded_in` stays
  `v1.0.0-draft.1`.

## v1.0.0-draft.3 — 2026-12-29

Changes after `v1.0.0-draft.2`.

- Set `OVPN-E1003` (`panic-recovered`) catalog severity to `crit`.
  `docs/LOGGING.md` requires recovered panics at `CRIT`. The catalog
  vocabulary value for that level is `crit`. No other catalog entry
  disagreed with a level required by `docs/LOGGING.md`.
- Document catalog severity `crit` and its mapping to syslog `CRIT`.
  The API error schema accepts `crit` so a catalog severity can appear
  in an error envelope.
- Relabel every existing registry `introduced_in` from a bare
  pre-release (`v1.0.0-draft`, and the planned `v1.1.0-draft` through
  `v1.5.0-draft` feature-bit labels) to `v1.0.0-draft.1`, the tag where
  those entries first appeared.
- Generalize the `docs/VERSIONING.md` release-label rule so it covers
  registry labels as well as vector labels. A label MUST be valid
  SemVer, MUST NOT be greater than the manifest `protocol`, MUST be an
  existing tag or the manifest `protocol`, and MUST NOT be a bare
  pre-release such as `v1.0.0-draft`.
- CI applies that label check to vector `protocol` fields and to
  registry release-label fields (`introduced_in`, `deprecated_in` when
  set, registry `protocol`, and compatibility `current.recorded_in`).
- Manifest `protocol` is `v1.0.0-draft.3`. The spec protocol document
  and registry `protocol` fields match that value.
- Add `planned_for` to every `registry/feature-bits.json` entry.
  `introduced_in` stays `v1.0.0-draft.1`. `planned_for` is the plain
  release that activates the bit: fragmentation `v1.1.0`,
  loop-endpoints `v1.2.0`, route-adv `v1.3.0`, auth-plugin `v1.4.0`,
  crypto-plugin `v1.5.0`. A bit active in `v1.0` would use `v1.0.0`.
- Add `schema/registry/feature-bits.schema.json` with `planned_for`,
  and document in `docs/VERSIONING.md` that `introduced_in` is the tag
  where the registry row first appeared while `planned_for` is the
  release that activates the feature and MAY exceed the manifest
  `protocol`.
- CI validates `planned_for` as plain SemVer with no pre-release. The
  field is exempt from the `<=` manifest rule and MUST be `>=` the
  `major.minor.patch` of `introduced_in`. Schema examples and checker
  self-tests reject a missing field, a non-SemVer value, a pre-release,
  and a `planned_for` older than `introduced_in`.

## v1.0.0-draft.2 — 2026-12-29

Changes after `v1.0.0-draft.1`.

- Relabel every existing conformance vector `protocol` from
  `v1.0.0-draft` to `v1.0.0-draft.1`, the tag where those vectors first
  appeared.
- Define vector label ordering. A vector's `protocol` label is the exact
  release tag where the vector was introduced or last changed its
  expected bytes. Labels and claimed releases compare by SemVer 2.0.0
  precedence, ignoring a leading `v`
  (`v1.0.0-draft.1` < `v1.0.0-draft.2` < `v1.0.0` < `v1.0.1`). An
  implementation claiming release `R` runs every vector with label
  `<= R`. A label MUST be an existing tag or the manifest's own
  `protocol` value. Bare pre-releases such as `v1.0.0-draft` are not
  valid labels.
- CI rejects a vector label that is not valid SemVer, that is greater
  than the manifest `protocol`, or that uses a bare pre-release without
  a numeric part.
- Manifest `protocol` is `v1.0.0-draft.2`. The spec protocol document
  and registry `protocol` fields match that value.

## v1.0.0-draft.1 — 2026-12-29

First protocol pre-release. `v1.0.0-draft.1` is a pinnable snapshot of the
Draft spec for wire version 1. It carries no stability guarantee and
precedes `v1.0.0`. Hello still carries protocol release `1.0.0`.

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
- Shared configuration JSON Schema (draft 2020-12) at
  `schema/config.schema.json`, with valid and invalid examples and
  `docs/CONFIG.md`. Both implementations MUST accept the same config.
- HTTP metrics API response schemas under `schema/api/` and `docs/API.md`
  so one web UI can work against either implementation.
- Append-only `registry/metrics.json` covering the metrics named in the
  design plan, including buffer/pool, in-flight, dedup, scheduler, MTU
  floor, fragmentation, handshake, preflight, log counts, and
  `api_cert_generated_total`.
- Append-only `registry/messages.json` operational catalog. Wire codes in
  `registry/error-codes.json` stay stable; `docs/LOGGING.md` documents the
  mapping.
- `docs/LOGGING.md` syslog levels and required record fields.
- `docs/TESTING.md` dual-stack rule, netns/veth + tc netem harness,
  metrics-driven assertions, conformance vectors, and the future Go to
  Rust interop matrix.
- CI validates schemas, checks examples (valid pass, invalid fail), keeps
  the new registries append-only, and keeps JSON pretty-printed.
- Open questions for config structure, API paths, metric label sets, and
  catalog `u16` encoding are listed in the new docs rather than invented.
- Compatibility table snapshot recorded in `v1.0.0-draft.1`. Protocol
  release `v1.0.0` remains listed with status `draft`.
- Versioning docs describe `-draft.N` pre-release tags as pinnable Draft
  snapshots that precede `v1.0.0`.

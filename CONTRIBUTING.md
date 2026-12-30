# Contributing

This repository is the language-neutral wire protocol and the shared
cross-implementation contract for octovpn and octorsvpn. Wire, config,
API, metrics, and message-catalog changes are interoperability changes.

## Required contents of a wire-change PR

Any change that affects the on-wire format, a registry assignment, a
normative timer or default, a state machine, the compatibility table, or a
conformance expectation **MUST** update all of the following **in the same
pull request**:

1. The specification: [`spec/octovpn-wire-v1.md`](spec/octovpn-wire-v1.md)
   (or a new `spec/octovpn-wire-vN.md` when the wire version number changes).
2. The registries under [`registry/`](registry/). Registries are append-only:
   a code, name, and meaning, once published, never change and are never
   reused.
3. The compatibility table: [`registry/compatibility.json`](registry/compatibility.json)
   and the human-readable view [`docs/COMPATIBILITY.md`](docs/COMPATIBILITY.md).
4. The conformance vectors under [`testdata/wire/`](testdata/wire/), including
   [`testdata/wire/manifest.json`](testdata/wire/manifest.json). Vectors MUST
   agree with the spec byte tables.
5. The Unreleased section of [`CHANGES.md`](CHANGES.md).
6. The protocol version bump described in
   [`docs/VERSIONING.md`](docs/VERSIONING.md):
   - **MAJOR** for a wire-incompatible change (new on-wire version number).
   - **MINOR** for a backward-compatible addition negotiated by feature bits.
   - **PATCH** for editorial clarification with no wire change.

A pull request that edits the spec without the matching registries, vectors,
compatibility table, and `CHANGES.md` Unreleased notes is incomplete.

A pull request that touches `spec/`, `registry/`, `testdata/`, `schema/`,
or `docs/` **MUST** update the Unreleased section of `CHANGES.md`. CI
enforces that rule.

## Shared configuration, API, metrics, and messages

Changes to the shared configuration schema, API response schemas, metric
registry, or message catalog **MUST** update the matching documentation
in the same pull request:

1. [`schema/config.schema.json`](schema/config.schema.json) and
   [`docs/CONFIG.md`](docs/CONFIG.md), plus examples under
   [`schema/examples/`](schema/examples/). Both implementations MUST
   accept the same config.
2. [`schema/api/`](schema/api/) and [`docs/API.md`](docs/API.md).
3. [`registry/metrics.json`](registry/metrics.json). Metric names, types,
   units, labels, and descriptions are append-only.
4. [`registry/messages.json`](registry/messages.json) and
   [`docs/LOGGING.md`](docs/LOGGING.md). Keep
   [`registry/error-codes.json`](registry/error-codes.json) stable. Every
   wire code MUST also appear in `messages.json` with the same code and
   name.
5. [`docs/TESTING.md`](docs/TESTING.md) when a change alters
   cross-implementation test requirements.

Mark undecided items as TODO or open questions. Do not invent settled
behavior.

## Documentation and tags

Documentation **MUST** be updated with every tag update. Each tagged
release is recorded in the root [`CHANGES.md`](CHANGES.md), which
accumulates over time: newest tag first, one section per tag, and an
`Unreleased` section at the top. Each note belongs in the release whose
tag first contained it. The release step **MUST** move `Unreleased` into
that tag section before the tag is created. Immediately after that move,
`Unreleased` MAY be empty until the next change.

## Release checklist

Before creating a protocol tag:

1. Update the documentation that the release changes (spec, README,
   VERSIONING, COMPATIBILITY, CONTRIBUTING, and any other affected docs).
2. Update the compatibility table (`registry/compatibility.json` and
   `docs/COMPATIBILITY.md`).
3. Update registries as needed.
4. Update vectors as needed.
5. Move the `Unreleased` notes in `CHANGES.md` into a new section for the
   tag, and leave a fresh empty `Unreleased` section at the top. Do this
   before creating the tag. The new section heading is the tag name and
   the release date, for example `## v1.0.0-draft.3 — 2026-12-29`.
6. Create the annotated tag `vMAJOR.MINOR.PATCH`, or
   `vMAJOR.MINOR.PATCH-draft.N` for a Draft pre-release.

**Every protocol release MUST update the compatibility table.** Append a
new `history` snapshot, set `current` to that snapshot, and update
`docs/COMPATIBILITY.md`. Do not rewrite a published snapshot.

Editorial fixes that do not change the wire (typos, clarifications that do
not alter a MUST/SHOULD, formatting) still update `CHANGES.md` and bump
PATCH when they land on a tagged release line. A PATCH release still
appends a compatibility snapshot whose `recorded_in` is the new PATCH.
Documentation MUST still be updated with that tag.

## Registries

- Add new entries at the end of the `entries` array.
- Do not renumber, rename, or rewrite the `description` of an existing entry.
- Do not delete an entry. Deprecate it by adding `deprecated_in` (protocol
  release tag) and leaving the original fields intact.
- `introduced_in`, `deprecated_in` when set, and other registry release
  labels MUST be the exact protocol tag, valid SemVer, and not greater
  than the manifest `protocol`. Bare pre-releases such as `v1.0.0-draft`
  are not valid. See
  [`docs/VERSIONING.md`](docs/VERSIONING.md#conformance-vector-labels).
- `registry/feature-bits.json` entries MUST include `planned_for`, the
  plain release that activates the bit. `planned_for` MUST be SemVer
  with no pre-release and MUST be greater than or equal to the
  `major.minor.patch` of `introduced_in`. It MAY exceed the manifest
  `protocol`. See
  [`schema/registry/feature-bits.schema.json`](schema/registry/feature-bits.schema.json).
- For `registry/compatibility.json`, append to `history` and replace
  `current` with a copy of the new last history entry. Never edit or delete
  an earlier history entry.
- JSON files MUST be pretty-printed with a 2-space indent and a trailing
  newline.
- `registry/metrics.json` is keyed by metric `name`. Do not change
  `type`, `unit`, `labels`, or `description` of an existing metric.
- `registry/messages.json` is keyed by catalog `code`. Do not change
  `name`, `severity`, `subsystem`, `message`, `context`, or
  `description` of an existing code. Before `v1.0.0` is tagged, a
  `severity` MAY be corrected to match a normative requirement in
  [`docs/LOGGING.md`](docs/LOGGING.md). That correction MUST be noted
  in [`CHANGES.md`](CHANGES.md). After `v1.0.0` is tagged, this rule is
  absolute: the `severity` of an existing code MUST NOT change.

## Vectors

Each vector in the manifest has a `name`, either `hex` or `file`, and either
an `expect.decode` object or an `expect.reject` object with an `error_code`.
See [`testdata/wire/README.md`](testdata/wire/README.md).

When you add a frame type, add at least one valid vector for it. When you
tighten a receiver rule, add a rejection vector. Handshake changes MUST
include Hello and HelloAck accept and reject vectors.

## Spec format

The decided spec format is Markdown with byte tables, plus a JSON manifest
and hex vectors. This repository does not use Kaitai Struct or another
parser generator as the source of truth.

## Local checks

```bash
python3 -m pip install 'jsonschema>=4.18'
python3 tools/check_json.py
python3 tools/check_schemas.py
python3 tools/check_registries.py --base origin/main
python3 tools/check_vectors.py
python3 tools/check_inner.py
python3 tools/check_faux.py
python3 tools/check_changes.py --base origin/main
```

CI runs the same checks. Markdown relative-link checking is optional and is
included in CI as a non-blocking extra.

## License of contributions

By contributing you agree that your contribution is licensed under
GPL-2.0-only, the same license as this repository.

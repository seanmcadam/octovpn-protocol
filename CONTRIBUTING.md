# Contributing

This repository is the language-neutral wire protocol for octovpn and
octorsvpn. Wire changes are interoperability changes.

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

A pull request that touches `spec/`, `registry/`, or `testdata/` **MUST**
update the Unreleased section of `CHANGES.md`. CI enforces that rule.

## Documentation and tags

Documentation **MUST** be updated with every tag update. Each tagged
release is recorded in the root [`CHANGES.md`](CHANGES.md), which
accumulates over time: newest tag first, one section per tag, and an
`Unreleased` section at the top.

## Release checklist

Before creating a protocol tag:

1. Update the documentation that the release changes (spec, README,
   VERSIONING, COMPATIBILITY, CONTRIBUTING, and any other affected docs).
2. Update the compatibility table (`registry/compatibility.json` and
   `docs/COMPATIBILITY.md`).
3. Update registries as needed.
4. Update vectors as needed.
5. Move the `Unreleased` notes in `CHANGES.md` into a new section for the
   tag, and leave a fresh empty-of-this-release `Unreleased` section at
   the top.
6. Create the annotated tag `vMAJOR.MINOR.PATCH`.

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
  version) and leaving the original fields intact.
- For `registry/compatibility.json`, append to `history` and replace
  `current` with a copy of the new last history entry. Never edit or delete
  an earlier history entry.
- JSON files MUST be pretty-printed with a 2-space indent and a trailing
  newline.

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
python3 tools/check_json.py
python3 tools/check_registries.py --base origin/main
python3 tools/check_vectors.py
python3 tools/check_changes.py --base origin/main
```

CI runs the same checks. Markdown relative-link checking is optional and is
included in CI as a non-blocking extra.

## License of contributions

By contributing you agree that your contribution is licensed under
GPL-2.0-only, the same license as this repository.

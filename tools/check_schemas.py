#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate JSON Schemas and check config and API examples against them."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schema"
CONFIG_SCHEMA = SCHEMA_DIR / "config.schema.json"
CONFIG_EXAMPLES = SCHEMA_DIR / "examples"
API_DIR = SCHEMA_DIR / "api"
API_EXAMPLES = API_DIR / "examples"
FEATURE_BITS_SCHEMA = SCHEMA_DIR / "registry" / "feature-bits.schema.json"
FEATURE_BITS_EXAMPLES = SCHEMA_DIR / "registry" / "examples"
FEATURE_BITS_REGISTRY = ROOT / "registry" / "feature-bits.json"

API_EXAMPLE_SCHEMAS = {
    "valid-summary.json": "summary.schema.json",
    "invalid-summary-missing-loss.json": "summary.schema.json",
    "valid-interface.json": "interface.schema.json",
    "valid-site.json": "site.schema.json",
    "valid-path.json": "path.schema.json",
    "valid-history.json": "history.schema.json",
    "valid-metrics.json": "metrics.schema.json",
    "valid-error.json": "error.schema.json",
    "invalid-error-missing-code.json": "error.schema.json",
}


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def require_jsonschema():
    try:
        from jsonschema import Draft202012Validator
        from jsonschema.exceptions import SchemaError
    except ImportError as exc:
        raise SystemExit(
            "jsonschema is required: python3 -m pip install 'jsonschema>=4.18'"
        ) from exc
    return Draft202012Validator, SchemaError


def check_schema(path: Path, validator_cls, schema_error) -> list[str]:
    rel = path.relative_to(ROOT)
    try:
        schema = load_json(path)
    except json.JSONDecodeError as exc:
        return [f"{rel}: invalid JSON: {exc}"]
    if not isinstance(schema, dict):
        return [f"{rel}: schema root must be an object"]
    if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        return [f"{rel}: $schema must be JSON Schema draft 2020-12"]
    try:
        validator_cls.check_schema(schema)
    except schema_error as exc:
        return [f"{rel}: invalid JSON Schema: {exc.message}"]
    return []


def validate_instance(schema: dict, instance: object, validator_cls) -> list[str]:
    validator = validator_cls(schema)
    return [err.message for err in validator.iter_errors(instance)]


def expected_valid(name: str) -> bool:
    return name.startswith("valid-")


def expected_invalid(name: str) -> bool:
    return name.startswith("invalid-")


def check_examples(
    schema_path: Path,
    examples_dir: Path,
    validator_cls,
    mapping: dict[str, Path] | None = None,
) -> list[str]:
    errors: list[str] = []
    if not examples_dir.is_dir():
        return [f"{examples_dir.relative_to(ROOT)}: missing examples directory"]
    files = sorted(p for p in examples_dir.glob("*.json"))
    if not files:
        return [f"{examples_dir.relative_to(ROOT)}: no example JSON files"]
    default_schema = load_json(schema_path)
    assert isinstance(default_schema, dict)
    saw_valid = False
    saw_invalid = False
    for path in files:
        rel = path.relative_to(ROOT)
        name = path.name
        if not expected_valid(name) and not expected_invalid(name):
            errors.append(f"{rel}: example name must start with valid- or invalid-")
            continue
        try:
            instance = load_json(path)
        except json.JSONDecodeError as exc:
            errors.append(f"{rel}: invalid JSON: {exc}")
            continue
        schema = default_schema
        if mapping is not None:
            mapped = mapping.get(name)
            if mapped is None:
                errors.append(f"{rel}: no schema mapping for this API example")
                continue
            loaded = load_json(mapped)
            if not isinstance(loaded, dict):
                errors.append(f"{mapped.relative_to(ROOT)}: schema root must be an object")
                continue
            schema = loaded
        problems = validate_instance(schema, instance, validator_cls)
        if expected_valid(name):
            saw_valid = True
            if problems:
                errors.append(f"{rel}: expected valid, schema errors: {problems[0]}")
        else:
            saw_invalid = True
            if not problems:
                errors.append(f"{rel}: expected invalid, but the document passed the schema")
    if not saw_valid:
        errors.append(f"{examples_dir.relative_to(ROOT)}: need at least one valid- example")
    if not saw_invalid:
        errors.append(f"{examples_dir.relative_to(ROOT)}: need at least one invalid- example")
    return errors


def main() -> int:
    validator_cls, schema_error = require_jsonschema()
    errors: list[str] = []

    schema_files = sorted(SCHEMA_DIR.rglob("*.schema.json"))
    if not schema_files:
        print("no schema files found", file=sys.stderr)
        return 1
    for path in schema_files:
        errors.extend(check_schema(path, validator_cls, schema_error))

    if CONFIG_SCHEMA.is_file():
        errors.extend(
            check_examples(CONFIG_SCHEMA, CONFIG_EXAMPLES, validator_cls)
        )
    else:
        errors.append("schema/config.schema.json is missing")

    api_mapping = {
        name: API_DIR / schema_name for name, schema_name in API_EXAMPLE_SCHEMAS.items()
    }
    errors.extend(
        check_examples(
            API_DIR / "metrics.schema.json",
            API_EXAMPLES,
            validator_cls,
            mapping=api_mapping,
        )
    )

    if FEATURE_BITS_SCHEMA.is_file():
        errors.extend(
            check_examples(
                FEATURE_BITS_SCHEMA,
                FEATURE_BITS_EXAMPLES,
                validator_cls,
            )
        )
        if FEATURE_BITS_REGISTRY.is_file():
            schema = load_json(FEATURE_BITS_SCHEMA)
            instance = load_json(FEATURE_BITS_REGISTRY)
            if not isinstance(schema, dict):
                errors.append("schema/registry/feature-bits.schema.json: schema root must be an object")
            else:
                problems = validate_instance(schema, instance, validator_cls)
                if problems:
                    errors.append(
                        "registry/feature-bits.json: schema errors: " + problems[0]
                    )
        else:
            errors.append("registry/feature-bits.json is missing")
    else:
        errors.append("schema/registry/feature-bits.schema.json is missing")

    if errors:
        print("schema check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(
        "schema check passed "
        f"({len(schema_files)} schemas; config, API, and feature-bit examples)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

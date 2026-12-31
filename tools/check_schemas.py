#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate JSON Schemas and check config, API, and registry examples."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schema"
CONFIG_SCHEMA = SCHEMA_DIR / "config.schema.json"
CONFIG_EXAMPLES = SCHEMA_DIR / "examples"
CONFIG_INVALID_CODES = SCHEMA_DIR / "config-invalid-codes.json"
MESSAGES = ROOT / "registry" / "messages.json"
ROUTE_TABLE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
RESERVED_SCHEDULER_KEYS = (
    "demote_loss_ratio",
    "recover_loss_ratio",
    "adapt_hold",
    "rank_hysteresis",
    "target_loss_ratio",
)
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
    "invalid-metrics-unknown-series.json": "metrics.schema.json",
    "invalid-metrics-missing-labels.json": "metrics.schema.json",
    "valid-error.json": "error.schema.json",
    "valid-error-not-found.json": "error.schema.json",
    "valid-error-bad-query.json": "error.schema.json",
    "invalid-error-missing-code.json": "error.schema.json",
    "valid-request-metrics.json": "request.schema.json",
    "valid-request-summary.json": "request.schema.json",
    "valid-request-interface.json": "request.schema.json",
    "valid-request-site.json": "request.schema.json",
    "valid-request-path.json": "request.schema.json",
    "valid-request-history.json": "request.schema.json",
    "invalid-request-history-missing-metric.json": "request.schema.json",
}
METRICS_REGISTRY = ROOT / "registry" / "metrics.json"
API_REQUEST_PATHS = {
    "/api/v1/metrics",
    "/api/v1/summary",
    "/api/v1/history",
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


def duplicate_names(items: object, scope: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(items, list):
        return errors
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str):
            continue
        if name in seen:
            errors.append(f"duplicate {scope} name {name!r}")
        else:
            seen.add(name)
    return errors


def check_config_semantics(instance: object) -> list[str]:
    """CONFIG.md checks that JSON Schema cannot express, plus belt-and-suspenders rules."""
    errors: list[str] = []
    if not isinstance(instance, dict):
        return errors

    local_site_id = instance.get("site_id")
    if "site_id" not in instance or local_site_id == 0:
        errors.append("local site_id is missing or reserved")
    errors.extend(duplicate_names(instance.get("sites"), "site"))
    errors.extend(duplicate_site_ids(instance.get("sites")))
    errors.extend(check_local_site_id_collision(instance.get("sites"), local_site_id))
    errors.extend(duplicate_names(instance.get("endpoints"), "top-level endpoint"))
    errors.extend(check_reserved_scheduler_keys(instance.get("scheduler"), "global scheduler"))

    sites = instance.get("sites")
    if isinstance(sites, list):
        for site in sites:
            if not isinstance(site, dict):
                continue
            site_name = site.get("name", "<unnamed>")
            site_id = site.get("id")
            if "id" not in site or site_id == 0:
                errors.append(f"site {site_name!r}: site id is missing or reserved")
            errors.extend(
                check_reserved_scheduler_keys(
                    site.get("scheduler"), f"site {site_name!r} scheduler"
                )
            )
            errors.extend(
                duplicate_names(site.get("paths"), f"path in site {site_name!r}")
            )
            errors.extend(
                duplicate_names(
                    site.get("endpoints"), f"endpoint in site {site_name!r}"
                )
            )
            paths = site.get("paths")
            if isinstance(paths, list):
                for path in paths:
                    if not isinstance(path, dict):
                        continue
                    if path.get("underlay") == "tcp" and path.get("fallback") == "tcp":
                        errors.append(
                            f"path {path.get('name')!r} in site {site_name!r}: "
                            "fallback tcp is invalid when underlay is tcp"
                        )
                    errors.extend(
                        check_path_role(path, f"path in site {site_name!r}")
                    )
            endpoints = site.get("endpoints")
            if isinstance(endpoints, list):
                errors.extend(check_precreated_devices(endpoints, f"site {site_name!r}"))
                errors.extend(check_route_tables(endpoints, f"site {site_name!r}"))
                errors.extend(check_generator_keys(endpoints, f"site {site_name!r}"))
            scheduler = site.get("scheduler")
            if isinstance(scheduler, dict):
                errors.extend(
                    check_scheduler_m(scheduler, f"site {site_name!r} scheduler")
                )

    endpoints = instance.get("endpoints")
    if isinstance(endpoints, list):
        errors.extend(check_precreated_devices(endpoints, "top-level endpoints"))
        errors.extend(check_route_tables(endpoints, "top-level endpoints"))
        errors.extend(check_generator_keys(endpoints, "top-level endpoints"))

    scheduler = instance.get("scheduler")
    if isinstance(scheduler, dict):
        errors.extend(check_scheduler_m(scheduler, "global scheduler"))

    api = instance.get("api")
    if isinstance(api, dict):
        history = api.get("history")
        if isinstance(history, dict) and "window" in history and "max_bytes" in history:
            errors.append("api.history must not set both window and max_bytes")

    return errors


def check_precreated_devices(endpoints: list, scope: str) -> list[str]:
    errors: list[str] = []
    for endpoint in endpoints:
        if not isinstance(endpoint, dict):
            continue
        if endpoint.get("type") not in ("tun", "tap"):
            continue
        if endpoint.get("precreated") is not True:
            continue
        device = endpoint.get("device")
        if not isinstance(device, str) or device == "":
            errors.append(
                f"{scope}: {endpoint.get('type')} {endpoint.get('name')!r} "
                "has precreated true and no device name"
            )
    for endpoint in endpoints:
        if not isinstance(endpoint, dict):
            continue
        device = endpoint.get("device")
        if not isinstance(device, dict):
            continue
        kind = device.get("type")
        endpoint_type = endpoint.get("type")
        if kind == "fauxtun" and endpoint_type != "tun":
            errors.append(f"{scope}: fauxtun requires endpoint type tun")
        if kind == "fauxtap" and endpoint_type != "tap":
            errors.append(f"{scope}: fauxtap requires endpoint type tap")
        if endpoint.get("precreated") is True:
            errors.append(f"{scope}: faux device must not set precreated")
        if kind == "fauxtun" and "mac" in device:
            errors.append(f"{scope}: fauxtun must not set mac")
    return errors


def check_local_site_id_collision(items: object, local_site_id: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(items, list) or not isinstance(local_site_id, int):
        return errors
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("id") == local_site_id:
            errors.append(
                f"site {item.get('name', '<unnamed>')!r}: id equals local site_id"
            )
    return errors


def duplicate_site_ids(items: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(items, list):
        return errors
    seen: set[int] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        site_id = item.get("id")
        if not isinstance(site_id, int):
            continue
        if site_id in seen:
            errors.append(f"duplicate site id {site_id}")
        else:
            seen.add(site_id)
    return errors


def check_reserved_scheduler_keys(scheduler: object, scope: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(scheduler, dict):
        return errors
    for key in RESERVED_SCHEDULER_KEYS:
        if key in scheduler:
            errors.append(f"{scope}: reserved key {key!r}")
    return errors


def check_path_role(path: dict, scope: str) -> list[str]:
    errors: list[str] = []
    name = path.get("name", "<unnamed>")
    role = path.get("role")
    if role not in ("server", "client"):
        errors.append(f"{scope} {name!r}: role is missing or invalid")
        return errors
    if role == "server":
        if not path.get("listen"):
            errors.append(f"{scope} {name!r}: server requires listen")
        if "remote" in path:
            errors.append(f"{scope} {name!r}: server must not set remote")
    if role == "client":
        if not path.get("remote"):
            errors.append(f"{scope} {name!r}: client requires remote")
        if "listen" in path:
            errors.append(f"{scope} {name!r}: client must not set listen")
    return errors


def check_route_tables(endpoints: list, scope: str) -> list[str]:
    errors: list[str] = []
    for endpoint in endpoints:
        if not isinstance(endpoint, dict) or "route_table" not in endpoint:
            continue
        if endpoint.get("type") != "tun":
            errors.append(
                f"{scope}: {endpoint.get('type')} {endpoint.get('name')!r} "
                "must not set route_table"
            )
            continue
        value = endpoint.get("route_table")
        if type(value) is int and 0 <= value <= 4294967295:
            continue
        if isinstance(value, str) and ROUTE_TABLE_NAME.fullmatch(value):
            continue
        errors.append(
            f"{scope}: tun {endpoint.get('name')!r} has invalid route_table"
        )
    return errors


GENERATOR_KEYS = ("packet_size", "rate_pps", "family", "count")
GENERATOR_FAMILIES = ("ipv4", "ipv6", "both")
GENERATOR_MTU = 1500
GENERATOR_HEADER = 20
IPV4_HEADER = 20
IPV6_HEADER = 40


def generator_min_packet_size(family: object) -> int:
    if family == "ipv4":
        return IPV4_HEADER + GENERATOR_HEADER
    return IPV6_HEADER + GENERATOR_HEADER


def check_generator_keys(endpoints: list, scope: str) -> list[str]:
    errors: list[str] = []
    for endpoint in endpoints:
        if not isinstance(endpoint, dict):
            continue
        present = [key for key in GENERATOR_KEYS if key in endpoint]
        if not present:
            continue
        endpoint_type = endpoint.get("type")
        name = endpoint.get("name")
        if endpoint_type != "generator":
            errors.append(
                f"{scope}: {endpoint_type} {name!r} must not set generator keys"
            )
            continue
        family = endpoint.get("family", "both")
        if family not in GENERATOR_FAMILIES:
            errors.append(
                f"{scope}: generator {name!r} has unknown family {family!r}"
            )
        packet_size = endpoint.get("packet_size", 128)
        if type(packet_size) is int:
            minimum = generator_min_packet_size(family if family in GENERATOR_FAMILIES else "both")
            if packet_size < minimum or packet_size > GENERATOR_MTU:
                errors.append(
                    f"{scope}: generator {name!r} packet_size {packet_size} is out of range"
                )
        rate_pps = endpoint.get("rate_pps", 100)
        if type(rate_pps) is int and rate_pps < 1:
            errors.append(
                f"{scope}: generator {name!r} rate_pps must be >= 1"
            )
        count = endpoint.get("count", 0)
        if type(count) is int and (count < 0 or count > 18446744073709551615):
            errors.append(
                f"{scope}: generator {name!r} count is out of range"
            )
    return errors


def check_scheduler_m(scheduler: dict, scope: str) -> list[str]:
    errors: list[str] = []
    redundancy = scheduler.get("redundancy", "n")
    if "m" in scheduler and redundancy != "n+m":
        errors.append(f"{scope}: m is allowed only with redundancy n+m")
    if redundancy == "n+m" and "m" not in scheduler:
        errors.append(f"{scope}: redundancy n+m requires m")
    return errors


def check_examples(
    schema_path: Path,
    examples_dir: Path,
    validator_cls,
    mapping: dict[str, Path] | None = None,
    semantic_check=None,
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
        if semantic_check is not None:
            problems.extend(semantic_check(instance))
        if expected_valid(name):
            saw_valid = True
            if problems:
                errors.append(f"{rel}: expected valid, schema errors: {problems[0]}")
        else:
            saw_invalid = True
            if not problems:
                errors.append(
                    f"{rel}: expected invalid, but the document passed the schema "
                    "and semantic checks"
                )
    if not saw_valid:
        errors.append(f"{examples_dir.relative_to(ROOT)}: need at least one valid- example")
    if not saw_invalid:
        errors.append(f"{examples_dir.relative_to(ROOT)}: need at least one invalid- example")
    if examples_dir == CONFIG_EXAMPLES:
        errors.extend(check_invalid_catalog_codes(examples_dir))
    return errors


def registered_metric_names() -> set[str]:
    if not METRICS_REGISTRY.is_file():
        return set()
    registry = load_json(METRICS_REGISTRY)
    if not isinstance(registry, dict):
        return set()
    names: set[str] = set()
    for entry in registry.get("entries", []):
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            names.add(entry["name"])
    return names


def check_api_semantics(instance: object) -> list[str]:
    if not isinstance(instance, dict):
        return []
    problems: list[str] = []
    if "series" in instance and isinstance(instance.get("series"), list):
        known = registered_metric_names()
        seen: set[str] = set()
        for sample in instance["series"]:
            if not isinstance(sample, dict):
                continue
            name = sample.get("name")
            if isinstance(name, str):
                seen.add(name)
                if known and name not in known:
                    problems.append(f"series {name!r} is not in registry/metrics.json")
        if known and seen == known:
            pass
        elif known and instance.get("series") and len(seen) >= 3:
            missing = sorted(known - seen)
            if missing:
                problems.append(
                    f"metrics example covers {len(seen)} series, missing {len(missing)}"
                )
    if instance.get("method") == "GET" and isinstance(instance.get("path"), str):
        path = instance["path"]
        query = instance.get("query") if isinstance(instance.get("query"), dict) else {}
        known_path = (
            path in API_REQUEST_PATHS
            or path.startswith("/api/v1/interfaces/")
            or path.startswith("/api/v1/sites/")
            or path.startswith("/api/v1/paths/")
        )
        if not known_path:
            problems.append(f"request path {path!r} is not a documented API endpoint")
        if path == "/api/v1/history" and not query.get("metric"):
            problems.append("history request requires query.metric")
    return problems


def check_invalid_catalog_codes(examples_dir: Path) -> list[str]:
    errors: list[str] = []
    if not CONFIG_INVALID_CODES.is_file():
        return [f"{CONFIG_INVALID_CODES.relative_to(ROOT)}: missing catalog-code map"]
    mapping = load_json(CONFIG_INVALID_CODES)
    if not isinstance(mapping, dict):
        return [f"{CONFIG_INVALID_CODES.relative_to(ROOT)}: root must be an object"]
    known_codes: set[str] = set()
    if MESSAGES.is_file():
        messages = load_json(MESSAGES)
        if isinstance(messages, dict):
            for entry in messages.get("entries", []):
                if isinstance(entry, dict) and isinstance(entry.get("code"), str):
                    known_codes.add(entry["code"])
    invalid_names = sorted(
        path.name for path in examples_dir.glob("invalid-*.json")
    )
    for name in invalid_names:
        code = mapping.get(name)
        if not isinstance(code, str) or not code:
            errors.append(f"{name}: missing catalog code in config-invalid-codes.json")
            continue
        if known_codes and code not in known_codes:
            errors.append(f"{name}: catalog code {code!r} is not in messages.json")
    extra = sorted(set(mapping) - set(invalid_names))
    for name in extra:
        errors.append(f"config-invalid-codes.json: unknown fixture {name}")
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
            check_examples(
                CONFIG_SCHEMA,
                CONFIG_EXAMPLES,
                validator_cls,
                semantic_check=check_config_semantics,
            )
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
            semantic_check=check_api_semantics,
        )
    )
    metrics_example = API_EXAMPLES / "valid-metrics.json"
    if metrics_example.is_file():
        example = load_json(metrics_example)
        known = registered_metric_names()
        seen = set()
        if isinstance(example, dict):
            for sample in example.get("series", []):
                if isinstance(sample, dict) and isinstance(sample.get("name"), str):
                    seen.add(sample["name"])
        missing = sorted(known - seen)
        extra = sorted(seen - known)
        if missing:
            errors.append(
                "schema/api/examples/valid-metrics.json: missing registry series: "
                + ", ".join(missing[:8])
            )
        if extra:
            errors.append(
                "schema/api/examples/valid-metrics.json: unregistered series: "
                + ", ".join(extra[:8])
            )
        if known and len(known) != 145:
            errors.append(
                f"registry/metrics.json: expected 145 series, found {len(known)}"
            )
    else:
        errors.append("schema/api/examples/valid-metrics.json is missing")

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
        f"({len(schema_files)} schemas; config, API, and feature-bit examples; "
        "config semantic checks)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

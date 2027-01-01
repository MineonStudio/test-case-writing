from __future__ import annotations

import json
import re
from pathlib import Path

DESIGN_SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "test-cases.schema.json"
RUN_SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "test-run.schema.json"


def load_schema(kind="design"):
    path = RUN_SCHEMA if kind == "run" else DESIGN_SCHEMA
    return json.loads(path.read_text(encoding="utf-8"))


def _type_ok(value, expected):
    mapping = {
        "object": dict,
        "array": list,
        "string": str,
        "boolean": bool,
    }
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected in mapping:
        return isinstance(value, mapping[expected])
    return True


def validate_schema(instance, schema=None, path="$", kind="design"):
    if schema is None:
        schema = load_schema(kind)
    errors = []
    if "type" in schema and not _type_ok(instance, schema["type"]):
        return [f"{path}: expected {schema['type']}"]
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value not in enum")
    if "minimum" in schema and isinstance(instance, (int, float)) and instance < schema["minimum"]:
        errors.append(f"{path}: below minimum")
    if "pattern" in schema and isinstance(instance, str) and not re.search(schema["pattern"], instance):
        errors.append(f"{path}: pattern mismatch")
    if schema.get("type") == "object" and isinstance(instance, dict):
        for key in schema.get("required") or []:
            if key not in instance:
                errors.append(f"{path}: missing {key}")
        props = schema.get("properties") or {}
        for key, sub in props.items():
            if key in instance:
                errors.extend(validate_schema(instance[key], sub, f"{path}.{key}", kind=kind))
    if schema.get("type") == "array" and isinstance(instance, list) and "items" in schema:
        for i, item in enumerate(instance):
            errors.extend(validate_schema(item, schema["items"], f"{path}[{i}]", kind=kind))
    if "anyOf" in schema:
        if not any(not validate_schema(instance, option, path, kind=kind) for option in schema["anyOf"]):
            errors.append(f"{path}: anyOf failed")
    return errors

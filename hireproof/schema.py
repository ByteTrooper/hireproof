"""Build the profile document and check it against profile.schema.json.

The validator is deliberately small and dependency free. It covers the subset of
JSON Schema this project uses: type, required, properties, items, enum, minimum
and maximum. If the schema grows past that, replace this with jsonschema.
"""

import json
import os

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profile.schema.json")

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
}


def load_schema(path=None):
    with open(path or SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


def validate(instance, schema=None, _path="$"):
    """Return a list of human readable errors. Empty means valid."""
    schema = schema or load_schema()
    errors = []
    _validate(instance, schema, _path, errors)
    return errors



def _matches(inst, t):
    if t == "number":
        return isinstance(inst, (int, float)) and not isinstance(inst, bool)
    if t == "integer":
        return isinstance(inst, int) and not isinstance(inst, bool)
    if t == "null":
        return inst is None
    py = _TYPES.get(t)
    return isinstance(inst, py) if py else True


def _validate(inst, schema, path, errors):
    t = schema.get("type")
    if t:
        options = t if isinstance(t, list) else [t]
        if not any(_matches(inst, opt) for opt in options):
            errors.append(f"{path}: expected {' or '.join(options)}, got {type(inst).__name__}")
            return
    if "enum" in schema and inst not in schema["enum"]:
        errors.append(f"{path}: {inst!r} is not one of {schema['enum']}")
    if isinstance(inst, dict):
        for req in schema.get("required", []):
            if req not in inst:
                errors.append(f"{path}: missing required key '{req}'")
        for key, sub in schema.get("properties", {}).items():
            if key in inst:
                _validate(inst[key], sub, f"{path}.{key}", errors)
    if isinstance(inst, list) and "items" in schema:
        for i, item in enumerate(inst):
            _validate(item, schema["items"], f"{path}[{i}]", errors)
    if isinstance(inst, (int, float)) and not isinstance(inst, bool):
        if "minimum" in schema and inst < schema["minimum"]:
            errors.append(f"{path}: {inst} is below the minimum {schema['minimum']}")
        if "maximum" in schema and inst > schema["maximum"]:
            errors.append(f"{path}: {inst} is above the maximum {schema['maximum']}")


def build_profile(facts, checks, score, subject, sources):
    return {
        "schema_version": "1.0",
        "subject": subject,
        "sources": sources,
        "facts": {
            "repo_count": facts["repo_count"],
            "code_repo_count": facts["code_repo_count"],
            "recent_code_repos": facts["recent_code_repos"],
            "repos_with_tests": facts["repos_with_tests"],
            "repos_with_ci": facts["repos_with_ci"],
            "release_count": facts["release_count"],
            "distinct_months": facts["distinct_months"],
            "first_month": facts["first_month"],
            "last_month": facts["last_month"],
            "language_share": facts["language_share"],
        },
        "checks": [c.as_dict() for c in checks],
        "score": score,
    }

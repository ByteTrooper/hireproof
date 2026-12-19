"""Load and validate the claims a candidate makes about themselves."""

import json

VALID_KINDS = {"language_primary", "tests", "releases", "sustained", "project", "metric",
               "unobservable", "tenure"}


class ClaimError(ValueError):
    pass


def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    claims = data["claims"] if isinstance(data, dict) else data
    return validate(claims)


def validate(claims):
    if not isinstance(claims, list) or not claims:
        raise ClaimError("claims must be a non-empty list")
    seen = set()
    for i, c in enumerate(claims):
        for key in ("id", "text", "kind"):
            if not c.get(key):
                raise ClaimError(f"claim {i} is missing '{key}'")
        if c["id"] in seen:
            raise ClaimError(f"duplicate claim id '{c['id']}'")
        seen.add(c["id"])
        if c["kind"] not in VALID_KINDS:
            raise ClaimError(
                f"claim '{c['id']}' has kind '{c['kind']}', which is not one of {sorted(VALID_KINDS)}"
            )
        if c["kind"] in {"language_primary", "project", "tenure"} and not c.get("value"):
            raise ClaimError(f"claim '{c['id']}' of kind '{c['kind']}' needs a 'value'")
    return claims

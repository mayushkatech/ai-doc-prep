"""Compare source-labelled holdouts without distributing their text or cell values."""

import json
from decimal import Decimal
from hashlib import sha256


def fingerprint(text):
    """Length counts Unicode code points, the same unit used by the position checks."""
    return {"length": len(text), "sha256": sha256(text.encode("utf-8")).hexdigest()}


def matches(value, expected):
    # Older frozen reports and hand-written control cases use plain strings.
    if isinstance(expected, dict) and "sha256" in expected:
        return isinstance(value, str) and len(value) == expected["length"] and fingerprint(value) == expected
    return value == expected


def offsets(text, expected, start=0):
    """Yield all matching positions, including repeats in a single source element."""
    if isinstance(expected, str):
        while (index := text.find(expected, start)) >= 0:
            yield index
            start = index + 1
            if start > len(text):
                return
    else:
        size = expected["length"]
        for index in range(start, len(text) - size + 1):
            if matches(text[index:index + size], expected):
                yield index


def json_fingerprint(value):
    """Compare decoded JSON with sorted object keys and exact decimal values."""
    def canonical(item):
        if isinstance(item, dict):
            return ("object", {key: canonical(v) for key, v in item.items()})
        if isinstance(item, list):
            return ("array", [canonical(v) for v in item])
        if isinstance(item, (Decimal, int)) and not isinstance(item, bool):
            sign, digits, exponent = Decimal(item).as_tuple()
            if not item:
                return ("number", 0)
            while digits[-1] == 0:
                exponent += 1
                digits = digits[:-1]
            return ("number", sign, digits, exponent)
        return item

    return fingerprint(json.dumps(canonical(value), sort_keys=True, ensure_ascii=False))

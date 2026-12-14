"""Export JSON values with their original number tokens and member occurrences."""

import json

from .common import ParseError


class NumberToken(str):
    pass


class ObjectMembers(list):
    pass


def invalid_constant(value):
    raise ValueError(f"Invalid JSON constant {value}")


def encoded(value):
    if isinstance(value, NumberToken):
        yield value
    elif isinstance(value, ObjectMembers):
        yield "{"
        for i, (key, item) in enumerate(value):
            if i:
                yield ", "
            yield json.dumps(key, ensure_ascii=False)
            yield ": "
            yield from encoded(item)
        yield "}"
    elif isinstance(value, list):
        yield "["
        for i, item in enumerate(value):
            if i:
                yield ", "
            yield from encoded(item)
        yield "]"
    else:
        yield json.dumps(value, ensure_ascii=False)


def records(text):
    try:
        root = json.loads(text, object_pairs_hook=ObjectMembers, parse_float=NumberToken,
                          parse_int=NumberToken, parse_constant=invalid_constant)
    except json.JSONDecodeError as exc:
        raise ParseError("damaged", f"Invalid JSON at line {exc.lineno}, column {exc.colno}.", "json") from None
    if not isinstance(root, list) or not root:
        yield {"type": "record", "pointer": "", "text": "".join(encoded(root))}
        return
    entries = root if isinstance(root, ObjectMembers) else enumerate(root)
    for key, value in entries:
        pointer = "/" + str(key).replace("~", "~0").replace("/", "~1")
        yield {"type": "record", "pointer": pointer, "text": f"{key}: " + "".join(encoded(value))}

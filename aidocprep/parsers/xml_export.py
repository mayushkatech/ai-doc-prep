"""Plain XML field labels shared by Markdown and retrieval exports."""

import json


def xml_label(element: dict) -> str:
    """Keep path and field metadata separate from the exact source text."""
    path = element.get("xml_path")
    kind = element.get("xml_content")
    if not isinstance(path, str) or not path or kind not in ("text", "tail", "attributes", "empty"):
        return ""
    if kind in ("empty", "tail"):
        return f"{path} ({kind})"
    # Attribute-only fields already have a JSON representation as their text.
    attributes = element.get("attributes")
    if kind == "attributes" or not isinstance(attributes, dict) or not attributes:
        return path
    fields = (f"{key}={json.dumps(value, ensure_ascii=False)}"
              for key, value in sorted(attributes.items()))
    return path + " " + " ".join(fields)

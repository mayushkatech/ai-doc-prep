"""Read independently sealed local labels and score ordered, source-bound facts."""

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any


METADATA = {"sha256", "producer", "language", "critical", "format", "ocr"}
CHECKS = {"status", "warnings", "facts", "elements", "amounts", "ids", "review"}
POSITIONS = {"page", "slide", "line", "notebook_cell", "output_index", "spine_index", "level"}
OWNERS = POSITIONS | {
    "id", "type", "part", "sheet", "row", "cell", "method", "source_path", "source_format",
    "list_ordinal", "bbox", "pointer", "xml_path", "tag", "cell_id", "cell_type", "output_type",
    "shape", "table_ref", "note_id", "comment_id", "author", "sheet_state", "mime_type",
}


def unique_labels(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate manifest key")
        result[key] = value
    return result


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def expected_format(name, label):
    """Keep an explicit format exact and normalize only the inferred suffix."""
    return label.get("format", Path(name).suffix[1:].lower())


def matches_format(name, label, actual_format):
    # A pre-detection error has no format. An explicit expectation still requires it.
    if actual_format is None:
        return "format" not in label
    expected = expected_format(name, label)
    return actual_format == expected or (
        expected == "application/vnd.wordperfect" and actual_format.startswith(expected + "; version=")
    )


def review_words(elements, targets):
    """Map only the labelled token indexes to their owner, cell and local offset."""
    wanted = {target["word"] for target in targets}
    positions = {}
    index = 0
    for i, el in enumerate(elements):
        if "rows" in el:
            cells = ((r, c, value) for r, row in enumerate(el["rows"]) for c, value in enumerate(row))
        else:
            cells = [(None, None, el["text"])]
        for r, c, value in cells:
            for offset, word in enumerate(value.split()):
                if index in wanted:
                    positions[index] = (i, r, c, offset, word)
                    if len(positions) == len(wanted):
                        return positions
                index += 1
    return positions


def valid_box(box):
    return (isinstance(box, list) and len(box) == 4
            and all(type(x) is int or (type(x) is float and math.isfinite(x)) for x in box)
            and box[0] <= box[2] and box[1] <= box[3])


def validate_reference(ref, *, fact):
    fields = {"text"} if fact else {"text", "rows", "addresses"}
    if not isinstance(ref, dict) or ref.keys() - OWNERS - fields:
        raise ValueError("unknown or invalid element or fact field")
    if "rows" in ref:
        rows = ref["rows"]
        if ("text" in ref or not isinstance(rows, list) or not rows
                or any(not isinstance(row, list) or any(not isinstance(v, str) for v in row) for row in rows)):
            raise ValueError("expected table rows of strings")
        if "addresses" in ref:
            addresses = ref["addresses"]
            if (len(rows) != 1 or not isinstance(addresses, list) or len(addresses) != len(rows[0])
                    or not all(nonblank(v) for v in addresses)):
                raise ValueError("supply one address per cell of a single spreadsheet row")
    elif ("addresses" in ref or not isinstance(ref.get("text"), str)
          or (fact and not nonblank(ref["text"]))):
        raise ValueError("expected element text or a nonempty fact")
    for field in ref.keys() & OWNERS:
        value = ref[field]
        if field == "bbox":
            valid = valid_box(value)
        elif field == "source_path":
            valid = isinstance(value, list) and value and all(nonblank(name) for name in value)
        elif field in POSITIONS:
            valid = type(value) is int and value >= 1
        elif field == "list_ordinal":
            valid = type(value) is int
        elif field == "pointer":
            valid = isinstance(value, str)
        else:
            valid = nonblank(value) or (field in {"row", "shape", "note_id", "comment_id"} and type(value) is int)
        if not valid:
            raise ValueError(f"invalid {field} in element or fact")


def validate_label(label):
    if not isinstance(label, dict) or not isinstance(label.get("critical"), bool):
        raise ValueError("declare critical true or false for every case")
    if label.keys() - METADATA - CHECKS - {"error"}:
        raise ValueError("unknown label field")
    if not nonblank(label.get("producer")) or not nonblank(label.get("language")):
        raise ValueError("missing producer or language")
    if "ocr" in label and not isinstance(label["ocr"], bool):
        raise ValueError("declare ocr true or false")
    if "error" in label:
        if not nonblank(label["error"]) or label.keys() & CHECKS:
            raise ValueError("expected error codes must be separate from recovered documents")
        return
    if label.get("status", "complete") not in ("complete", "partial"):
        raise ValueError("expected complete or partial status")
    warnings = label.get("warnings", [])
    if not isinstance(warnings, list) or not all(nonblank(w) for w in warnings):
        raise ValueError("expected a list of exact warning messages")
    if label.get("status") == "partial" and not warnings:
        raise ValueError("declare the exact warnings for planned recovery")
    if "elements" not in label and "facts" not in label:
        raise ValueError("expected source elements or ordered facts")
    for field in ("elements", "facts", "ids", "amounts", "review"):
        if field not in label:
            continue
        if not isinstance(label[field], list) or not label[field]:
            raise ValueError(f"expected a nonempty {field} list")
        for item in label[field]:
            if field in ("elements", "facts"):
                validate_reference(item, fact=field == "facts")
            elif field == "review":
                if ("elements" not in label or not isinstance(item, dict) or item.keys() != {"page", "word", "bbox"}
                        or type(item["page"]) is not int or item["page"] < 1
                        or type(item["word"]) is not int or item["word"] < 0 or not valid_box(item["bbox"])):
                    raise ValueError("invalid review mark")
            elif not isinstance(item, str) or not re.fullmatch(r"\S+", item):
                raise ValueError(f"expected exact tokens in {field}")
    if targets := label.get("review"):
        words = review_words(label["elements"], targets)
        if len(words) != len(targets):
            raise ValueError("choose distinct review indexes within the labelled words")
        for target in targets:
            element = label["elements"][words[target["word"]][0]]
            if element.get("page", target["page"]) != target["page"]:
                raise ValueError("review page differs from the labelled word's page")


def load_holdout() -> tuple[dict, Path, str]:
    directory = os.environ.get("AIDOCPREP_HOLDOUT")
    expected = os.environ.get("AIDOCPREP_HOLDOUT_SHA256", "").lower()
    if not directory or not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError("set AIDOCPREP_HOLDOUT and the independently recorded AIDOCPREP_HOLDOUT_SHA256")
    root = Path(directory).resolve()
    sources = (root / "sources").resolve()
    manifest = (root / "manifest.json").resolve()
    repo = Path(__file__).resolve().parents[2]
    if root.is_relative_to(repo) or sources.parent != root or manifest.parent != root:
        raise ValueError("keep the sealed manifest and sources together outside the checkout")
    payload = manifest.read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("holdout manifest hash mismatch")
    labels = json.loads(payload, object_pairs_hook=unique_labels)
    if not isinstance(labels, dict) or not labels:
        raise ValueError("expected a nonempty holdout manifest")
    hashes = set()
    for index, (name, label) in enumerate(labels.items(), 1):
        if (not name or name in {".", ".."} or any(c in name for c in "/\\:\0")
                or (sources / name).resolve().parent != sources):
            raise ValueError("expected a filename inside the sealed sources directory")
        try:
            validate_label(label)
        except ValueError as exc:
            raise ValueError(f"case-{index:03} {exc}") from None
        if not nonblank(expected_format(name, label)):
            raise ValueError("declare a format for extensionless inputs")
        checksum = label.get("sha256", "")
        if not isinstance(checksum, str) or not re.fullmatch("[0-9a-f]{64}", checksum) or checksum in hashes:
            raise ValueError("missing, invalid or duplicate source digest")
        hashes.add(checksum)
    if not any(label["critical"] for label in labels.values()):
        raise ValueError("no critical examples declared")
    return labels, sources, expected


def fact_pattern(text: str, strict: bool = False) -> re.Pattern[str]:
    """Accounting parentheses and other punctuation are significant in critical facts."""
    if strict:
        return re.compile(r"(?<!\S)" + re.escape(text) + r"(?!\S)")
    forms = [text]
    forms.extend(left + text + right for left, right in ('""', "''", "“”", "‘’", "()", "[]", "{}"))
    literal = "|".join(map(re.escape, forms))
    return re.compile(r"(?<!\S)(?:" + literal + r")[.,;:!?]?(?!\S)")


def match_facts(facts: list[dict[str, Any]], elements: list[dict[str, Any]], *, strict=False) -> list[bool]:
    """Require each literal occurrence on its own declared element, in reading order."""
    matched = []
    start, offset = 0, 0
    for fact in facts:
        pattern = fact_pattern(fact["text"], strict)
        for i in range(start, len(elements)):
            element = elements[i]
            if any(k not in element or element[k] != v for k, v in fact.items() if k != "text"):
                continue
            hit = pattern.search(element["text"], offset if i == start else 0)
            if hit:
                start, offset = i, hit.end()
                matched.append(True)
                break
        else:
            matched.append(False)
    return matched


def public_result(result: dict, critical: bool) -> dict:
    """Keep counts and mismatch categories. Do not copy filenames, labels or reader output."""
    safe = {"outcome": result["outcome"], "critical": critical}
    for key in ("matched", "status"):
        if key in result:
            safe[key] = result[key]
    if errors := result.get("errors"):
        safe["mismatches"] = sorted(errors)
        safe["dropped_words"] = len(errors.get("dropped_words", []))
    return safe

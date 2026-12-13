"""Read independently sealed local labels and score ordered, source-bound facts."""

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any


def unique_labels(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate manifest key")
        result[key] = value
    return result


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
    for name, label in labels.items():
        if (not name or name in {".", ".."} or any(c in name for c in "/\\:")
                or (sources / name).resolve().parent != sources):
            raise ValueError("expected a filename inside the sealed sources directory")
        if not isinstance(label, dict) or not isinstance(label.get("critical"), bool):
            raise ValueError("declare critical true or false for every case")
        if not label.get("producer") or not label.get("language"):
            raise ValueError("missing producer or language")
        if not label.get("format", Path(name).suffix[1:]):
            raise ValueError("declare a format for extensionless inputs")
        checksum = label.get("sha256", "")
        if not re.fullmatch("[0-9a-f]{64}", checksum) or checksum in hashes:
            raise ValueError("missing, invalid or duplicate source digest")
        hashes.add(checksum)
        if label.get("error"):
            if any(key in label for key in ("elements", "facts", "status", "amounts", "ids", "review")):
                raise ValueError("expected errors must be separate from recovered documents")
        elif not (label.get("elements") or label.get("facts")):
            raise ValueError("expected source elements or ordered facts")
        if label.get("review") and not label.get("elements"):
            raise ValueError("review marks require source elements")
        for fact in label.get("facts", []):
            if not isinstance(fact.get("text"), str) or not fact["text"].strip():
                raise ValueError("a fact needs nonempty text")
    if not any(label["critical"] for label in labels.values()):
        raise ValueError("no critical examples declared")
    return labels, sources, expected


def fact_pattern(text: str) -> re.Pattern[str]:
    """Match a whole literal phrase, allowing only paired wrappers and sentence punctuation."""
    forms = [text]
    forms.extend(left + text + right for left, right in ('""', "''", "“”", "‘’", "()", "[]", "{}"))
    literal = "|".join(map(re.escape, forms))
    return re.compile(r"(?<!\S)(?:" + literal + r")[.,;:!?]?(?!\S)")


def match_facts(facts: list[dict[str, Any]], elements: list[dict[str, Any]]) -> list[bool]:
    """Require each literal occurrence on its own declared element, in reading order."""
    matched = []
    start, offset = 0, 0
    for fact in facts:
        pattern = fact_pattern(fact["text"])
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

"""Score development or sealed release inputs against source labels, without downloading inputs."""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
from collections import Counter
from difflib import SequenceMatcher
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent)]

from converter import ParseError, convert
from quality.fixtures import MissingFont, generate
from quality.holdout import expected_format, load_holdout, match_facts, matches_format, public_result, review_words
from setup_ocr import DIRECTORY

MANIFEST = HERE / "development.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def blocks(elements):
    for el in elements:
        if "rows" in el:
            yield from (value for row in el["rows"] for value in row)
        else:
            yield el["text"]


def near(box, target):
    return len(box) == len(target) == 4 and all(abs(a-b) <= 5 for a, b in zip(box, target))


def owner_fields(label):
    # Content, cell addresses and approximate coordinates have separate checks.
    return label.keys() - {"text", "rows", "addresses", "bbox"}


def located(el, label):
    return (all(k in el and el[k] == label[k] for k in owner_fields(label))
            and ("bbox" not in label or near(el.get("bbox", ()), label["bbox"])))


def check_reviews(targets, expected, actual):
    """Each review mark can cover just one token in its own element and cell."""
    if not targets:
        return []
    source = review_words(expected, targets)
    observed = review_words(actual, targets)
    used = set()
    matched = [False] * len(targets)
    for n, target in enumerate(targets):
        index = target["word"]
        if index not in source or index not in observed or source[index][:4] != observed[index][:4]:
            continue
        i, r, c, _, word = observed[index]
        el = actual[i]
        if el.get("page") != target["page"] or not located(el, expected[i]):
            continue
        # A revised reading can differ from the source, but the mark must
        # describe the recognized word. Prefer the nearest available ink box.
        candidates = []
        for j, mark in enumerate(el.get("ocr_review", [])):
            if ((i, j) not in used and (mark.get("row"), mark.get("column")) == (r, c)
                    and mark.get("text") == word and near(mark.get("bbox", ()), target["bbox"])):
                distance = sum(abs(a-b) for a, b in zip(mark["bbox"], target["bbox"]))
                candidates.append((distance, j))
        if candidates:
            used.add((i, min(candidates)[1]))
            matched[n] = True
    return matched


def compare_words(words, read, found, errors):
    """Exact order and token counts are linear. Bound the optional deletion diagnostic."""
    expected = Counter(words)
    common = expected & found

    def shared(tokens):
        left = common.copy()
        for word in tokens:
            if left[word]:
                left[word] -= 1
                yield word

    if any(a != b for a, b in zip(shared(words), shared(read))):
        errors["order"] = True
    missing = expected - found
    if not missing:
        return
    if not found - expected:
        errors["dropped_words"] = list(missing.elements())
        return

    # Remove equal ends first. Large multi-edit spans can make SequenceMatcher
    # quadratic on repeated values. Flag them for review instead of guessing.
    start, stop, end = 0, len(words), len(read)
    while start < min(stop, end) and words[start] == read[start]:
        start += 1
    while start < min(stop, end) and words[stop-1] == read[end-1]:
        stop -= 1
        end -= 1
    if (stop - start) * (end - start) > 1_000_000:
        errors["unresolved_deletions"] = True
        return
    deleted = Counter()
    matcher = SequenceMatcher(None, words[start:stop], read[start:end], autojunk=False)
    for op, a, b, c, d in matcher.get_opcodes():
        if op in ("delete", "replace"):
            deleted.update(words[start+a+d-c:start+b])
    if dropped := deleted & missing:
        errors["dropped_words"] = list(dropped.elements())


def score(label, document):
    actual = document["elements"]
    output = list(blocks(actual))
    read = " ".join(output).split()
    errors = {}
    counts = {}

    # Extra occurrences invalidate that token's count, even if the first copy is correct.
    found = Counter(read)
    for field in ("ids", "amounts"):
        required = Counter(label.get(field, []))
        hits = sum(found[token] for token, n in required.items() if found[token] <= n)
        counts[field] = [hits, required.total()]
        if hits != required.total():
            errors[field] = [token for token, n in required.items() if found[token] != n]

    if document["status"] != label.get("status", "complete"):
        errors["status"] = document["status"]
    warnings = document.get("warnings", [])
    if (document["status"] == "partial" and (not warnings or "warnings" not in label)
            or "warnings" in label and label["warnings"] != warnings):
        errors["warnings"] = True
    if "facts" in label:
        exact = bool(label.get("critical") or label.get("amounts") or label.get("ids"))
        matches = match_facts(label["facts"], actual, strict=exact)
        counts["facts"] = [sum(matches), len(matches)]
        if not all(matches):
            errors["facts"] = [i for i, hit in enumerate(matches) if not hit]
    if "elements" not in label:
        return counts, errors

    expected = label["elements"]
    source = list(blocks(expected))
    # Exact text and relative order are independent. Compare order on shared words.
    same_blocks = source == output
    if (not same_blocks and Counter(source) != Counter(output)) or any(
            "rows" in el and el["text"] != "\n".join(" | ".join(row) for row in el["rows"])
            for el in actual):
        errors["text"] = True
    if not same_blocks:
        compare_words(" ".join(source).split(), read, found, errors)

    if "critical" in label and len(expected) != len(actual):
        errors["text"] = True
    cells, owners = [], []
    for i, ref in enumerate(expected):
        el = actual[i] if i < len(actual) else {}
        owner = located(el, ref)
        # Equal flattened text can hide changed paragraph or table boundaries.
        if "critical" in label and (ref.get("rows") != el.get("rows")
                                    or ("text" in ref and ref["text"] != el.get("text"))):
            errors["text"] = True
            if "text" in ref:
                owner = False
        if owner_fields(ref) or "bbox" in ref:
            owners.append(owner)
        if "list_ordinal" in ref and ref["list_ordinal"] != el.get("list_ordinal"):
            errors.setdefault("ordinal", []).append(i)
        if "rows" not in ref:
            continue
        for r, row in enumerate(ref["rows"]):
            for c, value in enumerate(row):
                rows = el.get("rows", [])
                good = (el.get("type") == "table" and owner
                        and r < len(rows) and c < len(rows[r]) and rows[r][c] == value)
                if "addresses" in ref:
                    records = el.get("cells", [])
                    good = (good and c < len(records) and records[c].get("cell") == ref["addresses"][c]
                            and records[c].get("value") == value)
                cells.append(good)
                if not good:
                    errors.setdefault("cells", []).append([i, r, c])

    review = check_reviews(label.get("review"), expected, actual)
    for key, checks in (("owners", owners), ("cells", cells), ("review", review)):
        counts[key] = [sum(checks), len(checks)]
        if not all(checks) and key not in errors:
            errors[key] = [i for i, ok in enumerate(checks) if not ok]
    for field in ("order", "text"):
        counts[field] = [int(field not in errors), 1]
    return counts, errors


def evaluate(name, label, *, sources=None, save_sources=None):
    if sources is None:
        try:
            data = generate(name)
        except MissingFont as exc:
            return {"outcome": "skipped" if save_sources is None else "unrun", "reason": str(exc)}
    else:
        try:
            data = (sources / name).read_bytes()
        except OSError:
            return {"outcome": "unrun", "reason": "missing or unreadable source"}
    checksum = digest(data)
    if checksum != label["sha256"]:
        return {"outcome": "unrun", "reason": "source hash mismatch", "sha256": checksum}
    if save_sources is not None:
        try:
            with (save_sources / name).open("xb") as target:
                target.write(data)
        except OSError as exc:
            return {"outcome": "unrun", "reason": f"cannot save source: {exc.strerror}"}
    if label.get("ocr") and not shutil.which("tesseract"):
        return {"outcome": "skipped", "reason": "requires Tesseract"}
    try:
        doc = convert(name, data, preview=False)
    except ParseError as exc:
        if label.get("error") == exc.code:
            if not matches_format(name, label, exc.fmt):
                return {"outcome": "failure", "status": "failed", "errors": {"format": True},
                        "matched": {"expected_errors": [0, 1]}}
            return {"outcome": "pass", "status": "failed", "matched": {"expected_errors": [1, 1]}}
        return {"outcome": "failure", "reason": exc.code}
    if label.get("error"):
        return {"outcome": "failure", "status": doc["status"], "errors": {"expected_error": True}}
    counts, errors = score(label, doc)
    if not matches_format(name, label, doc["format"]):
        errors["format"] = doc["format"]
    result = {"outcome": "partial" if errors else "pass", "matched": counts}
    if "critical" in label:
        result["status"] = doc["status"]
    if errors:
        result.update(errors=errors, observed=list(blocks(doc["elements"])))
    return result


def summary(items):
    outcomes = Counter(item["outcome"] for item in items)
    totals = {state: outcomes[state] for state in ("pass", "partial", "failure", "skipped", "unrun")}
    metrics = {}
    for item in items:
        for key, pair in item.get("matched", {}).items():
            hit, total = metrics.get(key, (0, 0))
            metrics[key] = [hit + pair[0], total + pair[1]]
    unresolved = sum("unresolved_deletions" in item.get("errors", {}) for item in items)
    if unresolved:
        totals["unresolved_deletions"] = unresolved
    return dict(total=len(items), **totals, matched=metrics,
                dropped_words=sum(len(item.get("errors", {}).get("dropped_words", [])) for item in items))


def runtime():
    versions = {pkg: version(pkg) for pkg in ("Pillow", "reportlab", "python-docx", "XlsxWriter",
                                              "pdfplumber", "pypdfium2", "openpyxl", "beautifulsoup4")}
    if exe := shutil.which("tesseract"):
        versions["tesseract"] = subprocess.check_output([exe, "--version"], text=True).splitlines()[0]
    return {"python": platform.python_version(), "system": platform.system(), **versions,
            "models": {f.name: digest(f.read_bytes()) for f in sorted(DIRECTORY.glob("*.traineddata"))}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", required=True, choices=("development", "holdout"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--save-sources", type=Path, metavar="DIR",
                      help="save verified generated inputs in a new directory")
    mode.add_argument("--sources", type=Path, metavar="DIR",
                      help="score saved inputs after verifying their hashes")
    args = parser.parse_args(argv)
    holdout = args.set == "holdout"
    if holdout:
        if args.save_sources or args.sources:
            parser.error("holdout uses its own sealed sources")
        try:
            labels, args.sources, manifest_hash = load_holdout()
        except OSError:
            parser.error("cannot read sealed holdout")
        except ValueError as exc:
            parser.error(str(exc))
    else:
        manifest = MANIFEST.read_text(encoding="utf-8")
        labels, manifest_hash = json.loads(manifest), digest(manifest.encode())
    # The stem is the source identity. Encodings of one image share a stem.
    if len({Path(name).stem.casefold() for name in labels}) != len(labels):
        parser.error("choose only one encoding per source")
    if args.save_sources is not None:
        try:
            args.save_sources.mkdir(parents=True)
        except OSError as exc:
            parser.error(f"cannot create new source directory: {exc}")
    cases = {name: evaluate(name, ref, sources=args.sources, save_sources=args.save_sources)
             for name, ref in labels.items()}
    totals = summary(cases.values())
    groups = {}
    for name, result in cases.items():
        key = expected_format(name, labels[name]) + "/" + labels[name]["language"]
        groups.setdefault(key, []).append(result)
    report = {"runtime": runtime(), "manifest_sha256": manifest_hash, "summary": totals,
              "by_format_language": {k: summary(v) for k, v in groups.items()}}
    failed = bool(totals["failure"] or totals["unrun"])
    if holdout:
        critical = summary([v for k, v in cases.items() if labels[k]["critical"]])
        report["critical"] = critical
        failed |= critical["pass"] != critical["total"] or bool(totals["skipped"])
        cases = {f"case-{i:03}": public_result(v, labels[k]["critical"])
                 for i, (k, v) in enumerate(cases.items(), 1)}
    print(json.dumps({**report, "cases": cases}, indent=2))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())

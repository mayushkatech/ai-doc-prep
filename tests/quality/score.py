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
from quality.holdout import load_holdout, match_facts, public_result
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
    return len(box) == 4 and all(abs(a-b) <= 5 for a, b in zip(box, target))


def owner_fields(label):
    # Treat every declared source attribute as a constraint. Content, cell
    # addresses, list ordinals and approximate coordinates have separate checks.
    return label.keys() - {"text", "rows", "addresses", "list_ordinal", "bbox"}


def located(el, label):
    return (all(k in el and el[k] == label[k] for k in owner_fields(label))
            and ("bbox" not in label or near(el.get("bbox", ()), label["bbox"])))


def score(label, document):
    actual = document["elements"]
    output = list(blocks(actual))
    read = " ".join(output).split()
    errors = {}
    counts = {}

    # Count repeated tokens. A valid amount elsewhere cannot cover a missing copy.
    for field in ("ids", "amounts"):
        required = Counter(label.get(field, []))
        found = Counter(read)
        counts[field] = [(required & found).total(), required.total()]
        if required - found:
            errors[field] = list((required - found).elements())

    if document["status"] != label.get("status", "complete"):
        errors["status"] = document["status"]
    if document["status"] == "partial" and not document.get("warnings"):
        errors["warnings"] = True
    if "facts" in label:
        matches = match_facts(label["facts"], actual)
        counts["facts"] = [sum(matches), len(matches)]
        if not all(matches):
            errors["facts"] = [i for i, hit in enumerate(matches) if not hit]
    if "elements" not in label:
        return counts, errors

    expected = label["elements"]
    source = list(blocks(expected))
    words = " ".join(source).split()
    # Exact text and relative order are independent. Compare order on shared words.
    if Counter(source) != Counter(output) or any(
            "rows" in el and el["text"] != "\n".join(" | ".join(row) for row in el["rows"])
            for el in actual):
        errors["text"] = True
    common = Counter(words) & Counter(read)

    def shared(tokens):
        left = common.copy()
        for word in tokens:
            if left[word]:
                left[word] -= 1
                yield word

    if list(shared(words)) != list(shared(read)):
        errors["order"] = True
    missing = []
    for op, a, b, c, d in SequenceMatcher(None, words, read, autojunk=False).get_opcodes():
        if op in ("delete", "replace"):
            missing.extend(words[a + d-c:b])
    # Tokens that moved to another position were not dropped.
    missing = list((Counter(missing) & (Counter(words) - Counter(read))).elements())
    if missing:
        errors["dropped_words"] = missing

    cells, owners = [], []
    for i, ref in enumerate(expected):
        el = actual[i] if i < len(actual) else {}
        if owner_fields(ref) or "bbox" in ref:
            owner = located(el, ref)
            if "critical" in label and "text" in ref:
                owner = owner and el.get("text") == ref["text"]
            owners.append(owner)
        if "list_ordinal" in ref and ref["list_ordinal"] != el.get("list_ordinal"):
            errors.setdefault("ordinal", []).append(i)
        if "rows" not in ref:
            continue
        for r, row in enumerate(ref["rows"]):
            for c, value in enumerate(row):
                rows = el.get("rows", [])
                good = (el.get("type") == "table" and located(el, ref)
                        and r < len(rows) and c < len(rows[r]) and rows[r][c] == value)
                if "addresses" in ref:
                    records = el.get("cells", [])
                    good = (good and c < len(records) and records[c].get("cell") == ref["addresses"][c]
                            and records[c].get("value") == value)
                cells.append(good)
                if not good:
                    errors.setdefault("cells", []).append([i, r, c])

    # Critical review marks are keyed to the recognized token (including a
    # misreading) and the ink box on the source page. Keep corrections visible.
    marks = [(el.get("page"), mark) for el in actual for mark in el.get("ocr_review", [])]
    review = []
    for target in label.get("review", []):
        index = target["word"]
        review.append(index < len(read) and any(
            page == target["page"] and mark["text"] == read[index]
            and near(mark["bbox"], target["bbox"]) for page, mark in marks))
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
            return {"outcome": "pass", "status": "failed", "matched": {"expected_errors": [1, 1]}}
        return {"outcome": "failure", "reason": exc.code}
    if label.get("error"):
        return {"outcome": "failure", "status": doc["status"], "errors": {"expected_error": True}}
    counts, errors = score(label, doc)
    fmt = label.get("format", Path(name).suffix[1:])
    if doc["format"] != fmt and not (
        fmt == "application/vnd.wordperfect" and doc["format"].startswith(fmt + "; version=")
    ):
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
        key = labels[name].get("format", Path(name).suffix[1:]) + "/" + labels[name]["language"]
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

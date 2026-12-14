"""Check sealed inputs offline before running either reader, or create synthetic practice files."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))

from quality.holdout import load_holdout
from quality.lean_parity import eligible


def practice_cases():
    """Stable byte strings keep the practice seal identical on Windows and Linux."""
    yield "practice-a.csv", b"Ref,Total\n0004,-21.50\n0005,21.50\n", {
        "elements": [{"rows": [["Ref", "Total"], ["0004", "-21.50"], ["0005", "21.50"]]}],
        "ids": ["0004", "0005"], "amounts": ["-21.50", "21.50"],
    }
    yield "practice-b.jsonl", b'{"row":"first"}\ninvalid\n{"row":"last"}\n', {
        "status": "partial",
        "elements": [{"line": 1, "text": '{"row":"first"}'}, {"line": 3, "text": '{"row":"last"}'}],
        "warnings": ["Skipped invalid JSON on source line 2."],
    }
    yield "practice-c.json", b'{"sum": }', {"error": "damaged"}
    yield "practice-d.txt", b"Delivery complete.\n\nReceived by the desk.", {
        "critical": False, "facts": [{"text": "Delivery complete"}, {"text": "Received by the desk"}],
    }


def make_practice(directory):
    """Create a fresh rehearsal folder without opening any private holdout."""
    if directory.resolve().is_relative_to(HERE.parents[1]):
        raise ValueError("Use a new practice directory outside the checkout.")
    directory.mkdir(parents=True, exist_ok=False)
    sources = directory / "practice" / "sources"
    sources.mkdir(parents=True)
    labels = {}
    for name, data, expectations in practice_cases():
        (sources / name).write_bytes(data)
        labels[name] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "producer": "synthetic practice only", "language": "en", "critical": True,
            **expectations,
        }
    manifest = (json.dumps(labels, indent=2) + "\n").encode()
    (sources.parent / "manifest.json").write_bytes(manifest)
    (directory / "screen_reader.md").write_bytes((HERE / "screen_reader.md").read_bytes())
    (directory / "pages.txt").write_bytes(b"\n\n".join(f"Section {i}".encode() for i in range(1, 131)))
    (directory / "long.txt").write_bytes(b"Start. " + b"Sample " * 43000 + b"End.")
    return {"practice_only": True, "manifest_sha256": hashlib.sha256(manifest).hexdigest()}


def check_sources():
    """Report case numbers only. Never parse a document or reproduce private metadata."""
    labels, sources, seal = load_holdout()
    if len({Path(name).stem.casefold() for name in labels}) != len(labels):
        raise ValueError("Choose one encoding per source.")
    practice = {hashlib.sha256(data).hexdigest() for _, data, _ in practice_cases()}
    problems = {}
    shared, omitted, synthetic = [], [], []
    for number, (name, label) in enumerate(labels.items(), 1):
        key = f"case-{number:03}"
        (shared if eligible(name, label) else omitted).append(key)
        if label["sha256"] in practice:
            synthetic.append(key)
        path = sources / name
        try:
            if not path.is_file() or path.is_symlink():
                problems[key] = "missing or not a regular file"
                continue
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != label["sha256"]:
                    problems[key] = "checksum mismatch"
        except OSError:
            problems[key] = "unreadable"
    return {
        "manifest_sha256": seal,
        "cases": len(labels),
        "critical": sum(label["critical"] for label in labels.values()),
        "lean_cases": shared,
        "omitted_from_lean": omitted,
        "practice_cases": synthetic,
        "source_problems": problems,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--make-practice", type=Path, metavar="NEW_DIRECTORY",
                        help="Create four invented cases and keyboard exercises outside the checkout.")
    args = parser.parse_args(argv)
    try:
        report = make_practice(args.make_practice) if args.make_practice else check_sources()
    except FileExistsError:
        parser.error("Choose a new directory. Existing files have been preserved.")
    except (OSError, RuntimeError, UnicodeError, json.JSONDecodeError):
        parser.error("Cannot access the practice folder or read the sealed inputs. Check paths and JSON.")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return int(bool(report.get("source_problems")))


if __name__ == "__main__":
    sys.exit(main())

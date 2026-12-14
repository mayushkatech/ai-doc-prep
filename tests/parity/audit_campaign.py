"""Verify a numbered replay against its frozen source and label evidence."""

import argparse
import json
from collections import Counter
from hashlib import file_digest
from pathlib import Path

from campaign_wave import is_holdout
from reviewed_pdf_labels import revise_expected


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def source_checks(score):
    return score.get("aidocprep_source", score.get("folio_source", {}))


def specimens(score):
    return score.get("specimens", {"": score})


def reviewed_labels(key, original, replay, previous, folder):
    if previous is None or replay["input_sha256"] != original["input_sha256"]:
        return False
    path = previous / "gold.json"
    if digest(path) != original["gold_sha256"]:
        return False
    old = read(path)
    expected = revise_expected(key.split("/", 1)[0], original["input_sha256"], old["kind"], old["expected"])
    return expected != old["expected"] and read(folder / "gold.json") == {**old, "expected": expected}


def check_frozen(key, original, replay, folder, previous=None):
    problems = []
    for field in ("input_sha256", "gold_sha256"):
        if replay[field] != original[field] and (field != "gold_sha256" or
                not reviewed_labels(key, original, replay, previous, folder)):
            problems.append((key, f"changed {field}"))
    artifacts = {"gold.json", "score.json", "folio.json", "aidocprep.json",
                 "observation.json", "reference.json", "workspace.mime"}
    files = [entry for entry in folder.iterdir() if entry.is_file() and entry.name not in artifacts]
    if len(files) != 1 or digest(files[0]) != replay["input_sha256"]:
        problems.append((key, "input digest"))
    if digest(folder / "gold.json") != replay["gold_sha256"]:
        problems.append((key, "annotation digest"))
    if "request" in replay:
        recorded = read(folder / "observation.json").get("request")
        if (recorded != replay["request"]
                or len(files) != 1 or recorded["filename"] != files[0].name
                or ("request" in original and original["request"] != recorded)):
            problems.append((key, "request identity"))
        if replay["request"]["endpoint"] == "workspace" and not (folder / "workspace.mime").is_file():
            problems.append((key, "workspace transport evidence"))
    if replay["verdict"] in {"matched", "reference discrepancy"} and not (folder / "reference.json").is_file():
        problems.append((key, "reference evidence"))
    labels = source_checks(replay)
    problems.extend((key, f"lost assertion: {name}") for name, passed in source_checks(original).items()
                    if passed and not labels.get(name))
    return problems


def audit(index, baseline, *, workspace):
    actual = read(index)
    expected = read(baseline)
    cases = Counter()
    per_format = {}
    release_files = {}
    source_mismatches, blocked, pending, problems, revised_labels = [], [], [], [], []
    checks = 0
    for key, prior_record in expected.items():
        if "evidence" not in prior_record:
            continue
        fmt, number = key.split("-")
        tally = per_format.setdefault(fmt, Counter())
        tally["planned"] += 1
        current = actual.get(key, {"verdict": "unrun"})
        tally[current["verdict"]] += 1
        if current["verdict"] == "unrun":
            pending.append(key)
            continue
        prior_path = (baseline.parent / prior_record["evidence"]).resolve()
        replay_path = (index.parent / current["evidence"]).resolve()
        prior, replay = read(prior_path), read(replay_path)
        tally["executed"] += 1
        tally["held_out"] += 193 <= int(number) <= 200 or 397 <= int(number) <= 404 or is_holdout(int(number))
        if any(not all(source_checks(part).values()) or not source_checks(part)
               for part in [replay, *specimens(replay).values()]):
            source_mismatches.append(key)
        else:
            tally["source_pass"] += 1
        if current["verdict"] == "blocked":
            blocked.append(key)
        env = replay_path.parent.parent / "environment.json"
        if env not in release_files:
            release_files[env] = read(env)["source_hashes"]
        if specimens(prior).keys() != specimens(replay).keys():
            problems.append((key, "specimen set changed"))
        if "specimens" in prior:
            problems.extend((key, f"lost combined assertion: {name}")
                            for name, ok in source_checks(prior).items()
                            if ok and not source_checks(replay).get(name))
        for tag, observed in specimens(replay).items():
            original = specimens(prior).get(tag)
            if original is not None:
                specimen = key + ("/" + tag if tag else "")
                errors = check_frozen(specimen, original, observed, replay_path.parent / tag,
                                      prior_path.parent / tag)
                if not errors and original["gold_sha256"] != observed["gold_sha256"]:
                    revised_labels.append(specimen)
                problems.extend(errors)
                checks += 1
    if release_files:
        snapshots = list(release_files.values())
        current = snapshots[0]
        if any(snapshot != current for snapshot in snapshots[1:]):
            problems.append(("integration", "mixed candidate revisions"))
        product = {name: sha for name, sha in current.items() if name in {"app.py", "converter.py", "requirements.txt"}
                   or name.startswith(("parsers/", "aidocprep/", "web/schemas/"))}
        changed = [name for name, sha in product.items()
                   if not (workspace / name).is_file() or digest(workspace / name) != sha]
        if changed:
            problems.append(("integration", f"workspace product files differ: {', '.join(changed)}"))
    for tally in per_format.values():
        cases.update(tally)
    if not cases:
        problems.append(("integration", "baseline contains no frozen observations"))
    return {
        "totals": dict(cases), "formats": dict(per_format),
        "rehashed_specimens": checks, "source_mismatches": source_mismatches,
        "blocked": blocked, "unrun": pending, "evidence_problems": problems,
        "reviewed_labels": revised_labels,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    report = audit(args.index, args.baseline, workspace=args.workspace)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"totals": report["totals"], "rehashed_specimens": report["rehashed_specimens"],
                      "source_mismatches": len(report["source_mismatches"]), "blocked": len(report["blocked"]),
                      "unrun": len(report["unrun"]), "evidence_problems": len(report["evidence_problems"])}, indent=2))
    return int(any(report[key] for key in ("source_mismatches", "blocked", "unrun", "evidence_problems")))


if __name__ == "__main__":
    raise SystemExit(main())

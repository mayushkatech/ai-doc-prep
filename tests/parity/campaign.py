"""Index the latest recorded observation per planned ID without counting retries twice."""

import json
import os
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

import campaign_wave
import next_wave
import wave_405
import wave_605
import wave_805
from api_cases import PLANS, ROOT
from fieldwork_track import ids as extension_ids
from visual_track_holdout import MANIFEST, label_identity, reviewed_anchors

BASE = ROOT / ".runtime/parity"
VERDICTS = ["matched", "reference discrepancy", "source-only pass", "AIDocPrep mismatch", "blocked"]


def main(reports=None, output=BASE):
    output = output.resolve()
    planned = {}
    for path in sorted(PLANS.glob("*.md")):
        ids = re.findall(r"^\| ([A-Z0-9]+-\d{3}) \|", path.read_text(encoding="utf-8"), re.MULTILINE)
        if ids != [f"{path.stem.upper()}-{i:03}" for i in range(1, 201)]:
            raise ValueError(f"Checklist is missing or repeating a row in {path}")
        planned[path.stem.upper()] = ids
    for key in [*sorted(extension_ids()), *next_wave.planned(), *wave_405.planned(), *wave_605.planned(),
                *wave_805.planned(), *campaign_wave.planned()]:
        fmt, number = key.split("-")
        if fmt not in planned or int(number) != len(planned[fmt]) + 1:
            raise ValueError(f"Extension is disconnected from the numbered checklist at {key}")
        planned[fmt].append(key)
    reviewed = {}
    if reports is None and MANIFEST.is_file():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        for key, review in manifest.get("label_corrections", {}).items():
            spec = manifest["cases"][key]
            anchors = reviewed_anchors(key, spec["anchors"], review)
            reviewed[key] = label_identity(dict(spec, anchors=anchors))
    latest = {}
    history = (BASE / "runs").glob("*/report.json") if reports is None else reports
    for report in sorted({path.resolve() for path in history}, key=lambda path: path.parent.name):
        for record in json.loads(report.read_text(encoding="utf-8"))["cases"]:
            key = record["case"]
            if key not in planned.get(key.split("-")[0], []):
                raise ValueError(f"Unplanned case {key} in {report}")
            verdict = record["verdict"]
            if verdict == "Folio mismatch":
                verdict = "AIDocPrep mismatch"
            if verdict not in VERDICTS:
                raise ValueError(f"Unknown verdict {verdict} for {key}")
            if key in reviewed:
                gold_path = report.parent / key / "gold.json"
                if not gold_path.is_file():
                    continue
                raw_gold = gold_path.read_bytes()
                if sha256(raw_gold).hexdigest() != record.get("gold_sha256"):
                    continue
                gold = json.loads(raw_gold)
                if gold["kind"] != "vision-holdout" or label_identity(gold["expected"]) != reviewed[key]:
                    continue
            checks = record["aidocprep_source"] if "aidocprep_source" in record else record["folio_source"]
            latest[key] = {"verdict": verdict, "aidocprep_pass": bool(checks) and all(checks.values()),
                           "evidence": Path(os.path.relpath(report.parent / key / "score.json", output)).as_posix()}
    description = ("Each row counts the latest completed observation for each numbered case across runs. "
            "Receipts with source-reviewed annotations count observations that used those annotations. "
            "Follow its evidence link in the JSON index for the exact software and fixture revision. "
            "An integrated qualification requires a replay on the final candidate." if reports is None else
            "Each row counts only the observations from this integration run. The JSON index links "
            "each case to its assertions, fixture digest and parser evidence.")
    rows = ["# Document benchmark coverage", "", description, "",
            "| Format | Executed | AIDocPrep source pass | Matched | Reference discrepancy | Source-only pass | AIDocPrep mismatch | Blocked | Unrun | Original holdouts executed | 205–404 holdouts executed | Campaign holdouts executed |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    def row(name, keys):
        seen = [k for k in keys if k in latest]
        counts = Counter(latest[k]["verdict"] for k in seen)
        numbers = [len(seen), sum(latest[k]["aidocprep_pass"] for k in seen), *(counts[v] for v in VERDICTS),
                   len(keys)-len(seen), sum(193 <= int(k.partition("-")[2]) <= 200 for k in seen),
                   sum(next_wave.HOLDOUT_FIRST <= int(k.partition("-")[2]) <= next_wave.LAST for k in seen),
                   sum(campaign_wave.is_holdout(int(k.partition("-")[2])) for k in seen)]
        return "| " + " | ".join([name, *map(str,numbers)]) + " |"
    rows.append(row("**Total**", [k for ids in planned.values() for k in ids]))
    rows.extend(row(fmt, ids) for fmt,ids in planned.items())
    (output / "campaign.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    index = {key: latest.get(key, {"verdict": "unrun"}) for ids in planned.values() for key in ids}
    (output / "campaign.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    print(rows[6])


if __name__ == "__main__":
    main()

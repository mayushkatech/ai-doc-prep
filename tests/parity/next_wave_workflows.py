"""Exercise the same native feature at the upload and export boundaries."""

from copy import deepcopy
from dataclasses import replace
from zipfile import ZIP_DEFLATED

from fieldwork_track import fact
from fixtures import PairedCase, archive


def bundle(key, children, *, prelude=(), recover=False, workspace=None):
    from next_wave import specimen

    inputs, facts, stories, excluded, cells, revisions = [], [], [], [], [], []
    if prelude:
        inputs.append(("opening.txt", "\n\n".join(prelude).encode(), ZIP_DEFLATED))
    if recover:
        inputs.append(("unavailable.txt", b"", ZIP_DEFLATED))
    for filename, case in children:
        inputs.append((filename, case.data, ZIP_DEFLATED))
        for options, labels in ((facts, case.gold["facts"]), (stories, case.gold.get("story_facts", []))):
            for label in labels:
                field = label["fields"]
                path = [filename, *field.get("source_path", [])]
                options.append({**label, "fields": {**field, "source_path": path}})
        for cell in case.gold.get("grid", {}).get("cells", []):
            cells.append({**cell, "source_path": [filename]})
        if "revisions" in case.gold:
            revisions.append([filename, case.gold["revisions"]])
        excluded.extend(case.gold.get("absent", []))
    if recover or workspace is not None:
        inputs.append(("receipt.txt", b"BUNDLE CONFIRMED", ZIP_DEFLATED))
        facts.append(fact("BUNDLE CONFIRMED", source_path=["receipt.txt"]))
    options = {"workspace": workspace} if workspace is not None else {}
    if stories:
        options["story_facts"] = stories
    result = specimen(key, archive(inputs), "Preserved native feature through a local archive",
                      "Original format producer and ZIP container", format="zip",
                      facts=facts, absent=excluded, cells_include=cells, nested_revisions=revisions, **options)
    result.filename = key + ".zip"
    result.status = "partial" if recover or any(case.status == "partial" for _, case in children) else "complete"
    result.warning = "unavailable.txt (empty)" if recover else ""
    if workspace is not None:
        result.endpoint = "workspace"
    return result


def execute(key, probe, build, first_marker, second_marker):
    from next_wave import specimen

    extension = key.split("-")[0].lower()
    primary = build(first_marker)
    child_path = f"published/report.{extension}"
    if probe == 0:
        second = build(second_marker)
        nested = bundle(key, [(child_path, primary), (f"secondary/report.{extension}", second)])
        return PairedCase(key, {"direct": primary, "nested": nested})
    if probe == 1:
        return bundle(key, [(child_path, primary)], recover=True)
    if probe == 2:
        full = replace(primary, endpoint="convert", gold=deepcopy(primary.gold))
        full.gold["shared"] = []
        target = next((item["text"] for item in reversed(primary.gold["facts"])
                       if item["text"] and len(item["text"]) < 100), None)
        if not target:
            target = next((cell["value"] for cell in primary.gold.get("grid", {}).get("cells", [])
                           if isinstance(cell["value"], str) and 3 <= len(cell["value"]) < 100), None)
        if target:
            full.gold["html_visible"] = [" ".join(target.split())] if " " not in target else [target.strip()]
        return PairedCase(key, {"canonical": primary, "convert": full})
    if probe in {3, 4}:
        prelude = [f"Checklist paragraph {i:03}" for i in range(1, 121)] if probe == 3 else [
            "Opening record", "B" * (256 * 1024), "Prior document overflow"]
        return bundle(key, [(child_path, primary)], prelude=prelude, workspace={
            "preview_count": 120 if probe == 3 else 1,
            "included": [prelude[0]], "late": ["BUNDLE CONFIRMED"],
        })
    if probe == 5:
        alias = replace(primary, filename=f"Alternate approved record.{extension.upper()}", gold=deepcopy(primary.gold))
        alias.gold["source"] = alias.filename
        alias.gold["shared"] = []
        return PairedCase(key, {"original": primary, "alias": alias})
    if probe == 6:
        peer = replace(build(second_marker), filename=primary.name)
        if peer.data == primary.data:
            raise ValueError("The two separately labelled documents must have different payloads")
        return PairedCase(key, {"first": primary, "second": peer})
    rejected = specimen(key, b"", "An empty upload ahead of a complete document",
                        "Empty upload control", error=[422, "empty"])
    return PairedCase(key, {"first": replace(rejected, status="failed"), "next": primary})

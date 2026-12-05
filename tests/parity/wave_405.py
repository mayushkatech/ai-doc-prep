"""Cases 405–604: native features exercised through eight public workflows."""

from dataclasses import replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from functools import lru_cache
from zipfile import ZIP_DEFLATED

from bs4 import BeautifulSoup

import next_wave
from api_cases import FORMATS
from fixtures import archive

FIRST, LAST = 405, 604
WORKFLOWS = (
    "canonical upload", "Unicode-named HTML export", "workspace export",
    "ZIP sibling ownership", "RFC 2231 MIME attachment", "ZIP omission recovery",
    "MIME attachment inside ZIP", "workspace member past its preview limit",
)
BEFORE, AFTER = "Archive intake checkpoint", "Archive release checkpoint"
SUBJECT, BODY = "Transport receipt checklist", "Transport receipt body."


def planned():
    return tuple(f"{fmt}-{number}" for fmt in FORMATS for number in range(FIRST, LAST + 1))


def zip_bytes(*members):
    return archive([(name, data, ZIP_DEFLATED) for name, data in members])


def email_bytes(filename, data):
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = "records@example.invalid"
    message["Subject"] = SUBJECT
    message.set_content(BODY)
    message.add_attachment(data, maintype="application", subtype="octet-stream", filename=filename)
    message.set_boundary("aidocprep-405-attachment")
    raw = message.as_bytes()
    part, = BytesParser(policy=policy.default).parsebytes(raw).iter_attachments()
    assert part.get_filename() == filename and part.get_payload(decode=True) == data
    return raw


@lru_cache(maxsize=32)
def native(fmt, group, variant):
    from wave_405_office import BUILDERS as office
    from wave_405_text import BUILDERS as text
    from wave_405_visual import BUILDERS as visual

    builders = text | office | visual
    if builders.keys() != set(FORMATS):
        raise ValueError("Cases 405–604 require a native producer for every format")
    return builders[fmt](fmt, group, variant)


def build(key):
    fmt, number = key.split("-")
    feature, workflow = divmod(int(number) - FIRST, len(WORKFLOWS))
    data, subject, producer, gold = native(fmt, *divmod(feature, 5))
    leaf = f"Récépissé + état #{feature + 1}.{fmt.lower()}"
    member = f"posted/{leaf}"
    outer = "mailroom/intake.eml"
    metadata = {"workflow": WORKFLOWS[workflow], "native_format": fmt.lower(),
                "shared": [], "path": [], "surrounding": []}
    status = "complete"
    name, endpoint = f"{key}.{fmt.lower()}", "document"
    if workflow == 0:
        metadata["shared"] = gold.get("shared", [])
    elif workflow == 1:
        name, endpoint = leaf, "convert"
    elif workflow == 2:
        endpoint = "workspace"
    elif workflow == 3:
        first, last = "review/intake.txt", "posted/intake.txt"
        data = zip_bytes((first, BEFORE.encode()), (member, data), (last, AFTER.encode()))
        name = f"{key}.zip"
        metadata.update(path=[member], surrounding=[[[first], BEFORE], [[last], AFTER]])
    elif workflow == 4:
        data = email_bytes(leaf, data)
        name = f"{key}.eml"
        metadata.update(path=[leaf], surrounding=[[[], BODY]])
    elif workflow == 5:
        data = zip_bytes(("empty.txt", b""), (member, data), ("release.txt", AFTER.encode()))
        name = f"{key}.zip"
        status = "partial"
        metadata.update(path=[member], surrounding=[[["release.txt"], AFTER]], after_only=True,
                        warning="empty.txt (empty)")
    elif workflow == 6:
        data = zip_bytes((outer, email_bytes(leaf, data)), ("release.txt", AFTER.encode()))
        name = f"{key}.zip"
        metadata.update(path=[outer, leaf], surrounding=[[[outer], BODY], [["release.txt"], AFTER]])
    else:
        prelude = "\n\n".join(f"Routing checkpoint {i:03}" for i in range(1, 121)).encode()
        data = zip_bytes(("routing.txt", prelude), (member, data), ("release.txt", AFTER.encode()))
        name, endpoint = f"{key}.zip", "workspace"
        metadata.update(path=[member], preview_count=120,
                        surrounding=[[["routing.txt"], "Routing checkpoint 120"], [["release.txt"], AFTER]])
    case = next_wave.specimen(key, data, subject, producer, **gold)
    case.gold.update(metadata, format=name.rsplit(".", 1)[1], source=name)
    return replace(case, kind="wave-405", filename=name, endpoint=endpoint, status=status)


def html_ids(markup):
    return [node["data-id"] for node in BeautifulSoup(markup, "html.parser").select("body [data-id]")]


def check(case, result, reference=False):
    if reference:
        return next_wave.check(case, result, True)
    gold = case.gold
    path = gold["path"]
    elements = result.get("elements", [])
    owned = []
    positions = []
    for index, element in enumerate(elements):
        owner = element.get("source_path", [])
        if owner[:len(path)] == path:
            record = dict(element)
            if path:
                child_path = owner[len(path):]
                if child_path:
                    record["source_path"] = child_path
                else:
                    record.pop("source_path")
            owned.append(record)
            positions.append(index)

    checks = next_wave.check(case, {**result, "elements": owned})
    checks["native document emits owned elements"] = bool(owned)
    if path:
        fmt = gold["native_format"]
        if fmt == "wpd":
            fmt = "application/vnd.wordperfect"
        if fmt not in {"eml", "zip", "msg", "docx", "ipynb"}:
            checks["native format retained under the transport path"] = bool(owned) and all(
                e.get("source_format", "").split(";", 1)[0] == fmt for e in owned)
        for i, (owner, expected) in enumerate(gold["surrounding"]):
            matches = [j for j, e in enumerate(elements)
                       if e.get("source_path", []) == owner and e["text"] == expected]
            before = i == 0 and not gold.get("after_only")
            checks[f"transport record {i + 1} retains its order and owner"] = (
                len(matches) == 1 and bool(positions) and
                (matches[0] < positions[0] if before else matches[0] > positions[-1]))
    if gold.get("warning"):
        checks["transport warning names missing member"] = any(
            gold["warning"] in warning for warning in result.get("warnings", []))
    if case.endpoint == "convert":
        checks["HTML retains all canonical element IDs in order"] = (
            html_ids(result.get("document_html", "")) == [e["id"] for e in elements])
    if case.endpoint == "workspace":
        workspace = result.get("workspace", {})
        preview = workspace.get("preview", {})
        count = gold.get("preview_count", len(elements))
        checks["workspace preview is the exact canonical prefix"] = (
            preview.get("elements") == elements[:count] and preview.get("element_count") == len(elements))
        checks["workspace HTML retains all canonical element IDs in order"] = (
            html_ids(workspace.get("html", "")) == [e["id"] for e in elements])
        checks["workspace preview HTML contains the bounded element IDs"] = (
            html_ids(preview.get("document_html", "")) == [e["id"] for e in elements[:count]])
    return checks

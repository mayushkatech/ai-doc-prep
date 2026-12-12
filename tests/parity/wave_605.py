"""Source-labelled document production and intake cases for IDs 605–804."""

from dataclasses import replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from functools import lru_cache

from api_cases import FORMATS
from bs4 import BeautifulSoup
from next_wave import specimen
from wave_405 import check as check_intake
from wave_405 import zip_bytes

FIRST, LAST = 605, 804
VARIANTS = 5
WORKFLOWS = ("original file", "full HTML", "forwarded mail with an unavailable attachment", "archived workspace")
INTAKE = "The regional office received this file."
CLOSE = "End of the current submission."


def planned():
    return tuple(f"{fmt}-{number}" for fmt in FORMATS for number in range(FIRST, LAST + 1))


@lru_cache(maxsize=12)
def native(fmt, feature, variant):
    from wave_605_office import BUILDERS as office
    from wave_605_text import BUILDERS as text
    from wave_605_visual import BUILDERS as visual

    builders = text | office | visual
    if builders.keys() != set(FORMATS):
        raise ValueError("Cases 605–804 require a producer for every format")
    return builders[fmt](fmt, feature, variant)


def forwarded(leaf, data):
    original = EmailMessage(policy=policy.SMTP)
    original["Subject"] = "Files from the regional office"
    original.set_content(INTAKE)
    for name, content in [(leaf, data), ("unavailable.txt", b""), ("receipt.txt", CLOSE.encode())]:
        original.add_attachment(content, maintype="application", subtype="octet-stream", filename=name)
    original.set_boundary("original-attachments-605")
    draft = EmailMessage(policy=policy.SMTP)
    draft["From"] = "registry@example.invalid"
    draft["Subject"] = "Fwd: Files from the regional office"
    draft.set_content("Please retain the source attachments.")
    draft.add_attachment(original, filename="original.eml")
    draft.set_boundary("forwarded-intake-605")
    wire = draft.as_bytes()
    mail = BytesParser(policy=policy.default).parsebytes(wire)
    inner, = mail.iter_attachments()
    attached, _, _ = inner.get_payload()[0].iter_attachments()
    assert attached.get_filename() == leaf and attached.get_payload(decode=True) == data
    return wire


def build(key):
    fmt, number = key.split("-")
    pair, workflow = divmod(int(number) - FIRST, len(WORKFLOWS))
    feature, variant = divmod(pair, VARIANTS)
    data, subject, producer, source_gold = native(fmt, feature, variant)
    gold = dict(source_gold)
    status = gold.pop("status", "complete")
    native_warning = gold.pop("warning", "")
    ext = fmt.lower()
    leaf = f"Record {feature + 1:02d} dépôt {variant + 1}.{ext}"
    name, endpoint, observed_format = f"{key}.{ext}", "document", ext
    metadata = {"workflow": WORKFLOWS[workflow], "native_format": ext, "path": [], "surrounding": [],
                "shared": []}
    warning = native_warning
    if workflow == 0:
        metadata["shared"] = gold.get("shared", [])
    elif workflow == 1:
        endpoint = "convert"
    elif workflow == 2:
        data = forwarded(leaf, data)
        name, observed_format, status = f"{key}.eml", "eml", "partial"
        metadata.update(path=["original.eml", leaf], warning="original.eml: unavailable.txt (empty)",
                        surrounding=[[["original.eml"], INTAKE], [["original.eml", "receipt.txt"], CLOSE]])
    else:
        member = f"release/{leaf}"
        large_prefix = variant == 4
        intro = INTAKE
        if large_prefix:
            # This paragraph exceeds 256 KiB after UTF-8 serialization
            # and exercises the byte cutoff with fewer than 120 elements.
            intro += "\n\n" + "é" * (128 * 1024)
            metadata["preview_count"] = 1
        data = zip_bytes(("intake.txt", intro.encode()), (member, data), ("receipt.txt", CLOSE.encode()))
        name, endpoint, observed_format = f"{key}.zip", "workspace", "zip"
        metadata.update(path=[member], surrounding=[[["intake.txt"], INTAKE], [["receipt.txt"], CLOSE]])
    case = specimen(key, data, subject, producer, **gold)
    case.gold.update(metadata, source=name, format=observed_format)
    return replace(case, kind="wave-605", filename=name, endpoint=endpoint, status=status, warning=warning)


def export_text_matches(markup, elements):
    nodes = BeautifulSoup(markup, "html.parser").select("body [data-id]")
    if len(nodes) != len(elements):
        return False

    def normalized(text):
        return " ".join(text.split())

    for node, record in zip(nodes, elements):
        if node.get("data-id") != record["id"]:
            return False
        if record.get("source_path") and node.get("data-source-path") != " / ".join(record["source_path"]):
            return False
        if record["type"] == "table":
            cells = [[normalized(cell.get_text()) for cell in row.find_all(["td", "th"], recursive=False)]
                     for row in node.find_all("tr")]
            if cells != [[normalized(cell) for cell in row] for row in record["rows"]]:
                return False
        else:
            text = "".join(string for string in node.strings
                           if string.find_parent(attrs={"data-id": True}) is node)
            if normalized(text) != normalized(record["text"]):
                return False
    return True


def check(case, result, reference=False):
    checks = check_intake(case, result, reference)
    if reference:
        return checks
    if case.endpoint in {"convert", "workspace"}:
        html = result.get("document_html", "") if case.endpoint == "convert" else result.get("workspace", {}).get("html", "")
        checks["export retains element text, matrix cells, and owner paths"] = export_text_matches(html, result.get("elements", []))
    if pages := case.gold.get("ocr_pages"):
        path = case.gold["path"]
        checks["OCR page or frame order"] = list(dict.fromkeys(
            e.get("page") for e in result.get("elements", [])
            if e.get("source_path", [])[:len(path)] == path and e.get("method") == "ocr"
        )) == pages
    return checks

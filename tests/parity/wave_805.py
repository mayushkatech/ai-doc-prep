"""Cases 805–1004 cover source composition, renamed uploads and archive handoffs."""

from dataclasses import replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from functools import lru_cache

from api_cases import FORMATS
from bs4 import BeautifulSoup
from next_wave import specimen
from wave_405 import zip_bytes
from wave_605 import check as check_intake

FIRST, LAST = 805, 1004
VARIANTS = 5
WORKFLOWS = ("canonical source", "renamed HTML export", "mail with a related body", "workspace archive handoff")
BEFORE, AFTER = "Current packet manifest", "Signed transfer receipt"
ALIASES = {"JPEG": "jpg", "TIFF": "tif", "HTML": "htm", "MD": "markdown", "TXT": "log",
           "JSONL": "ndjson", "WPD": "wp", "EML": "mhtml"}
SIGNATURES = frozenset(["BMP", "DOC", "DOCX", "EPUB", "GIF", "HEIC", "JPEG", "MSG", "ODP", "ODS", "ODT", "PDF", "PNG", "PPT", "PPTX", "RTF", "TIFF", "WEBP", "WPD", "XLS", "XLSB", "XLSX", "XML", "ZIP"])


def planned():
    return tuple(f"{fmt}-{number}" for fmt in FORMATS for number in range(FIRST, LAST + 1))


@lru_cache(maxsize=12)
def native(fmt, feature, variant):
    from wave_805_office import BUILDERS as office
    from wave_805_text import BUILDERS as text
    from wave_805_visual import BUILDERS as visual

    builders = text | office | visual
    if builders.keys() != set(FORMATS):
        raise ValueError("Cases 805–1004 require a native source producer for every format")
    return builders[fmt](fmt, feature, variant)


def related_mail(leaf, data):
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = "dispatch@example.invalid"
    message["Subject"] = "Part dispatch register"
    message.make_related()
    message.set_boundary("aidocprep-805-related")
    message.set_param("start", "<current@example.invalid>")
    stale = EmailMessage(policy=policy.SMTP)
    stale.set_content("Superseded dispatch cover")
    stale["Content-ID"] = "<previous@example.invalid>"
    message.attach(stale)
    head = EmailMessage(policy=policy.SMTP)
    head.set_content("<p>Current dispatch cover</p>", subtype="html", cte="quoted-printable")
    head["Content-ID"] = "<current@example.invalid>"
    message.attach(head)
    message.add_attachment(data, maintype="application", subtype="octet-stream", filename=leaf)
    message.add_attachment(AFTER.encode(), maintype="text", subtype="plain", filename="signed.txt")
    message.set_boundary("aidocprep-805-mail")
    source = message.as_bytes()
    checked = BytesParser(policy=policy.default).parsebytes(source)
    attachments = [part for part in checked.walk() if part.get_filename() == leaf]
    assert len(attachments) == 1 and attachments[0].get_payload(decode=True) == data
    return source


def build(key):
    fmt, number = key.split("-")
    pair, workflow = divmod(int(number) - FIRST, len(WORKFLOWS))
    feature, variant = divmod(pair, VARIANTS)
    data, subject, producer, source_gold = native(fmt, feature, variant)
    gold = dict(source_gold)
    status = gold.pop("status", "complete")
    warning = gold.pop("warning", "")
    large_export = gold.pop("large_export", False)
    ext = fmt.lower()
    leaf = f"Inventory {feature + 1:02d} – édition {variant + 1}.{ext}"
    name, endpoint, observed_format = f"{key}.{ext}", "document", ext
    metadata = {"workflow": WORKFLOWS[workflow], "native_format": ext, "path": [], "surrounding": [],
                "shared": []}
    if workflow == 0:
        metadata["shared"] = gold.get("shared", [])
    elif workflow == 1:
        endpoint = "convert"
        suffix = ALIASES.get(fmt, "download" if fmt in SIGNATURES else ext.upper())
        name = f"Réception + contrôle #{variant + 1}.{suffix}"
        if suffix == "download":
            metadata["rename_warning"] = ".download"
    elif workflow == 2:
        data = related_mail(leaf, data)
        name, observed_format = f"{key}.mhtml", "eml"
        metadata.update(path=[leaf], surrounding=[[[], "Current dispatch cover"], [["signed.txt"], AFTER]],
                        transport_excluded="Superseded dispatch cover")
    else:
        entry = f"release/{leaf}"
        carton = "dispatch/packet.zip"
        package = zip_bytes((entry, data))
        lead = BEFORE.encode()
        if variant == 4:
            # The source enters the archive after a real UTF-8 export boundary.
            lead += ("\n\n" + "é" * (128 * 1024)).encode()
        data = zip_bytes(("manifest.txt", lead), (carton, package), ("receipt.txt", AFTER.encode()))
        name, endpoint, observed_format = f"{key}.zip", "workspace", "zip"
        metadata.update(path=[carton, entry], surrounding=[[["manifest.txt"], BEFORE], [["receipt.txt"], AFTER]])
        if variant == 4 or large_export:
            metadata["preview_count"] = 1
    case = specimen(key, data, subject, producer, **gold)
    case.gold.update(metadata, source=name, format=observed_format)
    return replace(case, kind="wave-805", filename=name, endpoint=endpoint, status=status, warning=warning)


def check(case, result, reference=False):
    checks = check_intake(case, result, reference)
    if reference:
        return checks
    elements = result.get("elements", [])
    gold = case.gold
    if suffix := gold.get("rename_warning"):
        checks["filename mismatch explained"] = any(suffix in warning for warning in result.get("warnings", []))
    if decoy := gold.get("transport_excluded"):
        checks["unselected related body excluded"] = all(decoy not in e["text"] for e in elements)
    if case.endpoint in {"convert", "workspace"}:
        workspace = result.get("workspace", {})
        html = result.get("document_html", "") if case.endpoint == "convert" else workspace.get("html", "")
        nodes = BeautifulSoup(html, "html.parser").select("body [data-id]")
        attrs = ("page", "sheet", "slide", "cell", "part", "line")
        checks["export retains source location attributes"] = len(nodes) == len(elements) and all(
            node.get(f"data-{attr}") == str(e[attr])
            for node, e in zip(nodes, elements) for attr in attrs if attr in e)
    return checks

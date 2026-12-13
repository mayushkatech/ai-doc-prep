"""Intake source recipes and transport contracts for cases 1015–1204."""

import json
from dataclasses import replace
from email import policy
from email.message import EmailMessage
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED

from api_cases import ROOT
from fixtures import PairedCase, archive
from wave_405 import email_bytes, zip_bytes
from wave_405 import native as native_405
from wave_605 import native as native_605
from wave_805 import native as native_805

PUBLIC = {
    "BMP": ("feyn.bmp", "paragraph", "Caltech"),
    "CSV": ("iris.csv", "table", "virginica"),
    "DOC": ("gov-000001.doc", "paragraph", "DA 05-2340"),
    "DOCX": ("annotation-formatting.docx", "paragraph", "hello"),
    "EML": ("release.eml", "message_headers", "[PATCH] Python 3.12.0"),
    "EPUB": ("accessible.epub", "heading", "Colophon"),
    "GIF": ("feyn.gif", "paragraph", "Caltech"),
    "HTML": ("rfc8259.html", "code", "JavaScript Object Notation"),
    "IPYNB": ("upstream.ipynb", "heading", "nbconvert latex test"),
    "JPEG": ("feyn.jpeg", "paragraph", "Caltech"),
    "JSON": ("package.json", "record", "vega-lite"),
    "JSONL": ("people.jsonl", "record", "Michael"),
    "MD": ("pandas.md", "heading", "pandas: powerful Python data analysis toolkit"),
    "MSG": ("test-outlook.msg", "field", "Nouvel utilisateur"),
    "ODP": ("LibreOfficeImpress_odp_1.3.odp", "paragraph", "An example Impress file"),
    "ODS": ("stock.ods", "form_control", "Add Company"),
    "ODT": ("odf-spec.odt", "paragraph", "OASIS Standard"),
    "PDF": ("rfc9457.pdf", "paragraph", "Problem Details for HTTP APIs"),
    "PNG": ("feyn.png", "paragraph", "Caltech"),
    "PPT": ("gov-000290.ppt", "paragraph", "Eastern Region Laboratory"),
    "PPTX": ("bar-chart.pptx", "table", "1st Qtr"),
    "RTF": ("gov-000117.rtf", "paragraph", "END OF SECTION"),
    "TIFF": ("feyn.tiff", "paragraph", "Caltech"),
    "TSV": ("unemployment.tsv", "table", "72153"),
    "TXT": ("rfc4180.txt", "paragraph", "Shafranovich"),
    "WEBP": ("feyn.webp", "paragraph", "Caltech"),
    "WPD": ("wordperfect.wpd", "paragraph", "APPENDIX"),
    "XLS": ("testEXCEL.xls", "table", "Numbers and their Squares"),
    "XLSB": ("test-columnar.xlsb", "table", "Square of the Record Number"),
    "XLSX": ("SimpleWithComments.xlsx", "comment", "third cell"),
    "XML": ("rfc9651.xml", "field", "Structured Field Values for HTTP"),
    "ZIP": ("currencies.zip", "heading", "ISO 4217 Currency Codes"),
}
BASELINE = ROOT / ".runtime/parity/integrations/wave-805-full/qualified/campaign.json"


@lru_cache(maxsize=1)
def corpus_sources():
    return json.loads((ROOT / "tests/corpus_sources.json").read_bytes())


@lru_cache(maxsize=1)
def baseline():
    return json.loads(BASELINE.read_bytes())


def public_native(fmt):
    from fieldwork_track import fact

    if fmt == "ORG":
        lines = ("Public hearing agenda", "Decision register", "Continuation dated Tuesday")
        return (f"* {lines[0]}\n{lines[1]}\n\n** {lines[2]}\n".encode(), "Meeting agenda with nested heading",
                "Independently authored Org outline", {"facts": [fact(line) for line in lines]})
    if fmt == "RST":
        heading = "Exhibit inventory"
        data = (f"{heading}\n{'=' * len(heading)}\n\nReceiving copy.\n\n"
                ".. rubric:: Custodian sign-off\n\nCounterpart retained by the archivist.\n").encode()
        return (data, "Inventory with a separate rubric", "Independently authored reStructuredText",
                {"facts": [fact(heading), fact("Receiving copy."), fact("Counterpart retained by the archivist.")]})
    original = "PNG" if fmt == "HEIC" else fmt
    name, kind, phrase = PUBLIC[original]
    meta = corpus_sources()[name]
    path = ROOT / meta["local"] if "local" in meta else ROOT / ".runtime/corpus/files" / name
    data = path.read_bytes()
    if sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError(f"Public source digest changed for {name}")
    if fmt == "HEIC":
        from PIL import Image
        from pillow_heif import from_pillow

        with Image.open(BytesIO(data)) as image:
            buffer = BytesIO()
            from_pillow(image.convert("RGB")).save(buffer, quality=94)
            data = buffer.getvalue()
    return data, f"Public document {name}", f"Public corpus source {name}", {
        "at_least": [{"type": kind, "text": phrase}], "provenance": meta,
    }


@lru_cache(maxsize=40)
def development(fmt, profile):
    if profile == 0:
        return public_native(fmt)
    if profile < 6:
        return native_405(fmt, profile - 1, 2)
    if profile < 11:
        return native_605(fmt, profile - 6, 3)
    return native_805(fmt, profile - 10, 1)


@lru_cache(maxsize=12)
def independent(fmt):
    """Draw on the source families reserved in the earlier qualification.

    The source truths were published before this campaign. The intake packets
    below combine them in new ways and are exercised as holdouts for that composition.
    """
    from run import frozen_case

    accepted = []
    seen = set()
    for number in (*range(397, 405), *range(205, 397)):
        prior = f"{fmt}-{number}"
        score = BASELINE.parent / baseline()[prior]["evidence"]
        record = frozen_case(prior, score)
        options = record.specimens.values() if isinstance(record, PairedCase) else [record]
        for specimen in options:
            gold = specimen.gold
            if specimen.kind != "next-wave" or specimen.status != "complete" or specimen.endpoint != "document":
                continue
            kind = gold.get("format", Path(specimen.name).suffix[1:]).split(";", 1)[0]
            if kind not in {fmt.lower(), "application/vnd.wordperfect"} or not (gold["facts"] or any(
                    name in gold for name in ("projection", "matrices", "page_text", "grid", "revisions"))):
                continue
            subject = gold["subject"]
            if subject in seen:
                continue
            seen.add(subject)
            contract = {k: v for k, v in gold.items() if k not in {"source", "format", "workflow", "shared", "workspace"}}
            contract["provenance"] = {"accepted_case": prior, "source_sha256": sha256(specimen.data).hexdigest()}
            accepted.append((specimen.data, subject, specimen.producer, contract))
            break
        if len(accepted) == 8:
            return tuple(accepted)
    raise ValueError(f"Eight independently labelled intake subjects are required for {fmt}, found {len(accepted)}")


def styled_mail(leaf, data):
    body = EmailMessage(policy=policy.SMTP)
    body["From"] = "registry@example.invalid"
    body.set_content("The plain fallback is for old mail clients.")
    body.add_alternative('<p><strong>Final handoff memorandum</strong></p>', subtype="html")
    body.set_boundary("campaign-alternative-body")
    body.add_attachment(data, maintype="application", subtype="octet-stream", filename=leaf)
    body.set_boundary("campaign-alternative-mixed")
    return body.as_bytes()


def build(key):
    from campaign_wave import AFTER, BEFORE, make, source

    fmt, number = key.split("-")
    index = int(number) - 1005
    holdout = index >= 160
    profile, operation = divmod(index - 160, 5) if holdout else divmod(index, 8)
    native = independent(fmt)[profile] if holdout else development(fmt, profile)
    data = native[0]
    ext = fmt.lower()
    leaf = f"attested.{ext}"

    if operation == 0:
        name = f"handoff + reviewed #1.{ext.upper()}"
        direct = make(key, data, fmt, [source(native)], "Full conversion of a producer-authored original",
                      name=name, endpoint="convert", shared=native[3].get("shared", ()))
        return direct
    if operation == 1:
        return make(key, styled_mail(leaf, data), "EML", [source(native, [leaf])],
                    "Rich alternative and attached original both survive", endpoint="convert",
                    markers=[([], "Final handoff memorandum", "before")],
                    absent=["The plain fallback is for old mail clients."])
    if operation == 2:
        leaf = f"équipe/Receipt & signed #{profile + 1}.{ext}"
        wire = archive([("manifest.txt", BEFORE.encode(), ZIP_STORED), (leaf, data, ZIP_STORED),
                        ("closeout.txt", AFTER.encode(), ZIP_DEFLATED)], streamed=True)
        return make(key, wire, "ZIP", [source(native, [leaf])], "Streaming archive with literal HTML metacharacters in owners",
                    endpoint="convert", markers=[(["manifest.txt"], BEFORE, "before"),
                                                 (["closeout.txt"], AFTER, "after")])
    if operation == 3:
        manifest = "\n\n".join(f"Signed register line {i:03d}" for i in range(1, 120)).encode()
        wire = zip_bytes(("signed.txt", manifest), (leaf, data), ("release.txt", AFTER.encode()))
        return make(key, wire, "ZIP", [source(native, [leaf])], "Preview crosses from the register into native content",
                    endpoint="workspace", markers=[(["signed.txt"], "Signed register line 119", "before"),
                                                   (["release.txt"], AFTER, "after")], preview_count="bounded")
    if operation == 4:
        name = f"file/original.{ext}"
        direct = make(key, data, fmt, [source(native)], "Standalone source projection")
        nested = make(key, zip_bytes(("record.zip", zip_bytes((name, data)))), "ZIP",
                      [source(native, ["record.zip", name])], "Nested intake retains every native coordinate")
        return PairedCase(key, {"native": direct, "transport": replace(nested, gold={**nested.gold, "compare_native": True})})
    if operation == 5:
        name = f"Dispatch & review/{leaf}"
        outer = "release/Forwarded dispatch.eml"
        wire = zip_bytes(("open.txt", BEFORE.encode()), (outer, email_bytes(name, data)), ("close.txt", AFTER.encode()))
        return make(key, wire, "ZIP", [source(native, [outer, name])], "Multipart ownership spans both envelope and folder",
                    endpoint="workspace", markers=[(["open.txt"], BEFORE, "before"), (["close.txt"], AFTER, "after")],
                    preview_count="bounded")
    if operation == 6:
        other = development(fmt, (profile + 11) % 20)
        first, last = f"Received/{leaf}", f"Published/{leaf}"
        wire = zip_bytes((first, other[0]), ("comparison.txt", BEFORE.encode()), (last, data))
        return make(key, wire, "ZIP", [source(other, [first]), source(native, [last])],
                    "Two producers keep separate native facts through workspace rendering", endpoint="workspace",
                    preview_count="bounded", between=[(["comparison.txt"], BEFORE)])
    prelude = "<p><strong>Certified cover</strong></p><p>Records office copy.</p>"
    wire = zip_bytes(("cover.html", prelude.encode()), (leaf, data), ("signoff.txt", AFTER.encode()))
    return make(key, wire, "ZIP", [source(native, [leaf])], "Native content follows a formatted cover and precedes sign-off",
                endpoint="convert", markers=[(["cover.html"], "Certified cover", "before"),
                                             (["signoff.txt"], AFTER, "after")])

"""Public HTTP contract cases shared by every format in the numbered plan."""

import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_STORED

from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen.canvas import Canvas

from fixtures import Case, archive

ROOT = Path(__file__).resolve().parents[2]
PLANS = Path(__file__).resolve().with_name("checklists")
FORMATS = sorted(p.stem.upper() for p in PLANS.glob("*.md"))
API_KINDS = {"api-routing", "api-depth", "api-error"}


def labelled_pdf(text):
    output = BytesIO()
    pdf = Canvas(output, invariant=1)
    pdf.setFont("Helvetica", 20)
    pdf.drawString(50, 700, text)
    pdf.save()
    return output.getvalue()


def labelled_image(text):
    image = Image.new("RGB", (900, 120), "white")
    ImageDraw.Draw(image).text((25, 20), text, font=ImageFont.truetype("arial.ttf", 54), fill="black")
    return image


def native_payload(fmt):
    if fmt == "org":
        return b"* Ledger\nNorth office record 47.\n"
    if fmt == "rst":
        return b"Ledger\n======\n\nNorth office record 47.\n"
    if fmt == "heic":
        from pillow_heif import from_pillow

        out = BytesIO()
        from_pillow(labelled_image("North office record 47")).save(out)
        return out.getvalue()
    sources = json.loads((ROOT / "tests/corpus_sources.json").read_text())
    for name, meta in sources.items():
        if name.endswith("." + fmt):
            path = ROOT / meta["local"] if "local" in meta else ROOT / ".runtime/corpus/files" / name
            if path.is_file():
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != meta["sha256"]:
                    raise ValueError(f"Corpus digest mismatch for {name}")
                return data
    raise FileNotFoundError(f"Install the public corpus for the {fmt} HTTP fixtures")


def build(key, seeds):
    name, num = key.lower().split("-")
    n = int(num)
    if n == 185:
        return Case(key, b"", "error", [422, "empty"], "failed")
    if n == 186:
        text = "North office record 47" if name == "pdf" else f"Ledger entry for {name.upper()}"
        if name == "pdf":
            out = BytesIO()
            labelled_image(text).save(out, format="PNG")
            data, actual = out.getvalue(), "png"
        else:
            data, actual = labelled_pdf(text), "pdf"
        return Case(key, data, "api-routing", {"text": text, "format": actual},
                    warning=f"Detected {actual.upper()} content in a file named .{name}.")
    if n == 187:
        marker = "BENIGN-LABEL-" + name.upper()
        return Case(key, b"MZ\0\0" + marker.encode(), "api-error",
                    {"http": 422, "code": "unsupported", "absent": marker}, "failed")
    if n == 188:
        return Case(key, b"", "api-error",
                    {"http": 413, "code": "limit", "length": 256 * 1024 * 1024 + 1}, "failed")
    if name not in seeds:
        seeds[name] = native_payload(name)
    payload = seeds[name]
    if n == 189:
        return Case(key, payload, "api-error",
                    {"http": 422, "code": "damaged", "length": len(payload) + 1}, "failed")
    if n != 190:
        raise ValueError(key)
    leaf = "leaf." + name
    end = f"Surviving {name.upper()} sibling"
    wrapped = archive([(leaf, payload, ZIP_STORED)])
    wrapped = archive([("depth4.zip", wrapped, ZIP_STORED), ("end.txt", end.encode(), ZIP_STORED)])
    for depth in (3, 2, 1):
        wrapped = archive([(f"depth{depth}.zip", wrapped, ZIP_STORED)])
    return Case(key, wrapped, "api-depth",
                {"text": end, "path": ["depth1.zip", "depth2.zip", "depth3.zip", "end.txt"],
                 "format": "zip"}, "partial",
                f"depth1.zip: depth2.zip: depth3.zip: depth4.zip (no_content): No readable document content. {leaf} (limit): Nested document depth")

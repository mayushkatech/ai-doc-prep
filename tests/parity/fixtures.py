"""Source-labelled benchmark fixtures. Construct the answer before either parser runs."""

from dataclasses import dataclass
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


@dataclass
class Case:
    id: str
    data: bytes
    kind: str
    gold: object
    status: str = "complete"
    warning: str = ""
    filename: str = ""
    endpoint: str = "document"
    producer: str = ""

    @property
    def name(self):
        if self.filename:
            return self.filename
        if self.kind == "api-depth":
            return self.id + ".zip"
        return self.id + "." + self.id.split("-")[0].lower()


@dataclass
class PairedCase:
    id: str
    specimens: dict[str, Case]


def csv_cases():
    fixtures = [
        (
            1,
            b'Amount,Currency\r\n"12,50",INR\r\n',
            [["Amount", "Currency"], ["12,50", "INR"]],
        ),
        (9, b"Amount;Tax\n12,50;2,50\n", [["Amount", "Tax"], ["12,50", "2,50"]]),
        (
            17,
            b"Label|Detail\nA|red, green, blue\n",
            [["Label", "Detail"], ["A", "red, green, blue"]],
        ),
        (25, b'\xef\xbb\xbf"Code",Unit\nA,kg\n', [["Code", "Unit"], ["A", "kg"]]),
        (33, b"Item,Price\nHat,\x809\n", [["Item", "Price"], ["Hat", "€9"]]),
        (81, b'Place,Code\n"York, PA",A3\n', [["Place", "Code"], ["York, PA", "A3"]]),
        (
            89,
            b'Key,Note\r\nM,"line one\r\nline two"\r\n',
            [["Key", "Note"], ["M", "line one\r\nline two"]],
        ),
        (
            161,
            b"Account,Comparison\n000047,47\n",
            [["Account", "Comparison"], ["000047", "47"]],
        ),
    ]
    wide = [[f"field{i}" for i in range(300)], [f"value{i}" for i in range(300)]]
    fixtures.append((177, "\n".join(",".join(row) for row in wide).encode(), wide))
    return [Case(f"CSV-{n:03}", data, "table", matrix) for n, data, matrix in fixtures]


class Stream(BytesIO):
    def seek(self, *args):
        raise OSError("Sequential writer")


def archive(entries, streamed=False):
    out = Stream() if streamed else BytesIO()
    with ZipFile(out, "w") as z:
        for name, value, compression in entries:
            info = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = compression
            z.writestr(info, value)
    return out.getvalue()


def zip_cases():
    layouts = {
        1: [("a/report.txt", "North"), ("b/report.txt", "South")],
        9: [("stored.txt", "Stored entry"), ("compressed.txt", "Deflated entry")],
        17: [("bad.txt", "BADCRC"), ("end.txt", "After damage")],
        25: [("stream.txt", "Sequential payload ends here")],
        33: [("area/", ""), ("area/read.txt", "Visible child")],
        81: [("a.txt", "Total North"), ("b.txt", "Total South")],
        89: [("a.txt", "First"), ("empty.txt", ""), ("b.txt", "Last")],
        161: [("ids.txt", "Account 000047 beside 47")],
    }
    cases = []
    for n, layout in layouts.items():
        entries = [
            (k, v, ZIP_DEFLATED if n == 9 and i == 1 else ZIP_STORED)
            for i, (k, v) in enumerate(layout)
        ]
        data = archive(entries, streamed=n == 25)
        if n == 17:
            data = data.replace(b"BADCRC", b"badcrc", 1)
        expected = [[k, v] for k, v in layout if v and k != "bad.txt"]
        warning = {17: "bad.txt", 89: "empty.txt"}.get(n, "")
        cases.append(
            Case(
                f"ZIP-{n:03}",
                data,
                "children",
                expected,
                "partial" if warning else "complete",
                warning,
            )
        )
    cases.append(
        Case("ZIP-177", b"PK\x03\x04broken", "error", [422, "damaged"], "failed")
    )
    return cases


def mixed_pdf():
    out = BytesIO()
    canvas = Canvas(out, pagesize=(400, 500), invariant=1)
    canvas.setFont("Helvetica-Bold", 24)
    canvas.drawString(40, 430, "Receipt 41")
    image = Image.new("RGB", (550, 95), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf", 56)
    label = "Total 12.50"
    draw.text((12, 5), label, fill="black", font=font)
    left, top, right, bottom = draw.textbbox((12, 5), label, font=font)
    canvas.drawImage(ImageReader(image), 40, 330, width=275, height=47.5)
    canvas.save()
    return Case(
        "PDF-009",
        out.getvalue(),
        "regions",
        [
            {"text": "Receipt 41", "page": 1, "box": [40, 50, 156, 75]},
            {
                "text": label,
                "page": 1,
                "box": [
                    40 + left / 2,
                    122.5 + top / 2,
                    40 + right / 2,
                    122.5 + bottom / 2,
                ],
            },
        ],
    )


def catalogue():
    from csv_batch import more_csv_cases
    from delimited import variants
    from pilot import docx_cases, mail_cases, pdf_cases, workbook_cases

    cases = [
        *csv_cases(),
        *zip_cases(),
        mixed_pdf(),
        *pdf_cases(Case),
        *mail_cases(Case),
        *docx_cases(Case),
        *workbook_cases(Case),
    ]
    for fmt in ("CSV", "ZIP", "PDF", "EML", "XLSX", "DOCX"):
        cases.append(Case(f"{fmt}-185", b"", "error", [422, "empty"], "failed"))
    cases.extend(more_csv_cases(Case))
    existing = {c.id: c for c in cases}
    for fmt in ("CSV", "TSV"):
        for n in range(1, 161):
            if f"{fmt}-{n:03}" not in existing:
                cases.append(variants(fmt, (n - 1) // 8, (n - 1) % 8 + 1))
    import csv
    from io import StringIO
    for n in range(161, 185):
        gold = existing[f"CSV-{n}"].gold
        out = StringIO(newline="")
        csv.writer(out, delimiter="\t").writerows(gold)
        data = out.getvalue().encode()
        if n == 180:
            data = b'key\tvalue\r\nA\t"one\nline"\nB\ttwo\r\n'
        if n == 182:
            data = b'"Title"\nA\tB\nC\tD'
        cases.append(Case(f"TSV-{n}", data, "table", gold))
    catalogue_by_id = {case.id: case for case in cases}
    if len(catalogue_by_id) != len(cases):
        raise ValueError("A benchmark ID has more than one source fixture")
    return catalogue_by_id

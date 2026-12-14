"""Chunk boundaries and citations against the unmodified, complete v1 document."""

import copy
import hashlib
import io
import json
import os
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch

import jsonschema
from openpyxl import Workbook

from aidocprep import convert, write_document
from aidocprep.chunks import iter_chunks, write_chunks
from aidocprep.tokenizer import _cache_path, load_tokenizer
from aidocprep.parsers.common import table

SCHEMA = Path(__file__).resolve().parents[1] / "web/schemas/aidocprep-chunks-v1.json"


def document(*elements):
    doc = convert("sample.txt", b"source", preview=False)
    doc["elements"] = [dict(e, id=f"e{i}") for i, e in enumerate(elements, 1)]
    return doc


def digest(record):
    data = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


class ChunkValidationTests(unittest.TestCase):
    def test_rejects_invalid_bounds_and_unknown_tokenizers_before_output(self):
        doc = convert("sample.txt", b"text")
        for options in [
            {"limit": limit, "overlap": 0} for limit in (True, None, "5", 2.0, 0, -1, 1_000_001)
        ] + [
            {"limit": 3, "overlap": overlap} for overlap in (False, None, "2", 1.0, -1, 3, 5)
        ] + [
            {"tokenizer": name} for name in ("", "unknown", "../o200k_base", None, [])
        ]:
            with self.subTest(options=options):
                output = io.BytesIO()
                with self.assertRaisesRegex(ValueError, "limit|overlap|tokenizer"):
                    write_chunks(doc, output, **options)
                self.assertEqual(output.getvalue(), b"")

    def test_missing_or_corrupt_data_never_triggers_download_even_after_loading(self):
        doc = convert("sample.txt", b"text")
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"TIKTOKEN_CACHE_DIR": folder}),
            patch("socket.getaddrinfo", side_effect=AssertionError("unexpected network access")),
        ):
            for name in ("o200k_base", "cl100k_base"):
                with self.subTest(name=name):
                    with self.assertRaisesRegex(RuntimeError, f"python -m aidocprep.tokenizer {name}"):
                        list(iter_chunks(doc, tokenizer=name))
                    path = _cache_path(name)
                    self.assertFalse(path.exists())
                    path.write_bytes(b"corrupt")
                    with self.assertRaisesRegex(RuntimeError, "checksum"):
                        list(iter_chunks(doc, tokenizer=name))
                    self.assertEqual(path.read_bytes(), b"corrupt")

    def test_workspace_preview_cannot_be_mistaken_for_the_document(self):
        preview = dict(convert("sample.txt", b"text"), element_count=125)
        with self.assertRaisesRegex(ValueError, "full v1 document"):
            list(iter_chunks(preview))


class ChunkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.encoder = load_tokenizer()
        except RuntimeError as error:
            raise unittest.SkipTest(f"Offline o200k_base is required. {error}") from error
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        cls.validator = jsonschema.Draft202012Validator(schema)

    def check_chunks(self, doc, **options):
        original = copy.deepcopy(doc)
        chunks = list(iter_chunks(doc, **options))
        self.assertEqual(doc, original)
        self.assertTrue(chunks)
        limit = options.get("limit", 512)
        overlap = options.get("overlap", 64)
        source_digest = digest({k: v for k, v in doc.items() if k != "document_html"})
        elements = {e["id"]: e for e in doc["elements"]}
        recovered = {key: [] for key in elements}
        offsets = {key: 0 for key in elements}
        self.assertEqual(len({c["chunk_id"] for c in chunks}), len(chunks))
        previous = ""
        for chunk in chunks:
            self.validator.validate(chunk)
            self.assertEqual(chunk["document_sha256"], source_digest)
            self.assertEqual(chunk["chunk_id"], digest({k: v for k, v in chunk.items() if k != "chunk_id"}))
            self.assertEqual(chunk["source"], doc["source"])
            self.assertEqual(chunk["status"], doc["status"])
            self.assertEqual(chunk["tokenizer"], "o200k_base")
            self.assertEqual((chunk["limit"], chunk["overlap"]), (limit, overlap))
            self.assertEqual(chunk["token_count"], len(self.encoder.encode_ordinary(chunk["text"])))
            self.assertLessEqual(chunk["token_count"], limit)
            overlap_spans = []
            cursor = 0
            for span in chunk["spans"]:
                key = span["element_id"]
                element = elements[key]
                start, end = span["start"], span["end"]
                begin, finish = span["chunk_start"], span["chunk_end"]
                self.assertIn(chunk["text"][cursor:begin], ("", "\n"))
                self.assertGreaterEqual(begin, cursor)
                cursor = finish
                part = chunk["text"][begin:finish]
                self.assertTrue(part)
                self.assertEqual(part, element["text"][start:end])
                self.assertEqual(len(part), end - start)
                self.assertEqual(len(part), finish - begin)
                for field in ("page", "slide", "source_path", "sheet", "cell", "part"):
                    self.assertEqual(span.get(field), element.get(field))
                if span["role"] == "content":
                    self.assertEqual(start, offsets[key])
                    offsets[key] = end
                    recovered[key].append(part)
                else:
                    self.assertLessEqual(end, offsets[key])
                    if span["role"] == "overlap":
                        overlap_spans.append(span)
            self.assertEqual(cursor, len(chunk["text"]))
            if overlap_spans:
                repeated = chunk["text"][overlap_spans[0]["chunk_start"]:overlap_spans[-1]["chunk_end"]]
                self.assertLessEqual(len(self.encoder.encode_ordinary(repeated)), overlap)
                self.assertTrue(previous.endswith(repeated))
            previous = chunk["text"]
        for key, parts in recovered.items():
            self.assertEqual("".join(parts), elements[key]["text"])
        return chunks

    def test_missing_package_and_short_writes_cannot_report_success(self):
        doc = convert("sample.txt", b"text")
        output = io.BytesIO()
        with patch("aidocprep.tokenizer._encoding", side_effect=ImportError("tiktoken")):
            with self.assertRaisesRegex(RuntimeError, r"aidocprep\[chunks\]"):
                write_chunks(doc, output)
        self.assertEqual(output.getvalue(), b"")
        with patch.object(output, "write", return_value=1):
            with self.assertRaisesRegex(OSError, "chunk 1"):
                write_chunks(doc, output)

    def test_json_lines_determinism_and_complete_spool_parity(self):
        data = ("paragraph <|endoftext|> 漢😀\n\n" * 185 + "late fact").encode()
        doc = convert("résumé.txt", data)
        chunks = self.check_chunks(doc)
        self.assertGreater(len(chunks), 1)
        self.assertIn("late fact", chunks[-1]["text"])
        self.assertTrue(any(s["role"] == "overlap" for c in chunks for s in c["spans"]))
        spool = io.BytesIO()
        write_document("résumé.txt", data, spool)
        exported = json.loads(spool.getvalue())
        self.assertEqual(list(iter_chunks(exported)), chunks)
        result = io.BytesIO()
        self.assertEqual(write_chunks(doc, result), len(chunks))
        self.assertTrue(result.getvalue().endswith(b"\n"))
        self.assertIn("漢😀".encode(), result.getvalue())
        self.assertEqual([json.loads(line) for line in result.getvalue().splitlines()], chunks)
        rerun = io.BytesIO()
        write_chunks(exported, rerun)
        self.assertEqual(result.getvalue(), rerun.getvalue())
        exported["elements"][-1]["text"] += "!"
        changed = next(iter_chunks(exported))
        self.assertNotEqual(chunks[0]["document_sha256"], changed["document_sha256"])
        self.assertNotEqual(chunks[0]["chunk_id"], changed["chunk_id"])

    def test_exact_limit_zero_overlap_and_natural_boundaries(self):
        doc = convert("notes.txt", b"First paragraph\n\nSecond paragraph\n\nLast")
        limit = len(self.encoder.encode_ordinary("First paragraph\nSecond paragraph"))
        first, second = self.check_chunks(doc, limit=limit, overlap=0)
        self.assertEqual(first["token_count"], limit)
        self.assertEqual([first["text"], second["text"]], ["First paragraph\nSecond paragraph", "Last"])
        self.assertEqual([s["element_id"] for s in first["spans"]], ["e1", "e2"])
        self.assertEqual(len(self.check_chunks(doc, limit=1_000_000, overlap=999_999)), 1)
        # The complete word is cheaper than its first four characters.
        single = convert("one.txt", b"Enterprise")
        self.assertEqual(len(self.check_chunks(single, limit=1, overlap=0)), 1)

    def test_mixed_scripts_near_full_overlap_and_impossible_unit(self):
        doc = convert("notes.txt", ("🏳️‍🌈 தமிழ் हिन्दी العربية 𐍈e\u0301🌍" * 5).encode())
        chunks = self.check_chunks(doc, limit=5, overlap=4)
        self.assertLessEqual(len(chunks), len(doc["elements"][0]["text"]))
        self.assertNotIn("\ufffd", "".join(c["text"] for c in chunks))
        with self.assertRaisesRegex(ValueError, "e1.*offset 0.*Increase"):
            list(iter_chunks(convert("emoji.txt", "🌍".encode()), limit=1, overlap=0))
        chunks = self.check_chunks(convert("emoji.txt", "😀😀😀".encode()), limit=1, overlap=0)
        self.assertEqual([c["text"] for c in chunks], ["😀"] * 3)

    def test_headerless_transactions_are_not_repeated_as_context(self):
        lines = [f"2026-12-0{i};10{i},45;USD" for i in range(1, 6)]
        doc = convert("payments.csv", "\n".join(lines).encode(), preview=False)
        chunks = self.check_chunks(doc, limit=32, overlap=0)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(sum("101,45" in chunk["text"] for chunk in chunks), 1)
        self.assertTrue(all(s["role"] == "content" for c in chunks for s in c["spans"]))
        labelled = convert("ledger.csv", ("Date;Total;Unit\n" + "\n".join(lines)).encode())
        chunks = self.check_chunks(labelled, limit=32, overlap=0)
        self.assertTrue(all(c["text"].startswith("Date | Total | Unit") for c in chunks))

    def test_heading_and_table_header_context_are_budgeted(self):
        rows = [["Item", "Price"], ["ID", "USD"], *[[f"A{i}", str(i)] for i in range(24)]]
        headers = [{"row": i, "column": j, "header": True} for i in range(2) for j in range(2)]
        doc = document(
            {"type": "heading", "level": 1, "text": "Sales"},
            table(rows, cell_structure=headers),
            {"type": "heading", "level": 2, "text": "Terms"},
            {"type": "paragraph", "text": "Payment on delivery"},
        )
        chunks = self.check_chunks(doc, limit=24, overlap=0)
        self.assertGreater(len(chunks), 3)
        for c in chunks[:-1]:
            self.assertTrue(c["text"].startswith("Sales\nItem | Price\nID | USD\n"))
            for span in c["spans"]:
                if span["element_id"] == "e2":
                    row = span["row"]
                    self.assertEqual(c["text"][span["chunk_start"]:span["chunk_end"]].rstrip("\n"),
                                     " | ".join(rows[row - 1]))
        self.assertEqual([s["role"] for s in chunks[1]["spans"][:3]], ["context"] * 3)
        self.assertEqual(chunks[-1]["text"], "Terms\nPayment on delivery")

    def test_multiline_huge_cell_and_late_csv_rows(self):
        field = "漢😀, quoted\nو 42 " * 5000 + "literal | pipe"
        data = ('name,value\n1,"' + field + '"\n' + "line,item\n" * 125 + "last,row").encode()
        doc = convert("items.csv", data, preview=False)
        self.assertEqual(doc["elements"][0]["rows"][1], ["1", field])
        chunks = self.check_chunks(doc, limit=256, overlap=20)
        self.assertTrue(all(c["text"].startswith("name | value\n") for c in chunks))
        self.assertIn("1 | 漢😀", chunks[0]["text"])
        self.assertEqual(chunks[-1]["spans"][-1]["row"], 128)
        self.assertIn("last | row", chunks[-1]["text"])
        self.assertEqual(chunks[3]["spans"][-1]["columns"], [2])

    def test_oversize_headers_and_custom_projections_keep_all_text(self):
        doc = document(
            {"type": "heading", "level": 1, "text": "Long heading " * 100},
            table([["header " * 600], ["body"]]),
            {"type": "table", "rows": [["left", "right"]], "text": "left — right"},
        )
        chunks = self.check_chunks(doc, limit=12, overlap=0)
        self.assertTrue(all(s["role"] == "content" for c in chunks for s in c["spans"]))
        self.assertNotIn("row", chunks[-1]["spans"][-1])

    def test_sparse_sheet_cites_only_intersected_cells(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Fees"
        sheet["D27"] = "first"
        sheet["AB27"] = " amount" * 100
        sheet["BA27"] = "last"
        buf = io.BytesIO()
        workbook.save(buf)
        doc = convert("sample.xlsx", buf.getvalue(), preview=False)
        chunks = self.check_chunks(doc, limit=12, overlap=2)
        spans = [s for c in chunks for s in c["spans"]]
        self.assertTrue(all(s["sheet"] == "Fees" and s["row"] == "27" for s in spans))
        self.assertTrue(all(s["display_row"] == 1 for s in spans))
        self.assertEqual(spans[0]["cells"], ["D27", "AB27"])
        self.assertEqual(spans[2]["cells"], ["AB27"])
        self.assertEqual(spans[-1]["cells"][-1], "BA27")

    def test_sparse_legacy_rows_preserve_worksheet_addresses_and_merged_anchors(self):
        # Legacy readers can omit blank source rows, keep empty projected rows,
        # and format numbers differently from the underlying cell records.
        rows = [["Sales"], ["", "Region", "Total"], [], ["", "West", "68,909,283"]]
        cells = [
            {"cell": "A1", "value": "Sales\n"},
            {"cell": "B4", "value": "Region"},
            {"cell": "C4", "value": "Total"},
            {"cell": "B6", "value": "West"},
            {"cell": "C6", "value": "68909283", "value_type": "number", "number_format": "#,##0"},
        ]
        doc = document(
            table(rows, sheet="Fees", cells=cells),
            {"type": "merged_ranges", "sheet": "Fees", "ranges": ["A1:C1"], "text": "A1:C1"},
        )
        chunk, = self.check_chunks(doc)
        title, labels, blank, data, merged = chunk["spans"]
        self.assertEqual(title["cells"], ["A1"])
        self.assertEqual((labels["display_row"], labels["row"]), (2, 4))
        self.assertEqual((labels["columns"], labels["cells"]), ([2, 3], ["B4", "C4"]))
        self.assertNotIn("cells", blank)
        self.assertEqual((data["display_row"], data["row"]), (4, 6))
        self.assertEqual(data["cells"], ["B6", "C6"])
        self.assertNotIn("cells", merged)

    def test_legacy_addresses_follow_only_the_intersected_cells_in_every_fragment(self):
        text = " amount" * 150
        rows = [["Budget"], ["", "first", text, *([""] * 24), "last"]]
        cells = [
            {"cell": "A2", "value": "Budget"}, {"cell": "B14", "value": "first"},
            {"cell": "C14", "value": text}, {"cell": "AB14", "value": "last"},
        ]
        chunks = self.check_chunks(document(table(rows, sheet="Fees", cells=cells)), limit=18, overlap=4)
        for chunk in chunks:
            for span in chunk["spans"]:
                if span["row"] == 2:
                    self.assertEqual(span["cells"], ["A2"])
                    self.assertEqual(span["display_row"], 1)
                else:
                    self.assertEqual((span["row"], span["display_row"]), (14, 2))
                    refs = {2: "B14", 3: "C14", 28: "AB14"}
                    self.assertEqual(span.get("cells", []), [refs[i] for i in span.get("columns", [])])
        self.assertEqual(chunks[1]["spans"][0]["role"], "context")
        self.assertEqual(chunks[1]["spans"][1]["role"], "overlap")
        self.assertEqual(chunks[1]["spans"][-1]["cells"], ["C14"])

    def test_suppressed_blanks_never_consume_the_next_worksheet_value(self):
        cells = [{"cell": address, "value": value} for address, value in [
            ("A1", "Name"), ("D1", "Amount"), ("A2", "A"), ("B2", "   "), ("D2", "100"),
            ("B3", "\n"), ("A4", "B"), ("D4", "200"),
        ]]
        rows = [["Name", "", "", "Amount"], ["A", "", "", "100"], ["B", "", "", "200"]]
        chunks = self.check_chunks(document(table(rows, sheet="Ledger", cells=cells)), limit=64, overlap=0)
        spans = [s for chunk in chunks for s in chunk["spans"] if s["role"] == "content"]
        self.assertEqual([(s["row"], s["display_row"], s["cells"]) for s in spans], [
            (1, 1, ["A1", "D1"]), (2, 2, ["A2", "D2"]), (4, 3, ["A4", "D4"]),
        ])

    def test_flat_legacy_fallback_preserves_addresses_across_source_rows(self):
        cells = [{"cell": "B12", "value": "East"}, {"cell": "C23", "value": "West"}]
        doc = document(table([["East", "West"]], sheet="Bank", cells=cells))
        chunk, = self.check_chunks(doc)
        span, = chunk["spans"]
        self.assertEqual(span["cells"], ["B12", "C23"])
        self.assertEqual(span["display_row"], 1)
        self.assertNotIn("row", span)

    def test_unaligned_legacy_records_cannot_supply_worksheet_coordinates(self):
        for address, value in (("B5", "two"), ("A2", "two"), ("A5", "wrong"), ("bad", "two"), (None, "two")):
            with self.subTest(address=address, value=value):
                records = [{"cell": "A2", "value": "one"}, {"cell": address, "value": value}]
                doc = document(table([["one"], ["two"]], sheet="Fees", cells=records))
                chunk, = self.check_chunks(doc)
                self.assertEqual([s["display_row"] for s in chunk["spans"]], [1, 2])
                for span in chunk["spans"]:
                    self.assertNotIn("cells", span)
                    self.assertNotIn("row", span)
        records = [{"cell": "A2", "value": "one"},
                   {"cell": "A3", "value": "2300", "value_type": "number", "number_format": "#,##0"}]
        doc = document(table([["one"], ["2,301"]], sheet="Fees", cells=records))
        chunk, = self.check_chunks(doc)
        self.assertNotIn("cells", chunk["spans"][-1])

    def test_partial_archive_identical_member_names_never_share_a_chunk(self):
        nested = io.BytesIO()
        with zipfile.ZipFile(nested, "w") as archive:
            archive.writestr("notes.txt", "same")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                archive.writestr("notes.txt", "same")
            archive.writestr("empty.txt", b"")
        outer = io.BytesIO()
        with zipfile.ZipFile(outer, "w") as archive:
            archive.writestr("inner.zip", nested.getvalue())
            archive.writestr("notes.txt", "end")
        doc = convert("attachments.zip", outer.getvalue())
        self.assertEqual(doc["status"], "partial")
        chunks = self.check_chunks(doc)
        self.assertEqual([c["text"] for c in chunks], ["same", "same", "end"])
        self.assertEqual([c["spans"][0]["element_id"] for c in chunks], ["e1", "e2", "e3"])
        self.assertEqual([c["spans"][0]["source_path"] for c in chunks],
                         [["inner.zip", "notes.txt"]] * 2 + [["notes.txt"]])

    def test_page_slide_and_worksheet_boundaries_do_not_carry_context(self):
        doc = document(
            {"type": "heading", "text": "First", "level": 1, "page": 1},
            {"type": "page", "text": "", "page": 2},
            {"type": "paragraph", "text": "Second", "page": 3},
            {"type": "paragraph", "text": "Third", "slide": 1, "part": "body"},
            {"type": "comment", "text": "Fourth", "sheet": "Index", "cell": "D2"},
        )
        chunks = self.check_chunks(doc)
        self.assertEqual([c["text"] for c in chunks], ["First", "Second", "Third", "Fourth"])

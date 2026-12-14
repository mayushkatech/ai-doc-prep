"""Preserve revision boundaries and source image coordinates through Word and ODT projections."""
import io
import json
import unittest
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup
from test_formats import image_bytes, package
from test_word_drawings import anchored, drawing, relationships, word

from aidocprep import CitationResolver, OCRField, cite_chunk, create_converter, iter_chunks, write_markdown
from aidocprep.tokenizer import load_tokenizer


def change(kind, number, *parts):
    tag = "delText" if kind in ("del", "moveFrom") else "t"
    runs = "".join(f"<w:r><w:{tag}>{part}</w:{tag}></w:r>" for part in parts)
    return f'<w:{kind} w:id="{number}" w:author="QA">{runs}</w:{kind}>'


def invoice():
    return word('<w:p><w:r><w:t>Payment due within </w:t></w:r>' + change("del", 1, "30")
                + change("ins", 2, "15") + '<w:r><w:t> days.</w:t></w:r></w:p>')


class WordRevisionTests(unittest.TestCase):
    def test_replacement_distinguishes_values_and_preserves_both_audit_runs(self):
        for profile in ("auto", "lean"):
            with self.subTest(profile=profile):
                reader = create_converter(profile=profile)
                document = reader.convert("terms.docx", invoice())
                self.assertEqual(document["status"], "complete")
                self.assertEqual(sum("tracked changes" in w for w in document["warnings"]), 1)
                item, = document["elements"]
                self.assertEqual(item["text"], "Payment due within 30 → 15 days.")
                self.assertEqual("".join(r["text"] for r in item["runs"]), item["text"])
                before, boundary, after = item["runs"][1:-1]
                self.assertEqual(boundary, dict(role="revision_boundary", text=" → "))
                for piece, text, mark, kind, number in [(before, "30", "deletion", "del", "1"),
                                                        (after, "15", "insertion", "ins", "2")]:
                    self.assertEqual(piece, dict(text=text, marks=[mark],
                                                 revisions=[dict(type=kind, id=number, author="QA")]))
                dom = BeautifulSoup(document["document_html"], "html.parser")
                self.assertEqual((dom.p.text, dom.find("del").text, dom.ins.text), (item["text"], "30", "15"))
                stream, markdown = io.BytesIO(), io.BytesIO()
                meta, _ = reader.write_document("terms.docx", invoice(), stream)
                self.assertEqual(json.loads(stream.getvalue())["elements"], [item])
                write_markdown(stream, meta, markdown)
                self.assertIn("<del>30</del> → <ins>15</ins>", markdown.getvalue().decode())

    def test_chunk_and_citation_offsets_include_boundary(self):
        try:
            load_tokenizer()
        except RuntimeError as error:
            self.skipTest(str(error))
        for profile in ("auto", "lean"):
            with self.subTest(profile=profile):
                doc = create_converter(profile=profile, preview=False).convert("terms.docx", invoice())
                chunk, = iter_chunks(doc, limit=23, overlap=0)
                quote, = cite_chunk(doc, chunk)
                self.assertEqual(chunk["text"], "Payment due within 30 → 15 days.")
                self.assertEqual(quote["quote"], chunk["text"])
                self.assertEqual(doc["elements"][0]["text"][quote["start"]:quote["end"]], quote["quote"])
                left, boundary, right = quote["revision_runs"]
                self.assertEqual([r["run_index"] for r in (left, boundary, right)], [1, 2, 3])
                self.assertEqual((left["revisions"][0]["type"], right["revisions"][0]["type"]), ("del", "ins"))
                self.assertEqual(boundary["role"], "revision_boundary")
                left["revisions"][0]["type"] = "changed"
                self.assertEqual(doc["elements"][0]["runs"][1]["revisions"][0]["type"], "del")

    def test_partial_citations_clip_word_revisions_to_paragraphs_and_cells(self):
        try:
            load_tokenizer()
        except RuntimeError as error:
            self.skipTest(str(error))
        old, new = "June payment amount pending clearance", "July payment amount arrived"
        edit = change("moveFrom", 8, old) + change("moveTo", 9, new)
        data = word(f"<w:p>{edit}</w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Top</w:t></w:r></w:p></w:tc></w:tr>"
                    "<w:tr><w:tc><w:p><w:r><w:t>Literal | Line</w:t><w:br/></w:r></w:p></w:tc>"
                    f"<w:tc><w:p>{edit}</w:p></w:tc></w:tr></w:tbl>")
        for profile in ("auto", "lean"):
            with self.subTest(profile=profile):
                doc = create_converter(profile=profile, preview=False).convert("terms.docx", data)
                resolver = CitationResolver(doc)
                parts = {}
                for chunk in iter_chunks(doc, limit=4, overlap=0, table_headers="none"):
                    quotes = resolver.cite(chunk)
                    self.assertEqual(quotes, cite_chunk(doc, chunk))
                    for quote in quotes:
                        for part in quote.get("revision_runs", ()):
                            index = part["run_index"]
                            key = (quote["element_id"], index)
                            self.assertLessEqual(quote["start"], part["start"])
                            self.assertLessEqual(part["end"], quote["end"])
                            if quote["element_id"] == "e2":
                                self.assertEqual((part["row"], part["column"]), (1, 1))
                            if index != 1:
                                self.assertEqual(part["revisions"][0]["type"], "moveFrom" if index == 0 else "moveTo")
                            start = part["start"] - quote["start"]
                            parts.setdefault(key, []).append(quote["quote"][start:part["end"] - quote["start"]])
                for identifier in ("e1", "e2"):
                    self.assertGreater(len(parts[identifier, 0]), 1)
                    self.assertEqual(["".join(parts[identifier, i]) for i in range(3)], [old, " → ", new])

    def test_moved_and_reversed_revisions_in_cells_keep_source_order_and_split_runs(self):
        moves = change("moveFrom", 8, "3", "0") + change("moveTo", 9, "1", "5")
        reverse = change("ins", 3, "15") + change("del", 4, "30")
        data = word(f"<w:tbl><w:tr><w:tc><w:p>{moves}</w:p></w:tc>"
                    f"<w:tc><w:p>{reverse}</w:p></w:tc></w:tr></w:tbl>")
        for profile in ("auto", "lean"):
            with self.subTest(profile=profile):
                document = create_converter(profile=profile).convert("terms.docx", data)
                grid, = document["elements"]
                self.assertEqual(grid["rows"], [["30 → 15", "15 ← 30"]])
                self.assertEqual(sum("tracked changes" in w for w in document["warnings"]), 1)
                for cell in grid["formatted_cells"]:
                    self.assertEqual("".join(r["text"] for r in cell["runs"]), grid["rows"][0][cell["column"]])
                runs = grid["formatted_cells"][0]["runs"]
                self.assertEqual([r["text"] for r in runs], ["3", "0", " → ", "1", "5"])

    def test_single_insertions_and_untracked_numbers_remain_verbatim(self):
        data = word("<w:p><w:r><w:t>30</w:t></w:r>" + change("ins", 1, "15") + "</w:p>")
        document = create_converter().convert("terms.docx", data)
        self.assertEqual(document["elements"][0]["text"], "3015")
        self.assertFalse(any("tracked changes" in w for w in document["warnings"]))

    def test_word_fragments_distinguish_shared_digits_and_unpaired_deletions(self):
        for prefix, edit, suffix, expected in (
            ("3", change("del", 1, "0") + change("ins", 2, "5"), "", "3[deleted 0][inserted 5]"),
            ("", change("del", 1, "3") + change("ins", 2, "4"), "0", "[deleted 3][inserted 4]0"),
            ("3.", change("ins", 1, "5", "0") + change("del", 2, "2", "5"), "",
             "3.[inserted 50][deleted 25]"),
            ("", change("del", 1, "3") + change("ins", 2, "4"), ".00", "[deleted 3][inserted 4].00"),
            ("", change("del", 1, "3") + change("ins", 2, "4"), ".</w:t></w:r><w:r><w:t>00",
             "[deleted 3][inserted 4].00"),
            ("3", change("del", 1, "0"), "", "3[deleted 0]"),
            ("", change("del", 1, "cancelled"), "", "cancelled"),
        ):
            data = word(f"<w:p><w:r><w:t>Term {prefix}</w:t></w:r>{edit}"
                        f"<w:r><w:t>{suffix} days.</w:t></w:r></w:p>")
            for profile in ("auto", "lean"):
                with self.subTest(expected=expected, profile=profile):
                    reader = create_converter(profile=profile)
                    document = reader.convert("terms.docx", data)
                    self.assertEqual(sum("tracked changes" in w for w in document["warnings"]), 1)
                    item, = document["elements"]
                    self.assertEqual(item["text"], f"Term {expected} days.")
                    self.assertEqual("".join(r["text"] for r in item["runs"]), item["text"])
                    html = BeautifulSoup(document["document_html"], "html.parser")
                    self.assertEqual(html.p.text, item["text"])
                    stream = io.BytesIO()
                    reader.write_document("terms.docx", data, stream)
                    self.assertEqual(json.loads(stream.getvalue())["elements"], [item])

    def test_word_fragment_citations_keep_exact_offsets_and_original_runs(self):
        try:
            load_tokenizer()
        except RuntimeError as error:
            self.skipTest(str(error))
        data = word("<w:p><w:r><w:t>Payment due within 3</w:t></w:r>" +
                    change("del", 1, "0") + change("ins", 2, "5") +
                    "<w:r><w:t> days.</w:t></w:r></w:p>")
        doc = create_converter(preview=False).convert("terms.docx", data)
        item, = doc["elements"]
        expected = "Payment due within 3[deleted 0][inserted 5] days."
        original = [r for r in item["runs"] if r.get("role") != "revision_boundary"]
        self.assertEqual([r["text"] for r in original], ["Payment due within 3", "0", "5", " days."])
        self.assertEqual([r["revisions"][0]["id"] for r in original[1:3]], ["1", "2"])
        for limit in (4, 23):
            chunks = list(iter_chunks(doc, limit=limit, overlap=0))
            self.assertEqual("".join(c["text"] for c in chunks), expected)
            resolver = CitationResolver(doc)
            recovered = {}
            for chunk in chunks:
                quotes = resolver.cite(chunk)
                self.assertEqual(quotes, cite_chunk(doc, chunk))
                for quote in quotes:
                    for part in quote.get("revision_runs", ()):
                        text = expected[part["start"]:part["end"]]
                        recovered.setdefault(part["run_index"], []).append(text)
            self.assertEqual(["".join(parts) for parts in recovered.values()],
                             ["[deleted ", "0", "]", "[inserted ", "5", "]"])


def inline_documents(*, native=True):
    png = image_bytes("PNG")
    before, after = ("Native Ref:0099 ", ".") if native else ("", "")
    paragraph = anchored(drawing('<a:blip r:embed="scan"/>'), before, after)
    table = f"<w:tbl><w:tr><w:tc/><w:tc>{paragraph}</w:tc></w:tr></w:tbl>"
    yield "scan.docx", "word/media/scan.png", word(paragraph + table, **{
        "word/_rels/document.xml.rels": relationships(("scan", "image", "media/scan.png")),
        "word/media/scan.png": png,
    })
    paragraph = (f'<t:p>{before}<d:frame d:name="Figure"><d:image x:href="Pictures/scan.png"/>'
                 f'</d:frame>{after}</t:p>')
    yield "scan.odt", "Pictures/scan.png", package({
        "mimetype": "application/vnd.oasis.opendocument.text", "Pictures/scan.png": png,
        "content.xml": f"""<o:document-content xmlns:o="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
           xmlns:t="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
           xmlns:s="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
           xmlns:d="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:x="http://www.w3.org/1999/xlink">
           <o:body><o:text>{paragraph}<s:table><s:table-row><s:table-cell/><s:table-cell>{paragraph}</s:table-cell>
           </s:table-row></s:table></o:text></o:body></o:document-content>""",
    })


class EmbeddedImageTests(unittest.TestCase):
    def test_review_before_projection_with_native_text_reuse_and_json_replay(self):
        for name, path, data in inline_documents():
            with self.subTest(name=name):
                box = (5, 7, 65, 21)
                recognize = Mock(return_value=[dict(text="Ref:0021", bbox=box, confidence=98)])
                reader = create_converter(ocr=lambda: recognize, preview=False,
                                          ocr_fields=[OCRField(label="Ref", pattern="AA99")])
                document = reader.convert(name, data)
                recognize.assert_called_once()
                self.assertEqual(document["status"], "complete")
                self.assertEqual(sum("ocr_review" in w for w in document["warnings"]), 1)
                paragraph, grid = document["elements"]
                self.assertEqual(paragraph["text"], "Native Ref:0099 Ref:0021.")
                self.assertEqual(grid["rows"], [["", paragraph["text"]]])
                mark, = paragraph["ocr_review"]
                standalone, = reader.convert("source.png", image_bytes("PNG"))["elements"]
                self.assertEqual(mark, dict(standalone["ocr_review"][0], image=path, frame=1))
                self.assertEqual((mark["text"], mark["field_issue"]), ("0021", "format_mismatch"))
                self.assertEqual((mark["image"], mark["frame"], tuple(mark["bbox"])), (path, 1, box))
                self.assertEqual(grid["ocr_review"], [dict(mark, row=0, column=1)])
                for owner in [paragraph, grid["formatted_cells"][0]]:
                    image, = [r for r in owner["runs"] if r.get("image")]
                    self.assertEqual((image["image"], image["frame"], tuple(image["bbox"])), (path, 1, box))
                    self.assertEqual((image["ocr_confidence"], image["ocr_review"]), (98, [mark]))
                output = io.BytesIO()
                reader.write_document(name, data, output)
                self.assertEqual(json.loads(output.getvalue()), json.loads(json.dumps(document)))

    def test_image_only_empty_field_check_survives_without_text(self):
        reader = create_converter(ocr=lambda: lambda bitmap: [], preview=False,
                                  ocr_fields=[OCRField(label="Ref", pattern="AA99", min_occurrences=1)])
        for name, path, data in inline_documents(native=False):
            with self.subTest(name=name):
                document = reader.convert(name, data)
                self.assertEqual(document["status"], "partial")
                self.assertEqual(sum("required 1" in w for w in document["warnings"]), 1)
                image, grid = document["elements"]
                self.assertEqual(image["type"], "image")
                check, = image["ocr_field_checks"]
                self.assertEqual((check["image"], check["frame"], check["missing"]), (path, 1, 1))
                self.assertEqual(image["ocr_review"][0]["field_issue"], "insufficient_occurrences")
                self.assertEqual(grid["ocr_field_checks"], [dict(check, row=0, column=1)])

    def test_cached_image_reuses_validation_across_paragraph_and_table(self):
        for name, path, data in inline_documents():
            with self.subTest(name=name):
                check = Mock(return_value=False)
                reader = create_converter(ocr_fields=[OCRField(label="Ref", checksum=check)],
                                          ocr=lambda: lambda bitmap: [dict(text="Ref:0021", bbox=(0, 0, 55, 25))])
                paragraph, grid = reader.convert(name, data)["elements"]
                check.assert_called_once_with("0021")
                for item in (paragraph, grid):
                    mark, = item["ocr_review"]
                    self.assertEqual((mark["image"], mark["field_issue"]), (path, "checksum_failed"))

    def test_two_image_blocks_preserve_separate_boxes_and_one_frame_check(self):
        def recognize(bitmap):
            yield dict(text="Ref:0021", bbox=[0, 0, 80, 18], confidence=98)
            yield dict(text="Ref:XY87", bbox=[0, 20, 85, 35], confidence=99)

        reader = create_converter(ocr=lambda: recognize, preview=False, ocr_fields=[
            OCRField(label="Ref:", pattern="AA99", min_occurrences=2, suggest=True)])
        for name, path, data in inline_documents(native=False):
            with self.subTest(name=name):
                doc = reader.convert(name, data)
                self.assertEqual(doc["status"], "complete")
                paragraph, grid = doc["elements"]
                self.assertEqual(paragraph["text"], "Ref:0021\nRef:XY87")
                first, second = [r for r in paragraph["runs"] if r.get("image") == path]
                self.assertEqual((first["bbox"][1], second["bbox"][1]), (0, 20))
                self.assertEqual(first["ocr_review"][0]["suggestion_status"], "custom_provider")
                self.assertNotIn("ocr_review", second)
                check, = paragraph["ocr_field_checks"]
                self.assertEqual((check["located"], check["missing"], check["unresolved"]), (2, 0, 1))
                self.assertEqual(first["ocr_field_checks"], [check])
                self.assertEqual(grid["ocr_field_checks"], [dict(check, row=0, column=1)])

    def test_scanned_grid_coordinates_survive_projection_into_host_table(self):
        image = dict(type="table", bbox=(0, 0, 90, 60), column_edges=[0, 90],
                     rows=[["ID"], ["0021"]], text="ID\n0021", row_bboxes=[[0, 0, 90, 30], [0, 30, 90, 60]],
                     cell_ocr_confidence=[[96], [37]],
                     ocr_review=[dict(text="0021", bbox=[15, 36, 70, 44], row=1, column=0, confidence=37)])
        reader = create_converter(ocr_fields=[OCRField(column=0, pattern="AA99")])
        for name, path, data in inline_documents():
            with self.subTest(name=name), patch("aidocprep.parsers.visual.read_scan", return_value=[image]):
                paragraph, grid = reader.convert(name, data)["elements"]
                mark, = paragraph["ocr_review"]
                self.assertEqual((mark["image"], mark["frame"], mark["field_issue"]), (path, 1, "format_mismatch"))
                self.assertEqual((mark["bbox"], mark["confidence"]), ([15, 36, 70, 44], 37))
                self.assertEqual(grid["ocr_review"], [dict(mark, row=0, column=1, image_row=1, image_column=0)])
                self.assertEqual(grid["formatted_cells"][0]["runs"][1]["ocr_review"], [mark])
                self.assertNotIn("field_issue", image["ocr_review"][0])


if __name__ == "__main__":
    unittest.main()

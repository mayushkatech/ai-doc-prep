"""Required field coverage, bounded recognition and evidence in public output."""
import io
import json
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from aidocprep import OCRField, create_converter
from aidocprep.parsers.common import ParseError, Report
from aidocprep.parsers.field_recognition import MAX_CROPS, check_raster
from aidocprep.parsers.scan_layout import line_element
from aidocprep.parsers.visual import map_ocr_geometry
from test_formats import image_bytes

READERS = "aidocprep.parsers.field_recognition.alternatives"


def readings(a="OO21", b="0021"):
    return [dict(model="rapidocr-multilingual", text=a, score=.98),
            dict(model="rapidocr-english", text=b, score=.97)]


def block(text):
    return dict(type="paragraph", text=text, bbox=(0, 0, 95, 20), ocr_confidence=96)


def checked(fields, items, reader=None):
    report = Report()
    report.recognition.fields = fields
    result = check_raster(items, Image.new("RGB", (150, 80)), report, reader)
    return result, report


class FieldRecognitionTests(unittest.TestCase):
    def test_duplicate_readings_retain_their_own_field_boxes_and_scores(self):
        left = OCRField(label="ID", pattern="AA99", suggest=True)
        right = OCRField(label="Ref", pattern="AA99", suggest=True)
        tokens = [dict(text=word, bbox=(x, 0, x+20, 12), confidence=score) for word, x, score in (
            ("ID", 1, 95), ("0021", 25, 91), ("Ref", 70, 96), ("0021", 100, 82))]
        for fields in ([left, right], [right, left]):
            line = line_element(tokens, None, fields)
            with patch(READERS, return_value=readings()):
                (item,), _ = checked(fields, [line])
            by_field = {m["field"]: (m["bbox"][0], m["confidence"]) for m in item["ocr_review"]}
            self.assertEqual(by_field, {"ID": (25, 91), "Ref": (100, 82)})
            for check in item["ocr_field_checks"]:
                mark, = check["readings"]
                self.assertEqual((mark["bbox"][0], mark["confidence"]), by_field[check["field"]])

    def test_missing_value_cannot_consume_a_neighboring_field_or_a_longer_label(self):
        fields = [OCRField(label="Ref:", pattern="XX:AA99", min_occurrences=1),
                  OCRField(label="ID", pattern="AA99", min_occurrences=1)]
        page = ("level\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                "5\t1\t1\t1\t1\t1\t14\t10\t98\tRef:\n"
                "5\t1\t1\t1\t20\t1\t40\t10\t95\tID:AB12")
        for text in ("Ref: ID:AB12", "Ref: ID: AB12", "Ref:\u00a0ID#AB12"):
            reader = Mock(return_value=page)
            (item,), report = checked(fields, [block(text)], reader)
            self.assertTrue(report.partial)
            first, second = item["ocr_field_checks"]
            self.assertEqual((first["located"], first["missing"], first["layout"]), (0, 1, "no_improvement"))
            self.assertEqual(first["readings"][0]["field_issue"], "missing_value")
            self.assertEqual(second["readings"], [{"text": "AB12"}])
            self.assertEqual(reader.call_count, 1)
        fields.append(OCRField(label="Ref number", pattern="AA99", min_occurrences=1))
        (item,), _ = checked(fields, [block("Ref number: AA11 ID:AB12")], Mock(return_value=""))
        self.assertEqual([c["located"] for c in item["ocr_field_checks"]], [0, 1, 1])

    def test_repeated_untagged_value_never_borrows_an_unrelated_crop(self):
        item = dict(block("0021 Ref: 0021"), ocr_review=[dict(text="0021", bbox=(0, 0, 25, 9), confidence=50)])
        with patch(READERS) as models:
            (result,), _ = checked([OCRField(label="Ref", pattern="AA99", suggest=True)], [item])
        original, flagged = result["ocr_review"]
        self.assertNotIn("field", original)
        self.assertEqual(flagged["bbox"], item["bbox"])
        self.assertEqual(flagged["suggestion_status"], "no_crop")
        models.assert_not_called()

    def test_compact_value_cannot_take_the_next_occurrences_word_box(self):
        field = OCRField(label="Ref", pattern="AA99", min_occurrences=2, suggest=True)
        item = dict(block("Ref:0021 Ref: 0021"), ocr_review=[
            dict(text="0021", field="Ref", bbox=(70, 0, 95, 20), confidence=87)])
        with patch(READERS, return_value=readings()) as models:
            (result,), _ = checked([field], [item])
        first, second = result["ocr_field_checks"][0]["readings"]
        self.assertEqual(first["suggestion_status"], "no_crop")
        self.assertNotIn("confidence", first)
        self.assertEqual((second["bbox"], second["confidence"]), ((70, 0, 95, 20), 87))
        self.assertEqual(second["suggestion"], "OO21")
        self.assertEqual(models.call_count, 1)

    def test_label_separators_are_optional_and_do_not_cross_lines(self):
        for name in ("Ref", "Ref:", "Ref #"):
            rule = OCRField(label=name, pattern="AA99")
            self.assertEqual(list(rule.values("xref:0021 RefID:1 REF:0021 Ref#AB12 ref\u00a0:\tZZ55")),
                             ["0021", "AB12", "ZZ55"])
            self.assertEqual(list(rule.values("Ref: Ref:AB12 Ref:\nCD34 Ref:A Ref:")),
                             ["", "AB12", "", "A", ""])
        rule = OCRField(label="Invoice ref:", pattern="AA99")
        self.assertEqual(list(rule.values("Invoice\u00a0REF:KL00 Invoice ref # AA 81")), ["KL00", "AA 81"])
        for invalid in [dict(label="#"), dict(label=": "), dict(min_occurrences=True),
                        dict(min_occurrences=-1), dict(suggest=1)]:
            with self.assertRaises(ValueError):
                OCRField(pattern="AA99", **invalid)
        with self.assertRaises(ValueError):
            OCRField(suggest=True, allowed_values={"A"})

    def test_required_labels_retry_once_and_keep_source_coordinates(self):
        page = ("level\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                "5\t1\t1\t1\t1\t1\t14\t10\t98\tRef\n"
                "5\t1\t1\t1\t20\t1\t40\t10\t95\t0021\n"
                "5\t1\t1\t2\t1\t22\t14\t10\t98\tRef\n"
                "5\t1\t1\t2\t20\t22\t40\t10\t92\tAB01\n"
                "5\t1\t1\t3\t1\t40\t14\t10\t98\tID\n"
                "5\t1\t1\t4\t20\t62\t40\t10\t99\tAB01")
        reader = Mock(return_value=page)
        required = OCRField(label="Ref:", pattern="AA99", min_occurrences=2, suggest=True)
        other = OCRField(label="ID", pattern="AA99", min_occurrences=1)
        with patch(READERS, return_value=readings()) as models:
            (item,), report = checked([required, other], [block("Ref Ref")], reader)
        self.assertTrue(report.partial)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(reader.call_args.args[-1], ("--psm", "6", "tsv"))
        self.assertEqual(models.call_count, 1)
        self.assertEqual(item["text"], "Ref Ref")
        found, missing = item["ocr_field_checks"]
        self.assertEqual((found["initial"], found["located"], found["unresolved"], found["layout"]),
                         (0, 2, 1, "alternate"))
        self.assertEqual((missing["located"], missing["missing"], missing["layout"]), (0, 1, "no_improvement"))
        self.assertEqual(found["readings"][0]["suggestion"], "OO21")
        self.assertEqual(found["readings"][0]["confidence"], 95)
        self.assertNotIn("suggestion", found["readings"][1])
        mapped = map_ocr_geometry(item, .5, .5, 5, 10)
        self.assertEqual(mapped["ocr_field_checks"][0]["readings"][0]["bbox"], (15, 10.5, 35, 15.5))
        self.assertEqual(found["readings"][0]["bbox"], (20, 1, 60, 11))

    def test_coverage_handles_unavailable_retry_and_custom_providers(self):
        field = OCRField(label="Ref:", pattern="AA99", min_occurrences=2, suggest=True)
        reader = Mock(side_effect=ParseError("limit", "timeout"))
        (item,), report = checked([field], [block("Ref:0011")], reader)
        self.assertTrue(report.partial)
        self.assertEqual(item["ocr_field_checks"][0]["layout"], "unavailable")
        self.assertEqual(item["ocr_review"][0]["suggestion_status"], "no_crop")
        custom = create_converter(ocr=lambda: lambda image: [block("Ref:0021") | {"bbox": (1, 1, 7, 4)}],
                                  ocr_fields=[field], preview=False)
        with patch(READERS) as calls, patch("aidocprep.parsers.visual.ocr") as native:
            data = image_bytes("PNG")
            doc = custom.convert("a.png", data)
            output = io.BytesIO()
            custom.write_document("a.png", data, output)
        self.assertEqual(json.loads(output.getvalue()), json.loads(json.dumps(doc)))
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(doc["elements"][0]["ocr_review"][0]["suggestion_status"], "custom_provider")
        self.assertFalse(calls.called or native.called)

    def test_consensus_is_bounded_and_never_rewrites_high_confidence_text(self):
        field = OCRField(pattern="AA99", suggest=True)
        inputs = [block("AB11")] + [block("0021") for _ in range(MAX_CROPS+2)]
        with patch(READERS, return_value=readings()) as models:
            items, _ = checked([field], inputs)
        self.assertEqual(models.call_count, MAX_CROPS)
        self.assertNotIn("ocr_review", items[0])
        mark = items[1]["ocr_review"][0]
        self.assertEqual((items[1]["text"], mark["text"], mark["confidence"]), ("0021", "0021", 96))
        self.assertEqual(mark["recognition_evidence"], readings())
        self.assertEqual((mark["suggestion"], mark["field_issue"]), ("OO21", "format_mismatch"))
        self.assertEqual(items[-1]["ocr_review"][0]["suggestion_status"], "limit")
        self.assertNotIn("ocr_review", inputs[1])

    def test_abstains_on_disagreement_bad_mask_membership_checksum_or_missing_reader(self):
        for options, result in [
            ({}, readings("AO21", "BB21")), ({"allowed_values": {"AA01"}}, readings()),
            ({"checksum": lambda s: False}, readings()), ({}, readings()[:1]), ({}, ImportError()),
            ({"pattern": "A-99"}, readings()), ({}, readings("ØØ21", "ØØ21")),
        ]:
            field = OCRField(**({"pattern": "AA99", "suggest": True} | options))
            with patch(READERS, side_effect=[result]):
                (item,), _ = checked([field], [block("0021")])
            mark = item["ocr_review"][0]
            self.assertNotIn("suggestion", mark)
            self.assertIn(mark["suggestion_status"], ("unavailable", "no_agreement"))
        with patch(READERS) as models:
            (item,), _ = checked([OCRField(pattern="AA99", suggest=True)], [block("RI74")])
        self.assertFalse(models.called)
        self.assertNotIn("ocr_review", item)  # A valid-looking substitution needs independent evidence.

    def test_table_column_requires_cell_coordinates(self):
        table = dict(block("Name ID"), type="table", rows=[["Name", "ID"], ["Pen", "0021"]])
        field = OCRField(pattern="AA99", column=1, suggest=True, min_occurrences=1)
        with patch(READERS, return_value=readings()) as models:
            (item,), _ = checked([field], [table])
            self.assertEqual(item["ocr_review"][0]["suggestion_status"], "no_crop")
            table.update(column_edges=[0, 40, 95], row_bboxes=[[0, 0, 95, 10], [0, 10, 95, 20]])
            (item,), _ = checked([field], [table])
        self.assertEqual(models.call_count, 1)
        self.assertEqual(item["ocr_review"][0]["suggestion"], "OO21")
        self.assertEqual(item["rows"][1][1], "0021")

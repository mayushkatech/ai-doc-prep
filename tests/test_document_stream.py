"""Stream integrity across JSON conversion, replay and Markdown export."""

import io
import json
import unittest

from aidocprep import create_converter, saved_elements, write_document, write_markdown


class DocumentStreamTests(unittest.TestCase):
    def setUp(self):
        document = io.BytesIO()
        self.meta, count = write_document("résumé.txt", "One 🌏\n\nTwo.".encode(), document)
        self.assertEqual(count, 2)
        self.data = document.getvalue()

    def test_short_writes_fail_at_each_stage_including_large_elements(self):
        class Sink(io.BytesIO):
            def __init__(self, fail_at=None):
                super().__init__()
                self.fail_at = fail_at
                self.calls = 0

            def write(self, data):
                self.calls += 1
                if self.calls == self.fail_at:
                    data = data[:-1]
                return super().write(data)

        payload = ("第一" * 70000 + "\n\nEnd.").encode()
        reader = create_converter("txt")
        reference = Sink()
        reader.write_document("notes.txt", payload, reference)
        for call in range(1, reference.calls + 1):
            with self.subTest(call=call), self.assertRaisesRegex(OSError, "Incomplete write"):
                reader.write_document("notes.txt", payload, Sink(call))

    def test_nonblocking_sink_cannot_report_success(self):
        class Blocked(io.BytesIO):
            def write(self, data):
                return None

        with self.assertRaises(OSError):
            write_document("notes.txt", b"one", Blocked())

    def test_batched_rows_match_compact_json_for_exact_and_incomplete_batches(self):
        for count in (2048, 2049, 4096, 4097):
            data = ('001,"🧾,東京\n""paid"""\r\n' * count).encode()
            with self.subTest(count=count):
                output = io.BytesIO()
                reader = create_converter("csv", preview=False)
                expected = reader.convert("rows.csv", data)["elements"][0]
                meta, size = reader.write_document("rows.csv", data, output)
                self.assertEqual(size, 1)
                encoded = json.dumps(expected, ensure_ascii=False, separators=(",", ":")).encode()
                self.assertEqual(output.getvalue().split(b"\n")[1], encoded)
                self.assertEqual(list(saved_elements(output, expected_meta=meta)), [expected])

    def test_every_truncation_fails_in_replay_and_markdown(self):
        for offset in range(len(self.data)):
            with self.subTest(offset=offset):
                document = io.BytesIO(self.data[:offset])
                with self.assertRaises(ValueError):
                    list(saved_elements(document))
                with self.assertRaises(ValueError):
                    write_markdown(document, self.meta, io.BytesIO())

    def test_malformed_document_cannot_end_replay_successfully(self):
        header, first, last, trailer = self.data.split(b"\n")
        for parts in (
            (b'{"other":[', first, last, trailer),
            (header, first[:-1], last, trailer),
            (header, first, trailer),
            (header, b"null,", last, trailer),
            (header, first, last, b"]}"),
            (header, first, last, b'],"source":"only"}'),
            (header, first, last, trailer, b"{}"),
        ):
            with self.subTest(parts=parts), self.assertRaises(ValueError):
                list(saved_elements(io.BytesIO(b"\n".join(parts))))

    def test_replay_is_incremental_and_supports_windows_line_endings(self):
        expected = json.loads(self.data)["elements"]
        for data in (self.data, self.data.replace(b"\n", b"\r\n") + b"\r\n"):
            document = io.BytesIO(data)
            elements = saved_elements(document)
            self.assertEqual(next(elements), expected[0])
            header, first, *_ = data.splitlines(keepends=True)
            self.assertEqual(document.tell(), len(header) + len(first))
            self.assertEqual(list(elements), expected[1:])
            self.assertEqual(list(saved_elements(document)), expected)

    def test_missing_duplicate_reordered_or_invalid_elements_fail_both_exports(self):
        stream = io.BytesIO()
        meta, _ = write_document("list.txt", b"Alpha.\n\nBeta.\n\nGamma.", stream)
        header, first, second, third, footer = stream.getvalue().split(b"\n")
        invalid = [
            [first, third], [first, second, second, third], [second, first, third],
            [first, second.replace(b'"e2"', b'"e02"'), third],
        ]
        row = json.loads(second[:-1])
        for key in ("id", "type", "text"):
            damaged = row.copy()
            del damaged[key]
            invalid.append([first, json.dumps(damaged).encode() + b",", third])
        for changes in ({"type": ""}, {"text": None}, {"type": "table"}, {"type": "heading"}):
            invalid.append([first, json.dumps(row | changes).encode() + b",", third])
        for rows in invalid:
            with self.subTest(rows=rows):
                document = io.BytesIO(b"\n".join([header, *rows, footer]))
                with self.assertRaises(ValueError):
                    list(saved_elements(document))
                with self.assertRaises(ValueError):
                    write_markdown(document, meta, io.BytesIO())

    def test_bad_trailer_values_and_mismatched_markdown_metadata(self):
        prefix, _ = self.data.rsplit(b"\n],", 1)
        for changes in ({"schema_version": "2.0"}, {"source": None}, {"parser": 2},
                        {"status": "unexpected"}, {"warnings": "oops"}, {"warnings": [None]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                list(saved_elements(io.BytesIO(prefix + b"\n]," + json.dumps(self.meta | changes).encode()[1:])))
        partial = io.BytesIO()
        meta, _ = write_document("costs.csv", b'id,x\n1,"unfinished', partial)
        self.assertEqual(meta["status"], "partial")
        for changes in ({"source": "wrong.csv"}, {"status": "complete"}, {"warnings": []},
                        {"format": "txt"}, {"parser": "another"}, {"title": "Different"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                write_markdown(partial, meta | changes, io.BytesIO())
        output = io.BytesIO()
        write_markdown(partial, meta, output)
        self.assertIn(b"Partial extraction", output.getvalue())

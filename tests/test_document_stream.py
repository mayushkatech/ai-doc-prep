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

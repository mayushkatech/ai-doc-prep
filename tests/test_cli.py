"""Exercise the real module entry point and failure paths in the shared writer."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from aidocprep import __version__, document_html, saved_elements, write_chunks, write_document, write_markdown
from aidocprep import cli
from aidocprep.tokenizer import load_tokenizer

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "web/samples/payment-terms.docx"
ENCRYPTED = ROOT / "tests/fixtures/tika/encrypted.xlsx"


def directory_link(link, target):
    if os.name == "nt":
        # Junctions work on Windows without developer mode or admin privileges.
        import _winapi
        _winapi.CreateJunction(str(target.resolve()), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def command(*args, isolated=False, env=None):
    return subprocess.run(
        [sys.executable, *(["-S"] if isolated else []), "-m", "aidocprep", *map(str, args)],
        cwd=ROOT, capture_output=True, env=env, timeout=60,
    )


def invoke(*args, **options):
    return command("convert", *args, **options)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "résumé 雪.txt"
        self.source.write_text("Hello 🌐\n\nAnother paragraph.", encoding="utf-8")
        self.destination = self.root / "result 雪.md"

    def run_file(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["convert", str(self.source), "-o", str(self.destination), *args])
        self.assertEqual(out.getvalue(), "")
        return code, err.getvalue()

    def test_version_examples_defaults_and_exit_codes_without_optional_readers(self):
        result = command("--version", isolated=True)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertEqual(result.stdout.decode().strip(), f"aidocprep {__version__}")
        for args in ((), ("convert",), ("batch",)):
            with self.subTest(args=args):
                result = command(*args, "--help", isolated=True)
                self.assertEqual((result.returncode, result.stderr), (0, b""))
                help_text = " ".join(result.stdout.decode().split())
                self.assertIn("Examples", help_text)
                self.assertIn("0 complete, 1 failure, 2 invalid usage, 3 partial recovery", help_text)
                if args:
                    self.assertIn("aidocprep " + args[0] + " ", help_text)
                    for value in ("json", "auto", "512", "64", "o200k_base"):
                        self.assertIn(f"default {value}", help_text)

    def test_explain_chunk_overlap_and_both_missing_prerequisites(self):
        code, err = self.run_file("--format", "chunks", "--limit", "32")
        self.assertEqual(code, 2)
        self.assertIn("default --overlap 64", err)
        self.assertIn("--overlap 0", err)
        result = invoke(self.source, "--format", "chunks", "--limit", "32", "--overlap", "0",
                        "--tokenizer", "cl100k_base", isolated=True,
                        env=dict(os.environ, TIKTOKEN_CACHE_DIR=str(self.root)))
        self.assertEqual((result.returncode, result.stdout), (1, b""))
        self.assertIn(b'python -m pip install "aidocprep[chunks]"', result.stderr)
        self.assertIn(b"python -m aidocprep.tokenizer cl100k_base", result.stderr)
        self.assertFalse(self.destination.exists())

    def test_scan_on_pdf_profile_explains_ocr_and_native_only_alternative(self):
        from reportlab.lib.utils import ImageReader
        from test_formats import pdf_bytes, scan

        self.source = self.root / "scan.pdf"
        self.source.write_bytes(pdf_bytes(lambda c: c.drawImage(ImageReader(scan()), 25, 170, width=330, height=65)))
        result = subprocess.run(
            [sys.executable, "-c", "import sys; sys.modules['zxingcpp'] = None; "
             "from aidocprep.cli import main; sys.exit(main())", "convert", self.source],
            cwd=ROOT, capture_output=True, timeout=60,
        )
        self.assertEqual((result.returncode, result.stdout), (1, b""))
        self.assertIn(b"aidocprep[full]", result.stderr)
        self.assertIn(b"Tesseract", result.stderr)
        self.assertIn(b"python -m setup_ocr", result.stderr)
        self.assertIn(b"--ocr off", result.stderr)
        self.assertNotIn(b"aidocprep[pdf]", result.stderr)
        result = invoke(self.source, isolated=True)
        self.assertIn(b"aidocprep[pdf]", result.stderr)

    @unittest.skipUnless(os.name == "nt", "Windows redirected code pages")
    def test_redirected_windows_diagnostics_are_utf8_for_single_and_batch(self):
        folder = self.root / "input"
        folder.mkdir()
        missing = folder / "résumé தமிழ் 雪.txt"
        missing.touch()
        archive = self.root / "partial.zip"
        with ZipFile(archive, "w") as files:
            files.writestr(missing.name, b"")
            files.writestr(self.source.name, self.source.read_bytes())
        env = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252")
        single = invoke(archive, env=env)
        self.assertEqual(single.returncode, 3)
        self.assertIn(missing.name, single.stderr.decode("utf-8"))
        expected = io.BytesIO()
        write_document(archive.name, archive.read_bytes(), expected)
        self.assertEqual(single.stdout, expected.getvalue())
        batch = command("batch", folder, "-o", self.root / "out", env=env)
        self.assertEqual((batch.returncode, batch.stdout), (1, b""))
        self.assertIn(missing.name, batch.stderr.decode("utf-8"))

    def test_embedded_cli_leaves_redirected_text_stream_unchanged(self):
        with io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="backslashreplace") as err:
            with redirect_stderr(err):
                self.assertEqual(cli.main(["convert", str(self.root / "résumé.txt")]), 1)
            err.flush()
            self.assertIn("résumé.txt".encode("cp1252"), err.buffer.getvalue())
            self.assertEqual(err.encoding, "cp1252")

    def test_default_json_and_explicit_stdout_match_sdk(self):
        document = io.BytesIO()
        write_document(self.source.name, self.source.read_bytes(), document)
        for args in ((), ("--format", "json", "--output", "-", "--ocr", "off")):
            with self.subTest(args=args):
                result = invoke(self.source, *args, isolated=True)
                self.assertEqual((result.returncode, result.stderr), (0, b""))
                self.assertEqual(result.stdout, document.getvalue())

    def test_html_and_markdown_match_complete_sdk(self):
        document, markdown = io.BytesIO(), io.BytesIO()
        meta, _ = write_document(SAMPLE.name, SAMPLE.read_bytes(), document)
        write_markdown(document, meta, markdown)
        html = document_html(meta["source"], saved_elements(document), meta["status"], meta["warnings"])
        for fmt, expected in (("html", html.encode()), ("md", markdown.getvalue())):
            with self.subTest(fmt=fmt):
                result = invoke(SAMPLE, "--format", fmt)
                self.assertEqual((result.returncode, result.stderr), (0, b""))
                self.assertEqual(result.stdout, expected)
        self.source = SAMPLE
        self.assertEqual(self.run_file("--format", "md", "--ocr", "off"), (0, ""))
        self.assertEqual(self.destination.read_bytes(), markdown.getvalue())

    def test_chunk_options_produce_sdk_json_lines(self):
        try:
            load_tokenizer()
        except RuntimeError as error:
            self.skipTest(str(error))
        document, expected = io.BytesIO(), io.BytesIO()
        meta, _ = write_document(self.source.name, self.source.read_bytes(), document)
        write_chunks(dict(meta, elements=list(saved_elements(document))), expected, limit=4, overlap=0)
        result = invoke(self.source, "--format", "chunks", "--limit", 4, "--overlap", 0,
                        "--tokenizer", "o200k_base")
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertEqual(result.stdout, expected.getvalue())

    def test_structural_only_input_does_not_publish_an_empty_chunk_export(self):
        try:
            load_tokenizer()
        except RuntimeError as error:
            self.skipTest(str(error))
        folder = self.root / "source"
        folder.mkdir()
        self.source = folder / "flags.xml"
        self.source.write_bytes(b"<settings><paid/><approved/></settings>")
        code, err = self.run_file("--format", "chunks")
        self.assertEqual(code, 1)
        self.assertIn("--format json or --format md", err)
        self.assertFalse(self.destination.exists())
        result = invoke(self.source, "--format", "chunks")
        self.assertEqual((result.returncode, result.stdout), (1, b""))
        batch = self.root / "batch"
        result = command("batch", folder, "-o", batch, "--format", "chunks")
        self.assertEqual(result.returncode, 1)
        item, = json.loads((batch / "manifest.json").read_bytes())["files"]
        self.assertEqual(item["status"], "failed")
        self.assertIn("No text to chunk", item["error"])
        self.assertFalse((batch / item["output"]).exists())

    def test_chunk_boundaries_and_table_controls_match_sdk(self):
        try:
            load_tokenizer()
        except RuntimeError as error:
            self.skipTest(str(error))
        self.source.write_bytes(b"Part one. Part two. Part three.\n\nNext paragraph.")
        document, expected = io.BytesIO(), io.BytesIO()
        meta, _ = write_document(self.source.name, self.source.read_bytes(), document)
        write_chunks(dict(meta, elements=list(saved_elements(document))), expected,
                     limit=5, overlap=0, strategy="sentence", table_headers="none")
        result = invoke(self.source, "--format", "chunks", "--strategy", "sentence",
                        "--table-headers", "none", "--limit", 5, "--overlap", 0)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertEqual(result.stdout, expected.getvalue())

    def test_invalid_flags_fail_before_any_write(self):
        for args in (("--format", "pdf"), ("--ocr", "yes"), ("--limit", "5"),
                     ("--strategy", "sentence"), ("--table-headers", "first"),
                     ("--format", "chunks", "--strategy", "invalid"),
                     ("--format", "chunks", "--table-headers", "last"),
                     ("--format", "chunks", "--tokenizer", "bad"),
                     ("--format", "chunks", "--limit", "1000001"),
                     ("--format", "chunks", "--overlap", "512")):
            with self.subTest(args=args):
                code, err = self.run_file(*args)
                self.assertEqual(code, 2)
                self.assertIn("usage:", err)
                self.assertFalse(self.destination.exists())

    def test_partial_recovers_original_order_warnings_and_status(self):
        self.source = self.root / "mixed.zip"
        with ZipFile(self.source, "w") as archive:
            archive.writestr("first.txt", b"First")
            archive.writestr("broken.txt", b"")
            archive.writestr("end.txt", b"Last")
        result = invoke(self.source)
        self.assertEqual(result.returncode, 3)
        self.assertIn(b"broken.txt", result.stderr)
        doc = json.loads(result.stdout)
        self.assertEqual(doc["status"], "partial")
        self.assertEqual([e["text"] for e in doc["elements"]], ["First", "Last"])
        self.assertEqual(self.run_file("--format", "md")[0], 3)
        self.assertIn("Partial extraction", self.destination.read_text(encoding="utf-8"))

    def test_failures_keep_diagnostics_out_of_stdout(self):
        bad = self.root / "broken.zip"
        bad.write_bytes(b"PK\x03\x04damaged")
        for file, detail in ((bad, b"damaged"), (ENCRYPTED, b"encrypted"), (SAMPLE, b"dependency")):
            with self.subTest(file=file.name):
                result = invoke(file, isolated=file == SAMPLE)
                self.assertEqual((result.returncode, result.stdout), (1, b""))
                self.assertIn(detail, result.stderr)
        result = invoke(self.source, "--format", "chunks",
                        env=dict(os.environ, TIKTOKEN_CACHE_DIR=str(self.root)))
        self.assertEqual((result.returncode, result.stdout), (1, b""))
        self.assertIn(b"python -m aidocprep.tokenizer", result.stderr)

    def test_input_alias_and_existing_output_survive(self):
        original = self.source.read_bytes()
        os.link(self.source, self.destination)
        for path in (self.destination, self.source, self.source.parent / "." / self.source.name):
            with self.subTest(path=path):
                self.destination = path
                self.assertEqual(self.run_file()[0], 1)
                self.assertEqual(path.read_bytes(), original)
        self.destination = self.root / "prior.txt"
        self.destination.write_bytes(b"prior")
        self.assertEqual(self.run_file()[0], 1)
        self.assertEqual(self.destination.read_bytes(), b"prior")
        self.assertEqual(self.source.read_bytes(), original)

    def test_output_created_during_conversion_is_never_replaced(self):
        def race(*args):
            self.destination.write_bytes(b"new owner")
            return write_markdown(*args)

        with patch("aidocprep.cli.write_markdown", side_effect=race):
            self.assertEqual(self.run_file("--format", "md")[0], 1)
        self.assertEqual(self.destination.read_bytes(), b"new owner")
        self.assertCountEqual(self.root.iterdir(), [self.source, self.destination])

    def test_linked_output_ancestor_cannot_redirect_publication(self):
        outside = self.root / "outside"
        (outside / "child").mkdir(parents=True)
        directory_link(self.root / "link", outside)
        self.destination = self.root / "link/child/output.json"
        self.assertEqual(self.run_file()[0], 1)
        self.assertEqual(list((outside / "child").iterdir()), [])

    def test_platform_alias_cannot_redirect_publication(self):
        if os.name == "nt":
            self.destination = Path(str(self.source) + ":alternate")
        else:
            self.destination.symlink_to(self.root / "absent")
        self.assertEqual(self.run_file()[0], 1)
        self.assertFalse(self.destination.exists())
        if os.name != "nt":
            self.assertTrue(self.destination.is_symlink())

    def test_disk_errors_and_interrupts_leave_no_fragments(self):
        original = self.source.read_bytes()
        for exc in (OSError("disk full"), KeyboardInterrupt()):
            with self.subTest(exc=exc), patch("aidocprep.cli.os.fsync", side_effect=exc):
                code, err = self.run_file()
                self.assertEqual(code, 1)
                self.assertTrue(err)
                self.assertEqual(list(self.root.iterdir()), [self.source])
                self.assertEqual(self.source.read_bytes(), original)

    def test_late_chunk_failure_never_leaks_early_records(self):
        def fail(document, output, **options):
            print("reader diagnostic")
            output.write(b"early record")
            raise ValueError("limit too small")

        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("aidocprep.cli.write_chunks", side_effect=fail):
            self.assertEqual(cli.main(["convert", str(self.source), "--format", "chunks"]), 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("reader diagnostic", err.getvalue())
        self.assertIn("limit too small", err.getvalue())

    def test_size_limit_precedes_extraction(self):
        with patch("aidocprep.cli.MAX_BYTES", 2):
            code, err = self.run_file()
        self.assertEqual(code, 1)
        self.assertIn("limit", err)
        self.assertFalse(self.destination.exists())

"""Exercise opt-in batch caching with synthetic local inputs."""

import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch

from aidocprep import __version__, batch, cli


class IncrementalBatch(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = root / "inputs"
        self.source.mkdir()
        self.output = root / "exports"
        self.manifest = self.output / "manifest.json"

    def put(self, name, content):
        source = self.source / name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(content)
        return source

    def run_cli(self, *flags, code=0, incremental=True):
        out, err = io.StringIO(), io.StringIO()
        argv = ["batch", str(self.source), "-o", str(self.output), *flags]
        if incremental:
            argv.append("--incremental")
        with redirect_stdout(out), redirect_stderr(err):
            actual = cli.main(argv)
        self.assertEqual(actual, code, err.getvalue())
        self.assertFalse(out.getvalue())
        self.assertFalse(list(self.output.rglob(".aidocprep-*")))
        return err.getvalue()

    def records(self):
        data = json.loads(self.manifest.read_bytes())
        self.assertEqual(data["schema_version"], "1.1")
        self.assertTrue(data["incremental"])
        self.assertEqual(sum(data["counts"].values()), len(data["files"]))
        return {item["input"]: item for item in data["files"]}

    def test_edit_with_same_size_and_timestamp_add_remove_and_reintroduce(self):
        source = self.put("a.txt", b"EUR 2")
        self.put("other/b.txt", b"still here")
        self.run_cli()
        self.assertEqual(json.loads(self.manifest.read_bytes())["sdk_version"], __version__)
        old = source.stat()
        with patch.object(batch, "convert_one", wraps=cli.convert_one) as render:
            self.assertIn("0 attempted, 0 written, 2 reused", self.run_cli())
            render.assert_not_called()
            self.put("a.txt", b"EUR 3")
            os.utime(source, ns=(old.st_atime_ns, old.st_mtime_ns))
            self.put("new.txt", b"new")
            self.assertIn("2 attempted, 2 written, 1 reused", self.run_cli())
            self.assertEqual([c.args[0].name for c in render.call_args_list], ["a.txt", "new.txt"])
        result = self.output / "a.txt.json"
        self.assertIn(b"EUR 3", result.read_bytes())
        self.assertEqual(self.records()["a.txt"]["source_sha256"], hashlib.sha256(b"EUR 3").hexdigest())
        source.unlink()
        self.assertIn("1 removed", self.run_cli())
        self.assertIn(b"EUR 3", result.read_bytes())
        self.assertEqual(self.records()["a.txt"]["status"], "removed")
        self.put("a.txt", b"EUR 4")
        self.assertIn("1 attempted, 1 written, 2 reused", self.run_cli())
        self.assertIn(b"EUR 4", result.read_bytes())
        result.unlink()
        self.assertIn("1 attempted, 1 written, 2 reused", self.run_cli())
        self.assertIn(b"EUR 4", result.read_bytes())

    def test_partials_and_failures_retry_and_failed_refresh_preserves_old_bytes(self):
        self.put("part.jsonl", b'{"a":1}\nbroken')
        self.put("bad.txt", b"")
        self.run_cli(code=1)
        self.put("bad.txt", b"fixed")
        self.assertIn("2 attempted, 2 written, 0 reused", self.run_cli(code=3))
        self.put("part.jsonl", b'{"a":2}')
        self.assertIn("1 attempted, 1 written, 1 reused", self.run_cli())
        target = self.output / "part.jsonl.json"
        prior = target.read_bytes()
        self.put("part.jsonl", b"")
        self.assertIn("retained", self.run_cli(code=1))
        failed = self.records()["part.jsonl"]
        self.assertEqual(failed["status"], "failed")
        self.assertNotIn("output_sha256", failed)
        self.assertEqual(failed["previous_output_sha256"], hashlib.sha256(prior).hexdigest())
        self.assertEqual(target.read_bytes(), prior)
        self.put("part.jsonl", b'{"a":3}')
        self.run_cli()
        self.assertNotIn("previous_output_sha256", self.records()["part.jsonl"])
        self.assertNotEqual(target.read_bytes(), prior)

    def test_changed_sdk_and_options_refresh_cache_and_legacy_mode_stays_separate(self):
        self.put("one.txt", b"same")
        self.run_cli("--format", "md")
        self.assertIn("1 written", self.run_cli("--format", "md", "--ocr", "off"))
        with patch.object(batch, "__version__", "next"):
            self.assertIn("1 written", self.run_cli("--format", "md", "--ocr", "off"))
            self.assertIn("1 reused", self.run_cli("--format", "md", "--ocr", "off"))
        state = self.manifest.read_bytes()
        self.run_cli("--format", "json", code=1)
        self.run_cli("--retry-failed", code=2)
        self.run_cli("--format", "md", "--retry-failed", incremental=False, code=1)
        self.assertEqual(self.manifest.read_bytes(), state)

    def test_added_html_reader_refreshes_cached_email_once(self):
        mail = EmailMessage()
        mail.set_content("Account summary")
        mail.add_alternative("<p>Account summary</p><p>Payment due $562.93</p>", subtype="html")
        self.put("invoice.eml", mail.as_bytes())
        target = self.output / "invoice.eml.json"
        with patch.dict("sys.modules", {"bs4": None}):
            self.run_cli()
            self.assertEqual(self.records()["invoice.eml"]["status"], "complete")
            self.assertNotIn(b"562.93", target.read_bytes())
            self.assertIn("1 reused", self.run_cli())
        self.assertIn("1 written", self.run_cli())
        self.assertIn(b"Payment due $562.93", target.read_bytes())
        self.assertIn("1 reused", self.run_cli())

    def test_changed_reader_version_and_older_manifest_refresh_once(self):
        from importlib.metadata import version

        self.put("note.txt", b"Same source")
        self.run_cli()
        state = json.loads(self.manifest.read_bytes())
        self.assertRegex(state.pop("readers_sha256"), r"^[0-9a-f]{64}$")
        settings = {k: v for k, v in state.items() if k not in {"files", "counts", "files_sha256"}}
        state["files_sha256"] = batch._checksum([settings, state["files"]])
        self.manifest.write_text(json.dumps(state), encoding="utf8")
        self.assertIn("1 written", self.run_cli())
        self.assertIn("1 reused", self.run_cli())
        with patch("importlib.metadata.version", lambda name: "next" if name == "beautifulsoup4" else version(name)):
            self.assertIn("1 written", self.run_cli())
            self.assertIn("1 reused", self.run_cli())

    def test_same_version_rebuild_and_older_manifest_refresh_once(self):
        self.put("ledger.csv", b"<p>\tamount\nA100\t20")
        flags = ("--delimiter", "tab")
        self.run_cli(*flags)
        state = json.loads(self.manifest.read_bytes())
        self.assertRegex(state.pop("converter_sha256"), r"^[0-9a-f]{64}$")
        # Simulate the earlier v1.1 incremental manifest without a converter fingerprint.
        settings = {k: v for k, v in state.items() if k not in {"files", "counts", "files_sha256"}}
        state["files_sha256"] = batch._checksum([settings, state["files"]])
        self.manifest.write_text(json.dumps(state), encoding="utf8")
        self.assertIn("1 written", self.run_cli(*flags))
        self.assertIn("1 reused", self.run_cli(*flags))
        with patch.object(batch, "_converter_digest", return_value="a" * 64):
            self.assertIn("1 written", self.run_cli(*flags))
            self.assertIn("1 reused", self.run_cli(*flags))
        target = self.output / "ledger.csv.json"
        target.write_bytes(b"user edits")
        self.assertIn("Cannot verify", self.run_cli(*flags, code=1))
        self.assertEqual(target.read_bytes(), b"user edits")

    def test_fingerprint_includes_reader_and_java_code_only(self):
        base = self.source / "modules"
        base.mkdir()
        reader = base / "example.py"
        java = base / "Reader.java"
        reader.write_bytes(b"version = 1\n")
        java.write_bytes(b"class Reader {}")
        with patch.object(batch, "package_files", return_value=base):
            original = batch._converter_digest()
            (base / "cache.pyc").write_bytes(b"temporary")
            reader.write_bytes(b"version = 1\r\n")
            self.assertEqual(batch._converter_digest(), original)
            reader.write_bytes(b"version = 2\n")
            changed = batch._converter_digest()
            self.assertNotEqual(changed, original)
            java.write_bytes(b"class Other {}")
            self.assertNotEqual(batch._converter_digest(), changed)

    def test_unrelated_files_and_manifest_tampering(self):
        self.output.mkdir()
        target = self.output / "note.txt.json"
        target.write_bytes(b"owner data")
        self.put("note.txt", b"data")
        for _ in range(2):
            self.run_cli(code=1)
            self.assertEqual(target.read_bytes(), b"owner data")
        target.rename(self.output / "original")
        self.run_cli()
        original = target.read_bytes()
        data = json.loads(self.manifest.read_bytes())
        self.put("note.txt", b"edit")
        data["files"][0]["source_sha256"] = hashlib.sha256(b"edit").hexdigest()
        self.manifest.write_text(json.dumps(data))
        self.run_cli(code=1)
        self.assertEqual(target.read_bytes(), original)

    def test_edited_or_linked_output_blocks_whole_run(self):
        self.put("z.txt", b"notes")
        self.run_cli()
        before = self.manifest.read_bytes()
        self.put("new.txt", b"new")
        target = self.output / "z.txt.json"
        original = target.read_bytes()
        target.write_bytes(original.replace(b"notes", b"edits"))
        self.assertIn("Cannot verify", self.run_cli(code=1))
        target.write_bytes(original)
        os.link(target, self.output / "alias")
        self.assertIn("Cannot verify", self.run_cli(code=1))
        self.assertFalse((self.output / "new.txt.json").exists())
        self.assertEqual(self.manifest.read_bytes(), before)

    def test_concurrent_edit_cannot_be_overwritten(self):
        self.put("a.txt", b"first")
        self.run_cli()
        target = self.output / "a.txt.json"
        self.put("a.txt", b"edited")

        def change(*args, **kwargs):
            target.write_bytes(b"another owner")
            return cli.convert_one(*args, **kwargs)

        with patch.object(batch, "convert_one", side_effect=change):
            self.assertIn("Cannot verify", self.run_cli(code=1))
        self.assertEqual(target.read_bytes(), b"another owner")
        self.assertEqual(self.records()["a.txt"]["status"], "failed")

    def test_interrupt_after_publication_resumes_only_pending_files(self):
        for name in ("a.txt", "b.txt"):
            self.put(name, b"original")
        self.run_cli()
        for name in ("a.txt", "b.txt"):
            self.put(name, b"changed")
        replace = os.replace

        def interrupt(staged, target):
            replace(staged, target)
            if target.name == "a.txt.json":
                raise KeyboardInterrupt

        with patch.object(batch.os, "replace", side_effect=interrupt):
            self.run_cli(code=1)
        self.assertEqual([f["status"] for f in self.records().values()], ["complete", "pending"])
        self.assertIn("1 attempted, 1 written, 1 reused", self.run_cli())

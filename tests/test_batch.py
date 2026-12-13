"""Batch conversion safeguards and recovery across process runs."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from test_cli import ENCRYPTED, directory_link

from aidocprep import cli


class BatchConversion(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root / "input"
        self.output = self.root / "result"
        self.source.mkdir()
        self.manifest = self.output / "manifest.json"

    def invoke(self, *args, destination=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["batch", str(self.source), "--output", str(destination or self.output), *args])
        self.assertEqual(out.getvalue(), "")
        return code, err.getvalue()

    def records(self, complete=0, partial=0, failed=0, pending=0):
        report = json.loads(self.manifest.read_bytes())
        self.assertEqual(report["counts"], dict(complete=complete, partial=partial, failed=failed, pending=pending))
        files = report["files"]
        self.assertEqual(len(files), complete + partial + failed + pending)
        self.assertEqual([f["input"] for f in files], sorted(f["input"] for f in files))
        self.assertFalse(list(self.output.rglob(".aidocprep-*")))
        return {f["input"]: f for f in files}

    def put(self, name, content=b"readable"):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def partial(self):
        with ZipFile(self.source / "partial.zip", "w") as archive:
            archive.writestr("broken.txt", b"")
            archive.writestr("retained.txt", b"Retained")

    def test_mixed_tree_continues_retries_only_failures_and_retains_partial(self):
        self.put("z/report.txt", b"South")
        self.put("a/report.txt", b"North")
        self.partial()
        self.put("locked.xlsx", ENCRYPTED.read_bytes())
        self.put("prior.txt")
        self.output.mkdir()
        prior = self.output / "prior.txt.md"
        prior.write_bytes(b"unrelated")
        flags = ["--format", "md", "--ocr", "off"]
        code, err = self.invoke(*flags)
        self.assertEqual(code, 1)
        self.assertIn("2 failed", err)
        self.assertEqual(prior.read_bytes(), b"unrelated")
        entries = self.records(complete=2, partial=1, failed=2)
        self.assertIn("encrypted", entries["locked.xlsx"]["error"])
        self.assertNotIn("locked.xlsx.md", [p.name for p in self.output.iterdir()])
        self.assertEqual(entries["a/report.txt"]["output"], "a/report.txt.md")
        self.assertIn("broken.txt", str(entries["partial.zip"]["warnings"]))
        successful = {}
        for name, term in (("a/report.txt", b"North"), ("z/report.txt", b"South"),
                           ("partial.zip", b"Retained")):
            file = self.output / entries[name]["output"]
            self.assertIn(term, file.read_bytes())
            successful[file] = file.stat().st_ino, file.read_bytes()

        self.put("locked.xlsx", b"recovered content")
        prior.rename(self.output / "backup")
        self.put("added.txt")
        with patch("aidocprep.batch.convert_one", wraps=cli.convert_one) as convert:
            self.assertEqual(self.invoke(*flags, "--retry-failed")[0], 3)
        self.assertEqual([c.args[0].name for c in convert.call_args_list], ["locked.xlsx", "prior.txt"])
        self.records(complete=4, partial=1)
        self.assertFalse((self.output / "added.txt.md").exists())
        for file, state in successful.items():
            self.assertEqual((file.stat().st_ino, file.read_bytes()), state)
        self.assertEqual((self.output / "backup").read_bytes(), b"unrelated")

    def test_interrupt_and_retry_preserve_prior_exports(self):
        for name in ("a.txt", "b.txt", "c.txt"):
            self.put(name)
        original = cli._render

        def interrupt(source, stream, args):
            if source.name == "b.txt":
                stream.write(b"fragment")
                raise KeyboardInterrupt()
            return original(source, stream, args)

        with patch("aidocprep.cli._render", side_effect=interrupt):
            self.assertEqual(self.invoke()[0], 1)
        records = self.records(complete=1, failed=1, pending=1)
        self.assertEqual(records["b.txt"]["status"], "failed")
        self.assertFalse((self.output / "b.txt.json").exists())
        prior = self.output / "a.txt.json"
        previous = prior.stat().st_ino
        self.assertEqual(self.invoke("--retry-failed")[0], 0)
        self.records(complete=3)
        self.assertEqual(prior.stat().st_ino, previous)
        self.assertEqual(len(list(self.output.glob("*.txt.json"))), 3)

    def test_interrupt_after_atomic_publication_recognizes_completed_file(self):
        self.put("a.txt")
        self.put("b.txt")
        publish = cli._publish

        def interrupt(staged, destination):
            publish(staged, destination)
            if destination.name == "a.txt.json":
                raise KeyboardInterrupt()

        with patch("aidocprep.cli._publish", side_effect=interrupt):
            self.assertEqual(self.invoke()[0], 1)
        self.records(complete=1, pending=1)
        self.assertEqual(self.invoke("--retry-failed")[0], 0)
        self.records(complete=2)

    def test_overlap_in_either_direction_and_normalized_paths_are_invalid(self):
        source = self.put("sub/doc.txt")
        for dest in (self.source, self.root, self.source / "result", self.root / "other/../input/result"):
            with self.subTest(dest=dest):
                self.assertEqual(self.invoke(destination=dest)[0], 1)
                self.assertFalse((dest / "manifest.json").exists())
        self.assertEqual(source.read_bytes(), b"readable")
        self.assertFalse((self.source / "result").exists())

    def test_name_collisions_fail_preflight_before_creating_directories(self):
        folder = self.source
        for i, names in enumerate((("ß.txt", "ss.txt"), ("manifest",), ("MANIFEST.JSON/sub.txt",),
                                   ("report.txt", "REPORT.TXT.JSON/else.txt"))):
            with self.subTest(names=names):
                self.source = folder / str(i)
                for name in names:
                    self.put(name)
                code, err = self.invoke()
                self.assertEqual(code, 1)
                self.assertIn("collision", err)
                self.assertFalse(self.output.exists())

    def test_linked_source_directory_is_skipped(self):
        self.put("real.txt")
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_bytes(b"outside")
        directory_link(self.source / "link", outside)
        if os.name != "nt":
            (self.source / "file.txt").symlink_to(outside / "secret.txt")
            (self.source / "absent.txt").symlink_to(outside / "absent")
            os.mkfifo(self.source / "not-a-document")
        self.assertEqual(self.invoke("--format", "html")[0], 0)
        self.assertEqual(list(self.records(complete=1)), ["real.txt"])
        self.assertTrue((self.output / "real.txt.html").exists())

    def test_linked_output_ancestor_and_mirrored_directory_are_rejected(self):
        self.put("folder/source.txt")
        self.output.mkdir()
        outside = self.root / "outside"
        outside.mkdir()
        directory_link(self.output / "folder", outside)
        for dest in (self.output, self.output / "folder/new", self.output / "absent/../folder/new"):
            self.assertEqual(self.invoke(destination=dest)[0], 1)
            self.assertFalse(self.manifest.exists())
            self.assertEqual(list(outside.iterdir()), [])

    def test_old_manifest_and_hardlinked_manifest_are_not_overwritten(self):
        self.put("a.txt")
        self.output.mkdir()
        saved = self.root / "unrelated"
        saved.write_text("private", encoding="utf-8")
        os.link(saved, self.manifest)
        for flags in ((), ("--retry-failed",)):
            self.assertEqual(self.invoke(*flags)[0], 1)
            self.assertEqual(saved.read_bytes(), b"private")
            self.assertEqual(self.manifest.read_bytes(), b"private")

    def test_missing_success_wrong_options_and_corrupt_or_traversing_manifest(self):
        self.put("a.txt")
        self.put("z.txt", b"")
        self.assertEqual(self.invoke()[0], 1)
        original = self.manifest.read_bytes()
        self.assertEqual(self.invoke("--retry-failed", "--format", "md")[0], 1)
        self.assertEqual(self.manifest.read_bytes(), original)
        for key in ("input", "output"):
            with self.subTest(key=key):
                data = json.loads(original)
                data["files"][1][key] = "../foreign.txt"
                self.manifest.write_text(json.dumps(data), encoding="utf-8")
                before = self.manifest.read_bytes()
                self.assertEqual(self.invoke("--retry-failed")[0], 1)
                self.assertEqual(self.manifest.read_bytes(), before)
                self.assertFalse((self.root / "foreign.txt").exists())
        self.manifest.write_bytes(b"broken")
        self.assertEqual(self.invoke("--retry-failed")[0], 1)
        self.assertEqual(self.manifest.read_bytes(), b"broken")
        self.manifest.write_bytes(original)
        (self.output / "a.txt.json").rename(self.root / "elsewhere")
        self.assertEqual(self.invoke("--retry-failed")[0], 1)
        self.assertEqual(self.manifest.read_bytes(), original)

    def test_wrong_counts_and_failed_refresh_keep_prior_manifest_intact(self):
        self.put("a.txt")
        self.assertEqual(self.invoke()[0], 0)
        original = self.manifest.read_bytes()
        with patch("aidocprep.batch.os.replace", side_effect=OSError("disk full")):
            self.assertEqual(self.invoke("--retry-failed")[0], 1)
        self.assertEqual(self.manifest.read_bytes(), original)
        self.assertFalse(list(self.output.rglob(".aidocprep-*")))
        wrong = json.loads(original)
        wrong["counts"]["failed"] += 1
        self.manifest.write_bytes(json.dumps(wrong).encode())
        self.assertEqual(self.invoke("--retry-failed")[0], 1)
        self.assertEqual(json.loads(self.manifest.read_bytes()), wrong)

    def test_external_manifest_change_during_conversion_survives(self):
        self.put("a.txt")

        def change(*args, **kwargs):
            self.manifest.write_bytes(b"new owner")
            return cli.convert_one(*args, **kwargs)

        with patch("aidocprep.batch.convert_one", side_effect=change):
            self.assertEqual(self.invoke()[0], 1)
        self.assertEqual(self.manifest.read_bytes(), b"new owner")

    def test_truncated_manifest_with_adjusted_counts_is_rejected(self):
        self.put("empty.txt", b"")
        self.assertEqual(self.invoke()[0], 1)
        report = json.loads(self.manifest.read_bytes())
        report["files"].clear()
        report["counts"]["failed"] = 0
        self.manifest.write_bytes(json.dumps(report).encode())
        self.assertEqual(self.invoke("--retry-failed")[0], 1)
        self.assertEqual(json.loads(self.manifest.read_bytes()), report)

    def test_stale_pending_manifest_never_claims_an_existing_output(self):
        self.put("a.txt")
        with patch("aidocprep.batch.os.replace", side_effect=OSError("stopped before final snapshot")):
            self.assertEqual(self.invoke()[0], 1)
        self.records(pending=1)
        destination = self.output / "a.txt.json"
        previous = destination.stat().st_ino, destination.read_bytes()
        self.assertEqual(self.invoke("--retry-failed")[0], 1)
        self.assertIn("already exists", self.records(failed=1)["a.txt"]["error"])
        self.assertEqual((destination.stat().st_ino, destination.read_bytes()), previous)

    def test_interrupt_after_partial_keeps_that_output_on_retry(self):
        self.partial()
        self.put("z.txt")
        original = cli._render

        def interrupt(source, stream, args):
            if source.name == "z.txt":
                raise KeyboardInterrupt()
            return original(source, stream, args)

        with patch("aidocprep.cli._render", side_effect=interrupt):
            self.assertEqual(self.invoke()[0], 1)
        self.records(partial=1, failed=1)
        recovered = self.output / "partial.zip.json"
        previous = recovered.stat().st_ino
        self.assertEqual(self.invoke("--retry-failed")[0], 3)
        self.assertEqual(recovered.stat().st_ino, previous)
        self.records(partial=1, complete=1)

    def test_missing_vocabulary_records_actionable_failure_without_output(self):
        self.put("a.txt")
        with patch.dict(os.environ, {"TIKTOKEN_CACHE_DIR": str(self.root)}):
            self.assertEqual(self.invoke("--format", "chunks")[0], 1)
        item = self.records(failed=1)["a.txt"]
        self.assertIn("python -m aidocprep.tokenizer", item["error"])
        self.assertEqual(item["output"], "a.txt.jsonl")
        self.assertFalse((self.output / item["output"]).exists())

"""Exercise a real process exit without a finally block, using only temporary files."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from aidocprep import batch, cli


INTERRUPT = """
import os, sys
sys.path.insert(0, sys.argv.pop(1))
from aidocprep import batch, cli
original = batch._attempt
def stop_after_publication(*args, **kwargs):
    original(*args, **kwargs)
    os._exit(27)
batch._attempt = stop_after_publication
sys.exit(cli.main())
"""


class BatchRecovery(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root / "inputs"
        self.output = self.root / "exports"
        self.source.mkdir()
        for name in ("a.txt", "b.txt"):
            (self.source / name).write_bytes(b"first")
        self.target = self.output / "a.txt.json"
        self.manifest = self.output / "manifest.json"
        self.args = ["batch", str(self.source), "-o", str(self.output)]

    def crash(self, *flags):
        result = subprocess.run([sys.executable, "-I", "-c", INTERRUPT, str(Path(batch.__file__).parents[1]),
                                 *self.args, *flags], cwd=self.root, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 27, result.stderr)
        self.assertTrue(self.target.exists())
        self.assertEqual(json.loads(self.manifest.read_bytes())["files"][0]["status"], "pending")
        return next(self.output.glob(".aidocprep-*.progress"))

    def run_cli(self, *flags, code=0):
        err = io.StringIO()
        with redirect_stderr(err):
            actual = cli.main([*self.args, *flags])
        self.assertEqual(actual, code, err.getvalue())
        return err.getvalue()

    def test_crash_after_publication_recovers_incremental_progress(self):
        journal = self.crash("--incremental")
        identity = self.target.stat().st_ino
        with journal.open("ab") as stream:
            stream.write(b'["unfinished')
        self.assertIn("1 written, 1 reused", self.run_cli("--incremental"))
        self.assertEqual(self.target.stat().st_ino, identity)
        self.assertEqual(json.loads(self.manifest.read_bytes())["counts"]["complete"], 2)
        self.assertFalse(list(self.output.glob(".aidocprep-*")))
        self.assertIn("2 reused", self.run_cli("--incremental"))

    def test_retry_recovers_published_progress_after_hard_exit(self):
        self.crash()
        self.assertIn("1 written, 1 reused", self.run_cli("--retry-failed"))
        self.assertFalse(list(self.output.glob(".aidocprep-*")))

    def test_input_removed_while_stopped_then_reintroduced(self):
        self.crash("--incremental")
        source = self.source / "a.txt"
        source.unlink()
        for _ in range(2):
            self.run_cli("--incremental")
            self.assertIn(b"first", self.target.read_bytes())
        source.write_bytes(b"third")
        self.assertIn("1 written, 1 reused", self.run_cli("--incremental"))
        self.assertIn(b"third", self.target.read_bytes())

    def test_recovered_refresh_checks_the_current_source_again(self):
        self.run_cli("--incremental")
        for name in ("a.txt", "b.txt"):
            (self.source / name).write_bytes(b"other")
        self.crash("--incremental")
        self.assertIn(b"other", self.target.read_bytes())
        (self.source / "a.txt").write_bytes(b"third")
        self.assertIn("2 written, 0 reused", self.run_cli("--incremental"))
        self.assertIn(b"third", self.target.read_bytes())

    def test_recovery_preserves_edited_and_replaced_files(self):
        journal = self.crash("--incremental")
        before = self.manifest.read_bytes()
        original = self.target.read_bytes()
        self.target.write_bytes(original.replace(b"first", b"edits"))
        self.assertIn("Cannot verify", self.run_cli("--incremental", code=1))
        self.assertIn(b"edits", self.target.read_bytes())
        self.target.rename(self.root / "edited")
        self.target.write_bytes(original)
        self.assertIn("Cannot verify", self.run_cli("--incremental", code=1))
        self.assertTrue(journal.is_file())
        self.assertEqual(before, self.manifest.read_bytes())
        self.assertFalse((self.output / "b.txt.json").exists())

    def test_corrupt_receipt_is_never_used(self):
        journal = self.crash("--incremental")
        journal.write_bytes(journal.read_bytes().replace(b"complete", b"partial"))
        self.assertIn("Invalid batch journal", self.run_cli("--incremental", code=1))
        self.assertFalse((self.output / "b.txt.json").exists())

    def test_failed_snapshot_keeps_evidence_for_the_next_retry(self):
        with patch.object(batch.os, "replace", side_effect=OSError("disk full")):
            self.run_cli(code=1)
        self.assertIn("2 reused", self.run_cli("--retry-failed"))
        self.assertFalse(list(self.output.glob(".aidocprep-*")))

    def test_checkpoint_without_publication_never_claims_a_file(self):
        real_publish = cli._publish

        def no_publish(staged, dest):
            if dest == self.target:
                raise OSError("interrupted before publication")
            real_publish(staged, dest)

        with patch.object(cli, "_publish", side_effect=no_publish), patch.object(
                batch.os, "replace", side_effect=OSError("stopped before snapshot")):
            self.run_cli("--incremental", code=1)
        self.assertFalse(self.target.exists())
        self.assertIn("1 written, 1 reused", self.run_cli("--incremental"))

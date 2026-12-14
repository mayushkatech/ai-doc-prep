"""Exercise private-input checks only on invented bytes in a temporary folder."""

import hashlib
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

from quality import preflight

PRACTICE_SEAL = "9cfb5066133018423df56e6104ee0857b17b543c1c698d423a58082c8f352b40"


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "rehearsal"
        self.root = self.folder / "practice"
        self.sources = self.root / "sources"
        self.manifest = self.root / "manifest.json"
        self.enterContext(patch.dict(os.environ, {
            "AIDOCPREP_HOLDOUT": str(self.root),
            "AIDOCPREP_HOLDOUT_SHA256": PRACTICE_SEAL,
        }))

    def invoke(self, *args, code=0):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            try:
                result = preflight.main(args)
            except SystemExit as exc:
                result = exc.code
        self.assertEqual(result, code, stream.getvalue())
        return stream.getvalue()

    def test_standalone_rehearsal_is_deterministic_and_no_overwrite(self):
        command = [sys.executable, "-I", "-S", str(Path(preflight.__file__).resolve())]
        result = subprocess.check_output([*command, "--make-practice", self.folder])
        self.assertEqual(json.loads(result), {"practice_only": True, "manifest_sha256": PRACTICE_SEAL})
        self.assertEqual(hashlib.sha256(self.manifest.read_bytes()).hexdigest(), PRACTICE_SEAL)
        report = json.loads(subprocess.check_output(command))
        self.assertEqual((report["cases"], report["critical"]), (4, 3))
        self.assertEqual(report["lean_cases"], [f"case-{i:03}" for i in range(1, 5)])
        self.assertEqual(report["practice_cases"], report["lean_cases"])
        self.assertFalse(report["source_problems"])
        self.assertTrue((self.folder / "screen_reader.md").is_file())
        self.assertEqual((self.folder / "pages.txt").read_bytes().split(b"\n\n")[40], b"Section 41")
        self.assertGreater((self.folder / "long.txt").stat().st_size, 300000)
        self.manifest.write_bytes(b"keep")
        self.invoke("--make-practice", str(self.folder), code=2)
        self.assertEqual(self.manifest.read_bytes(), b"keep")

    def test_changed_missing_and_unreadable_are_reported_without_names(self):
        preflight.make_practice(self.folder)
        (self.sources / "practice-a.csv").write_bytes(b"confidential")
        (self.sources / "practice-b.jsonl").unlink()
        (self.sources / "practice-c.json").unlink()
        (self.sources / "practice-c.json").mkdir()
        output = self.invoke(code=1)
        self.assertEqual(set(json.loads(output)["source_problems"]), {"case-001", "case-002", "case-003"})
        for private in ("practice-a", "practice-b", "practice-c", "confidential", "Delivery", str(self.root)):
            self.assertNotIn(private, output)

    def test_checks_omitted_cases_too_and_never_prints_their_labels(self):
        preflight.make_practice(self.folder)
        data = b"private original"
        (self.sources / "client.PDF").write_bytes(data)
        labels = json.loads(self.manifest.read_bytes())
        labels["client.PDF"] = {
            "critical": True, "ocr": True, "producer": "private-producer", "language": "en",
            "sha256": hashlib.sha256(data).hexdigest(), "facts": [{"text": "sensitive"}],
        }
        self.manifest.write_text(json.dumps(labels), encoding="utf8")
        os.environ["AIDOCPREP_HOLDOUT_SHA256"] = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        output = self.invoke()
        self.assertEqual(json.loads(output)["omitted_from_lean"], ["case-005"])
        self.assertEqual(len(json.loads(output)["practice_cases"]), 4)
        for private in ("client", "private", "sensitive"):
            self.assertNotIn(private, output)
        (self.sources / "client.PDF").write_bytes(b"changed")
        self.assertIn("case-005", self.invoke(code=1))

    def test_manifest_seal_is_required_before_reading_sources(self):
        preflight.make_practice(self.folder)
        self.manifest.write_bytes(b"invalid")
        with patch("hashlib.file_digest", side_effect=AssertionError):
            self.assertIn("manifest hash mismatch", self.invoke(code=2))

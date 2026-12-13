"""Check the barcode-reader source and build inputs without Docker."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from container import sources
from container.zxing import build


class BarcodeBuildTests(unittest.TestCase):
    def test_barcode_source_matches_collection(self):
        item = build.INPUTS["zxing-cpp"]
        expected = "python/zxing-cpp/zxing_cpp-" + item["version"] + ".tar.gz"
        self.assertIn((expected, item["sha256"], item["url"]), set(sources.entries()))

    def test_changed_archive_rejected_before_install_or_unpack(self):
        with tempfile.TemporaryDirectory() as directory, patch("subprocess.run") as run:
            path = Path(directory)
            item = build.INPUTS["zxing-cpp"]
            (path / item["url"].split("/")[-1]).write_bytes(b"corrupt")
            with patch.object(build, "ROOT", path), self.assertRaisesRegex(SystemExit, "Incorrect digest"):
                build.build()
            run.assert_not_called()

    def test_unknown_binding_layout_rejected(self):
        with self.assertRaises(ValueError):
            build.reader_only("changed upstream bindings")

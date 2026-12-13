"""Offline checks for the Office JAR and the Maven input inventory."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from container.tika import build
from setup_tika import DIGEST


class OfficeBuildTests(unittest.TestCase):
    def test_inventory_covers_approved_components_and_sources(self):
        self.assertEqual(build.APP["sha256"], DIGEST)
        self.assertRegex(build.LOCK["output_sha256"], r"^[0-9a-f]{64}$")
        coordinates = [item["coordinate"] for item in build.COMPONENTS]
        self.assertEqual(coordinates, sorted(set(coordinates)))
        artifacts = {coord.split(":")[1] for coord in coordinates}
        self.assertTrue({"tika-parser-microsoft-module", "tika-parser-miscoffice-module",
                         "poi", "poi-scratchpad", "poi-ooxml-full"} <= artifacts)
        self.assertFalse({"junrar", "jhighlight", "juniversalchardet",
                          "tika-parser-pkg-module", "tika-parser-code-module"} & artifacts)
        for item in build.COMPONENTS:
            with self.subTest(component=item["coordinate"]):
                self.assertIn(item["license"], {"Apache-2.0", "MIT", "BSD-3-Clause",
                                                "BSD-3-Clause-No-Nuclear-Warranty"})
                self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
                if item["sources_sha256"] is None:
                    self.assertEqual(item["coordinate"], "com.adobe.xmp:xmpcore:6.1.11")
                    self.assertEqual(item["license"], "BSD-3-Clause")
                else:
                    self.assertRegex(item["sources_sha256"], r"^[0-9a-f]{64}$")

    def test_service_filter_leaves_only_available_providers_and_marks_changes(self):
        original = b"# Apache header\na.Office\nb.Archive\nc.Text # comment\n"
        kept = {"a/Office.class", "c/Text.class"}
        filtered = build.service(original, kept)
        self.assertTrue(filtered.startswith(b"# AIDocPrep"))
        self.assertTrue(filtered.endswith(b"# Apache header\na.Office\nc.Text # comment\n"))
        self.assertEqual(build.service(filtered, kept), filtered)
        self.assertIsNone(build.service(original, set()))
        self.assertEqual(build.service(original, kept | {"b/Archive.class"}), original)

    def test_offline_cache_and_unverified_inputs_fail_before_network_or_replacement(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(build, "urlopen") as network:
            cache = Path(temp)
            source = cache / build.artifact(build.APP)[0]
            target = cache / "office.jar"
            with self.assertRaises(FileNotFoundError):
                build.fetch(build.APP, cache, False, offline=True)
            source.write_bytes(b"wrong input")
            target.write_bytes(b"existing output")
            with self.assertRaisesRegex(ValueError, "Invalid cached artifact"):
                build.fetch(build.APP, cache, False, offline=True)
            with self.assertRaisesRegex(ValueError, "application digest"):
                build.build(source, target, cache)
            with self.assertRaisesRegex(ValueError, "Office JAR digest"):
                build.verify(source)
            network.assert_not_called()
            self.assertEqual(target.read_bytes(), b"existing output")

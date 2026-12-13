"""Offline tests for the private native evidence checks."""

import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools import native_provenance as native


class NativeProvenance(unittest.TestCase):
    def test_wheels_track_container_pins(self):
        pins = json.loads(native.LOCK.read_bytes())
        requirements = (native.CONTAINER / "requirements.lock").read_text(encoding="utf-8")
        self.assertEqual(set(pins["wheels"]), {"numpy", "scipy-openblas64", "pillow", "pypdfium2"})
        for project, wheel in pins["wheels"].items():
            if project != "scipy-openblas64":
                self.assertIn("--hash=sha256:" + wheel["sha256"], requirements)
            self.assertIn(wheel["publisher"]["repository"] + "/actions/runs/", wheel["run"])

    @patch("tools.native_provenance.urlopen")
    def test_offline_rejects_missing_or_modified_inputs(self, urlopen):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "input"
            expected = native.digest(b"original")
            with self.assertRaises(FileNotFoundError):
                native.fetch(file, "https://example.org", expected, True)
            file.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                native.fetch(file, "https://example.org", expected, True)
        urlopen.assert_not_called()

    def test_publication_checks_publisher_and_artifact(self):
        record = {"publisher": {"repository": "sample/project"}, "sha256": "a" * 64}
        path = Path("example.whl")
        statement = {"predicateType": "https://docs.pypi.org/attestations/publish/v1",
                     "subject": [{"name": path.name, "digest": {"sha256": record["sha256"]}}]}
        encoded = base64.b64encode(json.dumps(statement).encode()).decode()
        bundle = {"publisher": record["publisher"],
                  "attestations": [{"envelope": {"statement": encoded}}]}
        raw = json.dumps({"attestation_bundles": [bundle]}).encode()
        self.assertFalse(native.publication(path, record, raw, False)["signature_verified"])
        with self.assertRaisesRegex(ValueError, "subject"):
            native.publication(path, {**record, "sha256": "b" * 64}, raw, False)
        with self.assertRaisesRegex(ValueError, "Publisher"):
            native.publication(path, {**record, "publisher": {}}, raw, False)

    def test_chromium_release_must_pin_the_same_pdfium_revision(self):
        revision = "a" * 40
        line = f"  'pdfium_revision': '{revision}',\n".encode()
        encoded = base64.b64encode(line)
        checked = native.chromium_revision(encoded, "159.0.8149.0", revision)
        self.assertEqual(checked["deps_sha256"], native.digest(line))
        with self.assertRaisesRegex(ValueError, "versions differ"):
            native.chromium_revision(encoded, "159.0.8149.1", revision)
        for invalid in (b"", line + line, line.replace(revision.encode(), b"b" * 40)):
            with self.assertRaisesRegex(ValueError, "revisions differ"):
                native.chromium_revision(base64.b64encode(invalid), "159.0.8149.0", revision)

    def test_pdfium_deps_preserve_conditions_without_executing_code(self):
        sample = b"""
vars = {"base": "https://example.org", "rev": "1234567890123456789012345678901234567890"}
deps = {"external": {"url": Var("base") + "/external.git@" + Var("rev"),
                     "condition": "checkout_v8"},
        "tool": {"dep_type": "cipd"}}
"""
        result = native.pdfium_revisions(sample)
        self.assertEqual(result, {"external": {"url": "https://example.org/external.git",
                                               "revision": "1234567890" * 4,
                                               "condition": "checkout_v8"}})
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            native.pdfium_revisions(sample.replace(b'Var("rev")', b'open("unexpected")'))
        with self.assertRaisesRegex(ValueError, "Unpinned"):
            native.pdfium_revisions(sample.replace(b"1234567890" * 4, b"main"))

    def test_installed_check_rejects_extra_files_changed_classes_and_missing_notice(self):
        wheels = {"numpy": {"numpy/a.so": b"elf"}, "pypdfium2": {}, "pillow": {}}
        pins = {"pillow_features": {}, "adobe_notice_sha256": "notice"}
        actual = {"files": {"numpy/a.so": native.digest(b"elf")}, "pillow": {},
                  "classes": {"com/adobe/a.class": native.digest(b"class")},
                  "fribidi": ["/usr/lib/libfribidi.so"], "tika_sha256": "jar",
                  "adobe_notice_sha256": "notice"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(native, "CONTAINER", Path(tmp)):
            jar = Path(tmp) / "adobe.jar"
            with ZipFile(jar, "w") as archive:
                archive.writestr("com/adobe/a.class", b"class")
            info = {"coordinate": "com.adobe.xmp:xmpcore:6.1.11",
                    "sha256": native.digest(jar.read_bytes())}
            (Path(tmp) / "tika").mkdir()
            (Path(tmp) / "tika/components.json").write_text(
                json.dumps({"components": [info], "output_sha256": "jar"}), encoding="utf-8")
            native.check_installed(actual, wheels, pins, jar)
            for change in ({"files": {**actual["files"], "numpy/new.so": "extra"}},
                           {"classes": {}}, {"adobe_notice_sha256": ""}, {"fribidi": []},
                           {"pillow": {"new": "1"}}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    native.check_installed({**actual, **change}, wheels, pins, jar)


if __name__ == "__main__":
    unittest.main()

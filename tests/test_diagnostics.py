"""Exercise offline capability checks with synthetic models and vocabularies."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import aidocprep
import setup_ocr
import setup_tika
from aidocprep import _readers, tokenizer
from aidocprep.parsers import runtime

ROOT = Path(__file__).resolve().parents[1]


class Diagnostics(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="private-host-")))
        self.enterContext(patch.dict(os.environ, AIDOCPREP_EDITION="python",
                                     AIDOCPREP_RUNTIME=str(self.root), TIKTOKEN_CACHE_DIR=str(self.root)))
        self.enterContext(patch.multiple(runtime, DIRECTORY=self.root, JAR=self.root / "test.jar",
                                         PHOTO_MODEL=self.root / "test.onnx", PHOTO_KEYS=self.root / "test.txt"))
        self.spec = self.enterContext(patch.object(_readers, "find_spec", return_value=None))
        self.which = self.enterContext(patch.object(_readers, "which", return_value=None))

    def test_lean_python_and_private_environment(self):
        self.which.return_value = str(self.root / "private-program")
        os.environ["AIDOCPREP_EDITION"] = "secret-edition"
        with patch("socket.socket.connect", side_effect=AssertionError("network access")), \
                patch("subprocess.Popen", side_effect=AssertionError("tool execution")):
            result = _readers.capabilities()
        text = json.dumps(result)
        self.assertEqual(result, json.loads(text))
        self.assertNotIn(self.root.name, text)
        self.assertNotIn("secret-edition", text)
        self.assertEqual(result["edition"], "python")
        self.assertEqual(result["version"], aidocprep.__version__)
        self.assertIn("TXT", result["formats"])
        self.assertTrue(result["tools"]["tesseract"])
        groups = result["groups"]
        self.assertTrue(groups["base"]["ready"])
        self.assertIn("aidocprep[pdf]", groups["native_pdf"]["hint"])
        self.assertIn("python -m setup_tika", groups["legacy_office"]["hint"])
        self.assertIn("python -m setup_ocr", groups["ocr"]["hint"])
        self.assertIn("eng", groups["ocr"]["missing"])
        for group in groups.values():
            self.assertEqual(group["ready"], not group["missing"])
            self.assertEqual(group["ready"], group["hint"] is None)

    def test_disabled_or_unreadable_assets_do_not_disclose_paths(self):
        os.environ["TIKTOKEN_CACHE_DIR"] = ""
        runtime.JAR.write_bytes(b"bad")
        runtime.PHOTO_KEYS.write_bytes(b"unreadable")
        with patch.object(Path, "open", side_effect=PermissionError(str(self.root))):
            result = _readers.capabilities()
        self.assertEqual(result["ocr_models"]["photo_keys"], "unreadable")
        self.assertEqual(result["tika"], "unreadable")
        self.assertNotIn(self.root.name, json.dumps(result))
        self.assertEqual(result["vocabularies"]["o200k_base"], "disabled")
        self.assertIn("TIKTOKEN_CACHE_DIR", result["groups"]["chunks_o200k_base"]["hint"])

    def test_verifies_assets_independently_of_the_package_and_each_other(self):
        data = b"sample"
        digest = hashlib.sha256(data).hexdigest()
        target = tokenizer._cache_path("o200k_base")
        target.write_bytes(data)
        (self.root / "eng.traineddata").write_bytes(data)
        runtime.PHOTO_MODEL.write_bytes(b"bad")
        with patch.dict(tokenizer._ENCODINGS, o200k_base=(digest, "")), \
                patch.dict(_readers._LANGUAGES, eng=digest):
            result = _readers.capabilities()
            self.assertEqual(result["ocr_models"]["eng"], "verified")
            self.assertEqual(result["ocr_models"]["photo_model"], "invalid")
            self.assertEqual(result["vocabularies"], {"o200k_base": "verified", "cl100k_base": "missing"})
            self.assertEqual(result["groups"]["chunks_o200k_base"]["missing"], ["tiktoken"])
            self.spec.return_value = SimpleNamespace(origin=str(self.root / "reader.py"))
            result = _readers.capabilities()
            self.assertTrue(result["groups"]["chunks_o200k_base"]["ready"])
            self.assertFalse(result["groups"]["chunks_cl100k_base"]["ready"])
            self.assertFalse(result["groups"]["photo_ocr"]["ready"])
            target.write_bytes(b"edited")
            result = _readers.capabilities()
            self.assertEqual(result["vocabularies"]["o200k_base"], "invalid")
            self.assertIn("python -m aidocprep.tokenizer o200k_base", result["groups"]["chunks_o200k_base"]["hint"])
            self.assertEqual(target.read_bytes(), b"edited")

    def test_container_guidance_and_declared_formats(self):
        for profile in ("lean", "readers", "readers-heic", "full"):
            with self.subTest(profile=profile):
                os.environ["AIDOCPREP_EDITION"] = profile
                result = _readers.capabilities()
                self.assertEqual(result["formats"], _readers.available_formats(profile))
                groups = result["groups"]
                if profile == "lean":
                    self.assertIn("docker buildx bake", groups["native_pdf"]["hint"])
                if profile in {"lean", "readers"}:
                    self.assertIn("HEIC", groups["heic"]["hint"])
                self.assertIn("host", groups["chunks_o200k_base"]["hint"])

    def test_rechecks_each_model_when_a_previously_ready_asset_changes(self):
        data = b"sample"
        digest = hashlib.sha256(data).hexdigest()
        self.spec.return_value = SimpleNamespace(origin=str(self.root / "reader.py"))
        self.which.return_value = "present"
        (self.root / "models").mkdir()
        for name in _readers._RAPID_OCR:
            (self.root / "models" / name).write_bytes(data)
        for name in _readers._LANGUAGES:
            (self.root / f"{name}.traineddata").write_bytes(data)
        runtime.PHOTO_MODEL.write_bytes(data)
        runtime.PHOTO_KEYS.write_bytes(data)
        with patch.dict(_readers._LANGUAGES, dict.fromkeys(_readers._LANGUAGES, digest)), \
                patch.dict(_readers._RAPID_OCR, dict.fromkeys(_readers._RAPID_OCR, digest)), \
                patch.multiple(runtime, PHOTO_KEYS_SHA=digest, PHOTO_SHA=digest):
            groups = aidocprep.capabilities()["groups"]
            self.assertTrue(groups["ocr"]["ready"])
            self.assertTrue(groups["photo_ocr"]["ready"])
            (self.root / "tam.traineddata").write_bytes(b"edited")
            runtime.PHOTO_KEYS.unlink()
            groups = aidocprep.capabilities()["groups"]
            self.assertEqual(groups["ocr"]["missing"], ["tam"])
            self.assertEqual(groups["photo_ocr"]["missing"], ["photo_keys"])

    def test_optional_modules_on_search_path_are_never_executed(self):
        for name in ("PIL", "rapidocr", "pypandoc", "setup_ocr", "setup_tika", "tiktoken", "pdfplumber"):
            (self.root / f"{name}.py").write_text("raise AssertionError('optional module executed')\n")
        result = subprocess.run(
            [sys.executable, "-S", "-m", "aidocprep", "doctor"], cwd=self.root,
            env=dict(os.environ, PYTHONPATH=str(ROOT)), capture_output=True, timeout=20,
        )
        self.assertEqual((result.returncode, result.stderr), (0, b""), result.stderr)
        report = json.loads(result.stdout)
        self.assertNotIn("pdfplumber", report["groups"]["native_pdf"]["missing"])
        self.assertNotIn(self.root.name, json.dumps(report))

    def test_pins_match_setup_scripts_and_container_inventories(self):
        self.assertEqual(_readers._TIKA, setup_tika.DIGEST)
        self.assertEqual(_readers._LANGUAGES, {key: row[2] for key, row in setup_ocr.MODELS.items()})
        tika = json.loads((ROOT / "container/tika/components.json").read_bytes())
        self.assertEqual(_readers._DOCKER_TIKA, tika["output_sha256"])
        inventory = json.loads((ROOT / "sbom/full.cdx.json").read_bytes())
        models = {Path(row["name"]).name: row["hashes"][0]["content"] for row in inventory["components"]
                  if "/rapidocr/models/" in row["name"]}
        self.assertEqual(_readers._RAPID_OCR, models)

    def test_doctor_matches_sdk_without_site_packages_or_loading_readers(self):
        code = """
import aidocprep, json, sys
print(json.dumps(aidocprep.capabilities()))
assert not {"setup_ocr", "setup_tika", "tiktoken", "PIL", "rapidocr", "pypandoc"} & sys.modules.keys()
assert not {"aidocprep.parsers." + key for key in ("visual", "office", "legacy", "textual")} & sys.modules.keys()
"""
        def run(*args):
            process = subprocess.run([sys.executable, "-S", *args], cwd=ROOT, capture_output=True, timeout=20)
            self.assertEqual((process.returncode, process.stderr), (0, b""), process.stderr)
            return json.loads(process.stdout)

        result = run("-m", "aidocprep", "doctor")
        self.assertEqual(result, run("-c", code))
        self.assertEqual(result["vocabularies"]["o200k_base"], "missing")
        self.assertFalse(result["groups"]["native_pdf"]["ready"])

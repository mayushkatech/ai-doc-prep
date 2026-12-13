"""Offline controls for acquiring and checking benchmark inputs."""

import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import fetch_corpus
else:
    import fetch_corpus


class CorpusSetupTests(unittest.TestCase):
    def test_manifest_and_local_fixtures(self):
        sources = fetch_corpus.SOURCES
        self.assertEqual(len(sources), 49)
        self.assertEqual(len({Path(name).suffix for name in sources}), 32)
        self.assertEqual(sum("local" in info for info in sources.values()), 10)
        with patch.object(fetch_corpus, "urlopen") as network:
            for name, info in sources.items():
                with self.subTest(name=name):
                    self.assertRegex(info["sha256"], r"^[a-f0-9]{64}$")
                    if "local" in info:
                        fetch_corpus.read_input(name, fetch=True)
                    elif "derived_from" in info:
                        self.assertIn(info["derived_from"], sources)
                    else:
                        self.assertTrue(info["url"].startswith("https://"))
                    marker = info["landmark"]["text"]
                    if info.get("local", "").startswith("tests/fixtures/synthetic/"):
                        self.assertIsInstance(marker, str)
                    else:
                        self.assertGreater(marker["length"], 0)
                        self.assertRegex(marker["sha256"], r"^[a-f0-9]{64}$")
            network.assert_not_called()

    def test_missing_and_modified_files_do_not_trigger_downloads(self):
        name = "testMSChart-govdocs-428996.pptx"
        with tempfile.TemporaryDirectory() as directory, patch.object(fetch_corpus, "CACHE", Path(directory)), \
                patch.object(fetch_corpus, "urlopen") as network:
            with self.assertRaisesRegex(FileNotFoundError, "tests/fetch_corpus.py"):
                fetch_corpus.read_input(name)
            path = Path(directory) / name
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                fetch_corpus.read_input(name, fetch=True)
            network.assert_not_called()
            self.assertEqual(path.read_bytes(), b"changed")

    def test_only_verified_downloads_enter_the_cache(self):
        name, payload = "sample.txt", b"controlled sample"
        info = {"url": "https://example.invalid/sample.txt", "sha256": hashlib.sha256(payload).hexdigest()}
        with tempfile.TemporaryDirectory() as directory, patch.object(fetch_corpus, "CACHE", Path(directory)), \
                patch.dict(fetch_corpus.SOURCES, {name: info}), patch.object(fetch_corpus, "urlopen") as network:
            def response(data, url):
                stream = io.BytesIO(data)
                stream.geturl = lambda: url
                return stream

            network.side_effect = [response(payload, "http://example.invalid/sample.txt"),
                                   response(b"unrecognized", info["url"]), response(payload, info["url"])]
            with self.assertRaisesRegex(ValueError, "redirect"):
                fetch_corpus.read_input(name, fetch=True)
            self.assertFalse((Path(directory) / name).exists())
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                fetch_corpus.read_input(name, fetch=True)
            self.assertFalse((Path(directory) / name).exists())
            self.assertEqual(fetch_corpus.read_input(name, fetch=True), payload)
            self.assertEqual(fetch_corpus.read_input(name), payload)
            self.assertEqual(network.call_count, 3)

"""The setup command may download assets. Conversion must stay offline."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aidocprep.tokenizer import _cache_path, load_tokenizer


class OfflineTokenizer(unittest.TestCase):
    def test_missing_corrupt_and_disabled_cache_never_fetch(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, TIKTOKEN_CACHE_DIR=folder), \
                patch("socket.socket.connect", side_effect=AssertionError("network access")):
            with self.assertRaisesRegex(RuntimeError, "aidocprep.tokenizer"):
                load_tokenizer()
            target = _cache_path("o200k_base")
            self.assertEqual(target.parent, Path(folder))
            target.write_bytes(b"corrupt")
            with self.assertRaisesRegex(RuntimeError, "checksum"):
                load_tokenizer()
            self.assertEqual(target.read_bytes(), b"corrupt")
            os.environ["TIKTOKEN_CACHE_DIR"] = ""
            with self.assertRaisesRegex(RuntimeError, "TIKTOKEN_CACHE_DIR"):
                load_tokenizer()

    def test_invalid_name_is_rejected_before_reading_files(self):
        for name in ["", "../custom", "https://example.invalid", [], None]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                load_tokenizer(name)

    def test_verified_token_counts_match_reference(self):
        try:
            import tiktoken
        except ImportError:
            self.skipTest("Install the chunks extra to compare token counts.")
        if not _cache_path("o200k_base").is_file():
            self.skipTest("Run python -m aidocprep.tokenizer to stage the test vocabulary.")
        for name in ["o200k_base", "cl100k_base"]:
            if not _cache_path(name).is_file():
                continue
            with self.subTest(name=name), patch("tiktoken.load.read_file", side_effect=AssertionError("download")):
                reference = tiktoken.get_encoding(name)
                actual = load_tokenizer(name)
                for value in ["\r\n\n\t  ", "aB... 中文  1234567 \n\n", "தமிழ் 🏳️‍🌈 مرحباً",
                              "DON'T <|endoftext|> 99—𝒜bÉ ⅲ\u0301", "a//\n\nB..?!\n/"]:
                    self.assertEqual(actual.encode_ordinary(value), reference.encode_ordinary(value))

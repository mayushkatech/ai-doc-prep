"""Offline checks for the full image's source-built HEIC reader."""

import hashlib
from io import BytesIO
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from container.heif import build, repack
from container.sources import entries


class HeifBuild(unittest.TestCase):
    def test_repack_keeps_build_inputs_and_excludes_media(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            source = root / "reader.tar.gz"
            files = {"reader/LICENSE.txt": b"notice", "reader/build.py": b"pass",
                     "reader/tests/images/input.heic": b"\0image",
                     "reader/fuzzing/data/corpus/example": b"\0sample"}
            with tarfile.open(source, "w:gz") as archive:
                for name, data in files.items():
                    entry = tarfile.TarInfo(name)
                    entry.size = len(data)
                    archive.addfile(entry, BytesIO(data))
            for name in ("first", "second"):
                removed = repack.filter_archive(source, root / name, "reader")
                self.assertEqual(removed, list(files)[2:])
                with tarfile.open(root / name) as result:
                    self.assertEqual(result.getnames(), list(files)[:2])
                    for member in result:
                        self.assertEqual(result.extractfile(member).read(), files[member.name])
            self.assertEqual(build.digest(root / "first"), build.digest(root / "second"))

    def test_unrecognized_binary_in_repack_blocks_staging(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            source = root / "reader.tar.gz"
            with tarfile.open(source, "w:gz") as archive:
                entry = tarfile.TarInfo("reader/unknown.bin")
                entry.size = 1
                archive.addfile(entry, BytesIO(b"\0"))
            with self.assertRaisesRegex(ValueError, "Unreviewed binary"):
                repack.filter_archive(source, root / "review", "reader")

    def test_reader_sources_are_collected(self):
        locked = {(digest, url) for _, digest, url in entries()}
        for name in ("libheif", "libde265", "pillow_heif"):
            item = build.INPUTS[name]
            with self.subTest(name=name):
                self.assertTrue(item["url"].endswith(f"{name}-{item['version']}.tar.gz"))
                self.assertIn((item["sha256"], item["url"]), locked)

    def test_recheck_source_before_compile_and_reject_unpinned_tools(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            source = root / "reader.tar.gz"
            wheel = root / "tools" / "tool.whl"
            wheel.parent.mkdir()
            items = {}
            for item in (source, wheel):
                item.write_bytes(item.name.encode())
                items[item.name] = {"url": item.as_uri(), "sha256": build.digest(item)}
            (wheel.parent / "extra.whl").write_bytes(b"unreviewed")
            with patch.multiple(build, SOURCES=root, TOOLS=wheel.parent, INPUTS=items):
                self.assertEqual(build.inputs(fetch=False), [wheel])
                source.write_bytes(b"changed after download")
                with self.assertRaisesRegex(SystemExit, "Checksum mismatch"):
                    build.inputs(fetch=False)

    def test_untrusted_cache_cannot_substitute_an_archive(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            cached = root / "reader.tar.gz"
            cached.write_bytes(b"wrong")
            item = {"url": "https://example.invalid/reader.tar.gz",
                    "sha256": hashlib.sha256(b"correct").hexdigest()}
            with patch.multiple(build, CACHE=root, SOURCES=root / "sources", INPUTS={"reader": item}):
                with patch.object(build, "urlopen", return_value=BytesIO(b"wrong again")):
                    with self.assertRaisesRegex(SystemExit, "Checksum mismatch"):
                        build.inputs(fetch=True)
                with patch.object(build, "urlopen", return_value=BytesIO(b"correct")):
                    build.inputs(fetch=True)
                self.assertEqual(cached.read_bytes(), b"correct")
                with patch.object(build, "urlopen", side_effect=AssertionError("unexpected network")):
                    build.inputs(fetch=True)

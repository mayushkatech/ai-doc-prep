"""Exercise private full-image policy with no network or Docker dependency."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from container import review, sources


class ImageReview(unittest.TestCase):
    def test_debian_patches_must_be_in_source_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "debian").mkdir()
            name = "debian/test.dsc"
            (root / name).write_text("Checksums-Sha256:\n " + "a" * 64 + " 15 test.debian.tar.xz\n")
            with self.assertRaisesRegex(ValueError, "Incomplete source set"):
                sources.verify_descriptors(root, [(name, "b" * 64, "")])

    def test_rejects_embedded_runtime_and_old_wheels(self):
        for path in ["old/libx265-xyz.so.4", "usr/lib/libavcodec.so", "/absolute", "../outside",
                     "foo/pillow_heif.libs/lib.so", "data/unknown.onnx", "tmp/reader.whl",
                     "opt/aidocprep/.runtime/corpus/a.pdf", "lib/onnxruntime/datasets/mul_1.onnx"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                review.check_entry(path)
        review.check_entry("usr/lib/libde265.so.0")
        self.assertEqual(len(review.runtime_files()), 8)

    def test_source_lock_and_archive_mismatches_fail_closed(self):
        review.validate_locks()
        digest = sha256(b"source").hexdigest()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            lock = root / "test.lock"
            line = f"{digest} native/demo https://example.org/source.tar\n"
            for bad in [line * 2, line.replace("native", ".."), line.replace("https:", "http:"),
                        line.replace("source.tar", ".."), line.replace(digest, "unverified")]:
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    lock.write_text(bad)
                    list(sources.entries(lock))
            lock.write_text(line)
            item, = sources.entries(lock)
            path = root / item[0]
            path.parent.mkdir(parents=True)
            with self.assertRaises(ValueError):
                sources.collect(root, item, False)
            path.write_bytes(b"source")
            sources.collect(root, item, False)
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                sources.collect(root, item, True)

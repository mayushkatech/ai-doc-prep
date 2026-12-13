"""Offline tests of the private rebuild checks, without a Docker daemon."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from container import sources
from tools import rebuild_sources as rebuild


class TestPrivateRebuild(unittest.TestCase):
    def test_policy_binds_image_status_and_lock(self):
        from tools import source_bundle

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock = root / "inputs.lock"
            lock.write_bytes(b"local inputs")
            image = root / "image.json"
            image.write_text(json.dumps({"image_id": "one", "status": source_bundle.PRIVATE}))
            policy = root / "policy.json"
            mapping = {"image_id": "one", "evidence": {"image.json": sources.sha256(image)},
                       "source_lock_sha256": sources.sha256(lock)}
            policy.write_text(json.dumps(mapping))
            with patch.object(source_bundle, "POLICY", policy), patch.object(sources, "LOCK", lock):
                self.assertEqual(rebuild.preflight(root), mapping)
                lock.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "Source lock changed"):
                    rebuild.preflight(root)
                image.write_text("{}")
                with self.assertRaisesRegex(ValueError, "changed image.json"):
                    rebuild.preflight(root)

    def test_heif_requires_all_three_matching_artifacts(self):
        names = ["pillow_heif-1.9.0-cp314-cp314-linux_x86_64.whl", "libde265.so.0", "libheif.so.1"]
        refs = {name: hashlib.sha256(name.encode()).hexdigest() for name in names}
        rows = [f"{digest}  {name}\n".encode() for name, digest in refs.items()]
        actual = b"".join(rows)
        self.assertEqual(rebuild.compare_heif(actual, actual), refs)
        with self.assertRaisesRegex(ValueError, "differ"):
            rebuild.compare_heif(actual, b"0" * 64 + actual[64:])
        for invalid in [b"", rows[0], actual + rows[1], actual.replace(b"libheif", b"libfake")]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                rebuild.compare_heif(invalid, invalid)

    @patch("tools.rebuild_sources.subprocess.run")
    def test_docker_uses_only_local_images_and_no_network(self, process):
        rebuild.run("test-image", ["python", "-V"])
        args = process.call_args.args[0]
        self.assertEqual(args[args.index("--network") + 1], "none")
        self.assertEqual(args[args.index("--pull") + 1], "never")
        self.assertTrue(process.call_args.kwargs["check"])

    @patch("tools.rebuild_sources.run")
    def test_descriptors_require_every_locked_member_and_successful_extraction(self, run):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            items, results = [], []
            for group in ["debian/a", "pandoc/b"]:
                package = root / "sources" / group
                package.mkdir(parents=True)
                member = package / "changes.debian.tar.xz"
                member.write_bytes(b"patches")
                descriptor = package / "example.dsc"
                descriptor.write_text(f"Checksums-Sha256:\n {sources.sha256(member)} 7 {member.name}\n")
                for path in (member, descriptor):
                    items.append((group + "/" + path.name, sources.sha256(path), "unused"))
                results.append({"descriptor": items[-1][0], "sha256": items[-1][1]})

            with patch.object(sources, "entries", return_value=items):
                run.return_value = json.dumps(results).encode()
                report = rebuild.verify_packages(root, "extractor", root)
                self.assertEqual(report["extracted"], {"debian": 1, "pandoc": 1})
                run.return_value = json.dumps(results[:1]).encode()
                with self.assertRaisesRegex(ValueError, "Descriptor mismatch"):
                    rebuild.verify_packages(root, "extractor", root)
                run.reset_mock()
                member.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "Missing or changed"):
                    rebuild.verify_packages(root, "extractor", root)
                run.assert_not_called()

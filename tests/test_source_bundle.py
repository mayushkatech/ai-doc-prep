"""Offline checks for the private source candidate. No review files or Docker required."""

from collections import Counter
import hashlib
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from tools import source_bundle as bundle


class SourcePolicy(unittest.TestCase):
    def setUp(self):
        self.policy = bundle.read_json(bundle.POLICY)
        self.items = list(bundle.sources.entries())

    def test_pinned_selection_covers_static_and_replaceable_components(self):
        locked = bundle.sources.LOCK.read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(locked).hexdigest(), self.policy["source_lock_sha256"])
        audit = bundle.decisions(self.policy, self.items)
        self.assertEqual(Counter(row["action"] for row in audit), {"include": 934, "exclude": 124, "filter": 3})
        selected = [row["name"] for row in audit if row["action"] == "include"]
        descriptors = Counter(path.split("/")[1] for path in selected if path.endswith(".dsc"))
        self.assertEqual(descriptors, {"debian": 124, "pandoc": 172})
        groups = {path.rsplit("/", 1)[0] for path in selected}
        for group in ("native/geos", "native/shapely-build", "python/shapely", "python/certifi",
                      "python/tqdm", "debian/openjdk-21", "debian/pandoc", "pandoc/ghc", "build/pandoc"):
            self.assertIn(f"sources/{group}", groups)
        for group in (*bundle.repack.GROUPS.values(), "native/onnxruntime", "debian/fonts-noto",
                      "debian/tesseract-lang", "python/opencv-python-headless"):
            self.assertNotIn(f"sources/{group}", groups)
        replacements = [row["replacement"] for row in audit if row["action"] == "filter"]
        self.assertEqual(len(set(replacements)), 3)
        self.assertTrue(all(path.startswith("heif-filtered/sources/") for path in replacements))

    def test_missing_ambiguous_or_stale_policy_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "Missing policy"):
            bundle.decisions(self.policy, [*self.items, ("native/new/input", "a" * 64, "https://example.org")])
        self.policy["include"]["native/geos-copy"] = "Unused"
        with self.assertRaisesRegex(ValueError, "Stale policy"):
            bundle.decisions(self.policy, self.items)
        self.policy["include"]["native/geos-copy"] = "  "
        with self.assertRaisesRegex(ValueError, "empty policy"):
            bundle.decisions(self.policy, self.items)
        self.policy["include"].pop("native/geos-copy")
        self.policy["exclude"]["native/geos"] = "Contradiction"
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            bundle.decisions(self.policy, self.items)

    def test_private_media_cannot_switch_to_included(self):
        for group, action in [("native/onnxruntime", "exclude"), ("native/libheif", "filter")]:
            policy = bundle.read_json(bundle.POLICY)
            policy["include"][group] = policy[action].pop(group)
            with self.subTest(group=group), self.assertRaises(ValueError):
                bundle.decisions(policy, self.items)

    def test_unexpected_maven_classifier_gap_blocks_packaging(self):
        item = {**bundle.tika.COMPONENTS[0], "coordinate": "org:unknown:1", "sources_sha256": None}
        with patch.object(bundle.tika, "COMPONENTS", [item]), self.assertRaisesRegex(ValueError, "missing Maven"):
            bundle.java_inputs(Path("unused"))


class SourceArchive(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.review = self.root / "review"
        self.review.mkdir()
        self.output = self.root / "candidate"
        self.source = self.review / "source"
        self.source.write_bytes(b"x" * 5000)
        self.entry = self.source, bundle.sources.sha256(self.source)
        self.payload = {"sources/b": self.entry, "sources/a": self.entry}
        mock = patch.object(bundle, "collect", return_value=(self.payload, []))
        mock.start()
        self.addCleanup(mock.stop)

    def test_deterministic_chunks_keep_members_intact_and_use_fixed_metadata(self):
        policy = bundle.read_json(bundle.POLICY)
        files, parts = bundle.archives(self.payload, policy, self.root, tarfile.RECORDSIZE)
        self.assertEqual(len(parts), 2)
        self.assertEqual([row["name"] for row in files], sorted(self.payload))
        for part, row in zip(parts, files, strict=True):
            path = self.root / part["name"]
            self.assertEqual(part["size"], tarfile.RECORDSIZE)
            self.assertEqual(part["sha256"], bundle.sources.sha256(path))
            self.assertEqual(row["part"], part["name"])
            with tarfile.open(path, mode="r:") as archive:
                member, = archive.getmembers()
                self.assertEqual(member.name, row["name"])
                self.assertEqual((member.mtime, member.uid, member.gid, member.mode), (0, 0, 0, 0o644))
                self.assertEqual(archive.extractfile(member).read(), self.source.read_bytes())
        self.assertEqual(bundle.archives(self.payload, policy, limit=tarfile.RECORDSIZE), (files, parts))
        with self.assertRaisesRegex(ValueError, "exceeds part limit"):
            bundle.archives(self.payload, policy, limit=tarfile.RECORDSIZE - 1)

    def test_rejects_mutated_archive_even_with_rewritten_manifest(self):
        result = bundle.run("stage", self.review, self.output)
        self.assertEqual(bundle.run("verify", self.review, self.output), result)
        self.assertEqual(result["distribution"], "private review only")
        part, = result["parts"]
        path = self.output / part["name"]
        with path.open("r+b") as archive:
            archive.seek(512)
            archive.write(b"tampered")
        part["sha256"] = bundle.sources.sha256(path)
        (self.output / bundle.MANIFEST).write_bytes(bundle.canonical(result))
        with self.assertRaisesRegex(ValueError, "changed"):
            bundle.run("verify", self.review, self.output)

    def test_rejects_unexpected_outputs_and_prevents_overwrite(self):
        bundle.run("stage", self.review, self.output)
        (self.output / "extra").write_bytes(b"unreviewed")
        with self.assertRaisesRegex(ValueError, "inventory"):
            bundle.run("verify", self.review, self.output)
        with self.assertRaisesRegex(ValueError, "new output"):
            bundle.run("stage", self.review, self.output)
        with self.assertRaisesRegex(ValueError, "outside private"):
            bundle.run("stage", self.review, self.review / "destination")

    def test_rejects_source_drift_without_leaving_partial_archives(self):
        self.source.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Changed source"):
            bundle.run("stage", self.review, self.output)
        self.assertEqual(list(self.root.iterdir()), [self.review])

    def test_rejects_unsafe_archive_paths(self):
        for name in ("/outside", "a/../b", "a//b", r"a\b", "C:/drive"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Unsafe archive"):
                list(bundle.parts({name: self.entry}, bundle.LIMIT))

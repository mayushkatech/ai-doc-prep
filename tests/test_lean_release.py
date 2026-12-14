"""The public archive must contain just the isolated lightweight target."""

import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from tools import lean_release as release


class LeanRelease(unittest.TestCase):
    def archive(self, folder, *, tag=release.TAG, extra=False, altered=False, revision="revision"):
        entries = {}

        def blob(data):
            sha = release.digest(data)
            path = "blobs/sha256/" + sha
            entries[path] = data
            return path, {"digest": "sha256:" + sha, "size": len(data)}

        config, cfg = blob(json.dumps({
            "config": {"Env": [f"AIDOCPREP_REVISION={revision}"],
                       "Labels": {"org.opencontainers.image.source": release.REPO,
                                  "org.opencontainers.image.revision": "revision",
                                  "org.opencontainers.image.version": release.VERSION}},
            "rootfs": {"diff_ids": ["layer"]},
        }).encode())
        path, layer = blob(b"mock layer")
        if altered:
            entries[path] = b"corruption"
        _, image = blob(json.dumps({"config": cfg, "layers": [layer]}).encode())
        image.update(platform={"architecture": "amd64", "os": "linux"},
                     annotations={"io.containerd.image.name": "docker.io/library/" + release.TAG})
        entries["index.json"] = json.dumps({"manifests": [image]}).encode()
        entries["oci-layout"] = b'{"imageLayoutVersion":"1.0.0"}'
        entries["manifest.json"] = json.dumps([{"Config": config, "RepoTags": [tag], "Layers": [path]}]).encode()
        if extra:
            blob(b"unexpected private file")
        archive = folder / release.ARCHIVE
        with tarfile.open(archive, "w:gz") as output:
            for name, data in entries.items():
                header = tarfile.TarInfo(name)
                header.size = len(data)
                output.addfile(header, io.BytesIO(data))
        return archive

    def test_only_approved_tag_and_referenced_blobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            checked = release.read_archive(self.archive(root), "revision")
            self.assertEqual(checked["tag"], release.TAG)
            for options in ({"tag": "aidocprep:full"}, {"extra": True}, {"altered": True}, {"revision": "main"}):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    release.read_archive(self.archive(root, **options), "revision")
            with self.assertRaisesRegex(ValueError, "labels"):
                release.read_archive(self.archive(root), "other")

    def test_manual_workflow_must_match_actual_archive_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = self.archive(root)
            identity = release.read_archive(archive, "revision")
            report = dict(identity, archive=archive.name, sha256=release.digest(archive.read_bytes()))
            path = root / "image.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            workflow = (
                "on: workflow_dispatch\n"
                "  IMAGE: ghcr.io/mayushkatech/aidocprep-lean\n"
                f"  VERSION: {release.VERSION}\n"
                f"  MANIFEST: {report['manifest']}\n"
                f"      ARCHIVE_SHA256: {report['sha256']}\n"
            )
            release.check_pins(root, workflow)
            for value in ("workflow_dispatch", "aidocprep-lean", release.VERSION, report["manifest"], report["sha256"]):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    release.check_pins(root, workflow.replace(value, "stale"))
            with self.assertRaisesRegex(ValueError, "VERSION"):
                release.check_pins(root, workflow + f"  VERSION: {release.VERSION}\n")
            path.write_text(json.dumps(dict(report, manifest="stale")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "report"):
                release.check_pins(root, workflow)

    def test_decoder_only_in_explicit_local_target(self):
        config = json.loads((release.ROOT / "container/readers.json").read_bytes())
        self.assertEqual(config["group"]["default"]["targets"], ["readers"])
        targets = config["target"]
        self.assertEqual(targets["readers"]["tags"], [f"aidocprep:readers-{release.VERSION}"])
        self.assertEqual(targets["readers"]["output"], ["type=docker"])
        self.assertEqual(targets["readers"]["contexts"], {
            "packages": "target:packages", "barcode": "target:barcode",
            "vision": "target:vision", "recipe": "container/readers"})
        self.assertEqual(targets["readers-heic"]["contexts"], {"decoder": "target:decoder"})
        self.assertEqual(targets["decoder"]["target"], "heif")
        self.assertFalse(any(release.TAG in target.get("tags", []) for target in targets.values()))

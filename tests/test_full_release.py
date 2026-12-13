"""Exercise release signatures, the default hold and source-first delivery without a registry."""

from datetime import date
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from container.sources import sha256
from tools import full_release as release, release_oci as oci
from tools.license_check import read_json
from tools.source_bundle import canonical

IMAGE = "sha256:" + "a" * 64
SOURCE = "sha256:" + "b" * 64
PART = "aidocprep-1.0.1-sources-01.tar"
REFS = {oci.SOURCE: SOURCE, oci.IMAGE: IMAGE}
TODAY = date(2026, 12, 13)


def public(key):
    return key.public_key().public_bytes_raw().hex()


class FullRelease(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.payload = self.root / "payload"
        self.payload.mkdir()
        self.signing = Ed25519PrivateKey.generate()
        self.clearance = Ed25519PrivateKey.generate()
        self.key = public(self.signing)
        files = {}
        for name in [*release.STATIC, PART]:
            path = self.payload / name
            path.write_bytes(name.encode())
            files[name] = sha256(path)
        checks = self.payload / "SHA256SUMS"
        checks.write_bytes(release.checksums(files))
        files[checks.name] = sha256(checks)
        self.record = dict(purpose="release", version="1.0.1", repository=oci.REPO, platform="linux/amd64",
                           source=oci.SOURCE, image=oci.IMAGE, image_digest=IMAGE, files=files)
        self.sign()
        evidence = self.root / "evidence.json"
        evidence.write_bytes(canonical({"image_digest": IMAGE, "release_sha256": sha256(self.payload / release.NAME)}))
        self.decision = dict(purpose="release", repository=oci.REPO, refs=REFS, evidence_sha256=sha256(evidence),
                             release_public_key=self.key, reviewer="unit test", decision_reference="test-only",
                             approved_on="2026-12-12", expires="2026-12-14", approvals=dict.fromkeys(release.SCOPE, True))

    def sign(self):
        data = canonical(self.record)
        (self.payload / release.NAME).write_bytes(data)
        (self.payload / release.SIG).write_bytes(self.signing.sign(data))

    def policy(self):
        decision = self.root / "clearance.json"
        decision.write_bytes(canonical(self.decision))
        (self.root / "clearance.sig").write_bytes(self.clearance.sign(decision.read_bytes()))
        return dict(enabled=True, release_public_key=self.key, clearance_public_key=public(self.clearance),
                    clearance_sha256=sha256(decision))

    def verify(self):
        return release.verify_download(self.payload, self.key, "release", IMAGE)

    @patch("tools.release_oci.oras")
    def test_distribution_hold_precedes_all_registry_access(self, oras):
        self.assertEqual(read_json(release.POLICY), release.LOCKED)
        self.policy()
        with self.assertRaisesRegex(ValueError, "disabled"):
            release.publish(self.root)
        oras.assert_not_called()

    def test_release_signature_covers_image_and_every_file(self):
        self.assertEqual(self.verify(), self.record)
        for key, digest in [(self.key, SOURCE), (public(self.clearance), IMAGE)]:
            with self.assertRaises(ValueError):
                release.verify_download(self.payload, key, "release", digest)
        for path in self.payload.iterdir():
            with self.subTest(file=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b"x")
                with self.assertRaises(ValueError):
                    self.verify()
                path.write_bytes(original)

    def test_injected_asset_and_unsafe_paths_are_rejected(self):
        rogue = self.payload / "private.log"
        rogue.write_bytes(b"private")
        with self.assertRaisesRegex(ValueError, "extra"):
            self.verify()
        rogue.unlink()
        self.record["files"]["../private.log"] = "b" * 64
        self.sign()
        with self.assertRaisesRegex(ValueError, "asset list"):
            self.verify()

    def test_rehearsal_cannot_be_relabelled(self):
        self.record["purpose"] = "rehearsal"
        self.sign()
        with self.assertRaisesRegex(ValueError, "purpose"):
            self.verify()
        self.decision["purpose"] = "rehearsal"
        with self.assertRaisesRegex(ValueError, "scope"):
            release.authorize(self.root, self.policy(), TODAY)

    @patch("tools.full_release.verify_candidate")
    def test_approval_binds_keys_evidence_and_dates(self, verify):
        policy = self.policy()
        self.assertEqual(release.authorize(self.root, policy, TODAY), REFS)
        verify.assert_called_once_with(self.root, self.key, "release", REFS)
        for change in ({"release_public_key": public(self.clearance)}, {"clearance_sha256": "a" * 64},
                       {"clearance_public_key": public(Ed25519PrivateKey.generate())}):
            with self.assertRaises(ValueError):
                release.authorize(self.root, policy | change, TODAY)
        for expired in (date(2026, 12, 11), date(2026, 12, 15)):
            with self.assertRaisesRegex(ValueError, "validity period"):
                release.authorize(self.root, policy, expired)
        (self.root / "evidence.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "evidence"):
            release.authorize(self.root, policy, TODAY)
        self.assertEqual(verify.call_count, 1)

    def test_partial_and_modified_approvals_are_rejected(self):
        for area in release.SCOPE:
            self.decision["approvals"][area] = False
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                release.authorize(self.root, self.policy(), TODAY)
            self.decision["approvals"][area] = True
        policy = self.policy()
        (self.root / "clearance.sig").write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "signature"):
            release.authorize(self.root, policy, TODAY)

    @unittest.skipUnless(shutil.which("oras"), "ORAS required for local OCI transfer")
    def test_offline_oci_source_round_trip(self):
        files = {p.name: sha256(p) for p in self.payload.iterdir()}
        layout = self.root / oci.SOURCE
        digest = oci.pack_source(layout, self.payload, list(files))
        oci.validate_source(layout, digest, files)
        received = []
        oci.round_trip(self.root, {oci.SOURCE: digest}, lambda p: received.append(
            release.verify_download(p, self.key, "release", IMAGE)))
        self.assertEqual(received, [self.record])
        with self.assertRaisesRegex(ValueError, "contents"):
            oci.validate_source(layout, digest, files | {PART: "a" * 64})
        modified = layout / "blobs/sha256" / files[PART]
        modified.chmod(0o600)
        modified.write_bytes(b"altered")
        with self.assertRaisesRegex(ValueError, "changed"):
            oci.validate_source(layout, digest, files)


class Delivery(unittest.TestCase):
    @patch("tools.release_oci.oras")
    def test_conflicting_image_stops_before_sources(self, oras):
        oras.side_effect = [oci.IMAGE, SOURCE]
        with self.assertRaisesRegex(ValueError, "overwrite"):
            oci.deliver(Path("unused"), REFS, None)
        self.assertEqual([c.args[0] for c in oras.call_args_list], ["repo", "resolve"])

    @patch("tools.release_oci.oras")
    def test_unavailable_sources_block_image(self, oras):
        oras.side_effect = ["", "", "", SOURCE, ""]
        with self.assertRaisesRegex(ValueError, "corrupt download"):
            oci.deliver(Path("unused"), REFS, lambda _: self.fail_download())
        commands = [c.args[0] for c in oras.call_args_list]
        self.assertEqual(commands, ["repo", "repo", "cp", "resolve", "pull"])
        self.assertTrue(all(c.kwargs.get("anonymous") for c in oras.call_args_list[-2:]))
        self.assertEqual(oras.call_args_list[2].args[-1], f"{oci.REPO}:{oci.SOURCE}")

    @staticmethod
    def fail_download():
        raise ValueError("corrupt download")

    @patch("tools.release_oci.validate_layout")
    @patch("tools.release_oci.oras")
    def test_public_checks_run_in_order_and_allow_exact_retry(self, oras, validate):
        oras.side_effect = [oci.SOURCE, SOURCE, oci.SOURCE, SOURCE, SOURCE, "", "", "", IMAGE, ""]
        received = []
        oci.deliver(Path("unused"), REFS, received.append)
        self.assertEqual(len(received), 1)
        uploads = [c for c in oras.call_args_list if "--from-oci-layout" in c.args]
        self.assertEqual([c.args[-1] for c in uploads], [f"{oci.REPO}:{oci.IMAGE}"])
        self.assertIn("--from-registry-config", oras.call_args_list[-1].args)
        validate.assert_called_once()

    @patch("tools.release_oci.subprocess.check_output")
    def test_anonymous_clients_ignore_credentials_and_cache(self, process):
        with patch.dict(os.environ, {"ORAS_CACHE": "old", "GITHUB_TOKEN": "fake", "DOCKER_CONFIG": "private"}):
            oci.oras("resolve", "example.invalid", anonymous=True)
        env = process.call_args.kwargs["env"]
        self.assertFalse({"ORAS_CACHE", "GITHUB_TOKEN", "DOCKER_CONFIG"} & env.keys())

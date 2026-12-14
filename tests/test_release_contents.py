"""Run the archive and ledger checks with AIDOCPREP_TEST_INSTALL=1 after a build."""

import base64
import csv
import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from email.parser import BytesHeaderParser
from pathlib import Path

import release
from test_package_install import NAME, PROJECT, ROOT, SDIST, WHEEL


def git(*args, text=False):
    # On Windows restoring patch.dict(os.environ) can drop empty values from
    # the native environment while Python retains the complete mapping.
    return subprocess.check_output(["git", *args], cwd=ROOT, text=text, env=os.environ.copy())


class ReleaseNotesTests(unittest.TestCase):
    def test_release_commands_match_project_version(self):
        guide = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        version = PROJECT["version"]
        for prefix in ("python release.py ", "output/aidocprep-", "output/lean-release-",
                       "output/lean-download-", "aidocprep:readers-", "aidocprep:"):
            with self.subTest(prefix=prefix):
                versions = re.findall(re.escape(prefix) + r"(\d+\.\d+\.\d+)", guide)
                self.assertEqual(set(versions), {version})

    @unittest.skipUnless(shutil.which("git"), "Requires the checkout Git executable")
    def test_empty_git_setting_survives_environment_restore(self):
        index = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
        with patch.dict(os.environ, {
            "GIT_CONFIG_COUNT": str(index + 1),
            f"GIT_CONFIG_KEY_{index}": "aidocprep.empty",
            f"GIT_CONFIG_VALUE_{index}": "",
        }):
            with patch.dict(os.environ, AIDOCPREP_EDITION="lean"):
                pass
            self.assertEqual(git("config", "--get", "aidocprep.empty", text=True), "\n")

    def test_sdk_instructions_are_release_independent(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        quick_start = readme.split("### Command line", 1)[0]
        self.assertNotRegex(quick_start, r"\b\d+\.\d+\.\d+\b")
        self.assertNotRegex(readme, r"(?i)\d+\.\d+\.\d+ (?:in development|development SDK|candidate)")
        examples = quick_start.replace("VERSION", PROJECT["version"])
        self.assertIn(WHEEL.name, examples)
        self.assertIn(SDIST.name, examples)
        for target in re.findall(r"\]\(([^)\s]+)\)", readme):
            self.assertTrue(target.startswith(("https://", "http://", "#", "mailto:")),
                            f"Relative link in package description: {target}")

    def test_version_and_notes(self):
        self.assertEqual(PROJECT["name"], "aidocprep")
        self.assertEqual(PROJECT["license-files"], list(release.NOTICES))
        with self.assertRaises(SystemExit):
            release.release_notes("0.0.0", "abc")
        notes = release.release_notes(PROJECT["version"], "abc")
        if release.VERSION == "1.3.0":
            for change in ("v1.0.1", "--incremental", "aidocprep doctor", "PDF", "OCR",
                           "CSV", "JSON Lines", "CitationResolver", "--table-headers", "fingerprint"):
                self.assertIn(change, notes)
            self.assertNotIn("\n## v1.0.1\n", notes)
        for label in (f"# AIDocPrep v{release.VERSION}\n", "Migration", "Known limitations", "`abc`"):
            self.assertIn(label, notes)
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertEqual(notices.splitlines()[0], f"# Third-party notices for AIDocPrep {release.VERSION}")

    def test_checksums_cover_only_the_fresh_candidate(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = Path(temp)
            (stage / WHEEL.name).write_bytes(b"wheel")
            (stage / SDIST.name).write_bytes(b"sdist")
            stale = stage / "aidocprep-0.0.0.tar.gz"
            stale.touch()
            with self.assertRaises(SystemExit):
                release.finish_bundle(stage, "notes")
            stale.unlink()
            release.finish_bundle(stage, "notes")
            for name in release.NOTICES:
                self.assertEqual((stage / name).read_bytes(), (ROOT / name).read_bytes())
            checksums = (stage / "SHA256SUMS").read_text(encoding="ascii").splitlines()
            expected = [WHEEL.name, SDIST.name, *release.NOTICES, "RELEASE_NOTES.md"]
            self.assertCountEqual(checksums, [
                f"{hashlib.sha256((stage / name).read_bytes()).hexdigest()}  {name}" for name in expected
            ])


@unittest.skipUnless(os.environ.get("AIDOCPREP_TEST_INSTALL") == "1",
                     "Set AIDOCPREP_TEST_INSTALL=1 with a full checkout and built SDK archives")
class ReleaseContentsTests(unittest.TestCase):
    def test_source_download_includes_only_reviewed_files(self):
        # The release ZIP and tarball come from Git, independently of MANIFEST.in.
        approved = git("ls-tree", "-r", "--name-only", "HEAD", "--", "aidocprep", "parsers",
                       text=True).splitlines()
        schemas = {f"aidocprep/schemas/aidocprep-{kind}-v1.json" for kind in ("chunks", "document")}
        self.assertEqual({name for name in approved if not name.endswith((".py", ".java"))}, schemas)
        approved += [
            ".dockerignore", ".gitattributes", ".gitignore", "CHANGELOG.md", "Dockerfile",
            "LICENSE", "MANIFEST.in", "README.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md",
            "app.py", "converter.py", "pyproject.toml", "requirements-pdf.txt", "requirements.txt",
            "setup_ocr.py", "setup_tika.py", "container/DISTRIBUTION.md", "container/README.md",
            "container/lock.py", "container/requirements.lock", "web/index.html", "web/style.css",
            "container/lean.py", "container/lean.json", "sbom/sdk.cdx.json", "sbom/lean.cdx.json",
            "sbom/external.cdx.json",
            "container/full.py", "container/sources.py", "container/sources.lock",
            "container/readers.json", "container/readers/Dockerfile", "container/readers/inventory.py",
            "container/system.lock", "container/NATIVE.md", "container/review.py",
            "container/vision.lock", "licenses/native/NOTICE.txt",
            "container/zxing/build.py", "container/zxing/inputs.json",
            "container/heif/README.md", "container/heif/build.py", "container/heif/inputs.json",
            "container/heif/verify.py", "container/heif/repack.py", "container/tika/README.md", "container/tika/build.py",
            "container/tika/components.json", "licenses/models/NOTICE.md", "sbom/full.cdx.json",
            "web/workspace.js", "web/samples/payment-terms.docx",
            "web/schemas/aidocprep-chunks-v1.json", "web/schemas/aidocprep-document-v1.json",
        ]
        payload = git("archive", "--format=tar", "HEAD")
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            files = [entry for entry in archive if not entry.isdir()]
            self.assertTrue(all(entry.isfile() for entry in files))
            self.assertCountEqual([entry.name for entry in files], approved)

    def sdk_sources(self):
        modules = git("ls-files", "aidocprep/*.py", "aidocprep/parsers/*.java",
                      "aidocprep/schemas/aidocprep-*-v1.json", text=True).splitlines()
        return ["converter.py", "setup_ocr.py", "setup_tika.py", *modules]

    def check_metadata(self, data):
        metadata = BytesHeaderParser().parsebytes(data)
        self.assertEqual(metadata.get_all("Name"), ["aidocprep"])
        self.assertEqual(metadata.get_all("Version"), [PROJECT["version"]])
        self.assertCountEqual(metadata.get_all("License-File"), release.NOTICES)
        description = metadata.get_payload(decode=True).decode("utf-8").splitlines()
        self.assertEqual(description, (ROOT / "README.md").read_text(encoding="utf-8").splitlines())
        for heading in ("## Compatibility and upgrades", "### Stable Python imports",
                        "### Command-line guarantees", "### Local HTTP and saved data",
                        "### Upgrade from 0.3.0 and roll back"):
            self.assertIn(heading, description)

    def test_sdist_manifest(self):
        sources = self.sdk_sources() + ["pyproject.toml", "MANIFEST.in", "README.md", *release.NOTICES]
        egg_info = ["PKG-INFO", "SOURCES.txt", "dependency_links.txt", "entry_points.txt", "requires.txt", "top_level.txt"]
        manifest = sources + [f"aidocprep.egg-info/{name}" for name in egg_info]
        files = manifest + ["PKG-INFO", "setup.cfg"]
        with tarfile.open(SDIST) as archive:
            expected = [NAME, f"{NAME}/aidocprep", f"{NAME}/aidocprep.egg-info",
                        f"{NAME}/aidocprep/parsers", f"{NAME}/aidocprep/schemas"]
            expected += [f"{NAME}/{name}" for name in files]
            self.assertCountEqual(archive.getnames(), expected)
            for member in archive:
                self.assertEqual(member.isfile(), member.name.removeprefix(f"{NAME}/") in files)
                self.assertTrue(member.isfile() or member.isdir(), member.name)

            def read(name):
                return archive.extractfile(f"{NAME}/{name}").read()

            self.assertCountEqual(read("aidocprep.egg-info/SOURCES.txt").decode().splitlines(), manifest)
            for name in sources:
                self.assertEqual(read(name), (ROOT / name).read_bytes(), name)
            self.check_metadata(read("PKG-INFO"))
            self.check_metadata(read("aidocprep.egg-info/PKG-INFO"))

    def test_wheel_manifest(self):
        info = f"{NAME}.dist-info"
        expected = self.sdk_sources() + [f"{info}/licenses/{name}" for name in release.NOTICES]
        expected += [f"{info}/{name}" for name in ("METADATA", "WHEEL", "entry_points.txt", "top_level.txt", "RECORD")]
        with zipfile.ZipFile(WHEEL) as archive:
            self.assertCountEqual(archive.namelist(), expected)
            for member in archive.infolist():
                self.assertFalse(stat.S_ISLNK(member.external_attr >> 16), member.filename)
            record = list(csv.reader(archive.read(f"{info}/RECORD").decode().splitlines()))
            self.assertCountEqual([row[0] for row in record], expected)
            for name, digest, size in record:
                if name == f"{info}/RECORD":
                    self.assertEqual((digest, size), ("", ""))
                    continue
                payload = archive.read(name)
                encoded = base64.urlsafe_b64encode(hashlib.sha256(payload).digest())
                self.assertEqual(digest, "sha256=" + encoded.decode().rstrip("="), name)
                self.assertEqual(size, str(len(payload)), name)
            self.check_metadata(archive.read(f"{info}/METADATA"))
            self.assertEqual(archive.read(f"{info}/entry_points.txt").decode().splitlines(),
                             ["[console_scripts]", "aidocprep = aidocprep.cli:main"])

    def test_historical_ledger_checksums(self):
        audits = ROOT / "tests/audits"
        manifest = (audits / "SHA256SUMS").read_text(encoding="ascii").splitlines()
        self.assertEqual(len(manifest), 8)
        expected = []
        for path in audits.glob("*/files.jsonl"):
            name = path.relative_to(ROOT).as_posix()
            # Git may check out CRLF on Windows. Verify the committed bytes on both platforms.
            blob = git("cat-file", "blob", f"HEAD:{name}")
            expected.append(f"{hashlib.sha256(blob).hexdigest()}  {name}")
            for filename in ("summary.json", "report.md"):
                self.assertTrue(path.with_name(filename).is_file(), f"{name} missing {filename}")
        self.assertCountEqual(manifest, expected)

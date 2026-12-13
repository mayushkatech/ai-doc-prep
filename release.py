"""Rehearse the SDK release locally. No tagging or publication."""

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
NOTICES = ("LICENSE", "THIRD_PARTY_NOTICES.md")


def clean_commit():
    if subprocess.check_output(["git", "status", "--porcelain", "-uall"], cwd=ROOT):
        raise SystemExit("Use a clean checkout to record the tested commit.")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def release_notes(version, commit):
    if version != VERSION:
        raise SystemExit(f"Expected pyproject.toml version {VERSION}, got {version}")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changelog.partition("\n## ")[2].partition("\n## ")[0]
    if section.partition("\n")[0] != f"v{version}":
        raise SystemExit(f"Missing current release entry for v{version} in CHANGELOG.md")
    return (
        f"# AIDocPrep {section.strip()}\n\n"
        f"SDK installation and archive checks passed at `{commit}` "
        f"on {platform.system()} with Python {platform.python_version()}.\n"
    )


def finish_bundle(directory, notes):
    expected = {f"aidocprep-{VERSION}-py3-none-any.whl", f"aidocprep-{VERSION}.tar.gz"}
    if {path.name for path in directory.iterdir()} != expected:
        raise SystemExit("Expected only the matching wheel and sdist in the staging directory")
    for name in NOTICES:
        shutil.copyfile(ROOT / name, directory / name)
    (directory / "RELEASE_NOTES.md").write_text(notes, encoding="utf-8", newline="\n")
    checksums = "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        for path in sorted(directory.iterdir())
    )
    (directory / "SHA256SUMS").write_text(checksums, encoding="ascii", newline="\n")
    return checksums


def rehearse(version):
    commit = clean_commit()
    notes = release_notes(version, commit)
    subprocess.run([sys.executable, "tools/license_check.py"], cwd=ROOT, check=True)
    destination = ROOT / "output" / f"aidocprep-{version}-{commit}"
    if destination.exists():
        raise SystemExit(f"Preserve the previous candidate by moving it first: {destination}")
    destination.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "candidate"
        subprocess.run([sys.executable, "-m", "build", "--outdir", stage], cwd=ROOT, check=True)
        env = dict(os.environ, AIDOCPREP_TEST_INSTALL="1", AIDOCPREP_TEST_DIST=str(stage),
                   PYTHONPATH=str(ROOT / "tests"))
        subprocess.run(
            [sys.executable, "-m", "unittest", "-vf", "test_release_contents", "test_package_install"],
            cwd=ROOT, env=env, check=True,
        )
        if clean_commit() != commit:
            raise SystemExit("HEAD changed during the build")
        checksums = finish_bundle(stage, notes)
        stage.rename(destination)
    print(checksums, end="")
    print(f"Release candidate for review: {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help=f"Exact SDK version, e.g. {VERSION}")
    rehearse(parser.parse_args().version)

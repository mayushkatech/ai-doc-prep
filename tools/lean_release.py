"""Build or recheck a lean-only Docker download. No login, registry or upload required."""

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from container.review import VERSION
from tools.license_check import require

TAG = f"aidocprep:{VERSION}-lean"
ARCHIVE = f"aidocprep-{VERSION}-lean-linux-amd64.tar.gz"
REPO = "https://github.com/mayushkatech/ai-doc-prep"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_archive(path: Path, commit: str) -> dict:
    """Require one named image, with no extra platforms, attestations or unrelated blobs."""
    require(path.stat().st_size < 64 * 1024**2, "Unexpected download size")
    files = {}
    with tarfile.open(path) as bundle:
        for member in bundle:
            if member.isdir() and member.name in {"blobs", "blobs/sha256"}:
                continue
            require(member.isfile() and member.name not in files, "Invalid archive member")
            require(member.size < 64 * 1024**2 and len(files) < 10, "Unexpected archive contents")
            files[member.name] = bundle.extractfile(member).read()

    def blob(descriptor):
        ref = descriptor["digest"]
        require(re.fullmatch("sha256:[a-f0-9]{64}", ref), "Invalid digest")
        name = "blobs/sha256/" + ref[7:]
        data = files.pop(name)
        require(len(data) == descriptor["size"] and digest(data) == ref[7:], "Changed Docker blob")
        return name, data

    index = json.loads(files.pop("index.json"))
    require(json.loads(files.pop("oci-layout")) == {"imageLayoutVersion": "1.0.0"}, "Unknown OCI layout")
    reference, = index["manifests"]
    require(reference["platform"] == {"architecture": "amd64", "os": "linux"}
            and reference["annotations"]["io.containerd.image.name"] == "docker.io/library/" + TAG,
            "Unexpected image platform or tag")
    manifest = json.loads(blob(reference)[1])
    config_name, config_data = blob(manifest["config"])
    config = json.loads(config_data)
    labels = config["config"]["Labels"]
    require(labels == {"org.opencontainers.image.revision": commit, "org.opencontainers.image.source": REPO,
                       "org.opencontainers.image.version": VERSION}, "Wrong build labels")
    revisions = [v for v in config["config"].get("Env", []) if v.startswith("AIDOCPREP_REVISION=")]
    require(revisions == [f"AIDOCPREP_REVISION={commit}"], "Wrong reader download revision")
    layers = [blob(layer)[0] for layer in manifest["layers"]]
    require(json.loads(files.pop("manifest.json")) ==
            [{"Config": config_name, "RepoTags": [TAG], "Layers": layers}], "Unexpected Docker export")
    require(not files, "Extra files in Docker download")
    return {"tag": TAG, "commit": commit, "manifest": reference["digest"],
            "config": manifest["config"]["digest"], "layers": config["rootfs"]["diff_ids"]}


def run(command: list[str], root: Path) -> None:
    subprocess.run(command, check=True, cwd=root)


def stage_checkout(root: Path, commit: str) -> None:
    """Use Git's release exclusions and LF even on Windows. No untracked runtime or cache."""
    archive = subprocess.check_output(["git", "-c", "core.autocrlf=false", "archive", commit], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        source.extractall(root, filter="data")
    # Checkout-only verifiers are outside the Docker context allowlist.
    (root / "tools").mkdir()
    for name in ["public_image_check.py", "license_check.py", "source_bundle.py", "external-licenses.json"]:
        (root / "tools" / name).write_bytes(subprocess.check_output(
            ["git", "show", f"{commit}:tools/{name}"], cwd=ROOT))


def build(root: Path, destination: Path, commit: str) -> None:
    raw = destination.parent / "docker.tar"
    run(["docker", "buildx", "build", "--target", "lean", "--platform", "linux/amd64",
         "--network=none", "--provenance=false", "--sbom=false", "--tag", TAG,
         "--build-arg", f"AIDOCPREP_REVISION={commit}",
         "--label", f"org.opencontainers.image.version={VERSION}",
         "--label", f"org.opencontainers.image.source={REPO}",
         "--label", f"org.opencontainers.image.revision={commit}",
         "--output", f"type=docker,dest={raw}", "."], root)
    with raw.open("rb") as data, destination.open("xb") as target:
        with gzip.GzipFile(filename="", fileobj=target, mode="wb", mtime=0) as gz:
            shutil.copyfileobj(data, gz)


def verify(root: Path, archive: Path, commit: str) -> dict:
    identity = read_archive(archive, commit)
    run(["docker", "image", "load", "--input", str(archive)], root)
    report = root / "verification"
    run([sys.executable, "tools/public_image_check.py", "--lean", TAG, "--output", str(report)], root)
    checks = json.loads((report / "image.json").read_bytes())
    require(checks["image_id"] in (identity["manifest"], identity["config"])
            and [row["diff_id"] for row in checks["layers"]] == identity["layers"],
            "Loaded image does not match the export")
    return {**identity, "archive": archive.name, "sha256": digest(archive.read_bytes()),
            "platform": "linux/amd64", "runtime": checks["runtime"]}


def check_pins(output: Path, workflow: str) -> None:
    """Compare the manual workflow with a verified local bundle without loading or pushing it."""
    def check(key: str, expected: str) -> None:
        values = re.findall(rf"^ *{key}: *(.*)$", workflow, re.MULTILINE)
        require(values == [expected], f"Check {key} in publish-lean.yml")

    check("on", "workflow_dispatch")
    check("IMAGE", "ghcr.io/mayushkatech/aidocprep-lean")
    check("VERSION", VERSION)
    archive = output / ARCHIVE
    sha256 = digest(archive.read_bytes())
    check("ARCHIVE_SHA256", sha256)
    report = json.loads((output / "image.json").read_bytes())
    identity = read_archive(archive, report["commit"])
    check("MANIFEST", identity["manifest"])
    expected = {**identity, "archive": ARCHIVE, "sha256": sha256}
    require(all(report.get(k) == v for k, v in expected.items()), "Image report differs from archive")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "verify", "check-pins"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--sha256", help="Trusted archive SHA-256, required before loading a download")
    args = parser.parse_args()
    output = args.directory.resolve()
    if args.action == "check-pins":
        check_pins(output, (ROOT / ".github/workflows/publish-lean.yml").read_text(encoding="utf-8"))
        print(f"Workflow pins match {output / ARCHIVE}")
        return
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if args.action == "build":
        require(not output.exists(), "Choose a new destination")
        run([sys.executable, "tools/license_check.py"], ROOT)
    elif not args.sha256 or digest((output / ARCHIVE).read_bytes()) != args.sha256:
        parser.error("Supply --sha256 matching the original verified image archive")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        checkout = work / "source"
        stage_checkout(checkout, commit)
        archive = work / ARCHIVE if args.action == "build" else output / ARCHIVE
        if args.action == "build":
            build(checkout, archive, commit)
        identity = verify(checkout, archive, commit)
        metadata = {"image.json": (json.dumps(identity, indent=2) + "\n").encode()}
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "sbom/lean.cdx.json"):
            metadata[Path(name).name] = (checkout / name).read_bytes()
        hashes = {ARCHIVE: identity["sha256"], **{k: digest(v) for k, v in metadata.items()}}
        metadata["SHA256SUMS"] = "".join(f"{v}  {k}\n" for k, v in sorted(hashes.items())).encode()
        if args.action == "build":
            output.mkdir(parents=True)
            shutil.copyfile(archive, output / ARCHIVE)
            for name, data in metadata.items():
                (output / name).write_bytes(data)
        require({p.name for p in output.iterdir()} == set(metadata) | {ARCHIVE}, "Unexpected asset list")
        require(all((output / name).read_bytes() == data for name, data in metadata.items())
                and digest((output / ARCHIVE).read_bytes()) == identity["sha256"], "Changed release assets")
        print(f"Verified {TAG} from {commit} at {output}")


if __name__ == "__main__":
    main()

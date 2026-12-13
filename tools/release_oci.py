"""Local OCI layouts and source-first delivery for one approved Linux image."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from tools.license_check import read_json, require
from tools.source_bundle import check_file, regular

REPO = "ghcr.io/mayushkatech/aidocprep"
SOURCE = "1.0.1-source"
IMAGE = "1.0.1-full"
ARTIFACT = "application/vnd.aidocprep.sources.v1"
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
EMPTY = "sha256:" + hashlib.sha256(b"{}").hexdigest()


def oras(*args, cwd=None, anonymous=False) -> str:
    env = os.environ.copy()
    env.pop("ORAS_CACHE", None)
    if anonymous:
        # No inherited registry, GitHub or Docker credentials. Use an empty config too.
        env = {k: v for k, v in env.items() if k.upper() in
               {"PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "WINDIR", "PATHEXT"}}
    return subprocess.check_output(["oras", *args], cwd=cwd, env=env, text=True).strip()


def blob(layout: Path, descriptor: dict) -> Path:
    digest = descriptor["digest"]
    require(DIGEST.fullmatch(digest), "Invalid OCI digest")
    path = layout / "blobs" / "sha256" / digest[7:]
    check_file(path, digest[7:])
    require(path.stat().st_size == descriptor["size"], "Wrong OCI blob size")
    return path


def validate_layout(layout: Path, tag: str, expected: str) -> dict:
    """Only accept a single manifest and its exact set of content-addressed blobs."""
    for path in (layout, layout / "blobs", layout / "blobs/sha256", layout / "index.json"):
        regular(path)
    descriptor, = read_json(layout / "index.json")["manifests"]
    require(descriptor["annotations"]["org.opencontainers.image.ref.name"] == tag
            and descriptor["digest"] == expected, "Unexpected local OCI reference")
    manifest = read_json(blob(layout, descriptor))
    require(manifest["schemaVersion"] == 2 and manifest.get("mediaType") ==
            "application/vnd.oci.image.manifest.v1+json" and "subject" not in manifest,
            "Expected one standalone OCI image manifest")
    names = {expected[7:]}
    for item in [manifest["config"], *manifest["layers"]]:
        empty_config = (item is manifest["config"] and item["digest"] == EMPTY
                        and item.get("data") == "e30=" and tag == SOURCE)
        require("urls" not in item and ("data" not in item or empty_config),
                "Unexpected external or inline data")
        names.add(blob(layout, item).name)
    require(names == {p.name for p in (layout / "blobs/sha256").iterdir()}, "Extra OCI blobs")
    return manifest


def export_image(layout: Path, report: dict) -> str:
    """Choose the reviewed platform manifest. Leave local build attestations private."""
    image_id = report["image_id"]
    require(DIGEST.fullmatch(image_id), "Invalid local image ID")
    with tempfile.TemporaryDirectory(dir=layout.parent) as dirname:
        archive = Path(dirname) / "image.tar"
        subprocess.run(["docker", "image", "save", image_id, "-o", archive], check=True)
        oras("cp", "--from-oci-layout", f"{archive}@{image_id}", "--platform", "linux/amd64",
             "--to-oci-layout", f"{layout}:{IMAGE}")
    digest = oras("resolve", "--oci-layout", f"{layout}:{IMAGE}")
    manifest = validate_layout(layout, IMAGE, digest)
    config = read_json(blob(layout, manifest["config"]))
    require((config["os"], config["architecture"]) == ("linux", "amd64") and
            len(manifest["layers"]) == len(report["layers"]) and
            config["rootfs"]["diff_ids"] == [row["diff_id"] for row in report["layers"]],
            "Exported platform or layers differ from the reviewed image")
    return digest


def pack_source(layout: Path, payload: Path, files: list[str]) -> str:
    # ORAS uses the working directory to derive layer titles. Never glob review storage.
    oras("push", "--oci-layout", f"{layout.resolve()}:{SOURCE}", "--artifact-type", ARTIFACT,
         "--annotation", "org.opencontainers.image.created=2026-12-13T00:00:00Z",
         *(f"{name}:application/octet-stream" for name in sorted(files)), cwd=payload)
    return oras("resolve", "--oci-layout", f"{layout}:{SOURCE}")


def validate_source(layout: Path, digest: str, files: dict[str, str]) -> None:
    manifest = validate_layout(layout, SOURCE, digest)
    layers = manifest["layers"]
    titles = {layer["annotations"]["org.opencontainers.image.title"]: layer["digest"][7:]
              for layer in layers}
    require(manifest.get("artifactType") == ARTIFACT and len(layers) == len(files) and
            titles == files and manifest["config"]["digest"] == EMPTY and
            all(item["mediaType"] == "application/octet-stream" for item in layers),
            "OCI source contents differ from the signed files")


def round_trip(root: Path, refs: dict, verify_download) -> None:
    """Test the same OCI content and independent reader with all paths local."""
    with tempfile.TemporaryDirectory(dir=root) as temp:
        dest = Path(temp)
        for tag, digest in refs.items():
            layout = dest / tag
            oras("cp", "--from-oci-layout", f"{root / tag}@{digest}",
                 "--to-oci-layout", f"{layout}:{tag}", anonymous=True)
            validate_layout(layout, tag, digest)
            if tag == SOURCE:
                oras("pull", "--oci-layout", f"{layout}@{digest}", "-o", dest / "download", anonymous=True)
                verify_download(dest / "download")


def anonymous_check(tag: str, digest: str, verify_download) -> None:
    """Check discoverability by tag and fetch all bytes by digest into a clean directory."""
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp)
        config = dest / "empty.json"
        config.write_bytes(b'{"auths":{}}')
        actual = oras("resolve", "--registry-config", config, f"{REPO}:{tag}", anonymous=True)
        require(actual == digest, f"Wrong public digest for {tag}")
        if tag == SOURCE:
            oras("pull", "--registry-config", config, f"{REPO}@{digest}",
                 "-o", dest / "download", anonymous=True)
            verify_download(dest / "download")
        else:
            oras("cp", "--from-registry-config", config, f"{REPO}@{digest}",
                 "--to-oci-layout", f"{dest / 'image'}:{tag}", anonymous=True)
            validate_layout(dest / "image", tag, digest)


def deliver(root: Path, refs: dict, verify_download) -> None:
    """Only called after clearance. Never replace a different tagged artifact."""
    existing = set(oras("repo", "tags", REPO).splitlines())
    for tag in (SOURCE, IMAGE):
        if tag in existing:
            remote = f"{REPO}:{tag}"
            require(oras("resolve", remote) == refs[tag], f"Refusing to overwrite {remote}")
    for tag in (SOURCE, IMAGE):
        digest = refs[tag]
        remote = f"{REPO}:{tag}"
        tags = oras("repo", "tags", REPO).splitlines()
        if tag in tags:
            require(oras("resolve", remote) == digest, f"Refusing to overwrite {remote}")
        else:
            oras("cp", "--from-oci-layout", f"{root / tag}@{digest}", remote)
        anonymous_check(tag, digest, verify_download)

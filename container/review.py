"""Inspect the full image locally by ID. Never tag, push or upload artifacts."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from container import sources
from container.tika import build as tika
import setup_ocr
from tools.license_check import normalized, read_json, require

BASE = ROOT / "container"
BOM = ROOT / "sbom/full.cdx.json"
APP = "opt/aidocprep/"
ENSUREPIP = "usr/local/lib/python3.14/ensurepip/_bundled/pip-26.3-py3-none-any.whl"
PIP_SHA = "f3b60b20ffaadd4415ed7957212a38ac63fa4c5fa375bd0f4a797777940fad13"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"]["version"]


def inputs():
    files = ["Dockerfile", ".dockerignore", "setup_ocr.py", "setup_tika.py", "aidocprep/parsers/runtime.py",
             "licenses/models/NOTICE.md", "licenses/native/NOTICE.txt", "tools/external-licenses.json"]
    for pattern in ("*.lock", "full.py", "heif/*.json", "heif/*.py", "tika/*.json", "tika/*.py",
                    "zxing/*.py", "zxing/*.json", "zxing/*.lock"):
        files.extend(p.relative_to(ROOT).as_posix() for p in BASE.glob(pattern))
    return {path: hashlib.sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for path in sorted(files)}


def system_packages():
    for line in (BASE / "system.lock").read_text().splitlines():
        yield line.split("\t")


def validate_locks():
    records = list(sources.entries())
    dsc = {name for name, _, _ in records if name.endswith(".dsc")}
    expected = set()
    for _, _, source, version, digest in system_packages():
        require(re.fullmatch("[a-f0-9]{64}", digest), "Invalid copyright digest")
        expected.add(f"debian/{source}/{source}_{version.split(':')[-1]}.dsc")
    require({p for p in dsc if p.startswith("debian/")} == expected, "Mismatch in Debian source collection")
    require(len([p for p in dsc if p.startswith("pandoc/")]) == 172, "Review Pandoc static dependencies")
    required = {"native/libheif", "native/libde265", "native/cpython", "native/geos",
                "python/pillow-heif", "python/opencv-python-headless", "python/zxing-cpp", "build/pandoc"}
    require(required <= {name.rsplit("/", 1)[0] for name, _, _ in records}, "Missing source archive")


def runtime_files():
    files = {"tika-app-3.4.0.jar": tika.LOCK["output_sha256"],
             "photo-ocr/" + setup_ocr.PHOTO_MODEL.name: setup_ocr.PHOTO_SHA,
             "photo-ocr/" + setup_ocr.PHOTO_KEYS.name: setup_ocr.PHOTO_KEYS_SHA}
    for lang, (_, _, digest) in setup_ocr.MODELS.items():
        files[f"tessdata/{lang}.traineddata"] = digest
    return files


def expected_files():
    expected = {APP + ".runtime/" + k: v for k, v in runtime_files().items()}
    expected[ENSUREPIP] = PIP_SHA
    for pattern in ("app.py", "converter.py", "LICENSE", "THIRD_PARTY_NOTICES.md",
                    "aidocprep/*.py", "aidocprep/parsers/*.py", "aidocprep/parsers/*.java", "setup_ocr.py", "setup_tika.py",
                    "container/requirements.lock", "web/index.html", "web/style.css", "web/workspace.js",
                    "web/schemas/aidocprep-*.json", "web/samples/payment-terms.docx"):
        for path in ROOT.glob(pattern):
            expected[APP + path.relative_to(ROOT).as_posix()] = sources.sha256(path)
    return expected


def check_entry(name):
    lower = name.lower()
    require(not name.startswith("/") and ".." not in Path(name).parts, "Unexpected layer path")
    require(not any(key in lower for key in (
        "libx265", "libavcodec", "libavformat", "libswscale", "libswresample", "libavutil",
        "pillow_heif.libs", "pypandoc/files/pandoc", "onnxruntime/datasets/", "junrar/",
        "jhighlight/", "juniversalchardet/", "/.scratch/", "/.cache/pip/", "/.runtime/corpus/",
    )), f"Excluded content in image layer: {name}")
    require(not lower.endswith(".whl") or name == ENSUREPIP, f"Unexpected bundled wheel {name}")
    require(not lower.endswith(".onnx") or name.startswith(APP + ".runtime/photo-ocr/")
            or "/site-packages/rapidocr/models/" in name,
            f"Unexpected archive or model {name}")


def layers(info, inventory):
    """Stream each uncompressed layer, including shadowed paths, and verify Docker's diff IDs."""
    expected = expected_files()
    for path, digest in inventory["models"].items():
        if path.startswith("/"):
            expected[path.lstrip("/")] = digest
    report = []
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "image.tar"
        subprocess.run(["docker", "image", "save", info["Id"], "-o", path], check=True)
        with tarfile.open(path) as archive:
            manifest, = json.load(archive.extractfile("manifest.json"))
            for layer, digest in zip(manifest["Layers"], info["RootFS"]["Layers"], strict=True):
                stream = archive.extractfile(layer)
                if stream.peek(2)[:2] == b"\x1f\x8b":
                    stream = gzip.GzipFile(fileobj=stream)
                with tempfile.TemporaryFile() as tmp:
                    value = hashlib.sha256()
                    while block := stream.read(1024 * 1024):
                        value.update(block)
                        tmp.write(block)
                    require("sha256:" + value.hexdigest() == digest, f"Wrong layer digest {layer}")
                    tmp.seek(0)
                    count = 0
                    with tarfile.open(fileobj=tmp, mode="r|") as members:
                        for member in members:
                            count += 1
                            name = member.name.removeprefix("./")
                            if member.isdir():
                                continue
                            check_entry(name)
                            if name.startswith(APP) or name == ENSUREPIP or name.endswith((".onnx", ".traineddata")):
                                require(member.isfile() and name in expected, f"Unexpected app payload {name}")
                                actual = hashlib.file_digest(members.extractfile(member), "sha256").hexdigest()
                                require(actual == expected.pop(name), f"Changed image file {name}")
                    report.append({"diff_id": digest, "entries": count})
    require(not expected, f"Missing files {sorted(expected)}")
    return report


def properties(items):
    return [{"name": "aidocprep:" + k, "value": v} for k, v in items.items()]


def component(name, version, license_name=None, kind="library", digest=None, **extra):
    entry = {"type": kind, "name": name}
    if version:
        entry["version"] = version
    if license_name:
        entry["licenses"] = [{"license": {"name": license_name}}]
    if digest:
        entry["hashes"] = [{"alg": "SHA-256", "content": digest}]
    if extra:
        entry["properties"] = properties(extra)
    return entry


def bill(inventory):
    packages = inventory["python"]
    pins = {}
    for line in (BASE / "requirements.lock").read_text().splitlines():
        if line and not line.startswith("#"):
            pin, digest = line.split(" --hash=sha256:")
            pins[normalized(pin)] = digest
    built = {"pillow-heif==1.9.0", "opencv-python-headless==5.1.0.95", "pip==26.3", "zxing-cpp==3.2.0.post1"}
    actual = {f"{name}=={version}" for name, version in packages.items()}
    require(actual == set(pins) | built, f"Review Python packages {actual ^ (set(pins) | built)}")
    labels = {normalized(key): label for label, group in read_json(ROOT / "tools/external-licenses.json").items()
              for key in group}
    labels.update({"pip==26.3": "MIT", "pillow-heif==1.9.0": "BSD-3-Clause"})
    parts = [component("AIDocPrep", VERSION, "MIT", "application"),
             component("tiktoken segmentation patterns", "0.14.0", "MIT"),
             component("CPython", "3.14.11", "PSF-2.0"),
             component(ENSUREPIP, "26.3", "MIT", kind="file", digest=PIP_SHA),
             component("libheif", "1.23.7", "LGPL-3.0-or-later"),
             component("libde265", "1.1.3", "LGPL-3.0-or-later"),
             component("GEOS", "3.14.1", "LGPL-2.1-or-later")]
    for name, version, source, release, digest in system_packages():
        parts.append(component(name, version, source=source, source_version=release,
                               copyright_file=f"/licenses/system/{name}/copyright", copyright_sha256=digest))
    for pin in sorted(actual):
        name, version = pin.split("==")
        parts.append(component(name, version, labels[pin], digest=pins.get(pin),
                               notices=f"/licenses/python/{name}"))
    for item in tika.COMPONENTS:
        group, artifact, version = item["coordinate"].split(":")
        parts.append(component(group + ":" + artifact, version, item["license"],
                               upstream_sha256=item["sha256"]))
    parts.append(component("AIDocPrep Office JAR", "3.4.0", kind="file", digest=tika.LOCK["output_sha256"]))
    require(len(inventory["models"]) == 12, "Review changes in installed model files")
    for path, digest in sorted(inventory["models"].items()):
        parts.append(component(path, None, "Apache-2.0", kind="file" if path.endswith(".txt") else "machine-learning-model",
                               digest=digest))
    for path in sorted(inventory["native"]):
        parts.append({"type": "file", "name": path})
    return {"$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json", "bomFormat": "CycloneDX",
            "specVersion": "1.6", "version": 1,
            "metadata": {"component": component("aidocprep-full", VERSION, kind="container"),
                         "properties": properties(inputs())}, "components": parts}


def check():
    validate_locks()
    sbom = read_json(BOM)
    require(sbom["metadata"]["properties"] == properties(inputs()), "Full build inputs changed. Rebuild and review.")
    require(sbom["metadata"]["component"]["version"] == VERSION, "Full SBOM version mismatch")


def inspect(image, output, write):
    validate_locks()
    info, = json.loads(subprocess.check_output(["docker", "image", "inspect", image]))
    config = info["Config"]
    require((info["Os"], info["Architecture"]) == ("linux", "amd64")
            and config["User"] == "10001:10001" and not config.get("Entrypoint")
            and config["Cmd"] == ["python", "app.py", "--container"]
            and config["WorkingDir"] == "/opt/aidocprep", "Unexpected image configuration")
    # Only this isolated verification process loads replacement binaries from tmpfs.
    cmd = ["docker", "run", "--rm", "--network=none", "--read-only", "--tmpfs", "/tmp:exec", info["Id"]]
    inventory = json.loads(subprocess.check_output([*cmd, "cat", "/licenses/inventory.json"]))
    subprocess.run([*cmd, "python", "/usr/share/doc/aidocprep-heif/verify.py"], check=True)
    data = bill(inventory)
    if not write:
        require(data == read_json(BOM), "Full SBOM does not match this image")
    report = {"image_id": info["Id"], "layers": layers(info, inventory), "status": "private review only"}
    output.mkdir(parents=True, exist_ok=True)
    for name, obj in [("image.json", report), ("inventory.json", inventory), ("full.cdx.json", data)]:
        (output / name).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf8", newline="\n")
    if write:
        BOM.write_bytes((output / "full.cdx.json").read_bytes())
    print(f"Checked {len(report['layers'])} layers, {len(data['components'])} components for {info['Id']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?")
    parser.add_argument("--output", type=Path, default=ROOT / "output/full-review")
    parser.add_argument("--write", action="store_true", help="Record the reviewed image's SBOM")
    args = parser.parse_args()
    if args.image:
        inspect(args.image, args.output, args.write)
    elif args.write:
        parser.error("--write requires a locally built full image")
    else:
        check()

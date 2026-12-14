"""Verify the public lean image or the local readers image, entirely offline."""

import argparse
import gzip
import hashlib
import json
import lzma
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from container import lean, review
from tools.license_check import read_json, require
from tools.source_bundle import MemberDigest


# SHA-256 of sorted path and digest pairs for the readers target's pinned native
# binaries and archive payloads. Includes all layers, even overwritten files.
# Tika has HEIF metadata classes, not a decoder. Bind that JAR by exact hash.
READERS_PIN = "f8d439930d99cedfe8c0870684fb848ce6fb723bd173371e62ce6cecf1bfbd9f"
SITE = "usr/local/lib/python3.14/site-packages/"
LOCAL_BUILDS = {SITE + "cv2/cv2.abi3.so", SITE + "zxingcpp/zxingcpp.abi3.so"}
CODECS = re.compile(r"heif|heic|hevc|h[.-]?265|de265|x265|kvazaar|ffmpeg|avcodec|avformat|"
                    r"libavutil|libswscale|libswresample|libavfilter|libavdevice", re.I)
SYMBOLS = (b"libheif", b"libde265", b"libx265", b"libkvazaar", b"libavcodec",
           b"heif_context_", b"de265_new_decoder", b"x265_encoder_", b"hevc_decode",
           b"avcodec_find_decoder", b"avcodec_open2")
NATIVE = (b"\x7fELF", b"MZ", b"!<arch>\n")
ARCHIVES = (b"PK\x03\x04", b"JM\x01", b"\x1f\x8b", b"\xfd7zX", b"BZh",
            b"\x28\xb5\x2f\xfd", b"7z\xbc\xaf\x27\x1c")


def check_config(info: dict) -> None:
    config = info["Config"]
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", info["Id"]) and info["RootFS"]["Layers"],
            "Missing local image identity or layers")
    require((info["Os"], info["Architecture"]) == ("linux", "amd64")
            and config["User"] == "10001:10001" and config["WorkingDir"] == "/opt/aidocprep"
            and config["Cmd"] == ["python", "app.py", "--container"]
            and set(config["ExposedPorts"]) == {"8765/tcp"}
            and not any(config.get(key) for key in ("Entrypoint", "Volumes", "OnBuild", "Healthcheck")),
            "Unexpected public image configuration")
    require(not any(item.startswith(("LD_", "PYTHONPATH=", "PYTHONHOME=")) or CODECS.search(item)
                    for item in config["Env"]), "Unexpected runtime override")


def check_path(entry: tarfile.TarInfo) -> str:
    name = entry.name.removeprefix("./")
    review.check_entry(name)
    require("\\" not in name and not CODECS.search(name) and not CODECS.search(entry.linkname),
            f"Unexpected path or codec in layer: {name}")
    return name


def inspect_file(stream, name: str, expected: dict, binaries: list, builds: dict) -> None:
    head = stream.read(512)
    if name == "var/log/apt/eipp.log.xz":
        # APT logs vary with the package index. Accept only a single small text log.
        decoder = lzma.LZMADecompressor(memlimit=64 * 1024**2)
        data = decoder.decompress(head + stream.read(1024**2), max_length=1024**2)
        require(not stream.read(1) and decoder.eof and not decoder.unused_data
                and data.startswith(b"Request: EIPP ") and b"\0" not in data, "Unexpected APT log")
        return
    native = head.startswith(NATIVE)
    archive = head.startswith(ARCHIVES) or head[257:262] == b"ustar"
    app = name.startswith(review.APP) or name == review.ENSUREPIP or name.endswith((".onnx", ".traineddata"))
    if not (native or archive or app):
        return
    digest = hashlib.sha256()
    tail = b""
    block = head
    while block:
        digest.update(block)
        if native:
            sample = tail + block.lower()
            require(not any(marker in sample for marker in SYMBOLS), f"Codec symbol in {name}")
            tail = sample[-64:]
        block = stream.read(1024 * 1024)
    value = digest.hexdigest()
    if app:
        require(expected.pop(name, None) == value, f"Unexpected or changed app file {name}")
    elif name in LOCAL_BUILDS:
        require(native and name not in builds, f"Unexpected reader binary {name}")
        builds[name] = value
    else:
        binaries.append(f"{value}  {name}\n")


def scan_layer(stream, diff_id: str, expected: dict, binaries: list, builds: dict) -> dict:
    if stream.peek(2).startswith(b"\x1f\x8b"):
        stream = gzip.GzipFile(fileobj=stream)
    reader = MemberDigest(stream)
    count = 0
    # Inspect concatenated tar members too, even after zero-filled end markers.
    with tarfile.open(fileobj=reader, mode="r|", ignore_zeros=True) as archive:
        for entry in archive:
            count += 1
            name = check_path(entry)
            if entry.isfile():
                inspect_file(archive.extractfile(entry), name, expected, binaries, builds)
            elif not entry.isdir():
                require(not name.startswith(review.APP) and (entry.issym() or entry.islnk()),
                        f"Unexpected link or special file {name}")
    while reader.read(1024 * 1024):
        pass
    require("sha256:" + reader.digest.hexdigest() == diff_id, "Wrong uncompressed layer digest")
    return {"diff_id": diff_id, "entries": count}


def check_layers(info: dict, is_lean: bool) -> tuple[list, dict]:
    expected = review.expected_files()
    if is_lean:
        # lean.verify independently enforces its complete file and symlink allowlist.
        expected = {name: value for name, value in expected.items() if name.startswith(review.APP)}
    else:
        for component in read_json(review.BOM)["components"]:
            if component["name"].startswith("/") and component["name"].endswith((".onnx", ".traineddata")):
                expected[component["name"][1:]] = component["hashes"][0]["content"]
    layers, binaries, builds = [], [], {}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "image.tar"
        subprocess.run(["docker", "image", "save", "-o", path, info["Id"]], check=True)
        with tarfile.open(path) as bundle:
            manifest, = json.load(bundle.extractfile("manifest.json"))
            for layer, digest in zip(manifest["Layers"], info["RootFS"]["Layers"], strict=True):
                stream = bundle.extractfile(layer)
                layers.append(scan_layer(stream, digest, expected, binaries, builds))
    if not is_lean:
        require(not expected and builds.keys() == LOCAL_BUILDS, "Missing app or reader files")
        pin = hashlib.sha256("".join(sorted(binaries)).encode()).hexdigest()
        require(pin == READERS_PIN, f"Review changed native files or archives: {pin}")
    return layers, builds


PROBE = """
import importlib.util, json, os, shutil, sys
modules = ['pillow_heif', '_pillow_heif', 'pyheif', 'av', 'ffmpeg', 'imageio_ffmpeg']
tools = ['ffmpeg', 'ffprobe', 'heif-dec', 'heif-convert', 'dec265', 'x265', 'kvazaar']
found = [m for m in modules if importlib.util.find_spec(m)]
found.extend(t for t in tools if shutil.which(t))
if sys.argv[1] == 'readers':
    import ctypes.util
    from PIL import Image
    found.extend(n for n in ['heif', 'de265', 'x265', 'avcodec'] if ctypes.util.find_library(n))
    found.extend(ext for ext in ['.heic', '.heif', '.hevc'] if ext in Image.registered_extensions())
print(json.dumps({'uid': os.getuid(), 'gid': os.getgid(), 'codecs': found}))
"""


def verify(image: str, output: Path | None = None, *, is_lean: bool = False) -> dict:
    info, = json.loads(subprocess.check_output(["docker", "image", "inspect", "--", image]))
    check_config(info)
    image_id = info["Id"]
    target = "lean" if is_lean else "readers"
    layers, builds = check_layers(info, is_lean)
    if is_lean:
        lean.verify(image_id)
    run = ["docker", "run", "--rm", "--pull=never", "--network=none", "--read-only",
           "--cap-drop=ALL", "--security-opt=no-new-privileges", "--tmpfs", "/tmp:noexec", image_id]
    runtime = json.loads(subprocess.check_output([*run, "python", "-I", "-B", "-c", PROBE, target]))
    require(runtime == {"uid": 10001, "gid": 10001, "codecs": []}, "Unexpected user or codec support")
    if not is_lean:
        inventory = json.loads(subprocess.check_output([*run, "cat", "/licenses/inventory.json"]))
        require(not any(CODECS.search(name) for name in (*inventory["python"], *inventory["native"]))
                and all(inventory["native"][name.removeprefix(SITE)] == digest
                        for name, digest in builds.items()), "Unexpected installed reader inventory")
    report = {"image_id": image_id, "target": target, "layers": layers, "runtime": runtime}
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        (output / "image.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n")
    print(f"Checked {target} image {image_id}, {len(layers)} layers, no bundled HEVC detected.")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--lean", action="store_true", help="Require the public lean runtime and file inventory")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        verify(args.image, args.output, is_lean=args.lean)
    except (ValueError, KeyError, OSError, tarfile.TarError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from exc

"""Build the barcode reader without the Zint encoding library."""

import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
INPUTS = json.loads((ROOT / "inputs.json").read_bytes())
CACHE = Path("/zxing-cache")


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def fetch(item):
    name = item["url"].rsplit("/", 1)[1]
    path = ROOT / name
    cached = CACHE / name
    if cached.is_file() and digest(cached) == item["sha256"]:
        shutil.copyfile(cached, path)
    else:
        with urlopen(item["url"], timeout=180) as src, path.open("wb") as out:
            shutil.copyfileobj(src, out)
    if digest(path) != item["sha256"]:
        raise SystemExit(f"Incorrect digest for {name}")
    if CACHE.is_dir():
        shutil.copyfile(path, cached)


def reader_only(source):
    # ZXing's Python bindings unconditionally expose the C++ writer functions.
    # Exclude their implementations and registrations from this pinned release.
    for start, stop in [
        ("// MARK: - Writer", "// MARK: - Python"),
        ('\t\t.def("to_image",', "\t\t;\n"),
        ('\tm.def("create_barcode",', "\tnb::class_<ImageView>"),
        ('\tm.def("write_barcode",', "\n}"),
    ]:
        begin = source.index(start)
        source = source[:begin] + source[source.index(stop, begin):]
    return "// Modified by AIDocPrep to omit the barcode writing API.\n" + source


def build():
    wheels = []
    for item in INPUTS.values():
        path = ROOT / item["url"].rsplit("/", 1)[1]
        if digest(path) != item["sha256"]:
            raise SystemExit(f"Incorrect digest for {path.name}")
        if path.suffix == ".whl":
            wheels.append(path)
    pip = [sys.executable, "-m", "pip"]
    subprocess.run([*pip, "install", "--no-index", "--no-deps", *wheels], check=True)
    archive = ROOT / INPUTS["zxing-cpp"]["url"].rsplit("/", 1)[1]
    with tarfile.open(archive) as tar:
        tar.extractall(ROOT, filter="data")
    src = ROOT / archive.name.removesuffix(".tar.gz")
    wrapper = src / "zxing.cpp"
    wrapper.write_text(reader_only(wrapper.read_text(encoding="utf8")), encoding="utf8")
    subprocess.run([
        *pip, "wheel", "--no-index", "--no-deps", "--no-build-isolation", "-w", "/wheels",
        "-Ccmake.define.ZXING_WRITERS=OFF", "-Ccmake.define.ZXING_READERS=ON",
        "-Ccmake.define.ZXING_DEPENDENCIES=LOCAL", "-Cbuild.tool-args=-j3", src,
    ], check=True)
    subprocess.run([*pip, "install", "--no-index", "--no-deps", *Path("/wheels").glob("*.whl")], check=True)
    import zxingcpp

    if any(name.startswith(("create_barcode", "write_barcode")) for name in dir(zxingcpp)):
        raise SystemExit("Unexpected barcode API")
    native, = Path(zxingcpp.__file__).parent.glob("*.so")
    if b"zint_" in native.read_bytes().lower():
        raise SystemExit("Found a Zint symbol in the reader")
    # EAN-13 with all digits zero, using only the reader and a grayscale buffer.
    bars = "0" * 12 + "101" + "0001101" * 6 + "01010" + "1110010" * 6 + "101" + "0" * 12
    pixels = bytes(255 if bit == "0" else 0 for bit in bars for _ in range(3)) * 96
    view = zxingcpp.ImageView(pixels, len(bars) * 3, 96, zxingcpp.ImageFormat.Lum)
    result = zxingcpp.read_barcode(view)
    if not result or result.text != "0" * 13:
        raise SystemExit("Offline EAN-13 decoding failed")


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        with ThreadPoolExecutor(max_workers=4) as workers:
            list(workers.map(fetch, INPUTS.values()))
    elif sys.argv[1:] == ["compile"]:
        build()
    else:
        raise SystemExit("Usage: python build.py fetch|compile")

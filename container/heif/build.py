"""Build the Linux HEIC reader from verified sources in the heif stage."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen


SOURCES = Path("/sources")
TOOLS = Path("/tools")
CACHE = Path("/heif-cache")
LIB = Path("/out/usr/local/lib")
DOC = Path("/out/usr/share/doc/aidocprep-heif")
INPUTS = json.loads(Path(__file__).with_name("inputs.json").read_text())
RECIPE = ("inputs.json", "build.py", "verify.py", "README.md")


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def inputs(fetch):
    tools = []
    for item in INPUTS.values():
        name = item["url"].rsplit("/", 1)[1]
        path = (TOOLS if name.endswith(".whl") else SOURCES) / name
        if path.parent == TOOLS:
            tools.append(path)
        if fetch:
            path.parent.mkdir(exist_ok=True)
            cached = CACHE / name
            if cached.is_file() and digest(cached) == item["sha256"]:
                shutil.copyfile(cached, path)
            else:
                print("Fetching", name, flush=True)
                with urlopen(item["url"], timeout=180) as response, path.open("wb") as output:
                    shutil.copyfileobj(response, output)
                if CACHE.is_dir() and digest(path) == item["sha256"]:
                    with tempfile.TemporaryDirectory(dir=CACHE) as temp:
                        shutil.copyfile(path, Path(temp) / name)
                        (Path(temp) / name).replace(cached)
        if digest(path) != item["sha256"]:
            raise SystemExit(f"Checksum mismatch for {name}")
    return tools


def source(name):
    return Path(f"{name}-{INPUTS[name]['version']}")


def unpack(name):
    src = source(name)
    with tarfile.open(SOURCES / f"{src}.tar.gz") as archive:
        archive.extractall(filter="data")
    return src


def library(name, soname, *options):
    src = unpack(name)
    subprocess.run([
        "cmake", "-S", src, "-B", name, "-DCMAKE_INSTALL_PREFIX=/usr/local",
        "-DCMAKE_INSTALL_LIBDIR=lib", "-DBUILD_SHARED_LIBS=ON", "-DCMAKE_BUILD_TYPE=Release",
        *options,
    ], check=True)
    subprocess.run(["cmake", "--build", name, "-j4"], check=True)
    subprocess.run(["cmake", "--install", name], check=True)
    # Preserve the SONAME at a normal dynamic loader location without development files.
    shutil.copyfile(Path("/usr/local/lib") / soname, LIB / soname)
    shutil.copyfile(src / "COPYING", DOC / f"{name}-COPYING")
    headers = set()
    for file in (src / name).rglob("*"):
        if file.suffix in (".cc", ".h", ".c", ".hpp"):
            header = file.read_text(errors="replace").lstrip().partition("*/")[0]
            if header.startswith("/*") and "copyright" in header.lower():
                headers.add(header + "*/")
    (DOC / f"{name}-attribution.txt").write_text("\n\n".join(sorted(headers)) + "\n")


def build():
    tools = inputs(fetch=False)
    LIB.mkdir(parents=True)
    DOC.mkdir(parents=True)
    for name in RECIPE:
        shutil.copyfile(name, SOURCES / name)
        shutil.copyfile(name, DOC / name)
    versions = subprocess.check_output(["dpkg-query", "-W"])
    (SOURCES / "toolchain.tsv").write_bytes(versions)
    for license_name in ("GPL-3", "LGPL-3"):
        shutil.copyfile(Path("/usr/share/common-licenses") / license_name, DOC / license_name)
    os.environ.update(SOURCE_DATE_EPOCH="1704067200", PYTHONHASHSEED="0",
                      PIP_NO_INDEX="1", PIP_NO_CACHE_DIR="1")
    pip = [sys.executable, "-m", "pip"]
    subprocess.run([*pip, "install", "--no-deps", *tools], check=True)
    # ENABLE_DECODER controls the dec265 command-line utility, not the shared decoder.
    library("libde265", "libde265.so.0", "-DENABLE_ENCODER=OFF", "-DENABLE_DECODER=OFF",
            "-DENABLE_SDL=OFF")
    library("libheif", "libheif.so.1", "-DWITH_LIBDE265=ON", "-DWITH_X265=OFF", "-DWITH_X264=OFF",
            "-DWITH_OpenH264_DECODER=OFF", "-DWITH_AOM_DECODER=OFF", "-DWITH_AOM_ENCODER=OFF",
            "-DWITH_LIBSHARPYUV=OFF", "-DENABLE_PLUGIN_LOADING=OFF", "-DWITH_EXAMPLES=OFF",
            "-DWITH_GDK_PIXBUF=OFF", "-DBUILD_TESTING=OFF", "-DBUILD_DOCUMENTATION=OFF")
    # The C extension embeds its build directory in DWARF. Give it a stable path.
    subprocess.run([*pip, "wheel", "--no-build-isolation", "--no-deps", "-w", "/wheels",
                    unpack("pillow_heif").resolve()], check=True)
    wheel, = Path("/wheels").glob("pillow_heif-*.whl")
    subprocess.run([*pip, "install", "--no-deps", "--no-compile", "--root", "/out", wheel], check=True)
    artifacts = [wheel, *sorted(LIB.glob("*.so.*"))]
    (DOC / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.name}\n" for p in artifacts))
    shutil.copyfile(DOC / "SHA256SUMS", SOURCES / "SHA256SUMS")


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        inputs(fetch=True)
    elif sys.argv[1:] == ["compile"]:
        build()
    else:
        raise SystemExit("Usage: python build.py fetch|compile")

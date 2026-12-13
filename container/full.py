"""Build the notice bundle inside the full target. Never access the network."""

from hashlib import file_digest
from importlib import metadata
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path("/licenses")
SITE = Path("/usr/local/lib/python3.14/site-packages")


def digest(path):
    with path.open("rb") as data:
        return file_digest(data, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def copy(path, name):
    target = ROOT / name
    require(path.is_file() and path.stat().st_size, f"Missing notice {path}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target)


def debian():
    fields = ("Package", "Version", "source:Package", "source:Version")
    fmt = "\t".join("$" + "{" + field + "}" for field in fields) + "\n"
    rows = subprocess.check_output(["dpkg-query", "-W", "-f", fmt], text=True).splitlines()
    checked = []
    for line in rows:
        name = line.split("\t")[0]
        path = Path("/usr/share/doc") / name / "copyright"
        copy(path, f"system/{name}/copyright")
        checked.append(f"{line}\t{digest(path)}")
    require(checked == Path("/review/system.lock").read_text().splitlines(),
            "Debian binaries, source versions or copyright notices changed. Review system.lock.")
    for source, target in [("/usr/share/common-licenses", "common-licenses"),
                           ("/usr/lib/jvm/java-21-openjdk-amd64/legal", "java/openjdk"),
                           ("/usr/share/doc/aidocprep-heif", "native/heif")]:
        shutil.copytree(source, ROOT / target)
    copy(Path("/usr/share/doc/fonts-noto-core/copyright"), "fonts/Noto.txt")
    copy(Path("/usr/share/doc/tesseract-ocr-eng/copyright"), "models/debian-eng.txt")
    copy(Path("/usr/share/doc/tesseract-ocr-osd/copyright"), "models/debian-osd.txt")


def python_packages():
    import cv2

    build = cv2.getBuildInformation()
    require(not re.search(r"^\s*(FFMPEG|GStreamer|Intel IPP):\s+(?!NO\b)\S", build, re.M),
            "Unexpected OpenCV codec or IPP dependency")
    (ROOT / "native/opencv-build.txt").write_text(build)
    copy(SITE.parent / "LICENSE.txt", "python/CPython.txt")
    packages = {}
    native = {}
    for dist in metadata.distributions():
        name = re.sub("[-_.]+", "-", dist.name).lower()
        require(name not in packages, f"Duplicate Python package {name}")
        packages[name] = dist.version
        for entry in dist.files or []:
            src = Path(dist.locate_file(entry))
            if not src.is_file():
                continue
            if ".so" in src.suffixes:
                native[str(src.relative_to(SITE))] = digest(src)
            if re.search("licen[cs]e|notice|copying|copyright", str(entry), re.I) and src.suffix != ".pyc":
                copy(src, Path("python", name, src.resolve().relative_to(SITE)))
        require((ROOT / "python" / name).is_dir(), f"No Python notices for {name}")
    for name in ["BUILD_LICENSES", "ThirdPartyNotices.txt", "LICENSE_GEOS", "MODEL_LICENSES.md"]:
        require(any((ROOT / "python").rglob(name)), f"Missing third-party notice {name}")
    return packages, native


def jar_notices():
    jar = Path(".runtime/tika-app-3.4.0.jar")
    subprocess.run([sys.executable, "/review/tika/build.py", "verify", jar], check=True)
    with ZipFile(jar) as archive:
        for name in archive.namelist():
            if name.startswith("AIDocPrep/") or name in {
                "LICENSE", "META-INF/LICENSE", "META-INF/NOTICE", "META-INF/jsoup/LICENSE",
                "META-INF/DEPENDENCIES",
            }:
                target = ROOT / "java/tika" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(name))


def main():
    debian()
    packages, native = python_packages()
    jar_notices()
    for name in ["LICENSE", "THIRD_PARTY_NOTICES.md"]:
        copy(Path(name), name)
    models = [*SITE.rglob("*.onnx"), *Path("/usr/share/tesseract-ocr").rglob("*.traineddata"),
              *Path(".runtime").rglob("*.onnx"), *Path(".runtime").rglob("*.txt"),
              *Path(".runtime").rglob("*.traineddata")]
    inventory = {
        "python": packages, "native": native,
        "models": {str(p): digest(p) for p in models},
        "fonts": {str(p): digest(p) for p in Path("/usr/share/fonts").rglob("*") if p.is_file()},
        "notices": {str(p.relative_to(ROOT)): digest(p) for p in ROOT.rglob("*") if p.is_file()},
    }
    (ROOT / "inventory.json").write_text(json.dumps(inventory, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()

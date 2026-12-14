"""Assemble notices for the local reader build without the optional HEIC libraries."""

from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, "/review")
from full import ROOT, SITE, copy, digest, jar_notices, python_packages, require


def system_notices() -> None:
    rows = Path("/review/system.lock").read_text().splitlines()
    fmt = "\t".join("${" + key + "}" for key in ("Package", "Version", "source:Package", "source:Version"))
    installed = subprocess.check_output(["dpkg-query", "-W", "-f", fmt + "\n"], text=True)
    require(installed.splitlines() == [line.rsplit("\t", 1)[0] for line in rows], "System lock mismatch")
    for line in rows:
        name, _, _, _, checksum = line.split("\t")
        path = Path("/usr/share/doc") / name / "copyright"
        require(digest(path) == checksum, f"Changed notice for {name}")
        copy(path, f"system/{name}/copyright")
    shutil.copytree("/usr/share/common-licenses", ROOT / "common-licenses")
    shutil.copytree("/usr/lib/jvm/java-21-openjdk-amd64/legal", ROOT / "java/openjdk")
    copy(Path("/usr/share/doc/fonts-noto-core/copyright"), "fonts/Noto.txt")
    for lang in ("eng", "osd"):
        copy(Path(f"/usr/share/doc/tesseract-ocr-{lang}/copyright"), f"models/debian-{lang}.txt")


def main() -> None:
    require(find_spec("pillow_heif") is None, "Unexpected HEIC binding")
    system_notices()
    packages, native = python_packages()
    jar_notices()
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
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

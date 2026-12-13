"""Print the candidate Linux wheel lock from pip's JSON install report."""

import json
import sys
from pathlib import Path


def lock(report):
    env = report["environment"]
    if (env["sys_platform"], env["platform_machine"], env["python_version"]) != ("linux", "x86_64", "3.14"):
        raise ValueError("Run resolution in the pinned Linux x86-64 Python 3.14 image.")
    yield "# Linux x86-64 CPython 3.14 wheels. OpenCV, pillow-heif and zxing-cpp are built separately."
    for package in sorted(report["install"], key=lambda p: p["metadata"]["name"].lower()):
        info = package["download_info"]
        if not info["url"].endswith(".whl"):
            raise ValueError("The container accepts binary wheels only.")
        meta = package["metadata"]
        if meta["name"].lower().replace("_", "-") in {"pillow-heif", "opencv-python-headless", "zxing-cpp"}:
            continue
        if meta["name"].lower().replace("_", "-") == "pypandoc-binary":
            raise ValueError("Resolve pypandoc instead of pypandoc-binary for Debian Pandoc.")
        digest = info["archive_info"]["hashes"]["sha256"]
        yield f"{meta['name']}=={meta['version']} --hash=sha256:{digest}"


if __name__ == "__main__":
    print("\n".join(lock(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))))

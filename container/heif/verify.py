"""Reject bundled HEVC encoders and check dynamic library replacement."""

import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pillow_heif


LIBRARIES = ("libheif.so.1", "libde265.so.0")


def check(directory):
    versions = json.loads(Path(__file__).with_name("inputs.json").read_text())
    info = pillow_heif.libheif_info()
    if (pillow_heif.__version__ != versions["pillow_heif"]["version"]
            or info["libheif"] != versions["libheif"]["version"]
            or set(info["decoders"]) != {"libde265"}
            or not info["decoders"]["libde265"].endswith(versions["libde265"]["version"])
            or info["HEIF"] or info["encoders"].keys() - {"mask"}):
        raise SystemExit(f"Unexpected HEIF libraries or codecs: {info}")
    # Inspect the actual shared objects resolved by the Python extension.
    mapped = {line.split()[-1] for line in Path("/proc/self/maps").read_text().splitlines()}
    if any(str(directory / name) not in mapped for name in LIBRARIES):
        raise SystemExit(f"HEIF dynamic loader did not use {directory}")
    if any("libx265" in path or "pillow_heif.libs" in path for path in mapped):
        raise SystemExit("Unexpected private HEIF or x265 library")
    heif = ctypes.CDLL("libheif.so.1")
    hevc = 1  # heif_compression_HEVC
    if not heif.heif_have_decoder_for_format(hevc) or heif.heif_have_encoder_for_format(hevc):
        raise SystemExit("Expected HEVC decoding only")
    print("HEIC decoder verified", directory, info)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        check(Path(sys.argv[1]))
    else:
        lib = Path("/usr/local/lib")
        check(lib)
        with tempfile.TemporaryDirectory() as replacement:
            for name in LIBRARIES:
                shutil.copyfile(lib / name, Path(replacement) / name)
            subprocess.run([sys.executable, __file__, replacement], check=True,
                           env={**os.environ, "LD_LIBRARY_PATH": replacement})

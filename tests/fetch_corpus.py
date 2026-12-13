"""Fetch the requested public benchmark inputs or verify them locally with --check."""

import argparse
import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
SOURCES = json.loads((ROOT / "tests/corpus_sources.json").read_bytes())
CACHE = ROOT / ".runtime/corpus/files"
MAX_BYTES = 20 * 1024 * 1024


def verified(name, data):
    if hashlib.sha256(data).hexdigest() != SOURCES[name]["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {name}")
    return data


def read_input(name, fetch=False):
    info = SOURCES[name]
    if Path(name).name != name or "/" in name or "\\" in name or name in {"", ".", ".."}:
        raise ValueError(f"Invalid corpus name {name!r}")
    if "local" in info:
        path = (ROOT / info["local"]).resolve()
        if not path.is_relative_to(ROOT / "tests/fixtures"):
            raise ValueError(f"Invalid fixture path for {name}")
        return verified(name, path.read_bytes())

    path = CACHE / name
    if path.is_file():
        return verified(name, path.read_bytes())
    if not fetch:
        raise FileNotFoundError(f"Run python tests/fetch_corpus.py {name} to install this sample")

    if "derived_from" in info:
        from PIL import Image

        with Image.open(io.BytesIO(read_input(info["derived_from"], fetch=True))) as image:
            output = io.BytesIO()
            image.convert("L").save(output, format=path.suffix[1:])
            data = output.getvalue()
    else:
        if not info["url"].startswith("https://"):
            raise ValueError(f"Expected HTTPS for {name}")
        with urlopen(info["url"], timeout=60) as response:
            if not response.geturl().startswith("https://"):
                raise ValueError("Unexpected redirect away from HTTPS")
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f"Download exceeds 20 MiB for {name}")
    verified(name, data)
    CACHE.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as output:
        output.write(data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="file names from tests/corpus_sources.json (default all)")
    parser.add_argument("--check", action="store_true", help="verify without downloading any files")
    args = parser.parse_args()
    names = args.names or SOURCES
    for name in names:
        if name not in SOURCES:
            parser.error(f"Unknown corpus sample {name}")
    for name in names:
        read_input(name, fetch=not args.check)
        print(f"Verified {name}", flush=True)
    print(f"{len(names)} files verified")


if __name__ == "__main__":
    main()

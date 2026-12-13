"""Collect source archives by SHA-256. No archive is executed or unpacked."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import urlopen

BASE = Path(__file__).resolve().parent
LOCK = BASE / "sources.lock"


def entries(lock=LOCK):
    seen = set()
    for line in lock.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        digest, group, url = line.split()
        parsed = urlsplit(url)
        filename = parsed.path.split("/")[-1]
        if not (re.fullmatch("[a-f0-9]{64}", digest) and parsed.scheme == "https"
                and parsed.hostname and re.fullmatch(r"[\w+~.-]+/[\w+~.-]+", group)
                and re.fullmatch(r"[\w+~.-]+", filename)
                and all(not part.startswith(".") for part in [*group.split("/"), filename])):
            raise ValueError(f"Invalid source entry {line}")
        path = group + "/" + filename
        if path.casefold() in seen:
            raise ValueError(f"Duplicate destination {path}")
        seen.add(path.casefold())
        yield path, digest, url


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def collect(root, item, download):
    name, digest, url = item
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError(f"Unsafe destination for {name}")
    if not path.exists() and download:
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            try:
                with tempfile.TemporaryDirectory(dir=path.parent) as temp:
                    part = Path(temp) / "download"
                    with urlopen(url, timeout=120) as response, part.open("wb") as out:
                        if not response.geturl().startswith("https://"):
                            raise ValueError(f"Insecure redirect for {url}")
                        shutil.copyfileobj(response, out)
                    if sha256(part) != digest:
                        raise ValueError(f"Unexpected source checksum for {url}")
                    part.replace(path)
                return
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
    if not path.is_file() or sha256(path) != digest:
        raise ValueError(f"Missing or changed source {name}")


def verify(root, download=False):
    items = list(entries())
    errors = []
    with ThreadPoolExecutor(max_workers=6) as workers:
        jobs = [(item[0], workers.submit(collect, root, item, download)) for item in items]
        for name, job in jobs:
            if exc := job.exception():
                errors.append(f"{name} - {exc}")
    if errors:
        raise ValueError("\n".join(errors))
    expected = {name for name, _, _ in items}
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if not p.is_dir() or p.is_symlink()}
    if not expected or actual != expected:
        raise ValueError(f"Unexpected source inventory: {actual ^ expected}")
    verify_descriptors(root, items)
    print(f"Verified {len(items)} source files.")


def verify_descriptors(root, items):
    """Require each Debian descriptor's complete set of originals and patches."""
    locked = {name: digest for name, digest, _ in items}
    for path in locked:
        if not path.endswith(".dsc"):
            continue
        descriptor = (root / path).read_text(encoding="utf-8")
        members = re.findall(r"^ ([a-f0-9]{64}) (\d+) (\S+)$", descriptor, re.M)
        if not members:
            raise ValueError(f"No SHA-256 entries in {path}")
        for digest, size, name in members:
            member = path.rsplit("/", 1)[0] + "/" + name
            if locked.get(member) != digest or (root / member).stat().st_size != int(size):
                raise ValueError(f"Incomplete source set for {path}: {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--download", action="store_true", help="Retrieve missing archives by HTTPS")
    args = parser.parse_args()
    verify(args.directory, args.download)

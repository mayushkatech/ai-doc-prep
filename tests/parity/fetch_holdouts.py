"""Explicit local setup for the numbered benchmark. No downloads during scoring."""

import argparse
import json
import re
from hashlib import file_digest, sha256
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryFile
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / ".runtime/parity"
WORD_SEED = {
    "url": "https://raw.githubusercontent.com/apache/poi/REL_5_4_1/test-data/document/empty.doc",
    "sha256": "5f421a3970c70f12296073478380c0849a54c03fb2f4842392c7d3c5039bf1eb",
}


def annotations():
    result = {}
    for path in sorted(HERE.glob("heldout_*.json")):
        entries = json.loads(path.read_bytes())
        if entries.keys() & result.keys():
            raise ValueError(f"Duplicate case in {path.name}")
        result.update(entries)
    return result


def download(url, digest, path, limit):
    """Check the complete response before adding a new file to the local cache."""
    if not url.startswith("https://"):
        raise ValueError(f"Expected an HTTPS source for {path.name}")
    request = Request(url, headers={"User-Agent": "AIDocPrep qualification"})
    with TemporaryFile() as temp:
        with urlopen(request, timeout=120) as response:
            if not response.geturl().startswith("https://"):
                raise ValueError("Unexpected redirect away from HTTPS")
            while block := response.read(1024 * 1024):
                if temp.tell() + len(block) > limit:
                    raise ValueError(f"Download exceeds size limit for {path.name}")
                temp.write(block)
        temp.seek(0)
        if file_digest(temp, "sha256").hexdigest() != digest:
            raise ValueError(f"Unexpected SHA-256 for {path.name}")
        temp.seek(0)
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as stream:
            copyfileobj(temp, stream)


def read_input(key, meta, *, fetch=False):
    digest = meta["sha256"]
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError(f"Invalid SHA-256 for {key}")
    if key == "word-seed":
        path = BASE / "office-exports/empty.doc"
    elif "name" in meta:
        path = BASE / "heldout-inputs" / digest
    else:
        if not re.fullmatch("[A-Z]+-[0-9]+", key):
            raise ValueError(f"Invalid markup ID {key}")
        path = BASE / "markup-holdouts" / f"{key}.{key.split('-')[0].lower()}"
    if not path.exists():
        if not fetch:
            raise FileNotFoundError(f"Missing {key}. Run python tests/parity/fetch_holdouts.py --fetch")
        download(meta["url"], digest, path, 32 * 1024 * 1024)
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {key} at {path}")
    return data


def receipts(fetch):
    manifest = json.loads((HERE / "visual_holdout_manifest.json").read_bytes())
    expected = {r["receipt"]: r["image_sha256"] for r in manifest["cases"].values()}
    if len(expected) != 64 or not all(isinstance(i, int) for i in expected):
        raise ValueError("Expected 64 distinct receipt IDs")
    directory = BASE / "holdout-cord"
    archive = BASE / "holdout-cord-test.parquet"
    paths = {i: directory / f"receipt-{i}.img" for i in expected}
    if fetch and not archive.exists():
        download(manifest["source"], manifest["archive_sha256"], archive, 256 * 1024 * 1024)
    if archive.exists():
        with archive.open("rb") as source:
            if file_digest(source, "sha256").hexdigest() != manifest["archive_sha256"]:
                raise ValueError(f"Unexpected CORD SHA-256 at {archive}")
    missing = {i for i, path in paths.items() if not path.exists()}
    if missing and fetch:
        import pyarrow.parquet as pq
        directory.mkdir(exist_ok=True, parents=True)
        for batch in pq.ParquetFile(archive).iter_batches(batch_size=8):
            for row in batch.to_pylist():
                ident = json.loads(row["ground_truth"])["meta"]["image_id"]
                if ident in missing:
                    data = row["image"]["bytes"]
                    if sha256(data).hexdigest() != expected[ident]:
                        raise ValueError(f"Unexpected CORD receipt {ident}")
                    with paths[ident].open("xb") as stream:
                        stream.write(data)
                    missing.remove(ident)
            if not missing:
                break
    for ident, path in paths.items():
        if sha256(path.read_bytes()).hexdigest() != expected[ident]:
            raise ValueError(f"Unexpected CORD SHA-256 at {path}")
    print(f"Verified {len(paths)} local receipts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="check local copies offline")
    mode.add_argument("--fetch", action="store_true", help="retrieve missing inputs and verify their SHA-256")
    entries = {**annotations(), **json.loads((HERE / "markup_holdout_sources.json").read_bytes()),
               "word-seed": WORD_SEED}
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--case", action="append", help="one or more case IDs or word-seed")
    selection.add_argument("--receipts", action="store_true", help="only the CORD v2 receipt set")
    args = parser.parse_args()
    if args.receipts:
        return receipts(args.fetch)
    selected = args.case or entries
    if unknown := set(selected) - entries.keys():
        parser.error(f"Unknown IDs {sorted(unknown)}")
    for key in selected:
        read_input(key, entries[key], fetch=args.fetch)
    print(f"Verified {len(selected)} local inputs")


if __name__ == "__main__":
    main()

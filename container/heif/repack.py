"""Stage build sources without upstream test media. Keep the originals private."""

import argparse
import gzip
import json
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import tempfile

if __package__:
    from . import build
else:
    import build


BASE = Path(__file__).parent
GROUPS = {"libheif": "native/libheif", "libde265": "native/libde265",
          "pillow_heif": "python/pillow-heif"}
MEDIA = {".avif", ".gif", ".heic", ".heif", ".hif", ".jpeg", ".png", ".tif", ".tiff", ".webp"}


def filter_archive(original, output, package):
    removed = []
    with (tarfile.open(original) as source, output.open("xb") as raw,
          gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped,
          tarfile.open(fileobj=zipped, mode="w") as target):
        for member in source:
            path = PurePosixPath(member.name)
            if (not path.is_relative_to(package) or ".." in path.parts
                    or not (member.isfile() or member.isdir())):
                raise ValueError(f"Unexpected source entry {path}")
            if member.isdir():
                target.addfile(member)
                continue
            relative = path.relative_to(package)
            if path.suffix.lower() in MEDIA or relative.is_relative_to("fuzzing/data/corpus"):
                removed.append(member.name)
                continue
            with source.extractfile(member) as data:
                if b"\0" in data.read():
                    raise ValueError(f"Unreviewed binary in build sources: {path}")
                data.seek(0)
                target.addfile(member, data)
    return removed


def repack(private, destination):
    if destination.exists() or destination.resolve().is_relative_to(private.resolve()):
        raise ValueError("Choose a new staging directory outside the private source tree")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        tree = Path(tmp) / "stage"
        recipe, archives = tree / "build", tree / "sources"
        recipe.mkdir(parents=True)
        archives.mkdir()
        pins = dict(build.INPUTS)
        changes = {}
        for name, group in GROUPS.items():
            package = build.source(name).name
            filename = package + ".tar.gz"
            original = private / group / filename
            if not original.exists():
                original = private / filename
            if build.digest(original) != pins[name]["sha256"]:
                raise ValueError(f"Unverified original {filename}")
            filtered = archives / filename
            omissions = filter_archive(original, filtered, package)
            digest = build.digest(filtered)
            changes[name] = {"upstream": pins[name], "repacked_sha256": digest,
                             "omitted_media": omissions}
            pins[name] = {"version": pins[name]["version"], "sha256": digest,
                          "url": f"file:///sources/{filename}"}
        for entry in build.RECIPE:
            if entry != "inputs.json":
                shutil.copyfile(BASE / entry, recipe / entry)
        # The offline compile consumes the repacked pins. Retain upstream pins
        # separately so the omissions can be reproduced from pristine archives.
        (tree / "upstream-recipe").mkdir()
        for entry in (*build.RECIPE, "repack.py"):
            shutil.copyfile(BASE / entry, tree / "upstream-recipe" / entry)
        (recipe / "inputs.json").write_text(json.dumps(pins, indent=2) + "\n", newline="\n")
        (tree / "CHANGES.json").write_text(json.dumps(changes, indent=2) + "\n", newline="\n")
        tree.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    repack(args.private, args.destination)

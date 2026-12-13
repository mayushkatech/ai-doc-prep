"""Rebuild private HEIF and GEOS inputs and exercise Debian source extraction offline."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


# The next four functions execute in disposable Linux containers.
def extract_package(name):
    descriptor = Path("/sources") / name
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "src"
        subprocess.run(["dpkg-source", "-x", descriptor, source], check=True, stdout=sys.stderr)
        require((source / "debian/rules").is_file(), f"No debian/rules for {name}")
        first = (source / "debian/changelog").read_text(errors="replace").splitlines()[0]
        content = descriptor.read_text()
        package = re.search(r"^Source: (.+)$", content, re.M)[1]
        version = re.search(r"^Version: (.+)$", content, re.M)[1]
        require(first.startswith(f"{package} ({version})"), f"Version mismatch for {name}: {first}")
        applied = source / ".pc/applied-patches"
        return {"descriptor": name, "sha256": sha256(descriptor), "version": version,
                "quilt_patches": len(applied.read_text().splitlines()) if applied.is_file() else 0}


def extract():
    with ThreadPoolExecutor(max_workers=3) as pool:
        print(json.dumps(list(pool.map(extract_package, json.load(sys.stdin)))))


def geos():
    archive, = Path("/geos").glob("geos-*.tar.bz2")
    with tarfile.open(archive) as package:
        package.extractall(filter="data")
    subprocess.run(["cmake", "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_TESTING=OFF",
                    "-S", archive.name.removesuffix(".tar.bz2"), "-B", "build"],
                   stdout=sys.stderr, check=True)
    subprocess.run(["cmake", "--build", "build", "--target", "geos_c", "-j6"],
                   stdout=sys.stderr, check=True)
    for pattern in ("libgeos.so.*", "libgeos_c.so.*"):
        library, = [p for p in Path("build").rglob(pattern) if not p.is_symlink()]
        shutil.copyfile(library, Path("/replacement") / library.name)


def replacement():
    import sysconfig

    site = Path(sysconfig.get_path("platlib"))
    test = Path("/tmp/test")
    shutil.copytree(site / "shapely", test / "shapely")
    (test / "shapely.libs").mkdir()
    installed, = (site / "shapely.libs").glob("libgeos_c-*.so.*")
    rebuilt = sorted(Path("/replacement").glob("libgeos*.so.*"))
    api, = [lib for lib in rebuilt if lib.name.startswith("libgeos_c.")]
    (test / "shapely.libs" / installed.name).symlink_to(api)
    sys.path.insert(0, str(test))
    import shapely

    mapped = {Path(line.split()[-1]).resolve() for line in Path("/proc/self/maps").read_text().splitlines()
              if "/libgeos" in line}
    require(len(rebuilt) == 2 and set(rebuilt) == mapped, f"Unexpected GEOS libraries {mapped}")
    require(shapely.box(0, 0, 3, 4).area == 12, "GEOS operation failed")
    print(json.dumps({"replacement_verified": True, "version": shapely.geos_version_string,
                      "replacement_sha256": {lib.name: sha256(lib) for lib in rebuilt}}))


def run(image, command, mounts=(), options=(), data=b"", log=None):
    args = ["docker", "run", "--rm", "-i", "--network", "none", "--pull", "never",
            "--workdir", "/", "--entrypoint", command[0], *options]
    for source, target in [(Path(__file__), "/check.py:ro"), *mounts]:
        args.extend(["-v", f"{source.resolve(strict=True)}:{target}"])
    return subprocess.run([*args, image, *command[1:]], input=data, stdout=subprocess.PIPE,
                          stderr=log, check=True).stdout


def verify_packages(review, extractor, output):
    from container import sources

    root = review / "sources"
    items = [item for item in sources.entries()
             if item[0].startswith(("debian/", "pandoc/", "build/pandoc/"))]
    for item in items:
        sources.collect(root, item, download=False)
    sources.verify_descriptors(root, items)
    names = {name: digest for name, digest, _ in items if name.endswith(".dsc")}
    with (output / "dpkg-source.log").open("wb") as log:
        results = json.loads(run(extractor, ["python", "-B", "-c", "import check; check.extract()"],
                                 [(root, "/sources:ro")], ["--user", "10001:10001"],
                                 json.dumps(sorted(names)).encode(), log))
    require(len(results) == len(names) and
            {row["descriptor"]: row["sha256"] for row in results} == names, "Descriptor mismatch")
    counts = {key: sum(name.startswith(key + "/") for name in names) for key in ("debian", "pandoc")}
    require(all(counts.values()), "Missing Debian or Pandoc source sets")
    return {"extracted": counts, "descriptors": results}


def verify_geos(review, builder, candidate, output):
    from container import sources

    root = review / "sources"
    for item in sources.entries():
        if item[0].startswith(("native/geos/", "native/shapely-build/")):
            sources.collect(root, item, download=False)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        target = Path(tmp)
        with (output / "geos.log").open("wb") as log:
            run(builder, ["python", "-B", "-c", "import check; check.geos()"],
                [(root / "native/geos", "/geos:ro"), (target, "/replacement:rw")], log=log)
        result = run(candidate, ["python", "-B", "-c", "import check; check.replacement()"],
                     [(target, "/replacement:ro")],
                     ["--read-only", "--tmpfs", "/tmp:exec,mode=1777", "-e", "LD_LIBRARY_PATH=/replacement"])
        return {"geos": json.loads(result)}


def compare_heif(reference, rebuilt):
    expected = {}
    for line in reference.decode().splitlines():
        digest, name = line.split()
        require(re.fullmatch("[a-f0-9]{64}", digest) and name not in expected, "Bad artifact hash")
        expected[name] = digest
    require(len(expected) == 3 and {"libde265.so.0", "libheif.so.1"} <= expected.keys()
            and any(re.fullmatch(r"pillow_heif-[\w.-]+\.whl", name) for name in expected),
            "Missing HEIF artifact")
    require(reference == rebuilt, "HEIF artifacts differ from the candidate")
    return expected


def verify_heif(review, builder, policy, wheels, output):
    from container.heif import build
    from tools.source_bundle import heif_inputs

    archived = review / "heif-filtered"
    expected = run(policy["image_id"], ["cat", "/usr/share/doc/aidocprep-heif/SHA256SUMS"])
    require(expected == (archived / "SHA256SUMS").read_bytes(), "Wrong HEIF reference")
    inventory = run(builder, ["dpkg-query", "-W"])
    require(inventory == (archived / "toolchain.tsv").read_bytes(), "HEIF toolchain mismatch")
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        heif_inputs(review, Path(tmp), policy)
        stage = Path(tmp) / "heif-filtered"
        tools = Path(tmp) / "tools"
        tools.mkdir()
        for item in build.INPUTS.values():
            name = item["url"].rsplit("/", 1)[1]
            if name.endswith(".whl"):
                require(sha256(wheels / name) == item["sha256"], f"Changed tool {name}")
                shutil.copyfile(wheels / name, tools / name)
        with (output / "heif.log").open("wb") as log:
            rebuilt = run(builder, ["sh", "-ec", """
                cp -r /stage/sources /sources
                cd /build
                cp /stage/build/* .
                python build.py compile >&2
                cat /sources/SHA256SUMS
            """], [(stage, "/stage:ro"), (tools, "/tools:ro")], log=log)
    return {"heif": {"reproduced_sha256": compare_heif(expected, rebuilt)}}


def preflight(review):
    from container import sources
    from tools.license_check import read_json
    from tools.source_bundle import POLICY, PRIVATE, check_file

    policy = read_json(POLICY)
    check_file(review / "image.json", policy["evidence"]["image.json"])
    image = read_json(review / "image.json")
    require(image["image_id"] == policy["image_id"] and image["status"] == PRIVATE,
            "Expected the reviewed private image")
    inputs = sources.LOCK.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(inputs).hexdigest() == policy["source_lock_sha256"], "Source lock changed")
    return policy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("review", "wheels", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--builder", required=True)
    parser.add_argument("--extractor", required=True)
    args = parser.parse_args()
    output = args.output
    require(not output.resolve().is_relative_to(args.review.resolve()), "Keep logs outside the review tree")
    output.mkdir(parents=True, exist_ok=True)
    report = output / "rebuild.json"
    report.write_text('{"passed": false}\n', encoding="utf-8")
    policy = preflight(args.review)
    image = policy["image_id"]
    builder, extractor = [subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", name], text=True).strip()
        for name in (args.builder, args.extractor)]
    result = {"image_id": image, "builder": builder, "extractor": extractor, "passed": True}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(verify_packages, args.review, extractor, output),
                pool.submit(verify_geos, args.review, builder, image, output),
                pool.submit(verify_heif, args.review, builder, policy, args.wheels, output)]
        for task in jobs:
            result.update(task.result())
    report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Rebuild and source extraction checks passed. See {report}")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    main()

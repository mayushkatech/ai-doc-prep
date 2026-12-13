"""Stage or verify a private source candidate for the reviewed full Linux image."""

import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import sys
import tarfile
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from container import review, sources
from container.heif import repack
from container.tika import build as tika
from tools.license_check import read_json, require


POLICY = Path(__file__).with_name("source-policy.json")
MANIFEST = "source-manifest.json"
LIMIT = 1024 ** 3
PRIVATE = "private review only"


def canonical(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def regular(path):
    require(not path.is_symlink() and not path.is_junction(), f"Unexpected link {path.name}")


def check_file(path, digest):
    regular(path)
    require(path.is_file() and sources.sha256(path) == digest, f"Missing or changed {path.name}")


def tree(root):
    """Walk exact private input sets, rejecting links before descending."""
    regular(root)
    files = {}
    for path in root.iterdir():
        regular(path)
        if path.is_dir():
            subtree = tree(path)
            require(subtree, f"Unexpected empty directory {path.name}")
            for name, item in subtree.items():
                files[f"{path.name}/{name}"] = item
        else:
            require(path.is_file(), f"Unexpected file type {path.name}")
            files[path.name] = path
    return files


def checked_tree(root, expected):
    actual = tree(root)
    delta = actual.keys() ^ expected.keys()
    require(not delta, f"Unexpected {root.name} inventory: {sorted(delta)[:5]}")
    for name, digest in expected.items():
        check_file(actual[name], digest)


def decisions(policy, items):
    """Apply exact-group overrides to the three scoped defaults on this pinned lock."""
    rules = {}
    for action in ("include", "exclude", "filter"):
        for group, reason in policy[action].items():
            require(group not in rules and reason.strip(), f"Ambiguous or empty policy for {group}")
            rules[group] = action, reason
    require(set(policy["filter"]) == set(repack.GROUPS.values()), "Unexpected HEIF filtering scope")
    require("native/onnxruntime" in policy["exclude"], "Keep the ONNX archive private")
    used = set()
    audit = []
    for name, digest, url in items:
        category, package, filename = name.split("/")
        group = f"{category}/{package}"
        rule = group if group in rules else f"{category}/*"
        require(rule in rules, f"Missing policy for {group}")
        used.add(rule)
        action, reason = rules[rule]
        record = dict(name=f"sources/{name}", sha256=digest, url=url, action=action, reason=reason)
        if action == "filter":
            record["replacement"] = f"heif-filtered/sources/{filename}"
        audit.append(record)
    require(used == rules.keys(), f"Stale policy rules: {rules.keys() - used}")
    return audit


def java_inputs(root):
    """Account for all Maven source classifiers, including the known gap."""
    expected, audit = {}, []
    for item in tika.COMPONENTS:
        name, url, digest = tika.artifact(item, source=True)
        record = dict(coordinate=item["coordinate"], license=item["license"],
                      binary_sha256=item["sha256"], action="exclude")
        if digest:
            require(name not in expected, f"Duplicate Java source {name}")
            expected[name] = digest
            record.update(name=f"java/{name}", sha256=digest, url=url,
                          reason="Keep the Office build recipe and notices. Hold Maven source JARs separately.")
        else:
            require(item["coordinate"] == "com.adobe.xmp:xmpcore:6.1.11", "Review missing Maven source")
            record.update(action="unavailable", reason="XMPCore lacks a Maven source classifier. Retain BSD notice.")
        audit.append(record)
    checked_tree(root, expected)
    return audit


def heif_inputs(root, tmp, policy):
    """Reproduce the reviewed omissions and require the complete matching build record."""
    original = tree(root / "heif-filtered")
    hashes = {name: sources.sha256(path) for name, path in original.items()}
    digest = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    require(digest == policy["heif_tree_sha256"], "Changed filtered HEIF evidence")
    filtered = tmp / "heif-filtered"
    repack.repack(root / "sources", filtered)
    extras = {"Dockerfile", "SHA256SUMS", "toolchain.tsv"}
    checked_tree(filtered, {name: value for name, value in hashes.items() if name not in extras})
    check_file(root / "licenses/native/heif/SHA256SUMS", hashes["SHA256SUMS"])
    return {f"heif-filtered/{name}": (path if name in extras else filtered / name, hashes[name])
            for name, path in original.items()}


def collect(root, tmp, policy):
    """Bind a proposed selection to the original binaries, build inputs and notices."""
    review.check()
    require(policy["version"] == review.VERSION, "Unexpected application version")
    inputs = sources.LOCK.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(inputs).hexdigest() == policy["source_lock_sha256"], "Review changed source lock")
    for name, digest in policy["evidence"].items():
        check_file(root / name, digest)
    image = read_json(root / "image.json")
    require(image["image_id"] == policy["image_id"] and image["status"] == PRIVATE, "Wrong image")
    inventory = read_json(root / "inventory.json")
    require(review.bill(inventory) == read_json(root / "full.cdx.json") == read_json(review.BOM),
            "Build inputs or inventory differ from reviewed SBOM")
    with ZipFile(root / "aidocprep-build-inputs.zip") as build:
        require(build.comment.decode() == policy["commit"], "Wrong application build commit")
    notices = {**inventory["notices"], "inventory.json": policy["evidence"]["inventory.json"]}
    checked_tree(root / "licenses", notices)
    payload = {f"licenses/{name}": (root / "licenses" / name, digest) for name, digest in notices.items()}
    for name in ("aidocprep-build-inputs.zip", "base-build.txt", "full.cdx.json"):
        payload[name] = root / name, policy["evidence"][name]

    items = list(sources.entries())
    audit = decisions(policy, items)
    expected = {name: digest for name, digest, _ in items}
    checked_tree(root / "sources", expected)
    sources.verify_descriptors(root / "sources", items)
    payload.update(heif_inputs(root, tmp, policy))
    for item in audit:
        if item["action"] == "include":
            payload[item["name"]] = root / item["name"], item["sha256"]
        if item["action"] == "filter":
            item["replacement_sha256"] = payload[item["replacement"]][1]
    audit.extend(java_inputs(root / "java"))
    guide = tmp / "SOURCE_POLICY.md"
    guide.write_bytes(POLICY.with_name(guide.name).read_bytes().replace(b"\r\n", b"\n"))
    payload[guide.name] = guide, sources.sha256(guide)
    return payload, audit


def parts(payload, limit):
    """Use one USTAR header per file and reserve room for end markers and record padding."""
    capacity = limit // tarfile.RECORDSIZE * tarfile.RECORDSIZE - 1024
    group, used = [], 0
    for name, (path, digest) in sorted(payload.items()):
        require(not {"", "..", "."}.intersection(name.split("/")) and "\\" not in name and ":" not in name,
                f"Unsafe archive member {name}")
        size = path.stat().st_size
        length = 512 + (size + 511) // 512 * 512
        require(length <= capacity, f"Single input exceeds part limit: {name}")
        if used + length > capacity:
            yield group
            group, used = [], 0
        group.append((name, path, digest, size))
        used += length
    if group:
        yield group


class TarDigest:
    """Verification regenerates the precise archive stream without creating a second copy."""

    def __init__(self, output):
        self.output = output
        self.digest = hashlib.sha256()
        self.size = 0

    def write(self, data):
        if self.output:
            self.output.write(data)
        self.digest.update(data)
        self.size += len(data)
        return len(data)


class MemberDigest:
    """Check the bytes consumed by tar even if a source changed after the initial checks."""

    def __init__(self, data):
        self.data = data
        self.digest = hashlib.sha256()

    def read(self, size):
        block = self.data.read(size)
        self.digest.update(block)
        return block


def archives(payload, policy, destination=None, limit=LIMIT):
    files, artifacts = [], []
    for number, entries in enumerate(parts(payload, limit), 1):
        name = f"aidocprep-{policy['version']}-sources-{number:02}.tar"
        with (destination / name).open("xb") if destination else nullcontext() as output:
            stream = TarDigest(output)
            with tarfile.open(fileobj=stream, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
                for member, path, digest, size in entries:
                    header = tarfile.TarInfo(member)
                    header.size = size
                    with path.open("rb") as data:
                        source = MemberDigest(data)
                        archive.addfile(header, source)
                        require(source.digest.hexdigest() == digest, f"Changed source {member}")
                    files.append(dict(name=member, sha256=digest, size=size, part=name))
        require(stream.size <= limit and stream.size < 2 ** 31, f"Oversized part {name}")
        artifacts.append(dict(name=name, size=stream.size, sha256=stream.digest.hexdigest()))
    require(artifacts, "Empty source candidate")
    return files, artifacts


def run(action, root, output):
    require(action in ("stage", "verify"), "Expected stage or verify")
    regular(root)
    regular(output)
    require(not output.resolve().is_relative_to(root.resolve()), "Choose a location outside private review inputs")
    if action == "stage":
        require(not output.exists(), "Choose a new output directory")
        output.parent.mkdir(parents=True, exist_ok=True)
    else:
        require(output.is_dir(), "Missing source candidate")
    policy = read_json(POLICY)
    with tempfile.TemporaryDirectory(dir=output.parent if action == "stage" else None) as temp:
        tmp = Path(temp)
        payload, audit = collect(root, tmp, policy)
        stage = None
        if action == "stage":
            stage = tmp / "candidate"
            stage.mkdir()
        files, artifacts = archives(payload, policy, stage)
        manifest = dict(distribution=PRIVATE, version=policy["version"], image_id=policy["image_id"],
                        commit=policy["commit"], policy_sha256=hashlib.sha256(canonical(policy)).hexdigest(),
                        files=files, inputs=audit, parts=artifacts)
        data = canonical(manifest)
        if stage:
            (stage / MANIFEST).write_bytes(data)
        expected = {part["name"]: part["sha256"] for part in artifacts}
        expected[MANIFEST] = hashlib.sha256(data).hexdigest()
        checked_tree(stage or output, expected)
        if stage:
            stage.rename(output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage", "verify"])
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = run(args.action, args.review, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Checked private candidate for {result['image_id']}. "
          f"Files {len(result['files'])}, archives {len(result['parts'])}.")

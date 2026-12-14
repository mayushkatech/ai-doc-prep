"""Offline distribution checks. See CONTRIBUTING.md for the review process."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
TEXT = {".css", ".html", ".in", ".java", ".js", ".json", ".jsonl", ".lock", ".md",
        ".mts", ".py", ".toml", ".txt", ".yml"}
SPECIAL = {".dockerignore", ".gitattributes", ".gitignore", "Dockerfile", "container/readers/Dockerfile", "LICENSE",
           "tests/audits/SHA256SUMS"}
PIN = re.compile(r"([A-Za-z0-9_.-]+)==([0-9][A-Za-z0-9_.+-]*)")
SHA = re.compile(r"[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path):
    def unique(items):
        result = {}
        for key, value in items:
            require(key not in result, f"Duplicate key {key}")
            result[key] = value
        return result
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def normalized(pin):
    match = PIN.fullmatch(pin)
    require(match, f"Expected an exact dependency pin, got {pin!r}")
    return re.sub("[-_.]+", "-", match[1]).lower() + "==" + match[2]


def inventory(project, groups):
    require(project["license"] == "MIT" and not project["dependencies"],
            "Review any new SDK license or required runtime dependency")
    require(project["license-files"] == ["LICENSE", "THIRD_PARTY_NOTICES.md"],
            "The SDK must include both notices")
    declared = {}
    for license_name, pins in groups.items():
        require(license_name.strip() and license_name.lower() not in {"unknown", "noassertion"},
                "Missing package license declaration")
        for pin in pins:
            key = normalized(pin)
            require(key not in declared, f"Duplicate license entry for {pin}")
            declared[key] = license_name
    profiles = {}
    hashes = {}
    for profile, filename in [("local", "container/requirements.lock"),
                              ("test", "requirements-test.txt"),
                              ("reference", "tests/parity/reference.lock"),
                              ("full", "requirements.txt")]:
        items = set()
        for line in (ROOT / filename).read_text(encoding="utf8").splitlines():
            if not line or line.startswith("#") or (profile == "test" and line == "-r requirements.txt"):
                continue
            if profile == "local":
                line, _, digest = line.partition(" --hash=sha256:")
                require(SHA.fullmatch(digest), f"Missing wheel SHA-256 for {line}")
                hashes[normalized(line)] = digest
            if profile == "test":
                line = line.removesuffix('; sys_platform == "win32"')
            key = normalized(line)
            require(key not in items, f"Duplicate pin {line} in {filename}")
            items.add(key)
        profiles[profile] = items
    replaced = {"pypandoc-binary==1.17", "pillow-heif==1.9.0", "zxing-cpp==3.2.0.post1"}
    require(profiles["full"] - profiles["local"] == replaced
            and "pypandoc==1.17" in profiles["local"]
            and not any(key.startswith(("opencv-", "pillow-heif==", "pypandoc-binary==", "zxing-cpp=="))
                        for key in profiles["local"]), "Review full image build substitutions")
    profiles["source-build"] = {"opencv-python-headless==5.1.0.95", "pillow-heif==1.9.0",
                                "zxing-cpp==3.2.0.post1"}
    extras = project["optional-dependencies"]
    require(set(extras) == {"chunks", "full", "pdf"}, "Review new SDK extras")
    require({normalized(pin) for pin in extras["full"]} == profiles["full"], "Full extra mismatch")
    for name in ("chunks", "pdf"):
        profiles[name] = {normalized(pin) for pin in extras[name]}
    pdf = (ROOT / "requirements-pdf.txt").read_text(encoding="utf8").splitlines()
    require(pdf[0] == "-c requirements.txt" and set(pdf[1:]) ==
            {key.split("==")[0] for key in profiles["pdf"]} and profiles["pdf"] <= profiles["full"],
            "PDF constraints differ from the SDK")
    delta = set(declared) ^ set.union(*profiles.values())
    require(not delta, f"Review changed license entries for {sorted(delta)}")
    return declared, profiles, hashes


def asset_check(name, payload, approved):
    if name in approved:
        entry = approved[name]
        expected = entry["sha256"]
        if entry.get("text"):
            payload = payload.replace(b"\r\n", b"\n")
        require(hashlib.sha256(payload).hexdigest() == expected, f"Asset changed, review {name}")
        return
    require(not name.startswith("tests/audits/"), f"Unreviewed audit file at {name}")
    require(name in SPECIAL or Path(name).suffix in TEXT, f"Unreviewed file type at {name}")
    require(b"\0" not in payload, f"Unreviewed binary at {name}")
    payload.decode("utf8")
    require(not re.search(rb"(?:UEsDB|JVBERi0|iVBORw0KGgo|0M8R4KGxGu)[A-Za-z0-9+/]{100,}", payload),
            f"Review embedded file in {name}")
    require(not name.startswith(("tests/fixtures/", "web/samples/")) or name.endswith((".md", ".py")),
            f"Unreviewed fixture at {name}")


def check_files():
    registry = read_json(TOOLS / "reviewed-assets.json")
    ledger = "tests/audits/SHA256SUMS"
    require(ledger in registry, "Missing review of the historical ledger checksums")
    for line in (ROOT / ledger).read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ")
        require(name not in registry and re.fullmatch(r"tests/audits/[^/]+/files\.jsonl", name)
                and SHA.fullmatch(digest), f"Unexpected audit entry {name}")
        registry[name] = {"sha256": digest, "text": True}
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")[:-1]
    for name in names:
        path = ROOT / name
        require(not path.is_symlink() and path.is_file(), f"Unexpected file type or missing path {name}")
        require(not name.startswith((".runtime/", ".scratch/", "output/", ".venv/")),
                f"Local-only path in checkout {name}")
        asset_check(name, path.read_bytes(), registry)
    missing = set(registry) - set(names)
    require(not missing, f"Review missing inventory files {sorted(missing)}")
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf8")
    for text in ("2022 OpenAI, Shantanu Jain", "Permission is hereby granted", "tiktoken",
                 "Apache Tika", "CC BY 4.0", "CORD v2", "RapidAI", "Junrar"):
        require(text in notices, f"Missing notice for {text}")
    for name in names:
        if (name.startswith("tests/parity/heldout_") and name.endswith(".json")) or name in {
            "tests/corpus_sources.json", "tests/parity/markup_holdout_sources.json",
            "tests/parity/visual_holdout_manifest.json", "tests/parity/wp6_sources.json",
        }:
            require(name in registry, f"Review new benchmark metadata in {name}")
    return len(names)


def license_entry(label):
    return [{"license": {"name": label}}]


def document(name, version, kind, components):
    return {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {"component": {
            "type": kind, "name": name, "version": version,
            "licenses": [{"license": {"id": "MIT"}}],
        }},
        "components": components,
    }


def bills(project, packages, profiles, hashes, lean):
    version = project["version"]
    pattern = {
        "type": "library", "name": "tiktoken segmentation patterns",
        "version": "0.14.0", "licenses": [{"license": {"id": "MIT"}}],
        "copyright": "Copyright (c) 2022 OpenAI, Shantanu Jain",
        "externalReferences": [{"type": "vcs", "url":
            "https://github.com/openai/tiktoken/tree/0.14.0/tiktoken_ext"}],
    }
    sdk = document("aidocprep", version, "library", [pattern])
    external = []
    for pin, label in sorted(packages.items()):
        name, release = pin.split("==")
        component = {
            "type": "library", "name": name, "version": release,
            "purl": f"pkg:pypi/{name}@{release}", "scope": "excluded",
            "licenses": license_entry(label),
            "properties": [{"name": "aidocprep:profiles", "value":
                            ",".join(key for key, items in profiles.items() if pin in items)}],
        }
        if pin in hashes:
            component["properties"].append({"name": "aidocprep:linux-wheel-sha256", "value": hashes[pin]})
        external.append(component)
    runtime = [pattern]
    required = {"CPython", "musl", "zlib", "Expat", "HACL*", "defusedxml"}
    require({item["name"] for item in lean["components"]} == required
            and len(lean["components"]) == len(required), "Review changes to the lightweight image")
    for item in lean["components"]:
        require(SHA.fullmatch(item["sha256"]) and SHA.fullmatch(item["notice_sha256"]),
                f"Invalid component or notice hash for {item['name']}")
        require(item["license"] in {"PSF-2.0", "MIT", "Zlib", "BSD-2-Clause", "BSD-3-Clause"},
                f"Review lean image component {item['name']} and its notices")
        runtime.append({
            "type": "library", "name": item["name"], "version": item["version"],
            "licenses": [{"license": {"id": item["license"]}}],
            "externalReferences": [{"type": "distribution", "url": item["source"]}],
            "properties": [{"name": "aidocprep:" + key, "value": item[key]}
                           for key in ("artifact", "sha256", "notice", "notice_sha256")],
        })
    return {
        "sdk": sdk,
        "lean": document("aidocprep-lean", version, "container", runtime),
        "external": document("aidocprep-separate-installs", version, "application", external),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Regenerate SBOMs after review")
    args = parser.parse_args()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"]
    packages, profiles, hashes = inventory(project, read_json(TOOLS / "external-licenses.json"))
    lean = read_json(ROOT / "container/lean.json")
    for key, bill in bills(project, packages, profiles, hashes, lean).items():
        path = ROOT / "sbom" / (key + ".cdx.json")
        content = json.dumps(bill, indent=2, ensure_ascii=False) + "\n"
        if args.write:
            path.parent.mkdir(exist_ok=True)
            path.write_text(content, encoding="utf8", newline="\n")
        else:
            require(path.read_text(encoding="utf8") == content, f"Stale inventory {path.name}")
    if not args.write:
        print(f"Checked {check_files()} tracked files, {len(packages)} package pins and three SBOMs.")


if __name__ == "__main__":
    main()

"""Compare pinned Python dependencies with PyPI metadata without installing anything."""

import json
from pathlib import Path
import re
import tomllib
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
PIN = re.compile(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.!+-]+)")


def pins():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"]
    items = list(project["dependencies"])
    for extra in project["optional-dependencies"].values():
        items.extend(extra)
    for path in ROOT.glob("requirements*.txt"):
        items.extend(path.read_text(encoding="utf8").splitlines())
    found = {match.groups() for item in items if (match := PIN.match(item))}
    return sorted(found, key=lambda pair: pair[0].lower())


def main():
    packages = pins()
    failures = []
    print("## Python dependency review\n")
    print(f"Compared {len(packages)} SDK and test pins. Review differences before updating locks and notices.\n")
    print("| Package | Pinned | PyPI latest |\n| --- | --- | --- |")
    for name, version in packages:
        try:
            with urlopen(f"https://pypi.org/pypi/{name}/json", timeout=10) as response:
                current = json.load(response)["info"]["version"]
            if not re.fullmatch(r"[A-Za-z0-9_.!+-]+", current):
                raise ValueError("Unexpected version")
        except (URLError, TimeoutError, KeyError, ValueError):
            failures.append(name)
            current = "Lookup failed"
        if current != version:
            print(f"| [{name}](https://pypi.org/project/{name}/) | {version} | {current} |")
    if failures:
        raise SystemExit("Could not verify " + ", ".join(failures))


if __name__ == "__main__":
    main()

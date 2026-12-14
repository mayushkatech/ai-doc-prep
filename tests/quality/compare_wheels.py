"""Compare sealed case outcomes from two verified SDK wheels in isolated workers."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent


def checked_wheel(path, expected_version):
    path = path.resolve()
    if path.name != f"aidocprep-{expected_version}-py3-none-any.whl":
        raise ValueError(f"expected the SDK {expected_version} wheel")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    entries = path.with_name("SHA256SUMS").read_text(encoding="utf-8").splitlines()
    if [s for s in entries if s.endswith("  " + path.name)] != [f"{digest}  {path.name}"]:
        raise ValueError(f"incorrect or missing SDK {expected_version} checksum")
    return path, digest


def worker(target, expected_version):
    sys.path[:0] = [target, str(HERE.parent)]
    import aidocprep
    import converter
    import setup_ocr
    from quality.score import main

    if version("aidocprep") != expected_version or any(
        not Path(mod.__file__).resolve().is_relative_to(target)
        for mod in (aidocprep, converter, setup_ocr)
    ):
        raise SystemExit("wrong SDK installation")
    return main(["--set", "holdout"])


def run(path, expected_version):
    wheel, digest = checked_wheel(path, expected_version)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        target = root / "sdk"
        # Keep the shared reader dependencies and models constant between runs.
        subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated", "install",
                        "--no-index", "--no-deps", "--no-compile", "--target", target, wheel],
                       check=True, cwd=root, capture_output=True)
        if hashlib.sha256(wheel.read_bytes()).hexdigest() != digest:
            raise ValueError("SDK wheel changed during installation")
        process = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                                  "--worker", target, expected_version], cwd=root, capture_output=True)
    if process.returncode not in (0, 1) or not process.stdout:
        raise ValueError("scoring failed, check the sealed labels, runtime and reader dependencies")
    report = json.loads(process.stdout)
    report["sdk"] = {"version": expected_version, "sha256": digest}
    return report


def regressed(before, after):
    if before["outcome"] == "pass":
        return after["outcome"] != "pass"
    if before["outcome"] != "partial" or after["outcome"] == "pass":
        return False
    if after["outcome"] != "partial":
        return True
    return (bool(set(after["mismatches"]) - set(before["mismatches"]))
            or after["dropped_words"] > before["dropped_words"]
            or any(after["matched"].get(key, [0])[0] < hits
                   for key, (hits, _) in before["matched"].items()))


def compare(baseline, candidate):
    for field in ("manifest_sha256", "runtime"):
        if baseline[field] != candidate[field]:
            raise ValueError(f"different {field} between runs")
    old, new = baseline["cases"], candidate["cases"]
    if not old or old.keys() != new.keys() or any(old[k]["critical"] != new[k]["critical"] for k in old):
        raise ValueError("different or missing cases")
    if baseline["sdk"]["sha256"] == candidate["sdk"]["sha256"]:
        raise ValueError("expected distinct SDK builds")
    flags = {
        "incomplete": [k for k in new if any(r[k]["outcome"] in ("skipped", "unrun") for r in (old, new))],
        "regressions": [k for k in new if regressed(old[k], new[k])],
        "critical_misses": [k for k in new if new[k]["critical"] and new[k]["outcome"] != "pass"],
        "unexpected_failures": [k for k in new if new[k]["outcome"] == "failure"],
        "review_required": [k for k in new if new[k]["outcome"] == "partial"],
    }
    return {"baseline": baseline, "candidate": candidate, **flags}, int(any(flags.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    with (HERE.parents[1] / "pyproject.toml").open("rb") as project:
        current = tomllib.load(project)["project"]["version"]
    for key, default in (("baseline", "1.0.1"), ("candidate", current)):
        parser.add_argument("--" + key, type=Path, required=True, help="wheel beside SHA256SUMS")
        parser.add_argument("--" + key + "-version", default=default)
    args = parser.parse_args()
    # Workers change directory. Resolve all relative user paths before starting them.
    if not os.environ.get("AIDOCPREP_HOLDOUT") or not os.environ.get("AIDOCPREP_HOLDOUT_SHA256"):
        parser.error("supply the sealed directory and owner-recorded manifest digest")
    for key in ("AIDOCPREP_RUNTIME", "AIDOCPREP_HOLDOUT"):
        if os.environ.get(key):
            os.environ[key] = str(Path(os.environ[key]).expanduser().resolve())
    try:
        report, code = compare(run(args.baseline, args.baseline_version),
                               run(args.candidate, args.candidate_version))
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
        parser.error("check wheel files, checksums, pip and scorer prerequisites")
    except ValueError as exc:
        parser.error(str(exc))
    report["scorer_sha256"] = {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest()
                               for f in ("score.py", "holdout.py", "compare_wheels.py")}
    print(json.dumps(report, indent=2))
    return code


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        sys.exit(worker(*sys.argv[2:]))
    sys.exit(main())

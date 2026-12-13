"""Prepare and rehearse locally. Only the separately gated publish command may write to GHCR."""

import argparse
from datetime import date, datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from container import review, sources
from tools import release_oci as oci, source_bundle
from tools.license_check import read_json, require
from tools.source_bundle import canonical, check_file, regular

POLICY = Path(__file__).with_name("full-release-policy.json")
LOCKED = {"enabled": False, "release_public_key": None, "clearance_public_key": None,
          "clearance_sha256": None}
SCOPE = ("global_anonymous_distribution", "hevc_patents", "copyright_and_notices",
         "corresponding_source", "linkage_and_replacement", "compiler_exceptions")
STATIC = {"full.cdx.json", "SOURCE_ACCESS.md", "NATIVE.md"}
PART = re.compile(r"aidocprep-1\.0\.1-sources-[0-9]{2}\.tar")
HEX = re.compile(r"[a-f0-9]{64}")
NAME = "release.json"
SIG = "release.sig"


def verify_signature(payload: Path, signature: Path, key: str) -> None:
    require(isinstance(key, str) and HEX.fullmatch(key), "Expected a trusted Ed25519 public key in hex")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(signature.read_bytes(), payload.read_bytes())
    except InvalidSignature as exc:
        raise ValueError(f"Invalid signature for {payload.name}") from exc


def checksums(items: dict[str, str]) -> bytes:
    return "".join(f"{value}  {name}\n" for name, value in sorted(items.items())).encode()


def verify_download(payload: Path, key: str, purpose: str, image_digest: str) -> dict:
    """Recipients supply the pinned key and expected image digest independently."""
    regular(payload)
    for path in payload.iterdir():
        regular(path)
        require(path.is_file(), "Unexpected directory in source download")
    verify_signature(payload / NAME, payload / SIG, key)
    info = read_json(payload / NAME)
    require(info["purpose"] == purpose and info["version"] == "1.0.1" and
            info["repository"] == oci.REPO and info["image"] == oci.IMAGE and
            info["source"] == oci.SOURCE and info["platform"] == "linux/amd64" and
            oci.DIGEST.fullmatch(image_digest) and info["image_digest"] == image_digest,
            "Signature is for a different release, purpose or image")
    files = info["files"]
    parts = set(files) - STATIC - {"SHA256SUMS"}
    require(parts and all(PART.fullmatch(name) for name in parts) and
            parts == {f"aidocprep-1.0.1-sources-{i:02}.tar" for i in range(1, len(parts) + 1)}
            and set(files) == parts | STATIC | {"SHA256SUMS"}, "Unexpected source asset list")
    require({path.name for path in payload.iterdir()} == set(files) | {NAME, SIG},
            "Missing or extra download files")
    for name, digest in files.items():
        check_file(payload / name, digest)
    require((payload / "SHA256SUMS").read_bytes() ==
            checksums({k: d for k, d in files.items() if k != "SHA256SUMS"}), "Wrong checksums")
    return info


def evidence(review_dir: Path, work: Path, image_id: str) -> dict:
    reports = {"native": work / "native/report.json", "rebuild": work / "rebuild/rebuild.json",
               "sources": work / "sources/source-manifest.json", "corpus": review_dir / "corpus-results.json"}
    for area in ("native", "rebuild"):
        result = read_json(reports[area])
        require(result["image_id"] == image_id and result["passed"] is True, f"Missing {area} checks")
    native = read_json(reports["native"])
    lock = Path(__file__).with_name("native-provenance.json")
    require(native["manifest_sha256"] == sources.sha256(lock) and
            native["publications"] == {k: {**v, "signature_verified": True}
                                       for k, v in read_json(lock)["wheels"].items()},
            "Missing or changed native publication signatures")
    rebuilt = read_json(reports["rebuild"])
    heif = {name: digest for digest, name in (line.split() for line in
            (review_dir / "heif-filtered/SHA256SUMS").read_text().splitlines())}
    descriptors = {name: digest for name, digest, _ in sources.entries() if name.endswith(".dsc")}
    require(rebuilt["extracted"] == {"debian": 126, "pandoc": 172}
            and len(rebuilt["descriptors"]) == len(descriptors) == 298 and
            {r["descriptor"]: r["sha256"] for r in rebuilt["descriptors"]} == descriptors
            and rebuilt["geos"]["replacement_verified"] is True
            and len(heif) == 3 and rebuilt["heif"]["reproduced_sha256"] == heif,
            "Incomplete rebuild verification")
    corpus = read_json(reports["corpus"])
    expected = {item["sha256"] for item in read_json(ROOT / "tests/corpus_sources.json").values()}
    require(corpus["image"] == image_id and corpus["network"] == "none" and len(corpus["checks"]) == 49
            and len(expected) == 49 and {row["sha256"] for row in corpus["checks"]} == expected
            and all(row["named"] == row["anonymous"] == "passed" for row in corpus["checks"]),
            "Incomplete offline regression checks")
    return {area: sources.sha256(path) for area, path in reports.items()}


def prepare(review_dir: Path, work: Path, root: Path, purpose: str) -> None:
    require(not root.exists(), "Choose a fresh private directory")
    plan = source_bundle.run("verify", review_dir, work / "sources")
    report = read_json(review_dir / "image.json")
    fingerprints = evidence(review_dir, work, plan["image_id"])
    root.mkdir(parents=True, mode=0o700)
    review.inspect(plan["image_id"], root / "inspection", False)
    for name in ("image.json", "inventory.json", "full.cdx.json"):
        check_file(root / "inspection" / name, sources.sha256(review_dir / name))
    image = oci.export_image(root / oci.IMAGE, report)
    payload = root / "payload"
    payload.mkdir()
    for part in plan["parts"]:
        name = part["name"]
        require(PART.fullmatch(name), "Unexpected archive name")
        shutil.copyfile(work / "sources" / name, payload / name)
        check_file(payload / name, part["sha256"])
    shutil.copyfile(review_dir / "full.cdx.json", payload / "full.cdx.json")
    (payload / "NATIVE.md").write_bytes((ROOT / "container/NATIVE.md").read_bytes().replace(b"\r\n", b"\n"))
    access = (Path(__file__).with_name("SOURCE_ACCESS.md").read_text(encoding="utf8")
              .replace("IMAGE_DIGEST", image))
    (payload / "SOURCE_ACCESS.md").write_bytes(access.encode())
    names = STATIC | {item["name"] for item in plan["parts"]}
    files = {name: sources.sha256(payload / name) for name in names}
    (payload / "SHA256SUMS").write_bytes(checksums(files))
    files["SHA256SUMS"] = sources.sha256(payload / "SHA256SUMS")
    signed = dict(version=plan["version"], purpose=purpose, repository=oci.REPO, platform="linux/amd64",
                  image=oci.IMAGE, image_digest=image, source=oci.SOURCE, files=files, build_commit=plan["commit"])
    (payload / NAME).write_bytes(canonical(signed))
    record = dict(local_image_id=plan["image_id"], image_digest=image, evidence=fingerprints,
                  release_sha256=sources.sha256(payload / NAME))
    (root / "evidence.json").write_bytes(canonical(record))


def verify_candidate(root: Path, key: str, purpose: str, refs: dict) -> None:
    payload = root / "payload"
    info = verify_download(payload, key, purpose, refs[oci.IMAGE])
    record = read_json(root / "evidence.json")
    require(info["image_digest"] == record["image_digest"] and
            sources.sha256(payload / NAME) == record["release_sha256"], "Evidence does not match release")
    oci.validate_layout(root / oci.IMAGE, oci.IMAGE, refs[oci.IMAGE])
    files = {**info["files"], NAME: record["release_sha256"], SIG: sources.sha256(payload / SIG)}
    oci.validate_source(root / oci.SOURCE, refs[oci.SOURCE], files)


def seal(root: Path, key: str, purpose: str) -> None:
    record = read_json(root / "evidence.json")
    payload = root / "payload"
    info = verify_download(payload, key, purpose, record["image_digest"])
    require(not (root / oci.SOURCE).exists(), "Already sealed")
    digest = oci.pack_source(root / oci.SOURCE, payload, [*info["files"], NAME, SIG])
    refs = {oci.SOURCE: digest, oci.IMAGE: record["image_digest"]}
    verify_candidate(root, key, purpose, refs)
    oci.round_trip(root, refs, lambda p: verify_download(p, key, purpose, record["image_digest"]))
    pending = dict(repository=oci.REPO, refs=refs, purpose=purpose, release_public_key=key,
                   evidence_sha256=sources.sha256(root / "evidence.json"),
                   reviewer=None, decision_reference=None, approved_on=None, expires=None,
                   approvals=dict.fromkeys(SCOPE, False))
    (root / "pending.json").write_bytes(canonical(pending))
    print(f"Local OCI round trip passed for {purpose}. No registry writes.")


def verify_record(root: Path, record: dict, key: str, purpose: str) -> None:
    require(record["purpose"] == purpose and record["repository"] == oci.REPO and
            record["release_public_key"] == key and
            set(record["refs"]) == {oci.IMAGE, oci.SOURCE} and
            all(oci.DIGEST.fullmatch(v) for v in record["refs"].values()), "Wrong clearance scope")
    check_file(root / "evidence.json", record["evidence_sha256"])
    verify_candidate(root, key, purpose, record["refs"])


def authorize(root: Path, policy: dict, today: date) -> dict:
    require(policy["enabled"] is True, "Full image publication disabled pending legal clearance")
    signing, clearance = policy["release_public_key"], policy["clearance_public_key"]
    require(signing != clearance, "Independent clearance required")
    decision = root / "clearance.json"
    check_file(decision, policy["clearance_sha256"])
    verify_signature(decision, root / "clearance.sig", clearance)
    record = read_json(decision)
    require(set(record["approvals"]) == set(SCOPE) and
            all(value is True for value in record["approvals"].values()) and
            all(isinstance(record[field], str) and record[field].strip()
                for field in ("reviewer", "decision_reference")), "Incomplete legal clearance")
    require(date.fromisoformat(record["approved_on"]) <= today <= date.fromisoformat(record["expires"]),
            "Clearance is outside its validity period")
    verify_record(root, record, signing, "release")
    return record["refs"]


def publish(root: Path) -> None:
    policy = read_json(POLICY)
    refs = authorize(root, policy, datetime.now(timezone.utc).date())
    key = policy["release_public_key"]
    oci.deliver(root, refs, lambda p: verify_download(p, key, "release", refs[oci.IMAGE]))
    print("Anonymous source and image downloads passed.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check-hold")
    for cmd in ("rehearse", "prepare", "seal", "publish", "verify-download", "verify-rehearsal"):
        sub = commands.add_parser(cmd)
        sub.add_argument("path", type=Path)
        if cmd in ("rehearse", "prepare", "verify-rehearsal"):
            sub.add_argument("--review", type=Path, default=ROOT / "output/review-v1.0.1")
            sub.add_argument("--work", type=Path, default=ROOT / "output/v101-engineering")
        elif cmd in ("verify-download", "seal"):
            sub.add_argument("--public-key", required=True)
            if cmd == "verify-download":
                sub.add_argument("--image-digest", required=True)
    args = parser.parse_args()
    if args.command == "check-hold":
        require(read_json(POLICY) == LOCKED, "Review the full image distribution hold")
        print("Full image publication disabled.")
        return
    root = args.path.resolve()
    if args.command == "publish":
        publish(root)
    elif args.command == "verify-download":
        verify_download(root, args.public_key, "release", args.image_digest)
        print("Signature and all source files verified.")
    elif args.command == "verify-rehearsal":
        pending = read_json(root / "pending.json")
        verify_record(root, pending, pending["release_public_key"], "rehearsal")
        record = read_json(root / "evidence.json")
        require(record["evidence"] == evidence(args.review, args.work, record["local_image_id"]),
                "Private evidence has changed")
        print("Local rehearsal verified. No release authorization.")
    elif args.command == "seal":
        seal(root, args.public_key, "release")
    elif args.command == "prepare":
        prepare(args.review, args.work, root, "release")
        print("Unsigned private candidate prepared. Awaiting detached signature.")
    else:
        prepare(args.review, args.work, root, "rehearsal")
        ephemeral = Ed25519PrivateKey.generate()
        payload = root / "payload"
        (payload / SIG).write_bytes(ephemeral.sign((payload / NAME).read_bytes()))
        seal(root, ephemeral.public_key().public_bytes_raw().hex(), "rehearsal")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from exc

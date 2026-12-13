"""Compare a private linux/amd64 candidate with the reviewed upstream artifacts."""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tarfile
from urllib.request import urlopen
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "tools/native-provenance.json"
CONTAINER = ROOT / "container"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def fetch(path: Path, url: str, expected: str, offline: bool) -> bytes:
    if path.is_file():
        data = path.read_bytes()
    elif offline:
        raise FileNotFoundError(path)
    else:
        with urlopen(url, timeout=120) as response:
            data = response.read()
    require(digest(data) == expected, f"SHA-256 mismatch for {path.name}")
    if not path.exists():
        path.write_bytes(data)
    return data


def publication(path: Path, record: dict, data: bytes, signatures: bool) -> dict:
    bundle, = json.loads(data)["attestation_bundles"]
    require(bundle["publisher"] == record["publisher"], f"Publisher mismatch for {path.name}")
    attestation, = bundle["attestations"]
    statement = json.loads(base64.b64decode(attestation["envelope"]["statement"], validate=True))
    subject = {"name": path.name, "digest": {"sha256": record["sha256"]}}
    require(statement["subject"] == [subject] and
            statement["predicateType"] == "https://docs.pypi.org/attestations/publish/v1",
            f"Publication subject mismatch for {path.name}")
    if signatures:
        from cryptography.x509 import load_der_x509_certificate
        from pypi_attestations import Distribution, Provenance
        from sigstore.verify.policy import OIDCRunInvocationURI, OIDCSourceRepositoryDigest

        signed, = Provenance.model_validate_json(data).attestation_bundles
        item, = signed.attestations
        item.verify(signed.publisher, Distribution.from_file(path), offline=True)
        cert = load_der_x509_certificate(item.verification_material.certificate)
        OIDCSourceRepositoryDigest(record["commit"]).verify(cert)
        OIDCRunInvocationURI(record["run"]).verify(cert)
    return {**record, "signature_verified": signatures}


def wheel_records(directory: Path, pins: dict, offline: bool, signatures: bool) -> tuple[dict, dict]:
    requirements = (CONTAINER / "requirements.lock").read_text(encoding="utf-8").splitlines()
    publications = {}
    files = {}
    for name, record in pins.items():
        path = directory / record["url"].rsplit("/", 1)[1]
        version = path.name.split("-")[1]
        if name != "scipy-openblas64":
            line = f"{name}=={version} --hash=sha256:{record['sha256']}"
            require(line in requirements, f"Update the {name} wheel review")
        fetch(path, record["url"], record["sha256"], offline)
        url = f"https://pypi.org/integrity/{name}/{version}/{path.name}/provenance"
        evidence = fetch(directory / f"{name}.provenance.json", url,
                         record["provenance_sha256"], offline)
        publications[name] = publication(path, record, evidence, signatures)
        with ZipFile(path) as wheel:
            files[name] = {item: wheel.read(item) for item in wheel.namelist()
                           if not item.endswith("/") and (
                               ".so" in item or ".dist-info/licenses/" in item or
                               item == "pypdfium2_raw/version.json")}
    return publications, files


def source_files(sources: Path) -> dict[str, bytes]:
    wanted = {"native/pdfium-build", "native/pdfium-source", "native/pillow-build",
              "native/openblas", "native/blas-build"}
    files = {}
    for line in (CONTAINER / "sources.lock").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        sha, group, url = line.split()
        if group not in wanted:
            continue
        path = sources / group / url.rsplit("/", 1)[1]
        data = path.read_bytes()
        require(digest(data) == sha, f"Source mismatch for {path.name}")
        files[f"{group}/{path.name}"] = data
    require({name.rsplit("/", 1)[0] for name in files} == wanted, "Missing native source group")
    return files


def pdfium_revisions(content: bytes) -> dict:
    """Read literal pins and checkout conditions without running Chromium's DEPS."""
    assignments = {node.targets[0].id: node.value for node in ast.parse(content).body
                   if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    variables = assignments["vars"]
    literals = {key.value: value.value for key, value in zip(variables.keys, variables.values)
                if isinstance(value, ast.Constant)}

    def resolve(node: ast.expr) -> str:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return resolve(node.left) + resolve(node.right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Var":
            key, = node.args
            return literals[ast.literal_eval(key)]
        raise ValueError("Unexpected PDFium dependency expression")

    result = {}
    deps = assignments["deps"]
    for key, entry in zip(deps.keys, deps.values):
        condition = None
        if isinstance(entry, ast.Dict):
            fields = {k.value: v for k, v in zip(entry.keys, entry.values)}
            if "url" not in fields:  # Tool binaries from CIPD and Google Storage.
                continue
            entry = fields["url"]
            if "condition" in fields:
                condition = resolve(fields["condition"])
        url, revision = resolve(entry).rsplit("@", 1)
        require(re.fullmatch("[a-f0-9]{40}", revision) is not None, f"Unpinned {url}")
        result[key.value] = {"url": url, "revision": revision, "condition": condition}
    return result


def chromium_revision(content: bytes, version: str, revision: str) -> dict:
    """Corroborate the branch snapshot independently using the numbered Chromium release."""
    pin = json.loads(LOCK.read_bytes())["inputs"]["pdf.chromium"]
    require(pin["url"] == f"https://chromium.googlesource.com/chromium/src/+/{version}/DEPS?format=TEXT",
            "Chromium and wheel versions differ")
    deps = base64.b64decode(content, validate=True)
    revisions = re.findall(rb"^  'pdfium_revision': '([0-9a-f]{40})',$", deps, re.MULTILINE)
    require(revisions == [revision.encode()], "Chromium and PDFium revisions differ")
    return {"version": version, "pdfium_revision": revision, "deps_sha256": digest(deps)}


def pdfium(inputs: dict, sources: dict, wheel: dict) -> dict:
    info = json.loads(wheel["pypdfium2_raw/version.json"])
    require(info["origin"] == "sourcebuild-toolchained" and info["flags"] == [],
            "Unexpected PDFium build")
    branch = f"refs/heads/chromium/{info['build']}"
    revision = json.loads(inputs["pdf.ref"].removeprefix(b")]}'\n"))[branch]["value"]
    version = ".".join(str(info[k]) for k in ("major", "minor", "build", "patch"))
    chromium = chromium_revision(inputs["pdf.chromium"], version, revision)
    source = f"pdfium-{revision}"
    builder, = [p for p in sources if p.startswith("native/pdfium-build/")]
    with tarfile.open(fileobj=BytesIO(sources[builder])) as tar:
        prefix = "pypdfium2-" + Path(builder).name.removesuffix(".tar.gz")
        for item, key in (("setupsrc/base.py", "pdf.commitbuild"),
                          (".github/workflows/main.yaml", "pdf.mainwf")):
            require(tar.extractfile(f"{prefix}/{item}").read() == inputs[key],
                    f"PDFium release and publisher differ in {item}")
        recipe = tar.extractfile(f"{prefix}/setupsrc/build_toolchained.py").read()
        require(b"checkout_configuration=minimal" in recipe, "Review PDFium checkout flags")
    pin = f"SBUILD_TOOLCHAINED_PIN = {info['build']}".encode()
    require(pin in inputs["pdf.commitbuild"].splitlines(), "PDFium pin mismatch")
    with tarfile.open(fileobj=BytesIO(sources[f"native/pdfium-source/{revision}.tar.gz"])) as tar:
        deps = tar.extractfile(f"{source}/DEPS").read()
    require(deps == base64.b64decode(inputs["pdf.gitdeps"]), "PDFium DEPS mismatch")
    return {"wheel": info, "branch": branch, "observed_head": revision, "chromium": chromium,
            "checkout_configuration": "minimal", "deps_sha256": digest(deps),
            "declared_git_dependencies": pdfium_revisions(deps)}


def elf_sections(binary: bytes, wanted: set[str]) -> dict[str, bytes]:
    """Compare code and data despite wheel repair changing ELF names and offsets."""
    require(binary.startswith(b"\x7fELF\x02\x01"), "Expected little-endian ELF64")
    offset, size, count, index = struct.unpack_from("<Q10xHHH", binary, 40)
    entries = [struct.unpack_from("<I20xQQ", binary, offset + i * size) for i in range(count)]
    strings = entries[index][1]
    sections = {}
    for name, start, length in entries:
        label = binary[strings + name:strings + name + 64].split(b"\0", 1)[0].decode()
        if label in wanted:
            require(0 < length <= len(binary) - start, "Invalid ELF section")
            sections[label] = binary[start:start + length]
    require(sections.keys() == wanted, "Missing ELF section")
    return sections


def runtime_objects(installed: bytes, rpm: bytes) -> dict:
    # Stream only the reviewed members to stdout, without extracting to disk.
    tar = shutil.which("bsdtar") or "tar"
    prefix = "./opt/rh/gcc-toolset-14/root/usr/lib/gcc/x86_64-redhat-linux/14"
    archive = subprocess.check_output([tar, "-xOf", "-", f"{prefix}/libgfortran.a"], input=rpm)
    result = {}
    for routine in ("pow_r4_i8", "pow_r8_i8"):
        obj = subprocess.check_output([tar, "-xOf", "-", f"{routine}.o"], input=archive)
        name = f".text._gfortran_{routine}"
        sections = elf_sections(obj, {name, ".rela" + name})
        code = sections[name]
        # R_X86_64_PC32 fields depend on the link address. Compare every other byte.
        relocations = []
        pattern = b""
        start = 0
        for offset, kind, _, _ in struct.iter_unpack("<QIIq", sections[".rela" + name]):
            require(kind == 2 and start <= offset <= len(code) - 4, "Unknown relocation")
            pattern += re.escape(code[start:offset]) + b".{4}"
            start = offset + 4
            relocations.append(offset)
        pattern += re.escape(code[start:])
        matches = list(re.finditer(pattern, installed, re.DOTALL))
        require(len(matches) == 1, f"Unexpected libgfortran code for {routine}")
        result[routine] = {"object_sha256": digest(obj), "length": len(code),
                           "pc32_offsets": relocations, "file_offset": matches[0].start()}
    return result


def blas(wheels: dict, rpm: bytes) -> dict:
    upstream, = [b for n, b in wheels["scipy-openblas64"].items() if n.endswith(".so")]
    name, = [n for n in wheels["numpy"] if n.startswith("numpy.libs/libscipy_openblas")]
    installed = wheels["numpy"][name]
    wanted = {".text", ".rodata", ".data"}
    sections = elf_sections(installed, wanted)
    require(digest(upstream)[:8] in name and sections == elf_sections(upstream, wanted),
            "NumPy and SciPy OpenBLAS payload mismatch")
    symbols = sorted(set(re.findall(rb"_gfortran_\w+", installed)))
    require(symbols == [b"_gfortran_concat_string", b"_gfortran_pow_r4_i8", b"_gfortran_pow_r8_i8"]
            and b"libquadmath" not in installed and b"libgfortran.so" not in installed,
            "Recheck Fortran runtime dependencies")
    return {"upstream_sha256": digest(upstream), "installed_sha256": digest(installed),
            "matching_sections": {key: digest(data) for key, data in sections.items()},
            "fortran_symbols": [s.decode() for s in symbols],
            "matching_runtime_objects": runtime_objects(installed, rpm),
            "compiler_markers": [s.decode() for s in re.findall(rb"GCC: [ -~]+", installed)]}


PROBE = r"""
import hashlib, json, sysconfig, warnings, zipfile
from pathlib import Path
from PIL import features

def sha(data):
    return hashlib.sha256(data).hexdigest()

site = Path(sysconfig.get_path('platlib'))
files = {}
for pattern in ('numpy', 'numpy.libs', 'numpy-*.dist-info/licenses', 'PIL', 'pillow.libs',
                'pillow-*.dist-info/licenses', 'pypdfium2_raw', 'pypdfium2-*.dist-info/licenses'):
    for root in site.glob(pattern):
        for path in root.rglob('*'):
            if path.is_file() and ('.so' in path.name or 'licenses' in root.parts or
                                   path.name == 'version.json'):
                files[path.relative_to(site).as_posix()] = sha(path.read_bytes())
with warnings.catch_warnings():
    warnings.filterwarnings('ignore', message='libtk.*')
    pillow = {name: features.version(name) for name in features.get_supported()}
maps = {line.split()[-1] for line in Path('/proc/self/maps').read_text().splitlines()
        if '/libfribidi.so' in line}
jar, = Path('.runtime').glob('tika-*.jar')
with zipfile.ZipFile(jar) as tika:
    classes = {n: sha(tika.read(n)) for n in tika.namelist()
               if n.startswith('com/adobe/') and n.endswith('.class')}
    notice = tika.read('META-INF/LICENSE').split(b'XMPCore library (xmpcore)')[1]
    notice = notice.split(b'juniversalchardet library')[0].strip().replace(b'\r\n', b'\n')
print(json.dumps(dict(files=files, pillow=pillow, fribidi=sorted(maps), classes=classes,
                      adobe_notice_sha256=sha(notice), tika_sha256=sha(jar.read_bytes()))))
"""


def inspect_image(image: str) -> dict:
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", "--", image], text=True).strip()
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) is not None, "Expected local image ID")
    command = ["docker", "run", "--rm", "-i", "--network", "none", "--read-only",
               "--pull=never", "--user", "10001:10001", "--cap-drop=ALL",
               "--entrypoint", "python", image_id, "-I", "-B", "-"]
    result = json.loads(subprocess.check_output(command, input=PROBE.encode()))
    return {"image_id": image_id, **result}


def check_installed(actual: dict, wheels: dict, pins: dict, adobe: Path) -> None:
    expected = {key: digest(data) for name in ("numpy", "pillow", "pypdfium2")
                for key, data in wheels[name].items()}
    differences = sorted({key for key, _ in actual["files"].items() ^ expected.items()})
    require(not differences, f"Installed wheel files differ: {differences}")
    require(actual["pillow"] == pins["pillow_features"], "Pillow feature mismatch")
    require(len(actual["fribidi"]) == 1 and actual["fribidi"][0].startswith("/usr/lib/"),
            "Expected system FriBidi")
    tika = json.loads((CONTAINER / "tika/components.json").read_bytes())
    xmp, = [c for c in tika["components"] if c["coordinate"] == "com.adobe.xmp:xmpcore:6.1.11"]
    require(digest(adobe.read_bytes()) == xmp["sha256"] and
            actual["tika_sha256"] == tika["output_sha256"], "Tika or Adobe JAR mismatch")
    with ZipFile(adobe) as jar:
        classes = {n: digest(jar.read(n)) for n in jar.namelist() if n.endswith(".class")}
    require(classes and classes == actual["classes"], "Adobe classes differ")
    require(actual["adobe_notice_sha256"] == pins["adobe_notice_sha256"], "Adobe notice mismatch")


def review(args: argparse.Namespace) -> dict:
    pins = json.loads(LOCK.read_bytes())
    directory = args.output / "inputs"
    directory.mkdir(parents=True, exist_ok=True)
    inputs = {name: fetch(directory / name, pin["url"], pin["sha256"], args.offline)
              for name, pin in pins["inputs"].items()}
    publications, wheels = wheel_records(directory, pins["wheels"], args.offline, args.signatures)
    sources = source_files(args.sources)
    actual = inspect_image(args.image)
    check_installed(actual, wheels, pins, directory / "adobe.jar")
    return {**actual, "passed": True, "scope": "Private evidence comparison only",
            "manifest_sha256": digest(LOCK.read_bytes()), "publications": publications,
            "sources": {name: digest(data) for name, data in sources.items()},
            "pillow_recipe": json.loads(sources["native/pillow-build/dependencies.json"]),
            "openblas": blas(wheels, inputs["gfortran.rpm"]),
            "pdfium": pdfium(inputs, sources, wheels["pypdfium2"])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Local Docker tag or image ID")
    parser.add_argument("--sources", type=Path, required=True, help="Private sources.lock cache")
    parser.add_argument("--output", type=Path, required=True, help="Private evidence directory")
    parser.add_argument("--offline", action="store_true", help="Use only cached inputs")
    parser.add_argument("--signatures", action="store_true", help="Verify with pypi-attestations")
    args = parser.parse_args()
    report = args.output / "report.json"
    report.unlink(missing_ok=True)
    result = review(args)
    report.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8",
                      newline="\n")
    print(f"Matched {len(result['files'])} wheel files and {len(result['classes'])} Adobe classes")


if __name__ == "__main__":
    main()

"""Assemble a minimal root from the pinned builder or verify a built Docker image."""

import argparse
import gzip
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

LOCK = Path(__file__).with_name("lean.json")
LIB = Path("/usr/local/lib/python3.14")
EXTENSIONS = frozenset("""
    _bisect _blake2 _codecs_cn _codecs_jp _csv _decimal _elementtree _heapq _hmac _json _md5 _multibytecodec
    _pickle _posixsubprocess _queue _random _sha1 _sha2 _sha3 _socket _struct
    array binascii fcntl math mmap pyexpat select unicodedata zlib
""".split())
EXCLUDED = {
    "site-packages", "lib-dynload", "config-3.14-x86_64-linux-musl", "ensurepip",
    "idlelib", "tkinter", "turtledemo", "test", "tests", "venv", "unittest",
    "ctypes", "sqlite3", "multiprocessing", "asyncio", "pydoc_data", "__pycache__",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, error):
    if not condition:
        raise SystemExit(error)


def runtime_hash(files):
    records = "".join(f"{files[name]}  {name}\n" for name in sorted(files)
                      if name.startswith(("usr/", "lib/")))
    return hashlib.sha256(records.encode()).hexdigest()


def assemble():
    """Only these files cross the scratch stage boundary."""
    root = Path("/rootfs")
    lock = json.loads(LOCK.read_bytes())
    check(sys.version_info[:3] == (3, 14, 11), "Unexpected Python build")
    (root / "tmp").mkdir(parents=True)
    (root / "tmp").chmod(0o1777)

    def place(target, data, mode=0o644):
        dest = root / target.lstrip("/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        dest.chmod(mode)

    for filename in ("/lib/ld-musl-x86_64.so.1", "/usr/lib/libz.so.1",
                     "/usr/local/lib/libpython3.14.so.1.0", "/usr/local/bin/python3.14"):
        place(filename, Path(filename).read_bytes(), 0o755)
    (root / "lib/libc.musl-x86_64.so.1").symlink_to("ld-musl-x86_64.so.1")
    (root / "usr/local/bin/python").symlink_to("python3.14")

    for source in LIB.rglob("*.py"):
        if not EXCLUDED.intersection(source.relative_to(LIB).parts):
            place(str(source), source.read_bytes())
    for name in sorted(EXTENSIONS):
        source = LIB / "lib-dynload" / (name + ".cpython-314-x86_64-linux-musl.so")
        place(str(source), source.read_bytes())

    wheel = Path("defusedxml.whl")
    with zipfile.ZipFile(wheel) as archive:
        for name in archive.namelist():
            if name.startswith("defusedxml/") and name.endswith(".py"):
                place(str(LIB / "site-packages" / name), archive.read(name))
        place("/licenses/defusedxml.txt", archive.read("defusedxml-0.7.1.dist-info/LICENSE"))

    for label in ("musl", "zlib", "expat"):
        place(f"/licenses/{label}.txt", Path(label).read_bytes())
    place("/licenses/python.txt", (LIB / "LICENSE.txt").read_bytes())
    place("/licenses/python-components.rst", Path("python.rst").read_bytes())
    place("/licenses/hacl.txt", Path("hacl.c").read_bytes().split(b"*/", 1)[0] + b"*/\n")
    place("/licenses/lean.json", LOCK.read_bytes())
    for item in lock["components"]:
        artifact = wheel if item["name"] == "defusedxml" else root / item["artifact"].lstrip("/")
        check(digest(artifact) == item["sha256"], f"Unreviewed {artifact}")
        check(digest(root / item["notice"].lstrip("/")) == item["notice_sha256"], item["notice"])
    contents = {f.relative_to(root).as_posix(): str(f.readlink()) if f.is_symlink() else digest(f)
                for f in root.rglob("*") if f.is_file()}
    check(runtime_hash(contents) == lock["runtime_sha256"], "Unreviewed Python runtime")
    check(digest(root / "licenses/python-components.rst") == lock["python_notices_sha256"],
          "Python component notices changed")


def image_files(image, layers):
    """Check every layer, including files that would be hidden at runtime."""
    data = subprocess.check_output(["docker", "image", "save", image])
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as bundle:
        manifest, = json.load(bundle.extractfile("manifest.json"))
        for layer, expected in zip(manifest["Layers"], layers, strict=True):
            payload = bundle.extractfile(layer).read()
            if payload.startswith(b"\x1f\x8b"):
                payload = gzip.decompress(payload)
            check("sha256:" + hashlib.sha256(payload).hexdigest() == expected,
                  f"Unexpected layer {layer}")
            with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
                for entry in archive:
                    if entry.isdir():
                        continue
                    name = entry.name.removeprefix("./")
                    check(name not in files, f"Replaced image file {name}")
                    check(entry.isfile() or entry.issym(), f"Unexpected file type for {name}")
                    files[name] = (entry.linkname if entry.issym() else
                                   hashlib.sha256(archive.extractfile(entry).read()).hexdigest())
    return files


def smoke_test():
    """Run inside the image with only the loopback network available."""
    import os
    from http.client import HTTPConnection
    from threading import Thread
    from app import Handler, ThreadingHTTPServer

    cases = {
        "txt": (b"Invoice 164", "Invoice 164"),
        "csv": (b"date,total\nMay,731", "731"),
        "tsv": (b"region\tcount\nNorth\t18", "North"),
        "json": (b'{"code":"SPR-3"}', "SPR-3"),
        "jsonl": (b'{"part":"Spring"}\n{"part":"Socket"}', "Socket"),
        "xml": (b"<note><part>Washer</part></note>", "Washer"),
        "docx": (Path("web/samples/payment-terms.docx").read_bytes(), "Payment due"),
    }
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        client = HTTPConnection(*server.server_address, timeout=15)
        try:
            client.request("GET", "/")
            response = client.getresponse()
            check(response.status == 200 and b"AIDocPrep" in response.read(), "Workspace failed")
            client.request("GET", "/api/capabilities")
            response = client.getresponse()
            profile = json.load(response)
            check(response.status == 200 and profile["edition"] == "lean"
                  and profile["formats"] == ["TXT", "CSV", "TSV", "JSON", "JSONL", "XML", "basic DOCX"],
                  "Lightweight workspace advertised unexpected readers")
            if revision := os.environ.get("AIDOCPREP_REVISION"):
                check(profile.get("revision") == revision, "Reader downloads must match the image source")
            headers = {"Content-Type": "application/octet-stream"}
            client.request("POST", "/api/document?name=report.pdf", b"%PDF-1.7\n", headers)
            response = client.getresponse()
            error = json.load(response)
            check(response.status == 422 and error["code"] == "dependency"
                  and "docker buildx bake -f container/readers.json" in error["error"]
                  and "aidocprep[" not in error["error"], "Missing Docker recovery for PDF")
            client.request("POST", "/api/workspace?name=sample.docx&progressive=1&include_markdown=1",
                           cases["docx"][0], headers)
            response = client.getresponse()
            parts = response.read()
            check(response.status == 200 and b"Payment due" in parts and
                  all(b'name="' + key + b'"' in parts for key in
                      (b"preview", b"document", b"html", b"markdown")), "Workspace export failed")
            for fmt, (body, needle) in cases.items():
                client.request("POST", "/api/document?name=sample." + fmt, body, headers)
                response = client.getresponse()
                doc = json.load(response)
                check(response.status == 200 and doc["status"] == "complete" and doc["format"] == fmt
                      and needle in json.dumps(doc["elements"]), f"Conversion failed for {fmt}")
        finally:
            client.close()
            server.shutdown()
    print("HTTP checks passed for", ", ".join(cases))


def verify(tag):
    info, = json.loads(subprocess.check_output(["docker", "image", "inspect", tag]))
    lock = json.loads(LOCK.read_bytes())
    config = info["Config"]
    check(f"{info['Os']}/{info['Architecture']}" == lock["platform"], "Wrong target platform")
    check(config["User"] == "10001:10001" and config["WorkingDir"] == "/opt/aidocprep"
          and not config.get("Entrypoint") and config["Cmd"] == ["python", "app.py", "--container"],
          "Unexpected runtime settings")
    check(info["Size"] < 64 * 1024**2, "Unexpected size for the lean image")
    image = info["Id"]
    files = image_files(image, info["RootFS"]["Layers"])
    check(runtime_hash(files) == lock["runtime_sha256"], "Unexpected runtime files or links")
    expected = {"licenses/lean.json": digest(LOCK),
                "licenses/python-components.rst": lock["python_notices_sha256"]}
    for item in lock["components"]:
        expected[item["notice"].lstrip("/")] = item["notice_sha256"]
    root = LOCK.resolve().parents[1]
    for pattern in ("app.py", "converter.py", "LICENSE", "THIRD_PARTY_NOTICES.md", "aidocprep/*.py",
                    "aidocprep/parsers/*.py", "web/index.html", "web/style.css", "web/workspace.js",
                    "web/schemas/aidocprep-*.json", "web/samples/payment-terms.docx"):
        for path in root.glob(pattern):
            expected["opt/aidocprep/" + path.relative_to(root).as_posix()] = digest(path)
    for name, value in files.items():
        if not name.startswith(("usr/", "lib/")):
            check(expected.pop(name, None) == value, f"Unexpected or changed image file {name}")
    check(not expected, f"Missing image files {sorted(expected)}")
    print(f"Verified {len(files)} files and links in {image}", flush=True)
    subprocess.run(["docker", "run", "--rm", "--read-only", "--network", "none", "--tmpfs", "/tmp",
                    "-i", image, "python", "-", "smoke"], input=Path(__file__).read_bytes(), check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="action")
    commands.add_parser("assemble")
    commands.add_parser("verify").add_argument("image")
    commands.add_parser("smoke")
    args = parser.parse_args()
    if args.action == "verify":
        verify(args.image)
    elif args.action == "smoke":
        smoke_test()
    else:
        assemble()

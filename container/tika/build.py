"""Prepare the full image's Office-only Apache Tika runtime from pinned inputs."""
import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from zipfile import ZipFile, ZipInfo


LOCK = json.loads(Path(__file__).with_name("components.json").read_text(encoding="utf-8"))
COMPONENTS = LOCK["components"]
APP = next(item for item in COMPONENTS if item["coordinate"] == "org.apache.tika:tika-app:3.4.0")
CENTRAL = "https://repo.maven.apache.org/maven2/"
MIRROR = "https://maven-central.storage-download.googleapis.com/maven2/"
_central_limited = Event()
UPSTREAM = ("LICENSE", "META-INF/LICENSE", "META-INF/NOTICE", "META-INF/jsoup/LICENSE",
            "META-INF/DEPENDENCIES")
TIKA = "org/apache/tika/"
# These classes belong to otherwise retained modules, but require excluded libraries.
OMIT = tuple(TIKA + name for name in (
    "parser/txt/UniversalEncoding", "parser/microsoft/Jackcess",
    "parser/microsoft/pst/", "parser/microsoft/chm/", "parser/microsoft/onenote/",
))
FORBIDDEN = ("com/github/junrar/", "org/codelibs/jhighlight/", "com/uwyn/jhighlight/",
             "org/mozilla/universalchardet/", TIKA + "parser/code/", TIKA + "parser/pkg/", *OMIT)
CHANGES = """AIDocPrep modified the Apache Tika 3.4.0 application for Office and WordPerfect.
The original CLI, Office parsers, embedded-content readers and their selected
dependencies are retained. The service lists have been filtered. This build
omits the archive and source code parsers and the universal encoding detector,
including Junrar, JHighlight and juniversalchardet. The unmodified upstream
DEPENDENCIES and license files cover the larger original application.
See AIDocPrep/components.json for the selected artifacts and hashes, and
AIDocPrep/licenses/ for additional upstream notices.
"""


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def artifact(item, source=False):
    group, name, version = item["coordinate"].split(":")
    filename = f"{name}-{version}{'-sources' if source else ''}.jar"
    url = f"{CENTRAL}{group.replace('.', '/')}/{name}/{version}/{filename}"
    return filename, url, item["sources_sha256" if source else "sha256"]


def fetch(item, cache, source, offline):
    return download(*artifact(item, source), cache, offline)


def _retrieve(url):
    # Share the rate-limit signal across concurrent component downloads. Only
    # the Maven base URL changes. The caller verifies the same pinned bytes.
    for attempt in range(4):
        target = url
        if _central_limited.is_set() and url.startswith(CENTRAL):
            target = MIRROR + url.removeprefix(CENTRAL)
        delay = 2 ** (attempt + 1)
        try:
            with urlopen(target, timeout=90) as response:
                return response.read()
        except HTTPError as exc:
            exc.close()
            if attempt == 3 or exc.code not in (408, 429, 500, 502, 503, 504):
                raise
            if exc.code == 429 and target.startswith(CENTRAL):
                _central_limited.set()
                continue
            if retry := (exc.headers or {}).get("Retry-After"):
                # Stop if the requested wait is outside our bounded retry policy.
                if not retry.isdecimal() or int(retry) > 120:
                    raise
                delay = max(delay, int(retry))
        except (URLError, ConnectionError, TimeoutError, IncompleteRead) as exc:
            if attempt == 3 or (isinstance(exc, URLError)
                                and not isinstance(exc.reason, (ConnectionError, TimeoutError))):
                raise
        sleep(delay)


def download(filename, url, digest, cache, offline):
    path = cache / filename
    if path.exists():
        if sha256(path) != digest:
            raise ValueError(f"Invalid cached artifact: {filename}")
        return path
    if offline:
        raise FileNotFoundError(f"Missing offline input: {filename}")
    with TemporaryDirectory(dir=cache) as temp:
        tmp = Path(temp) / filename
        tmp.write_bytes(_retrieve(url))
        if sha256(tmp) != digest:
            raise ValueError(f"Invalid download: {filename}")
        tmp.replace(path)
    return path


def collect(cache, offline, sources=False):
    cache.mkdir(parents=True, exist_ok=True)
    if sources:
        items = [item for item in COMPONENTS if item["sources_sha256"]]
    else:
        items = [item for item in COMPONENTS if item != APP]
    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(lambda item: fetch(item, cache, sources, offline), items))


def service(data, names):
    """Retain comments, order and only providers whose class files are included."""
    lines = []
    removed = included = False
    for line in data.decode().splitlines():
        name = line.partition("#")[0].strip()
        if name:
            if name.replace(".", "/") + ".class" not in names:
                removed = True
                continue
            included = True
        lines.append(line)
    if not included:
        return None
    if not removed:
        return data
    lines.insert(0, "# AIDocPrep removed providers excluded from the Office build.")
    return ("\n".join(lines) + "\n").encode()


def selection(app, jars, curves, icu):
    # Intersect upstream entries with independently pinned component inventories.
    # Bytes always come from the verified Apache assembly, preserving its shading.
    entries = set(app.namelist())
    keep = set(UPSTREAM) | {"log4j2.xml", "tika-config-default-single-file.xml", "META-INF/MANIFEST.MF"}
    keep.update(n for n in entries if n.startswith(TIKA + "cli/"))
    additions = {
        "AIDocPrep/CHANGES.txt": CHANGES.encode(),
        "AIDocPrep/components.json": json.dumps(COMPONENTS, indent=2).encode(),
        "AIDocPrep/licenses/ICU-LICENSE.txt": icu.read_bytes(),
    }
    for path in jars:
        with ZipFile(path) as jar:
            for name in jar.namelist():
                if re.fullmatch(r"META-INF/(?:[^/]+/)?[^/]*(?:LICENSE|NOTICE)(?:\.[^/]+)?", name):
                    additions[f"AIDocPrep/licenses/{path.stem}/{name}"] = jar.read(name)
                if name in entries and not name.startswith(("META-INF/services/", *OMIT)):
                    if not name.endswith(("module-info.class", ".jar")):
                        keep.add(name)
    # The Curves API binary lacks a standalone BSD notice. Retain the source header.
    with ZipFile(curves) as jar:
        header = jar.read("com/graphbuilder/curve/Curve.java").split(b"*/", 1)[0]
        if b"Graph Builder" not in header or b"Redistribution" not in header:
            raise ValueError("Curves API notice is missing")
        additions["AIDocPrep/licenses/curvesapi-1.08/LICENSE"] = header + b"*/\n"
    for name in entries:
        if name.startswith("META-INF/services/") and not name.endswith("/"):
            content = service(app.read(name), keep)
            if content:
                additions[name] = content
    return {name for name in keep if not name.endswith("/")}, additions


def build(upstream, target, cache, offline=False):
    if sha256(upstream) != APP["sha256"]:
        raise ValueError("Unexpected Apache Tika application digest")
    if upstream.resolve() == target.resolve():
        raise ValueError("Preserve the original application in a separate file")
    jars = collect(cache, offline)
    curves = next(item for item in COMPONENTS if ":curvesapi:" in item["coordinate"])
    source = fetch(curves, cache, True, offline)
    # Tika's text module includes code adapted from ICU's encoding detector.
    notice = LOCK["icu_notice"]
    icu = download("ICU-LICENSE.txt", notice["url"], notice["sha256"], cache, offline)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as temp:
        tmp = Path(temp) / "office.jar"
        with ZipFile(upstream) as app, ZipFile(tmp, "w") as output:
            keep, additions = selection(app, jars, source, icu)
            for name in sorted(keep | additions.keys()):
                # Fixed OS, epoch and stored entries give identical bytes across zlib versions.
                info = ZipInfo(name)
                info.create_system = 3
                output.writestr(info, additions[name] if name in additions else app.read(name))
        verify(tmp)
        tmp.replace(target)


def verify(path):
    digest = sha256(path)
    if digest != LOCK["output_sha256"]:
        raise ValueError(f"Unexpected Office JAR digest: {digest}")
    with ZipFile(path) as jar:
        names = set(jar.namelist())
        for name in names:
            member = re.sub(r"^META-INF/versions/\d+/", "", name)
            if name.endswith(".jar") or member.startswith(FORBIDDEN):
                raise ValueError(f"Unexpected Office JAR entry: {name}")
            if name.startswith("META-INF/services/"):
                data = jar.read(name)
                if service(data, names) != data:
                    raise ValueError(f"Missing service provider: {name}")
        if json.loads(jar.read("AIDocPrep/components.json")) != COMPONENTS:
            raise ValueError("Unexpected Office JAR inventory")
        if hashlib.sha256(jar.read("AIDocPrep/licenses/ICU-LICENSE.txt")).hexdigest() != LOCK["icu_notice"]["sha256"]:
            raise ValueError("ICU notice changed")
        for name in (*UPSTREAM, "AIDocPrep/CHANGES.txt", "AIDocPrep/licenses/curvesapi-1.08/LICENSE",
                     TIKA + "parser/microsoft/OfficeParser.class", TIKA + "parser/wordperfect/WordPerfectParser.class",
                     "org/apache/poi/hwpf/HWPFDocument.class"):
            if not jar.read(name):
                raise ValueError(f"Missing Office JAR content: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    assemble = commands.add_parser("build")
    assemble.add_argument("upstream", type=Path)
    assemble.add_argument("output", type=Path)
    sources = commands.add_parser("sources")
    for command in (assemble, sources):
        command.add_argument("--cache", type=Path, required=True)
        command.add_argument("--offline", action="store_true")
    commands.add_parser("verify").add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(args.upstream, args.output, args.cache, args.offline)
    elif args.command == "sources":
        paths = collect(args.cache, args.offline, sources=True)
        print(f"Verified {len(paths)} source archives")
        return
    else:
        verify(args.output)
    print(f"Verified Office JAR {LOCK['output_sha256']}")


if __name__ == "__main__":
    main()

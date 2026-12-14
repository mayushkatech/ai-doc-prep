"""Measure loopback workspace conversion of the large-document test cases."""

import argparse
import hashlib
import http.client
import io
import json
import platform
import re
import statistics
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from time import perf_counter
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]


def large_pdf() -> bytes:
    from reportlab.pdfgen.canvas import Canvas

    buf = io.BytesIO()
    doc = Canvas(buf, invariant=True)
    for page in range(1, 104):
        if page != 101:
            doc.drawString(40, 600, f"Page {page}")
        doc.showPage()
    doc.save()
    # Padding here leaves xref offsets intact and the final trailer discoverable.
    head, trailer = buf.getvalue().rsplit(b"startxref", 1)
    return head + b" " * (21 * 1024**2) + b"\nstartxref" + trailer


def large_workbook() -> bytes:
    from openpyxl import Workbook

    book = Workbook(write_only=True)
    first = book.create_sheet("Records")
    for row in range(1, 50002):
        first.append([row])
    book.create_sheet("Totals").append(["=Records!A50001"])
    buf = io.BytesIO()
    book.save(buf)

    # openpyxl sets the modified time during save. Freeze both the package
    # properties and the ZIP headers so a later invocation can reproduce it.
    result = io.BytesIO()
    with ZipFile(buf) as original, ZipFile(result, "w") as archive:
        for name in sorted(original.namelist()):
            data = original.read(name)
            if name == "docProps/core.xml":
                data = re.sub(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", b"2000-01-01T00:00:00Z", data)
            info = ZipInfo(name)
            info.create_system = 0
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    return result.getvalue()


def large_csv() -> bytes:
    return b"a,b,c,d,e\n" * 100000 + b"last,record,with,five,cells\n"


def ragged_csv() -> bytes:
    # Uneven widths force the delimiter fallback before row streaming starts.
    return b"ID,Amount\n" + b"A,9\nABC\n" * 150_000


def wide_csv() -> bytes:
    # Each field exceeds the default csv.field_size_limit. Include an escaped
    # quote, an embedded record boundary and a sentinel after the wide fields.
    line = b'001,"' + b'A' * 200000 + b',""second""\r\n' + b'B' * 200000 + b'"\r\n'
    return b"Ref,Details\r\n" + line * 8 + b"009,end\r\n"


def peak_bytes() -> int:
    if sys.platform == "win32":
        import ctypes
        from ctypes.wintypes import DWORD, HANDLE

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", DWORD), ("PageFaultCount", DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("other", ctypes.c_size_t * 7),
            ]

        counters = ProcessMemoryCounters()
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        if not kernel.K32GetProcessMemoryInfo(HANDLE(-1), ctypes.byref(counters), ctypes.sizeof(counters)):
            raise ctypes.WinError(ctypes.get_last_error())
        return counters.PeakWorkingSetSize
    if sys.platform == "linux" and Path("/proc/self/status").is_file():
        # ru_maxrss can include the fixture generator's memory before exec.
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) * 1024
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def serve_once() -> None:
    # Import the checkout under test in a clean interpreter. No fixture data
    # or client-side response buffers enter the measured process.
    sys.path.insert(0, str(Path.cwd()))
    from http.server import ThreadingHTTPServer

    from app import Handler

    class QuietHandler(Handler):
        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
        server.daemon_threads = False  # Join the request thread on close.
        print(server.server_port, flush=True)
        server.handle_request()
    print(peak_bytes())


def receive(port: int, name: str, source: bytes, progressive: bool):
    route = "/api/workspace?name=" + name + ("&progressive=1" if progressive else "")
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=180)) as client:
        start = perf_counter()
        client.request("POST", route, source, {"Content-Type": "application/octet-stream"})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{name} returned HTTP {response.status}")
        boundary = b"--" + response.headers.get_boundary().encode("ascii")
        if response.readline() != boundary + b"\r\n":
            raise ValueError("Missing initial multipart boundary")
        headers = http.client.parse_headers(response)
        if headers.get_filename() != "preview":
            raise ValueError("Expected the preview first")
        if progressive:
            if "Content-Length" not in headers:
                raise ValueError("The candidate did not send a length-delimited preview")
            preview = response.read(int(headers["Content-Length"]))
        else:
            # The default handler sends compact JSON on a single line.
            preview = response.readline().removesuffix(b"\r\n")
        part_time = perf_counter()
        body = response.read()
        end = perf_counter()

    times = {
        "preview_part_ms": round(1000 * (part_time - start), 3),
        "preview_ms": round(1000 * ((part_time if progressive else end) - start), 3),
        "complete_ms": round(1000 * (end - start), 3),
    }
    parts = {}
    prefix, document, html, closing_line = body.split(boundary)
    if prefix != (b"\r\n" if progressive else b"") or closing_line != b"--\r\n":
        raise ValueError("Invalid multipart framing")
    for part in (document, html):
        header, payload = part.removeprefix(b"\r\n").split(b"\r\n\r\n", 1)
        field = http.client.parse_headers(io.BytesIO(header)).get_filename()
        parts[field] = payload.removesuffix(b"\r\n")
    return times, json.loads(preview), parts["document"], parts["html"]


def measure(root: Path, name: str, source: bytes, progressive: bool):
    command = [sys.executable, "-I", str(Path(__file__).resolve()), "--serve"]
    with subprocess.Popen(command, cwd=root, stdout=subprocess.PIPE, text=True) as child:
        try:
            port = int(child.stdout.readline())
            times, preview, doc, html = receive(port, name, source, progressive)
            out, _ = child.communicate(timeout=30)
        finally:
            if child.poll() is None:
                child.kill()
        if child.returncode:
            raise RuntimeError(f"Workspace process exited with code {child.returncode}")
        times["peak_bytes"] = int(out)

    lines = doc.split(b"\n")[1:-1]
    if (preview["status"] != "complete" or not (preview["elements"] or preview.get("excerpt"))
            or preview["element_count"] != len(lines)):
        raise ValueError(f"Incomplete preview or document for {name}")
    exports = {
        "elements": len(lines),
        "largest_element_bytes": max(len(line.removesuffix(b",")) for line in lines),
        "temporary_bytes": len(doc) + len(html),
        "document_bytes": len(doc),
        "document_sha256": hashlib.sha256(doc).hexdigest(),
        "html_bytes": len(html),
        "html_sha256": hashlib.sha256(html).hexdigest(),
    }
    return times, exports


def benchmark(name, source, variants, runs):
    samples = {label: [] for label in variants}
    expected = None
    for i in range(runs + 1):
        # Alternate which checkout goes first within each pair.
        order = reversed(variants) if i % 2 else variants
        for label in order:
            root, progressive = variants[label]
            sample, exports = measure(root, name, source, progressive)
            if expected is None:
                expected = exports
            if exports != expected:
                raise ValueError(f"{name} {label} run {i} changed exports: {expected} vs {exports}")
            if i:
                samples[label].append(sample)
    result = {"input_bytes": len(source), "input_sha256": hashlib.sha256(source).hexdigest(), **expected}
    for label, series in samples.items():
        medians = {k: statistics.median(item[k] for item in series) for k in series[0]}
        result[label] = {"medians": medians, "runs": series}
    if "baseline" in samples:
        peaks = [sample["peak_bytes"] for sample in samples["baseline"]]
        delta = result["baseline"]["medians"]["peak_bytes"] - result["candidate"]["medians"]["peak_bytes"]
        result.update(peak_saving_bytes=delta, baseline_peak_range_bytes=max(peaks) - min(peaks))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5, help="measured runs after one warm-up")
    parser.add_argument("--baseline-root", type=Path, help="also run an unmodified checkout")
    parser.add_argument("--progressive", action="store_true", help="request progressive preview on candidate")
    parser.add_argument("--case", action="append", choices=("csv", "ragged", "wide", "pdf", "xlsx"),
                        help="select one benchmark, repeat to select more")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("use at least one measured run")
    variants = {"candidate": (ROOT, args.progressive)}
    if args.baseline_root:
        variants["baseline"] = (args.baseline_root.resolve(), False)
    for root, _ in variants.values():
        if not (root / "app.py").is_file():
            parser.error(f"no workspace in {root}")
    report = {"python": platform.python_version(), "platform": platform.platform(),
              "progressive": args.progressive, "warmups": 1, "cases": {}}
    for case, name, make in (("csv", "data.csv", large_csv), ("wide", "wide.csv", wide_csv),
                             ("ragged", "ragged.csv", ragged_csv),
                             ("pdf", "no-extension", large_pdf), ("xlsx", "records.xlsx", large_workbook)):
        if args.case and case not in args.case:
            continue
        report["cases"][name] = benchmark(name, make(), variants, args.runs)
    print(json.dumps(report, indent=2))
    csv = report["cases"].get("data.csv")
    return int(args.baseline_root is not None and csv is not None
               and csv["peak_saving_bytes"] <= csv["baseline_peak_range_bytes"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--serve"]:
        serve_once()
    else:
        sys.exit(main())

"""Run the authored, source-labelled cases through AIDocPrep's public endpoint."""

import argparse
import copy
import hashlib
import http.client
import importlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import UTC, datetime
from email import policy
from email.parser import BytesParser
from http.server import ThreadingHTTPServer
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

import api_cases
import campaign_wave
import dependency_track
import fieldwork_track
import holdouts
import json_cases
import literals
import mail_track_native
import next_wave
import notebook_cases
import reviewed_pdf_labels
import wave_405
import wave_605
import wave_805
import xml_cases
import zip_cases
from assertions import mail_checks, sheet_checks, word_checks
from bs4 import BeautifulSoup
from fixtures import Case, PairedCase, catalogue
from jsonschema import Draft202012Validator
from plain import plain


def additional_tracks():
    return [importlib.import_module(p.stem) for p in sorted(Path(__file__).parent.glob("*_track.py"))]

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app import Handler

BASE = ROOT / ".runtime/parity"
LOCAL_OFFICE = BASE / "libreoffice/portable/program"
CALIBRATION = ["CSV-001", "CSV-185", "ZIP-001", "PDF-009"]
SCHEMA = Draft202012Validator(
    json.loads((ROOT / "web/schemas/aidocprep-document-v1.json").read_text())
)
SOURCE_KINDS = {"error", "jsonl-error", "children", "wrapped-table", "wrapped"} | api_cases.API_KINDS
SOURCE_FORMATS = {"ZIP", "IPYNB", "ODS", "ODP", "XLSB", "WPD", "GIF"}
RECENT_WAVES = {"wave-405": wave_405, "wave-605": wave_605, "wave-805": wave_805,
                campaign_wave.KIND: campaign_wave}


def case_order(key):
    fmt, number = key.rsplit("-", 1)
    return fmt, int(number)


def comparable(case):
    if case.kind in RECENT_WAVES:
        return case.gold["native_format"].upper() not in SOURCE_FORMATS and bool(case.gold["shared"])
    if case.kind in {"fieldwork", "next-wave"}:
        return bool(case.gold["shared"])
    fmt, number = case_order(case.id)
    return case.kind not in SOURCE_KINDS and fmt not in SOURCE_FORMATS and number not in {191, 192}


def write_json(path, value):
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, delete=False, encoding="utf-8"
    ) as f:
        json.dump(value, f, indent=2, ensure_ascii=True)
    Path(f.name).replace(path)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def environment(reference_python):
    files = [
        ROOT / "app.py",
        ROOT / "converter.py",
        ROOT / "requirements.txt",
        ROOT / "web/schemas/aidocprep-document-v1.json",
        *sorted((ROOT / "aidocprep").rglob("*.py")),
        *sorted((ROOT / "aidocprep/parsers").glob("*.java")),
        *sorted(Path(__file__).parent.glob("*.py")),
        *sorted(Path(__file__).parent.glob("*.java")),
        *sorted(Path(__file__).parent.glob("*.json")),
        ROOT / "tests/corpus_sources.json",
        Path(__file__).with_name("reference.lock"),
        *sorted((ROOT / ".runtime/tessdata").glob("*.traineddata")),
    ]
    result = {"source_hashes": {p.relative_to(ROOT).as_posix(): sha(p) for p in files}}
    try:
        reader = distribution("rapidocr")
        directory = reader.locate_file("rapidocr/models")
        result["aidocprep_photo_ocr"] = {
            "rapidocr": reader.version, "onnxruntime": distribution("onnxruntime").version,
            "models": {p.name: sha(p) for p in [*sorted(directory.glob("*.onnx")),
                                                *sorted((ROOT/".runtime/photo-ocr").glob("*.onnx"))]},
        }
    except PackageNotFoundError:
        result["aidocprep_photo_ocr"] = None
    soffice = LOCAL_OFFICE / "soffice.exe"
    if not soffice.exists() and (installed := shutil.which("soffice")):
        soffice = Path(installed)
    if soffice.is_file():
        result["libreoffice"] = {p.name: sha(p) for p in
                                 (soffice, soffice.with_name("soffice.bin"), soffice.with_name("mergedlo.dll"))
                                 if p.is_file()}
    if reference_python.is_file():
        query = "import importlib.metadata as m,json,platform;print(json.dumps([platform.python_version(),sorted((d.metadata['Name'].lower(),d.version) for d in m.distributions())]))"
        result["reference_packages"] = json.loads(
            subprocess.check_output([str(reference_python), "-c", query], text=True)
        )
    model_cache = Path(
        os.environ.get(
            "HF_HUB_CACHE",
            Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub",
        )
    )
    result["model_hashes"] = {
        p.relative_to(model_cache).as_posix(): sha(p)
        for model in (
            "models--unstructuredio--yolo_x_layout",
            "models--microsoft--table-transformer-structure-recognition",
        )
        for p in sorted((model_cache / model / "snapshots").glob("*/*"))
        if p.is_file()
    }
    for name, flag in (
        ("tesseract", "--version"),
        ("pdftoppm", "-v"),
        ("java", "-version"),
    ):
        try:
            output = subprocess.run(
                [name, flag], check=False, capture_output=True, text=True, timeout=10
            )
            result[name] = (output.stdout + output.stderr).splitlines()[0]
        except (OSError, IndexError, subprocess.TimeoutExpired):
            result[name] = None
    return result


def frozen_case(key, evidence):
    """Restore the recorded upload and label, including every paired request."""
    result = json.loads(evidence.read_bytes())
    parts = {}
    artifacts = {"aidocprep.json", "folio.json", "reference.json", "observation.json",
                 "gold.json", "score.json", "workspace.mime"}
    for label, scorecard in result.get("specimens", {"":result}).items():
        folder = evidence.parent / label
        saved = folder/"gold.json"
        source, = (p for p in folder.iterdir() if p.is_file() and p.name not in artifacts)
        if sha(saved) != scorecard["gold_sha256"] or sha(source) != scorecard["input_sha256"]:
            raise ValueError(f"Frozen input or label changed for {key}/{label}")
        gold = json.loads(saved.read_bytes())
        request = scorecard.get("request", {"filename": source.name,
                                           "endpoint": "convert" if label == "preview" else "document"})
        if request["filename"] != source.name or request["endpoint"] not in {"document", "convert", "workspace"}:
            raise ValueError(f"Frozen request is invalid for {key}/{label}")
        if "request" in scorecard:
            observation = json.loads((folder / "observation.json").read_bytes())
            if observation.get("request") != request:
                raise ValueError(f"Frozen request does not match the observation for {key}/{label}")
        parts[label] = Case(key, source.read_bytes(), gold["kind"], gold["expected"], gold["status"],
                            gold["warning"], request["filename"], request["endpoint"],
                            gold.get("producer",""))
    return parts[""] if "" in parts else PairedCase(key, parts)


def reference_identity(snapshot):
    excluded = {"case_ids", "unrun_case_ids", "source_hashes", "aidocprep_photo_ocr", "folio_photo_ocr"}
    identity = {k: v for k, v in snapshot.items() if k not in excluded}
    identity["source_hashes"] = {k: v for k, v in snapshot["source_hashes"].items()
                                 if k.endswith(("/reference.py", "/reference.lock", ".traineddata"))}
    path = "tests/parity/reference.py"
    source = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
    canonical = hashlib.sha256(source).hexdigest()
    windows = hashlib.sha256(source.replace(b"\n", b"\r\n")).hexdigest()
    if identity["source_hashes"].get(path) in {canonical, windows}:
        identity["source_hashes"][path] = canonical
    return identity


def reference_runs(source, snapshot):
    """Select earlier runs by case ID, checking each distinct environment once."""
    if source is None:
        return {}
    if source.is_file():
        index = json.loads(source.read_text(encoding="utf-8"))
        selected = set(snapshot["case_ids"])
        runs = {key: (source.parent / record["evidence"]).parent.parent
                for key, record in index.items() if key in selected and "evidence" in record}
    else:
        prior = json.loads((source / "environment.json").read_text(encoding="utf-8"))
        runs = dict.fromkeys(prior["case_ids"], source)
    identity = reference_identity(snapshot)
    eligible = {run for run in set(runs.values()) if reference_identity(
        json.loads((run / "environment.json").read_text(encoding="utf-8"))) == identity}
    if source.is_dir() and not eligible:
        raise ValueError("The selected reference environment or partitioner has changed.")
    return {key: run for key, run in runs.items() if run in eligible}


@contextmanager
def service():
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/api/document"
        finally:
            server.shutdown()
            thread.join()


def submit(url, case, *, workspace_artifact=None):
    url = url.rsplit("/", 1)[0] + "/" + case.endpoint
    query = "?" + urlencode({"name": case.name})
    if case.kind == "api-error" and "length" in case.gold:
        address = urlsplit(url)
        conn = http.client.HTTPConnection(address.hostname, address.port, timeout=30)
        try:
            conn.request("POST", address.path + query, body=case.data,
                         headers={"Content-Type": "application/octet-stream",
                                  "Content-Length": str(case.gold["length"])})
            if case.gold["code"] == "damaged":
                conn.sock.shutdown(socket.SHUT_WR)
            with conn.getresponse() as response:
                return response.status, json.load(response)
        finally:
            conn.close()
    req = Request(
        url + query,
        data=case.data,
        headers={"Content-Type": "application/octet-stream"},
    )
    for attempt in range(6):
        try:
            response = urlopen(req, timeout=300)
            break
        except HTTPError as exc:
            if exc.code != 429 or attempt == 5:
                response = exc
                break
            exc.close()
        except (ConnectionError, URLError) as exc:
            if attempt == 5 or not isinstance(getattr(exc, "reason", exc), ConnectionError):
                raise
        time.sleep(.05 * 2 ** attempt)
    with response:
        if case.endpoint == "workspace" and response.status == 200:
            header = f"Content-Type: {response.headers['Content-Type']}\r\nMIME-Version: 1.0\r\n\r\n"
            raw = header.encode("ascii") + response.read()
            if workspace_artifact is not None:
                workspace_artifact.write_bytes(raw)
            message = BytesParser(policy=policy.default).parsebytes(raw)
            parts = {}
            for part in message.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if name in parts:
                    raise ValueError(f"Duplicate workspace part {name}")
                parts[name] = part.get_payload(decode=True)
            if parts.keys() != {"preview", "document", "html"}:
                raise ValueError("The workspace did not return its three named parts")
            return response.status, {
                **json.loads(parts["document"]),
                "workspace": {"preview": json.loads(parts["preview"]), "html": parts["html"].decode("utf-8")},
            }
        return response.status, json.load(response)


def overlap(a, b):
    def area(box):
        return max(0, box[2] - box[0]) * max(0, box[3] - box[1])

    intersection = area(
        [max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])]
    )
    return intersection / (area(a) + area(b) - intersection or 1)


def table_rows(elements, reference):
    if reference:
        matrices = []
        for element in elements:
            if element["type"] == "Table":
                dom = BeautifulSoup(
                    element.get("metadata", {}).get("text_as_html", ""), "html.parser"
                )
                matrices.append(
                    [
                        [
                            cell.get_text()
                            for cell in row.find_all(["td", "th"], recursive=False)
                        ]
                        for row in dom.find_all("tr")
                    ]
                )
        return matrices
    return [e["rows"] for e in elements if e["type"] == "table"]


def region(element, reference):
    if not reference:
        return element.get("bbox", []), element.get("page")
    meta = element.get("metadata", {})
    coords = meta.get("coordinates") or {}
    points = coords.get("points") or []
    if not points or not coords.get("layout_width") or not coords.get("layout_height"):
        return [], meta.get("page_number")
    xs, ys = zip(*points)
    return [
        min(xs) * 400 / coords["layout_width"],
        min(ys) * 500 / coords["layout_height"],
        max(xs) * 400 / coords["layout_width"],
        max(ys) * 500 / coords["layout_height"],
    ], meta.get("page_number")


def checks(case, data, reference=False):
    elements = data.get("elements", [])
    if case.kind in RECENT_WAVES:
        return RECENT_WAVES[case.kind].check(case, data, reference)
    if case.kind == "next-wave":
        return next_wave.check(case, data, reference)
    if case.kind == "fieldwork":
        return fieldwork_track.check(case, elements, reference)
    if case.kind == "doc-story":
        from doc_story_track import check
        return check(case, elements, reference)
    if case.kind == "heldout-grid":
        return holdouts.workbook_check(case.gold, elements, reference)
    if case.kind == "word-binary":
        from word_binary_track import check
        return check(case, elements, reference)
    if case.kind == "wp-structure":
        from wp_structure_track import check
        return check(case, elements, reference)
    if case.kind=="heldout-table":
        return holdouts.table_check(case.gold,table_rows(elements,reference))
    if case.kind=="heldout-anchors":
        if reference and any("cells" in a for a in case.gold["anchors"]):
            elements = [dict(el, rows=table_rows([el], True)[0]) if el["type"] == "Table" else el
                        for el in elements]
        return holdouts.anchor_check(case,elements,reference)
    for prefix, module in (("deck-native", "deck_native_track"), ("odf-native", "odf_track"), ("binary-doc-", "binary_doc_track"), ("office-", "office_track"), ("vision-", "visual_track"), ("markup-", "markup_track")):
        if case.kind.startswith(prefix):
            return importlib.import_module(module).check(case, elements, reference)
    if case.kind == "xml-facts":
        return xml_cases.check(case, elements, reference)
    if case.kind == "zip-members":
        return zip_cases.check(case, elements)
    if case.kind in {"notebook-facts","legacy-notebook"}:
        return notebook_cases.check(case,elements)
    if case.kind == "mime-facts":
        return mail_track_native.check(case,elements,reference)
    if case.kind in {"typed-json","ndjson-lines"}:
        verdict = json_cases.check(case, elements, reference)
        if case.kind == "ndjson-lines" and not reference:
            verdict["malformed lines identified"] = all(any(f"line {i}." in w for w in data.get("warnings", [])) for i in case.gold["skipped"])
        return verdict
    if case.kind == "jsonl-error":
        return {"damaged records identified": data.get("http_status")==422 and data.get("code")=="no_content" and not elements and
                all(f"line {i}." in data.get("error","") for i in case.gold["lines"])}
    if case.kind == "plain":
        def eol(s):
            return s.replace("\r\n", "\n")
        return {"exact ordered paragraphs": [eol(e["text"]) for e in elements] == [eol(s) for s in case.gold]}
    if case.kind == "wrapped":
        g = case.gold
        inner = Case(case.id, b"", g["kind"], g["expected"])
        inside = [dict(e, source_path=e["source_path"][1:]) for e in elements if e.get("source_path", [])[:1] == [g["path"]]]
        checked = checks(inner, {"elements": inside, "warnings":data.get("warnings",[])})
        checked["wrapper preserves member order"] = bool(inside) and [e.get("source_path", [None])[0] for e in elements] == [g["path"]] * len(inside) + ["END.txt"]
        checked["final sibling"] = bool(elements) and elements[-1]["text"] == "End of archive"
        if g["inner_warning"]:
            checked["inner warning"] = any(g["inner_warning"] in w for w in data.get("warnings", []))
        return checked
    if case.kind in {"literal", "labelled-records"}:
        return literals.check(case, elements, reference)
    if case.kind == "wrapped-table":
        target, end = case.gold["path"], "END.txt"
        tables = [e for e in elements if e.get("source_path") == [target]]
        return {"member matrix": table_rows(tables, False) == [case.gold["rows"]],
                "ordered surviving member paths": [e.get("source_path") for e in elements] == [[target], [end]],
                "surviving final sibling": bool(elements) and elements[-1]["text"] == "End of archive"}
    if case.kind == "api-error":
        return {"HTTP status and machine-readable code":
                [data.get("http_status"), data.get("code")] == [case.gold["http"], case.gold["code"]],
                "no extracted content": not elements and
                ("absent" not in case.gold or case.gold["absent"] not in json.dumps(data))}
    if case.kind in {"api-routing", "api-depth"}:
        result = {"exact surviving text": [e["text"] for e in elements] == [case.gold["text"]]}
        if case.kind == "api-depth":
            result["sibling ownership"] = [e.get("source_path") for e in elements] == [case.gold["path"]]
        return result
    if case.kind == "cells":
        return sheet_checks(case, elements, reference)
    if case.kind == "word":
        return word_checks(case, elements, reference)
    if case.kind == "mail":
        return mail_checks(case, elements, reference)
    if case.kind == "pdf":
        if "tables" in case.gold:
            matrices = table_rows(elements, reference)
            pages = [
                e.get("metadata", {}).get("page_number") if reference else e.get("page")
                for e in elements
                if e["type"].lower() == "table"
            ]
            return {
                "page-local matrices": matrices == case.gold["tables"],
                "table page numbers": pages
                == list(range(1, len(case.gold["tables"]) + 1)),
            }
        observed = []
        for e in elements:
            page = (
                e.get("metadata", {}).get("page_number") if reference else e.get("page")
            )
            observed.extend(
                [
                    [page, line.strip()]
                    for line in e["text"].splitlines()
                    if line.strip()
                ]
            )
        result = {"ordered page text": observed == case.gold["pages"]}
        if "region" in case.gold:
            box, _ = region(elements[0], reference) if elements else ([], None)
            if reference and box and case.id == "PDF-017":
                # Reference raster covers the rotated CropBox. AIDocPrep reports media coordinates.
                box = [
                    box[0] * 340 / 400 + 30,
                    box[1] * 440 / 500 + 20,
                    box[2] * 340 / 400 + 30,
                    box[3] * 440 / 500 + 20,
                ]
            result["oriented media box"] = (
                len(box) == 4 and overlap(box, case.gold["region"]) >= 0.70
            )
        return result
    if case.kind == "table":
        return {"exact matrix": table_rows(elements, reference) == [case.gold]}
    if case.kind == "children":
        actual = [[e.get("source_path"), e["text"]] for e in elements]
        expected = [[[k], v] for k, v in case.gold]
        return {"ordered member paths and payloads": actual == expected}
    if case.kind == "regions":
        actual = [e for e in elements if e["text"].strip()]
        result = {
            "exact ordered text and multiplicity": [e["text"] for e in actual]
            == [g["text"] for g in case.gold]
        }
        for i, g in enumerate(case.gold):
            box, page = region(actual[i], reference) if i < len(actual) else ([], None)
            result[g["text"] + " page and geometry"] = bool(
                len(box) == 4 and page == g["page"] and overlap(box, g["box"]) >= 0.70
            )
        if not reference:
            result["native heading and OCR body"] = [
                e.get("method") == "ocr" for e in actual
            ] == [False, True]
        return result
    if case.kind == "error":
        return {
            "HTTP status and error code": [data["http_status"], data.get("code")]
            == case.gold
        }
    raise ValueError("Unknown case kind " + case.kind)


def score(case, aidocprep, ref):
    local = checks(case, aidocprep)
    local["status"] = aidocprep.get("status") == case.status
    wave_error = case.kind == "next-wave" and "error" in case.gold
    if case.kind not in {"error", "api-error", "jsonl-error"} and not wave_error:
        suffix = case.name.rsplit(".", 1)[-1]
        if case.kind.startswith("heldout-") or case.kind in {"fieldwork", "next-wave"}:
            suffix = case.id.split("-")[0].lower()
        expected_format = case.gold["format"] if case.kind in {"api-routing","api-depth"} else {"ndjson":"jsonl"}.get(suffix,suffix)
        if case.kind == "next-wave" or case.kind in RECENT_WAVES:
            expected_format = case.gold.get("format", expected_format)
        observed_format = aidocprep.get("format")
        if case.id.startswith("WPD-") and case.kind not in {"api-routing","api-depth","wrapped"} and expected_format not in {"zip", "eml"}:
            expected_format = "application/vnd.wordperfect"
            observed_format = (observed_format or "").split(";",1)[0]
        local["response"] = (
            aidocprep["http_status"] == 200
            and observed_format == expected_format
        )
        local["schema"] = SCHEMA.is_valid(
            {k: v for k, v in aidocprep.items()
             if k != "http_status" and (case.endpoint, k) not in {("convert", "document_html"), ("workspace", "workspace")}}
        )
        local["IDs"] = bool(aidocprep.get("elements")) and all(
            e.get("id") == f"e{i}" for i, e in enumerate(aidocprep["elements"], 1)
        )
    if case.warning:
        local["warning identifies omission"] = any(
            case.warning in w for w in aidocprep.get("warnings", [])
        )
    result = {
        "aidocprep_source": local,
        "reference_source": None,
        "shared_fields": None,
        "automatic_route": ref.get("auto_route") if ref else None,
    }
    if not comparable(case):
        verdict = "source-only pass"
    elif not ref or "setup_error" in ref:
        verdict = "blocked"
    elif "error" in ref:
        last_error = ref["error"].lower().rsplit("error:", 1)[-1]
        parser_rejected = "pandoc died with exitcode" in ref["error"].lower()
        missing = not parser_rejected and ref.get("error_type") in {
            "ImportError",
            "ModuleNotFoundError",
            "FileNotFoundError",
            "LookupError",
            "OSError",
            "RuntimeError",
            "ValueError",
        } and any(
            x in last_error
            for x in (
                "install",
                "resource",
                "not found",
                "download",
                "load model",
                "couldn't",
                "cannot find",
                "no such file",
                "network",
            )
        )
        verdict = "blocked" if missing else "reference discrepancy"
    else:
        shared = checks(case, ref, reference=True)
        result["reference_source"] = shared
        result["shared_fields"] = all(shared.values()) and all(local.values())
        verdict = "matched" if all(shared.values()) else "reference discrepancy"
    result["verdict"] = verdict if all(local.values()) else "AIDocPrep mismatch"
    return result


def sensitivity(cases, results):
    bad = copy.deepcopy(results["CSV-001"])
    bad["elements"][0]["rows"][1].insert(1, "")
    duplicate = copy.deepcopy(results["PDF-009"])
    duplicate["elements"].insert(0, copy.deepcopy(duplicate["elements"][0]))
    zip_elements = results["ZIP-001"]["elements"]
    anchors = [fieldwork_track.fact(text, source_path=[path]) for path, text in cases["ZIP-001"].gold]
    extension = fieldwork_track.specimen("ZIP-001", "Calibration", b"", anchors, producer="Calibration")
    wrong_owner = copy.deepcopy(zip_elements)
    if wrong_owner:
        wrong_owner[0]["source_path"] = ["wrong.txt"]
    return {
        "shifted CSV cell rejected": not checks(cases["CSV-001"], bad)["exact matrix"],
        "duplicate PDF heading rejected": not checks(cases["PDF-009"], duplicate)[
            "exact ordered text and multiplicity"
        ],
        "missing reference blocked": score(cases["CSV-001"], results["CSV-001"], None)[
            "verdict"
        ]
        == "blocked",
        "extension accepts the original labelled evidence": all(fieldwork_track.check(extension, zip_elements, False).values()),
        "extension rejects a dropped anchor": not all(fieldwork_track.check(extension, zip_elements[1:], False).values()),
        "extension rejects the wrong source owner": not all(fieldwork_track.check(extension, wrong_owner, False).values()),
    }


def main():
    parser = argparse.ArgumentParser()
    select = parser.add_mutually_exclusive_group(required=True)
    select.add_argument("--case", action="append")
    select.add_argument("--calibrate", action="store_true")
    select.add_argument("--authored", action="store_true")
    select.add_argument("--all", action="store_true", help="Replay the full numbered campaign")
    select.add_argument("--extension", action="store_true", help="Run the 201–204 expansion")
    select.add_argument("--next-200", action="store_true", help="Select cases 205–404 across all formats")
    select.add_argument("--wave-405", action="store_true", help="Select cases 405–604 across all formats")
    select.add_argument("--wave-605", action="store_true", help="Select cases 605–804 across all formats")
    select.add_argument("--wave-805", action="store_true", help="Select cases 805–1004 across all formats")
    select.add_argument("--campaign-wave", type=int, choices=campaign_wave.STARTS,
                        help="Select a 200-case wave by its first ID")
    parser.add_argument("--list-cases", action="store_true", help="Print selected IDs without preparing fixtures")
    parser.add_argument("--report", action="store_true", help="Write the coverage report after the run")
    parser.add_argument("--reuse-reference-from", type=Path,
                        help="Use successful reference outputs from an identically configured run on identical inputs")
    parser.add_argument("--frozen-from", type=Path, help="Replay the exact input and label hashes from a campaign index")
    parser.add_argument("--frozen-through", type=int, metavar="ID",
                        help="With --frozen-from, replay through this ID and author later cases")
    select.add_argument("--api-boundaries", action="store_true", help="Run public API cases 185–190 in all formats")
    select.add_argument("--literals", action="store_true", help="Run authored literal-fidelity cases 161–176")
    select.add_argument("--exports", action="store_true", help="Run authored request-isolation and export cases 191–192")
    select.add_argument(
        "--pilot", action="store_true", help="Run the original six-format 60-case pilot"
    )
    select.add_argument(
        "--format", type=str.upper, help="Run authored cases in one format"
    )
    parser.add_argument(
        "--range", dest="interval", help="Inclusive case range within --format"
    )
    parser.add_argument(
        "--reference-python", type=Path, default=BASE / "ref312/Scripts/python.exe"
    )
    parser.add_argument(
        "--resume",
        type=Path,
        help="Reuse complete observations in an interrupted run directory",
    )
    args = parser.parse_args()
    previous_wave = set(next_wave.planned())
    recent = {kind: set(wave.planned()) for kind, wave in RECENT_WAVES.items()}
    planned_wave = previous_wave | set().union(*recent.values())
    recent_ids = set().union(*(ids for kind, ids in recent.items() if kind != campaign_wave.KIND),
                             campaign_wave.authored())
    original = {f"{fmt}-{number:03}" for fmt in api_cases.FORMATS for number in range(1, 205)}
    planned = original | planned_wave
    cutoff = args.frozen_through
    last_planned = max(int(key.rsplit("-", 1)[1]) for key in planned)
    if cutoff is not None and (not args.frozen_from or not 1 <= cutoff < last_planned):
        parser.error(f"--frozen-through requires an index and a cutoff from 1 through {last_planned - 1}")
    frozen = {}
    if args.frozen_from:
        frozen = {key: observation for key, observation in json.loads(args.frozen_from.read_bytes()).items()
                  if "evidence" in observation}
        if not frozen:
            parser.error("The frozen campaign index contains no recorded observations")
    live = planned if not args.frozen_from else set()
    if cutoff is not None:
        live = {key for key in planned if int(key.rsplit("-", 1)[1]) > cutoff}
        frozen = {key: value for key, value in frozen.items() if key not in live}
        if args.all and (missing := planned - live - frozen.keys()):
            parser.error(f"The frozen index is missing {len(missing)} cases at or below the cutoff")
    if args.all and args.list_cases:
        print("\n".join(sorted(frozen.keys() | live, key=case_order)))
        return 0
    if args.all:
        import campaign
        batch = BASE / "integrations" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
        batch.mkdir(parents=True)
        reports, failures = [], []
        def run_format(checklist):
            fmt = checklist.stem.upper()
            cmd = [sys.executable, __file__, "--format", fmt, "--reference-python", str(args.reference_python)]
            if args.frozen_from:
                cmd.extend(["--frozen-from",str(args.frozen_from)])
            if cutoff is not None:
                cmd.extend(["--frozen-through", str(cutoff)])
            cache = args.reuse_reference_from or BASE / "campaign.json"
            if cache.exists():
                cmd.extend(["--reuse-reference-from", str(cache)])
            with (batch / (fmt + ".log")).open("w", encoding="utf-8") as log:
                status = subprocess.run(cmd, check=False, stdout=log, stderr=subprocess.STDOUT).returncode
            folders = [Path(s.strip()) for s in (batch / (fmt + ".log")).read_text(encoding="utf-8",errors="replace").splitlines()
                       if s.startswith(str(BASE / "runs"))]
            report = folders[0] / "report.json" if len(folders) == 1 else None
            return fmt, status, report

        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(run_format, p) for p in sorted(api_cases.PLANS.glob("*.md"))]
            for future in as_completed(futures):
                fmt, status, report = future.result()
                if report and report.is_file():
                    reports.append(report)
                if status or not report or not report.is_file():
                    failures.append(fmt)
                campaign.main(reports, batch)
        if args.report:
            campaign.main()
        print(batch, flush=True)
        coverage = json.loads((batch / "campaign.json").read_text(encoding="utf-8"))
        required = frozen.keys() | live
        return int(bool(failures) or any(coverage.get(key, {}).get("verdict", "unrun") == "unrun" for key in required))
    cases = catalogue() if live else {}
    api_ids = {f"{fmt}-{n}" for fmt in api_cases.FORMATS for n in range(185,191)}
    literal_ids = {f"{fmt}-{n}" for fmt in literals.FORMATS for n in literals.FIELDS}
    export_ids = {f"{fmt}-{n}" for fmt in literals.FORMATS for n in (191, 192)}
    family_builders = {"TXT": plain, "XML": xml_cases.xml_case, "ZIP": zip_cases.zip_case,
                       "JSON":json_cases.json_case, "JSONL":json_cases.ndjson_case, "IPYNB":notebook_cases.notebook_case,
                       "EML":mail_track_native.mail_case}
    plain_ids = {f"{fmt}-{n:03}" for fmt in family_builders for n in (*range(1, 161), *range(177, 185))}
    tracks = {key: module for module in additional_tracks() for key in module.ids()}
    heldout = holdouts.annotations()
    authored = (
        cases.keys() | api_ids | literal_ids | export_ids | plain_ids | tracks.keys() | heldout.keys()
        | next_wave.recipes().keys() | recent_ids
    )
    available = frozen.keys() | (authored & live)
    ids = args.case or (CALIBRATION if args.calibrate else sorted(available, key=case_order))
    if args.literals:
        ids = sorted(literal_ids)
    if args.extension:
        ids = sorted(fieldwork_track.ids())
    if args.next_200:
        ids = sorted(previous_wave & (frozen.keys() | live))
    if args.wave_405:
        ids = sorted(recent["wave-405"] & (frozen.keys() | live))
    if args.wave_605:
        ids = sorted(recent["wave-605"] & (frozen.keys() | live))
    if args.wave_805:
        ids = sorted(recent["wave-805"] & (frozen.keys() | live), key=case_order)
    if args.campaign_wave is not None:
        ids = sorted(set(campaign_wave.planned(args.campaign_wave)) & (frozen.keys() | live), key=case_order)
    if args.exports:
        ids = sorted(export_ids)
    if args.api_boundaries:
        ids = sorted(api_ids)
    if args.pilot:
        ids = [
            f"{fmt}-{n:03}"
            for fmt in ("PDF", "DOCX", "XLSX", "EML", "CSV", "ZIP")
            for n in (1, 9, 17, 25, 33, 81, 89, 161, 177, 185)
        ]
    if args.interval and not args.format:
        parser.error("--range requires --format")
    if args.format:
        if args.interval or args.list_cases:
            ids = sorted(set(ids) | (planned_wave & live), key=case_order)
        highest = max((int(key.rsplit("-", 1)[1]) for key in ids
                       if key.startswith(args.format + "-")), default=0)
        if not highest:
            parser.error("No authored cases in that format")
        try:
            low, high = map(int, (args.interval or f"1-{highest}").split("-"))
        except ValueError:
            parser.error("Use an inclusive range such as 1-192")
        if not 1 <= low <= high <= highest:
            parser.error(f"The valid range is 1-{highest}")
        ids = [
            k
            for k in ids
            if k.startswith(args.format + "-") and low <= int(k.split("-")[1]) <= high
        ]
        if not ids:
            parser.error("No authored cases in that format and interval")
    unknown = set(ids) - set(available) - planned_wave
    if unknown:
        parser.error("Unknown case: " + ", ".join(sorted(unknown)))
    if len(set(ids)) != len(ids):
        parser.error("A case may be selected only once")
    if args.list_cases:
        print("\n".join(ids))
        return 0
    unrun = sorted(set(ids) - set(available))
    ids = [key for key in ids if key in available]
    if unrun:
        print(f"{len(unrun)} selected IDs have no authored fixture; they remain unrun.", flush=True)
    if not ids:
        return 1
    seeds, authoring_errors = {}, {}
    def prepare(key):
        if key in frozen:
            cases[key] = frozen_case(key, args.frozen_from.parent / frozen[key]["evidence"])
            return
        if key in api_ids and key not in cases:
            cases[key] = api_cases.build(key, seeds)
        if key in literal_ids and key not in cases:
            fmt, num = key.split("-")
            cases[key] = literals.make(fmt, key, literals.FIELDS[int(num)])
        if key in export_ids and key not in cases:
            cases[key] = literals.export_case(key)
        if key in plain_ids and key not in cases:
            fmt, number = case_order(key)
            cases[key] = family_builders[fmt](number)
        if key in tracks and key not in cases:
            cases[key] = tracks[key].build(key)
        if key in heldout and key not in cases:
            cases[key] = holdouts.build(key,heldout[key])
        if key in recent_ids:
            wave = next(RECENT_WAVES[kind] for kind, keys in recent.items() if key in keys)
            cases[key] = wave.build(key)
        elif key in previous_wave:
            cases[key] = next_wave.build(key)
    for key in ids:
        try:
            prepare(key)
            cases[key] = reviewed_pdf_labels.apply(cases[key])
        except Exception:  # noqa: BLE001 - report each fixture failure without losing the batch.
            authoring_errors[key] = traceback.format_exc()
            print(f"{key} fixture preparation failed: {authoring_errors[key].splitlines()[-1]}", flush=True)
    unknown = set(ids) - cases.keys() - authoring_errors.keys()
    if unknown:
        parser.error("No authored fixture for " + ", ".join(sorted(unknown)))
    run_dir = args.resume or BASE / "runs" / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    )
    snapshot = environment(args.reference_python)
    snapshot["case_ids"] = ids
    if unrun:
        snapshot["unrun_case_ids"] = unrun
    prior_runs = reference_runs(args.reuse_reference_from, snapshot)
    if args.resume:
        if json.loads((run_dir / "environment.json").read_text()) != snapshot:
            parser.error(
                "Inputs to execution have changed. Start a fresh run for this configuration."
            )
    else:
        run_dir.mkdir(parents=True)
        write_json(run_dir / "environment.json", snapshot)
    print(run_dir, flush=True)
    write_json(run_dir / "authoring-errors.json", authoring_errors)
    ids = [key for key in ids if key not in authoring_errors]
    jobs = {}
    for key in ids:
        item = cases[key]
        if isinstance(item, PairedCase):
            for label, specimen in item.specimens.items():
                jobs[f"{key}/{label}"] = specimen
        else:
            jobs[key] = item
    paths, outcomes, results = [], {}, {}
    with service() as url:
        for key, case in jobs.items():
            folder = run_dir / key
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / case.name
            gold = {
                "kind": case.kind,
                "expected": case.gold,
                "status": case.status,
                "warning": case.warning,
            }
            if case.producer:
                gold["producer"] = case.producer
            request = {"filename": case.name, "endpoint": case.endpoint}
            if path.exists() and path.read_bytes() != case.data:
                parser.error("Fixture changed for " + key)
            if (folder / "gold.json").exists() and json.loads(
                (folder / "gold.json").read_text()
            ) != gold:
                parser.error("Gold changed for " + key)
            path.write_bytes(case.data)
            write_json(folder / "gold.json", gold)
            if (folder / "observation.json").exists():
                observation = json.loads((folder / "observation.json").read_text())
                if observation.get("request", request) != request:
                    parser.error("Request changed for " + key)
                seconds = observation["aidocprep_seconds"]
                aidocprep = json.loads((folder / "aidocprep.json").read_text())
            else:
                start = time.monotonic()
                if case.id in dependency_track.ids():
                    code, aidocprep = dependency_track.submit_without_java(case, submit)
                elif case.id == "HEIC-178":
                    from visual_track import submit_without_heic
                    code, aidocprep = submit_without_heic(case)
                elif case.endpoint == "workspace":
                    code, aidocprep = submit(url, case, workspace_artifact=folder / "workspace.mime")
                else:
                    code, aidocprep = submit(url, case)
                aidocprep["http_status"] = code
                seconds = round(time.monotonic() - start, 3)
                write_json(folder / "aidocprep.json", aidocprep)
                write_json(folder / "observation.json", {"aidocprep_seconds": seconds, "request": request})
            results[key] = aidocprep
            outcomes[key] = {
                "case": key,
                "input_sha256": sha(path),
                "gold_sha256": sha(folder / "gold.json"),
                "aidocprep_seconds": seconds,
                "request": request,
            }
            old = prior_runs.get(case.id)
            if old and comparable(case) and not (folder / "reference.json").exists():
                prior_file = old / key / case.name
                prior_result = old / key / "reference.json"
                prior_score = old / key / "score.json"
                prior_request = {"filename": case.name, "endpoint": "convert" if key.endswith("/preview") else "document"}
                if prior_score.is_file():
                    prior_request = json.loads(prior_score.read_bytes()).get("request", prior_request)
                if (prior_request == request and prior_file.is_file() and prior_result.is_file()
                        and sha(prior_file) == outcomes[key]["input_sha256"]):
                    cached = json.loads(prior_result.read_text(encoding="utf-8"))
                    if "elements" in cached and not cached.get("error") and not cached.get("setup_error"):
                        shutil.copyfile(prior_result, folder / "reference.json")
                        outcomes[key]["reference_evidence"] = str(prior_result.resolve())
            if (
                comparable(case)
                and not (folder / "reference.json").exists()
            ):
                paths.append(path)
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "TESSDATA_PREFIX": str(ROOT / ".runtime/tessdata"),
    }
    if (LOCAL_OFFICE / "soffice.exe").is_file():
        env["PATH"] = str(LOCAL_OFFICE) + os.pathsep + env.get("PATH", "")
    if paths and args.reference_python.is_file():
        manifest = run_dir / "reference-inputs.json"
        write_json(manifest, [str(path.resolve()) for path in paths])
        with (run_dir / "reference.log").open("w", encoding="utf-8") as log:
            try:
                subprocess.run(
                    [
                        str(args.reference_python.resolve()),
                        str(Path(__file__).with_name("reference.py")),
                        "--manifest", str(manifest),
                    ],
                    env=env,
                    stdout=log,
                    stderr=log,
                    timeout=300 * len(paths),
                    check=False,
                )
            except subprocess.TimeoutExpired:
                log.write("\nReference worker timed out.\n")
    for key, case in jobs.items():
        folder = run_dir / key
        ref_path = folder / "reference.json"
        ref = (
            json.loads(ref_path.read_text(encoding="utf-8"))
            if ref_path.exists()
            else None
        )
        outcomes[key].update(score(case, results[key], ref))
        write_json(folder / "score.json", outcomes[key])
        print(key, outcomes[key]["verdict"], flush=True)
    controls = sensitivity(cases, results) if set(CALIBRATION) <= set(ids) else {}
    summary = []
    for key in ids:
        if key in outcomes:
            summary.append(outcomes[key])
            continue
        parts = {label: outcomes[f"{key}/{label}"] for label in cases[key].specimens}
        verdicts = {part["verdict"] for part in parts.values()}
        verdict = next(v for v in ("AIDocPrep mismatch", "blocked", "reference discrepancy", "matched", "source-only pass") if v in verdicts)
        combined = {"case": key, "verdict": verdict, "specimens": parts,
                    "aidocprep_source": {label: all(p["aidocprep_source"].values()) for label, p in parts.items()}}
        if key.endswith("-192") or {"canonical", "convert"} <= parts.keys():
            full = "preview" if key.endswith("-192") else "convert"
            first = results[f"{key}/canonical"]
            second = dict(results[f"{key}/{full}"])
            html = second.pop("document_html", None)
            combined["aidocprep_source"]["full exports agree"] = first == second and (
                bool(html) or first.get("status") == "failed"
            )
            if not all(combined["aidocprep_source"].values()):
                combined["verdict"] = "AIDocPrep mismatch"
        if {"canonical", "workspace"} <= parts.keys():
            first = results[f"{key}/canonical"]
            second = dict(results[f"{key}/workspace"])
            artifact = second.pop("workspace", {})
            combined["aidocprep_source"]["canonical and workspace JSON agree"] = (
                first == second and bool(artifact.get("html"))
            )
            if not all(combined["aidocprep_source"].values()):
                combined["verdict"] = "AIDocPrep mismatch"
        if {"native", "transport"} <= parts.keys():
            transport = cases[key].specimens["transport"]
            if transport.kind == campaign_wave.KIND and transport.gold.get("compare_native"):
                combined["aidocprep_source"]["native projection survives transport"] = campaign_wave.native_transport_agrees(
                    transport, results[f"{key}/native"], results[f"{key}/transport"])
                if not all(combined["aidocprep_source"].values()):
                    combined["verdict"] = "AIDocPrep mismatch"
        summary.append(combined)
        write_json(run_dir / key / "score.json", combined)
    report = {
        "cases": summary,
        "fault_checks": controls,
        "environment": "environment.json",
    }
    if unrun:
        report["unrun"] = unrun
    write_json(run_dir / "report.json", report)
    if args.report:
        import campaign
        campaign.main()
    if args.calibrate:
        # A measured reference disagreement can demonstrate a working comparator.
        calibrated = (
            not authoring_errors and all(controls.values())
            and all(all(v["aidocprep_source"].values()) for v in outcomes.values())
            and outcomes["CSV-001"]["verdict"] == "matched"
            and outcomes["CSV-185"]["verdict"] == "source-only pass"
            and outcomes["ZIP-001"]["verdict"] == "source-only pass"
            and outcomes["PDF-009"]["reference_source"] is not None
        )
        return 0 if calibrated else 1
    return int(
        bool(authoring_errors or unrun) or not all(controls.values())
        or any(
            v["verdict"] not in {"source-only pass", "matched"}
            for v in summary
        )
    )


if __name__ == "__main__":
    sys.exit(main())

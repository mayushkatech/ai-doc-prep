"""Run inside the isolated reference environment. Output one atomic result per input."""

import argparse
import importlib
import json
import os
import platform
import sysconfig
import time
import traceback
from importlib import metadata
from pathlib import Path


def run(path):
    from unstructured.file_utils.filetype import detect_filetype

    # The checklist determines the direct partitioner even for a published
    # filename alias. Automatic detection still observes the unmodified name.
    fmt = path.suffix[1:].lower()
    if path.parent.name.rsplit("-", 1)[-1].isdigit():
        fmt = path.parent.name.split("-")[0].lower()
    outcome = {
        "release": metadata.version("unstructured"),
        "python": platform.python_version(),
    }
    if outcome["release"] != "0.27.39":
        raise RuntimeError("Expected unstructured 0.27.39")
    try:
        outcome["auto_route"] = detect_filetype(file_path=str(path)).value
    except Exception:  # noqa: BLE001 - record third-party routing failures for this specimen.
        outcome["routing_error"] = traceback.format_exc()
    name = {"eml": "email", "txt": "text", "jsonl": "ndjson", "xls": "xlsx",
            **dict.fromkeys(("png", "jpeg", "tiff", "bmp", "webp", "heic"), "image")}.get(fmt, fmt)
    opts = {"filename": str(path)}
    if name in {"pdf", "image"}:
        from unstructured.partition.strategies import determine_pdf_or_image_strategy

        strategy = determine_pdf_or_image_strategy(
            strategy="hi_res", is_image=name == "image", pdf_text_extractable=fmt == "pdf"
        )
        if strategy != "hi_res":
            raise RuntimeError("Required hi_res unavailable: " + str(strategy))
        n = int(path.stem.rsplit("-", 1)[-1]) if path.stem.rsplit("-", 1)[-1].isdigit() else 0
        languages = ["eng"]
        if 97 <= n <= 104 or n in {166,179}:
            languages.append("tam")
        if 105 <= n <= 112 or n == 167:
            languages.append("hin")
        if n == 168:
            languages.append("ara")
        opts.update(strategy=strategy, hi_res_model_name="yolox", languages=languages)
        if path.stem == "PDF-025" or 89 <= n <= 96 or 153 <= n <= 160:
            opts["infer_table_structure"] = True
    elif fmt == "eml":
        opts.update(include_headers=True, process_attachments=True)
    elif fmt == "xlsx":
        opts.update(
            find_subtable=False, include_header=False, infer_table_structure=True
        )
    module = importlib.import_module("unstructured.partition." + name)
    partition = getattr(module, "partition_" + name)
    outcome["options"] = {k: v for k, v in opts.items() if k != "filename"}
    try:
        outcome["elements"] = [e.to_dict() for e in partition(**opts)]
    except Exception as exc:  # noqa: BLE001 - preserve the reference partitioner failure as evidence.
        outcome["error_type"] = type(exc).__name__
        outcome["error"] = traceback.format_exc()
    return outcome


if __name__ == "__main__":
    if os.name == "nt":
        magic = Path(sysconfig.get_path("purelib")) / "magic" / "libmagic"
        if (magic / "libmagic.dll").is_file():
            os.environ["PATH"] = str(magic) + os.pathsep + os.environ["PATH"]
            os.environ["MAGIC"] = str(magic / "magic.mgc")
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    paths = [Path(p) for p in json.loads(args.manifest.read_text())] if args.manifest else args.files
    for path in paths:
        start = time.monotonic()
        try:
            result = run(path)
        except Exception:  # noqa: BLE001 - record setup failures and continue the reference batch.
            result = {"setup_error": traceback.format_exc()}
        result["seconds"] = round(time.monotonic() - start, 3)
        dest = path.parent / "reference.json"
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, ensure_ascii=True), encoding="utf-8")
        tmp.replace(dest)

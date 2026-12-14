"""Sequential, restartable folder conversion with a local manifest."""

import hashlib
import json
import os
import re
import stat
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from .cli import SUFFIXES, check_directory, convert_one, failure, is_link, new_file

_MANIFEST = "manifest.json"
_STATUSES = ("complete", "partial", "failed", "pending")


def _key(path):
    return tuple(unicodedata.normalize("NFC", name).casefold() for name in path.parts)


def _roots(source, output):
    check_directory(source)
    # Normalize missing/../link before checking the existing ancestors. A
    # resolution that followed that link first would erase the evidence.
    output = Path(os.path.abspath(output))
    existing = output
    while not os.path.lexists(existing):
        if existing.parent == existing:
            raise OSError(f"Output volume is unavailable at {existing}.")
        existing = existing.parent
    check_directory(existing)
    source, output = source.resolve(strict=True), output.resolve()
    first, second = sorted((_key(source), _key(output)), key=len)
    if second[:len(first)] == first:
        raise ValueError("The input and output directory trees must not overlap.")
    return source, output


def _files(source):
    pending = [source]
    while pending:
        folder = pending.pop()
        check_directory(folder)
        with os.scandir(folder) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if is_link(info):
                    continue
                if stat.S_ISDIR(info.st_mode):
                    pending.append(Path(entry.path))
                elif stat.S_ISREG(info.st_mode):
                    yield Path(entry.path).relative_to(source)


def _plan(source, output, suffix):
    # Check file vs directory aliases as well as two files with equal names.
    # Reserve the manifest's name before creating any part of the output tree.
    layout = {}
    plans = {}
    for path in sorted(_files(source), key=lambda p: p.as_posix()):
        destination = path.with_name(path.name + suffix)
        plans[path.as_posix()] = destination.as_posix()
    for name in (_MANIFEST, *plans.values()):
        path = Path(name)
        for parent in (*reversed(path.parents), path):
            if not parent.parts:
                continue
            key = _key(parent)
            target = (parent.as_posix(), parent == path)
            if key in layout:
                if target[1] or target != layout[key]:
                    raise ValueError(f"Output name collision for {parent}.")
            else:
                layout[key] = target

    # A differently cased existing path on a case-sensitive volume would
    # collide if the batch were subsequently moved to a case-insensitive one.
    parents = {Path(name).parent for name, _ in layout.values()}
    for parent in sorted(parents, key=lambda p: len(p.parts)):
        directory = output / parent
        if not os.path.lexists(directory):
            continue
        check_directory(directory)
        for child in directory.iterdir():
            relative = parent / child.name
            expected = layout.get(_key(relative))
            if expected and expected[0] != relative.as_posix():
                raise ValueError(f"Output name collision for {relative}.")
    return plans


def _settings(source, output, args):
    roots = json.dumps([str(source), str(output)]).encode()
    settings = {"schema_version": "1.0", "roots_sha256": hashlib.sha256(roots).hexdigest(),
                "format": args.format, "ocr": args.ocr}
    if args.format == "chunks":
        settings.update(tokenizer=args.tokenizer, limit=args.limit, overlap=args.overlap)
    return settings


def _signature(info):
    if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError("Expected a regular file without links.")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _identity(path):
    return _signature(path.lstat())


def _output_sha256(stream, size):
    """Hash exactly the observed file length, even if a writer extends it."""
    stream.seek(0)
    digest = hashlib.sha256()
    while size:
        block = stream.read(min(size, 64 * 1024))
        if not block:
            raise OSError("Output changed while reading.")
        digest.update(block)
        size -= len(block)
    if stream.read(1):
        raise OSError("Output changed while reading.")
    return digest.hexdigest()


def _verify_export(path, expected):
    try:
        check_directory(path.parent)
        previous = _identity(path)
        with path.open("rb") as stream:
            info = os.fstat(stream.fileno())
            if previous != _signature(info):
                raise OSError("File changed while opening.")
            digest = _output_sha256(stream, info.st_size)
            if previous != _signature(os.fstat(stream.fileno())):
                raise OSError("File changed while reading.")
        check_directory(path.parent)
        if previous != _identity(path) or digest != expected:
            raise OSError("File changed since conversion.")
    except OSError as exc:
        raise ValueError(
            f"Cannot verify prior export {path}: {exc} "
            "Restore the original file or start a batch in a new output directory."
        ) from exc


def _counts(files):
    counts = Counter(item["status"] for item in files)
    return {k: counts[k] for k in _STATUSES}


def _checksum(files):
    data = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def _resume(path, settings, plans):
    identity = _identity(path)
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or any(data.get(k) != v for k, v in settings.items()):
        raise ValueError("The manifest does not match these folders and conversion options.")
    files = data.get("files")
    if not isinstance(files, list) or data.keys() != settings.keys() | {"files", "counts", "files_sha256"}:
        raise ValueError("Invalid batch manifest.")
    seen = set()
    for item in files:
        name = item.get("input") if isinstance(item, dict) else None
        if (not isinstance(name, str) or name in seen or name not in plans
                or item.get("output") != plans[name] or item.get("status") not in _STATUSES
                or not isinstance(item.get("warnings"), list)
                or not all(isinstance(w, str) for w in item["warnings"])
                or (item["status"] == "failed") != isinstance(item.get("error"), str)):
            raise ValueError("The manifest does not match the input files.")
        seen.add(name)
        if item["status"] in ("complete", "partial"):
            digest = item.get("output_sha256")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(f"Missing or invalid export checksum for {name}. Use a new output directory.")
        elif "output_sha256" in item:
            raise ValueError(f"Unexpected export checksum for unfinished input {name}.")
    if data.get("counts") != _counts(files):
        raise ValueError("Invalid batch manifest counts.")
    if data.get("files_sha256") != _checksum(files):
        raise ValueError("Batch manifest records changed or were truncated.")
    # Verify the entire prior batch before publishing even one retry or
    # rewriting the manifest. Preserve damaged files for the owner to review.
    reused = 0
    for item in files:
        if item["status"] in ("complete", "partial"):
            _verify_export(path.parent / item["output"], item["output_sha256"])
            reused += 1
    added = len(plans) - len(files)
    if added:
        noun = "file" if added == 1 else "files"
        print(f"Skipping {added} new {noun} outside the original batch.", file=sys.stderr)
    return files, identity, reused


def _save(path, settings, files, previous):
    manifest = dict(settings, counts=_counts(files), files_sha256=_checksum(files), files=files)

    def replace_owned(staged, destination):
        if previous != _identity(destination):
            raise OSError("The manifest changed during conversion.")
        os.replace(staged, destination)

    with new_file(path, update_manifest=replace_owned if previous else None) as stream:
        created = os.fstat(stream.fileno())
        stream.write(json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8", "backslashreplace"))
        stream.write(b"\n")
    identity = _identity(path)
    if identity[:2] != (created.st_dev, created.st_ino):
        raise OSError("The manifest changed during publication.")
    return identity, manifest["counts"]


def _attempt(source, destination, args, item):
    ready = None

    def prepared(meta, stream):
        nonlocal ready
        info = os.fstat(stream.fileno())
        digest = _output_sha256(stream, info.st_size)
        ready = (_signature(info), dict(status=meta["status"], warnings=meta["warnings"], output_sha256=digest))

    def published():
        if ready is None:
            return False
        try:
            return ready[0] == _identity(destination)
        except OSError:
            return False

    def record_export():
        item.update(ready[1])
        item.pop("error", None)

    try:
        check_directory(source.parent)
        check_directory(destination.parent, create=True)
        convert_one(source, destination, args, on_ready=prepared)
        if not published():
            raise OSError("Export changed during publication. Review it before retrying.")
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        # Ctrl+C can arrive just after publication. Attribute the final name
        # only if it is the very same file the converter prepared.
        if published():
            record_export()
            raise
        message = failure(exc)
        if isinstance(exc, FileExistsError):
            message = "Output already exists. Review it before retrying."
        item.update(status="failed", error=message or "Interrupted.", warnings=[])
        print(f"{item['input']}: {item['error']}", file=sys.stderr)
        if isinstance(exc, KeyboardInterrupt):
            raise
        return
    record_export()


def run_batch(args):
    source, output = _roots(args.input, Path(args.output))
    settings = _settings(source, output, args)
    plans = _plan(source, output, SUFFIXES[args.format])
    path = output / _MANIFEST
    if args.retry_failed:
        files, identity, reused = _resume(path, settings, plans)
    else:
        reused = 0
        files = [dict(input=name, output=dest, status="pending", warnings=[]) for name, dest in plans.items()]
        check_directory(output, create=True)
        identity, _ = _save(path, settings, files, None)
    attempted = 0
    try:
        for item in files:
            if item["status"] in ("failed", "pending"):
                name = item["input"]
                attempted += 1
                _attempt(source / name, output / plans[name], args, item)
    finally:
        # The initial reservation and this snapshot avoid rewriting the
        # entire file list once per conversion, even for large folders.
        try:
            _, counts = _save(path, settings, files, identity)
        except KeyboardInterrupt:
            if _identity(path) == identity:
                _save(path, settings, files, identity)
            raise
        # Use the saved statuses so an interrupt just after publication still
        # counts the export that reached its final destination.
        written = counts["complete"] + counts["partial"] - reused
        print(f"This run     {attempted} attempted, {written} written, {reused} reused", file=sys.stderr)
        totals = ", ".join(f"{count} {key}" for key, count in counts.items())
        print(f"Batch total  {totals}", file=sys.stderr)
        if reused:
            print("Retry keeps complete and partial exports even if inputs changed.", file=sys.stderr)
        if reused or len(plans) > len(files):
            print("To refresh reused exports or include new files, run without --retry-failed "
                  "in a new output directory.", file=sys.stderr)
    if counts["failed"] or counts["pending"]:
        return 1
    return 3 if counts["partial"] else 0

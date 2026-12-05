"""Incremental PowerPoint saves retaining both the old and current text atoms."""
import base64
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess

import olefile
from fixtures import Case
from interactions import build as interact
from doc_piece_track import replace_streams
from markup_track_ppt import encode, b64
from office_track_export import desktop_export
from office_track_slides import pptx
from pilot import stable_package


def ids():
    return {f"PPT-{i:03}" for i in range(1, 9)}


def record(data, offset):
    size, = struct.unpack_from("<I", data, offset+4)
    return data[offset:offset+8+size]


def directory_entries(directory):
    entries = {}
    pos = 8
    while pos < len(directory):
        desc, = struct.unpack_from("<I", directory, pos)
        first, count = desc & 0xfffff, desc >> 20
        positions = struct.unpack_from(f"<{count}I", directory, pos+4)
        entries.update(zip(range(first, first+count), positions))
        pos += 4 + count*4
    return entries


def updated_directory(old_directory, edit, changed, old_edit, new_directory, alternate):
    if alternate:
        from setup_tika import JAR
        spec = {"directory": base64.b64encode(old_directory).decode(), "edit": base64.b64encode(edit).decode(),
                "changed": list(changed.items()), "old_edit": old_edit, "new_directory": new_directory}
        return subprocess.run(["java", "--class-path", str(JAR), str(Path(__file__).with_name("PersistUpdate.java"))],
                              input=json.dumps(spec).encode(), capture_output=True, timeout=45, check=True).stdout
    rows = b"".join(struct.pack("<II", (1 << 20) | ident, offset) for ident, offset in sorted(changed.items()))
    edit = bytearray(edit)
    struct.pack_into("<II", edit, 16, old_edit, new_directory)
    return struct.pack("<HHI", 0, 6002, len(rows)) + rows + edit


def build(key):
    def writer(units, alternate=False):
        labels = [("Balance " + value) if target else value for target, value in units]
        original = [label.replace("Balance North", "Balance South") for label in labels]
        previous = [[{"kind": "p", "text": label}] for label in original]
        if alternate:
            source = desktop_export(stable_package(pptx(previous, -1)), "pptx", "ppt")
        else:
            source = encode("\n".join("slide\np\t" + b64(label) for label in original))
        with olefile.OleFileIO(BytesIO(source)) as storage:
            stream = bytearray(storage.openstream("PowerPoint Document").read())
            user = bytearray(storage.openstream("Current User").read())
        edit_pos, = struct.unpack_from("<I", user, 16)
        edit = record(stream, edit_pos)
        directory_pos, = struct.unpack_from("<I", edit, 20)
        directory = record(stream, directory_pos)
        atoms = {}
        for old, new in zip(original, labels):
            if old == new:
                continue
            for typ, charset in [(4000, "utf-16-le"), (4008, "ascii")]:
                before = old.encode(charset)
                header = struct.pack("<HHI", 0, typ, len(before))
                atoms[header+before] = header+new.encode(charset)
        old_index = directory_entries(directory)
        changed = {}
        for ident, pos in old_index.items():
            old_record = record(stream, pos)
            updated = old_record
            for old, new in atoms.items():
                updated = updated.replace(old, new)
            if old_record != updated:
                changed[ident] = len(stream)
                stream.extend(updated)
        if not changed:
            raise ValueError("Source producer did not emit the labelled PowerPoint text atoms")
        new_dir = len(stream)
        tail = updated_directory(directory, edit, changed, edit_pos, new_dir, alternate)
        latest_edit = new_dir + len(record(tail, 0))
        stream.extend(tail)
        struct.pack_into("<I", user, 16, latest_edit)
        data = replace_streams(source, {"Current User": user, "PowerPoint Document": stream})
        with olefile.OleFileIO(BytesIO(data)) as result:
            saved = result.openstream("PowerPoint Document").read()
            current, = struct.unpack_from("<I", result.openstream("Current User").read(), 16)
            back, live = struct.unpack_from("<II", record(saved, current), 16)
            if back != edit_pos or directory_entries(record(saved, live)) != changed:
                raise ValueError("PowerPoint user edit does not supersede the original persist directory")
            for ident, pos in changed.items():
                stale = record(saved, old_index[ident])
                active = record(saved, pos)
                if not any(a in stale and b in active for a, b in atoms.items()) or any(a in active for a in atoms):
                    raise ValueError("Failed to verify the superseded and active PowerPoint text atoms")
        return Case(key, data, "office-slide", [[{"kind":"p", "text": v}] for v in labels],
                    producer="PowerPoint and HSLF persist writer" if alternate else "HSLF and Python persist writer")
    return interact(key, writer)

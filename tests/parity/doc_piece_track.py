"""Word 97 incremental saves and mixed-width text in native piece tables."""
import json
import re
import struct
import subprocess
from io import BytesIO
from pathlib import Path

import olefile
import pythoncom
from fixtures import Case
from interactions import build as interact
from office_track_doc import authored
from office_track_export import desktop_export
from office_track_word import _word
from win32com.storagecon import STGM_READWRITE, STGM_SHARE_EXCLUSIVE


def ids():
    return {f"DOC-{i:03}" for i in range(1, 17)}


def streams(data):
    with olefile.OleFileIO(BytesIO(data)) as storage:
        word = bytearray(storage.openstream("WordDocument").read())
        name = "1Table" if word[11] & 2 else "0Table"
        return word, bytearray(storage.openstream(name).read()), name


def replace_streams(data, values):
    memory = pythoncom.CreateILockBytesOnHGlobal()
    memory.WriteAt(0, data)
    mode = STGM_READWRITE | STGM_SHARE_EXCLUSIVE
    root = pythoncom.StgOpenStorageOnILockBytes(memory, None, mode)
    for name, raw in values.items():
        stream = root.OpenStream(name, None, mode)
        stream.SetSize(len(raw))
        stream.Write(bytes(raw))
        stream.Commit(0)
        del stream
    root.Commit(0)
    del root
    return memory.ReadAt(0, memory.Stat(1)[2])


def piece_rows(clx):
    # These Word 97 fixtures have no character formatting exceptions in their CLX.
    if clx[0] != 2 or int.from_bytes(clx[1:5], "little") != len(clx) - 5 or (len(clx)-9) % 12:
        raise ValueError("Unexpected Word piece table layout")
    count = (len(clx) - 9) // 12
    cps = struct.unpack_from(f"<{count+1}I", clx, 5)
    rows = []
    for i in range(count):
        fc, = struct.unpack_from("<I", clx, 5 + 4*(count+1) + 8*i + 2)
        compressed = bool(fc & (1 << 30))
        position = (fc & 0x3fffffff) // (2 if compressed else 1)
        rows.append((cps[i], cps[i+1], position, compressed))
    return rows


def encode(rows, alternate):
    if alternate:
        from setup_tika import JAR
        helper = Path(__file__).with_name("WordPieceTable.java")
        return subprocess.run(["java", "--class-path", str(JAR), str(helper)],
                              input=json.dumps(rows).encode(), capture_output=True, timeout=45, check=True).stdout
    plc = bytearray(struct.pack(f"<{len(rows)+1}I", *(r[0] for r in rows), rows[-1][1]))
    for _, _, offset, compressed in rows:
        fc = (offset * 2) | (1 << 30) if compressed else offset
        plc.extend(struct.pack("<HIH", 0, fc, 0))
    return b"\x02" + struct.pack("<I", len(plc)) + plc


def read_text(word, clx):
    text = []
    for first, end, offset, compressed in piece_rows(clx):
        size = (end - first) * (1 if compressed else 2)
        text.append(word[offset:offset+size].decode("ascii" if compressed else "utf-16-le"))
    return "".join(text)


def build(key):
    incremental = int(key[-3:]) <= 8
    def writer(units, alternate=False):
        lines = [("Account " + label + " 東京") if target else label
                 for target, label in units]
        source = (desktop_export(_word([{"kind": "p", "text": s} for s in lines], [], False), "docx", "doc")
                  if alternate else authored(lines))
        word, table, name = streams(source)
        # FibRgFcLcb97.fcClx/lcbClx in these Word 97 FIBs.
        old_offset, old_len = struct.unpack_from("<II", word, 0x1a2)
        template = table[old_offset:old_offset+old_len]
        seed, = piece_rows(template)
        full_text = "\r".join(lines) + "\r"
        if seed[3] or read_text(word, template) != full_text:
            raise ValueError("Expected the independently produced document to have one UTF-16 piece")
        rows, previous = [], []
        replacements = []
        cursor = 0
        for match in re.finditer(r"Account North\d+", full_text):
            start, end = match.span()
            if start != cursor:
                unchanged = (cursor, start, seed[2]+2*cursor, False)
                rows.append(unchanged)
                previous.append(unchanged)
            offset = seed[2] + 2*start
            value = match.group().encode("ascii")
            if incremental:
                # A compressed first save leaves free bytes before the next Unicode piece.
                # Preserve the old bytes and PLC while publishing the replacement PLC.
                word[offset:offset+len(value)] = value.replace(b"North", b"South")
                previous.append((start, end, offset, True))
                offset += len(value)
            replacements.append((offset, value))
            rows.append((start, end, offset, True))
            cursor = end
        unchanged = (cursor, len(full_text), seed[2]+2*cursor, False)
        rows.append(unchanged)
        previous.append(unchanged)
        if incremental:
            previous_clx = encode(previous, alternate)
            previous_offset = len(table)
            table.extend(previous_clx)
            struct.pack_into("<II", word, 0x1a2, previous_offset, len(previous_clx))
            source = replace_streams(source, {"WordDocument": word, name: table})
            flags, = struct.unpack_from("<H", word, 10)
            saves = 0xf0 if struct.unpack_from("<H", word, 2)[0] >= 0xd9 else 0x10
            struct.pack_into("<H", word, 10, (flags & ~0xf0) | saves | 4)
        for offset, value in replacements:
            word[offset:offset+len(value)] = value
        current = encode(rows, alternate)
        struct.pack_into("<II", word, 0x1a2, len(table), len(current))
        table.extend(current)
        data = replace_streams(source, {"WordDocument": word, name: table})
        saved, saved_table, _ = streams(data)
        fc, size = struct.unpack_from("<II", saved, 0x1a2)
        active = saved_table[fc:fc+size]
        if read_text(saved, active) != full_text or {row[3] for row in piece_rows(active)} != {True, False}:
            raise ValueError("Live Word pieces do not reconstruct the source paragraph")
        if incremental and (not saved[10] & 4 or read_text(saved, saved_table[previous_offset:fc])
                            != full_text.replace("Account North", "Account South")):
            raise ValueError("Missing superseded Word text or inactive piece table")
        return Case(key, data, "office-doc", {"lines": lines, "rows": []},
                    producer="Microsoft Word and POI PlexOfCps" if alternate else "HWPF and Python CLX writer")
    return interact(key, writer)

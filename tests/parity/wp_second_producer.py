"""Rebuild or verify the local WordPerfect exports for independent producer checks."""

import argparse
import json
import re
import subprocess
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory

SUPPORTED = set(range(8, 161, 8))
HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "wp6_sources.json").read_bytes())
CACHE = HERE.parents[1] / ".runtime/parity/wp6-producer"


def checked(filename, data):
    if sha256(data).hexdigest() != MANIFEST["sha256"][filename]:
        raise ValueError("Unexpected digest for " + filename)
    return data


def sources():
    for filename, body in MANIFEST["bodies"].items():
        if not re.fullmatch(r"WPD-[0-9]{3}\.fodt", filename):
            raise ValueError(filename)
        xml = MANIFEST["template"].format(body=body).encode("utf-8")
        yield filename, checked(filename, xml)


def export(number):
    filename = f"WPD-{number:03}.wpd"
    path = CACHE / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing {filename}. See tests/parity/README.md for local WP6 setup.")
    return checked(filename, path.read_bytes())


def generate(executable, builder):
    # The pinned test helper imports just this constant from a larger TypeScript
    # module. The local adapter supplies the fixed WP6 index record size.
    original = builder.read_bytes().replace(b"\r\n", b"\n")
    if sha256(original).hexdigest() != MANIFEST["documents_js"]["builder_sha256"]:
        raise ValueError("Use the pinned documents.js build-wpd.ts from wp6_sources.json")
    adapted = original.replace(b'import { WPD_INDEX_RECORD_SIZE } from "../container/prefix";',
                               b'const WPD_INDEX_RECORD_SIZE = 14;')
    with TemporaryDirectory() as tmp:
        temp = Path(tmp)
        (temp / "build-wpd.ts").write_bytes(adapted)
        (temp / "wp_codecs_cases.mts").write_bytes((HERE / "wp_codecs_cases.mts").read_bytes())
        subprocess.run(["node", "wp_codecs_cases.mts", tmp], cwd=temp, check=True)
        for name, xml in sources():
            (temp / name).write_bytes(xml)
            subprocess.run([executable, "--wp6", name, Path(name).with_suffix(".wpd")], cwd=temp, check=True)
        # A producer version or settings mismatch must leave the cache untouched.
        outputs = {}
        for n in sorted(SUPPORTED):
            name = f"WPD-{n:03}.wpd"
            outputs[name] = checked(name, (temp / name).read_bytes())
            verify(n, outputs[name])
            if (CACHE / name).exists():
                export(n)
        CACHE.mkdir(parents=True, exist_ok=True)
        for name, data in outputs.items():
            if not (CACHE / name).exists():
                with (CACHE / name).open("xb") as output:
                    output.write(data)


def controls(body):
    """Yield complete variable-length function groups, skipping their payload bytes."""
    pos = 0
    while pos < len(body):
        code = body[pos]
        if 0xd0 <= code <= 0xef:
            size, = unpack_from("<H", body, pos + 2)
            end = pos + size
            if size < 8 or end > len(body) or body[end - 1] != code or body[end-3:end-1] != body[pos+2:pos+4]:
                raise ValueError("Invalid WordPerfect function framing")
            yield pos, end, body[pos:end]
            pos = end
        elif code in (0xf0, 0xf2, 0xf3):
            pos += 4 if code == 0xf0 else 3
        else:
            pos += 1


def packet(data, record, typ=8, n=0):
    if not record[4] & 128 or record[5] <= n:
        return b""
    ref, = unpack_from("<H", record, 6+2*n)
    index = unpack_from("<H", data, 14)[0] or 16
    if not 0 < ref < unpack_from("<H", data, index + 2)[0]:
        return b""
    offset = index + 14 * ref
    if data[offset + 1] != typ:
        return b""
    size, pos = unpack_from("<II", data, offset + 6)
    return data[pos:pos + size]


def verify(number, data):
    body = data[unpack_from("<I", data, 4)[0]:]
    before, after = b"BEFORE\x80ledger\xcc", b"AFTER\x80ledger\xcc"
    left = body.index(before) + len(before)
    middle = body[left:body.index(after, left)]
    groups = list(controls(middle))
    # Represent functions by their leading group/subgroup, retaining the surrounding text.
    chunks = []
    start = 0
    for pos, end, rec in groups:
        chunks.extend((middle[start:pos], rec[:2]))
        start = end
    compact = b"".join(chunks) + middle[start:]
    if number == 8:
        ok = middle == b"Caf\xf0\x29\x01\xf0\x80North47\xcc"
    elif number == 16:
        ok = middle == b"Book\x82keeper\x80North47\xcc"
    elif number == 24:
        ok = middle == b"AB\x84North47\xcc"
    elif number == 32:
        ok = middle == b"Before\x80North47\xccEnd\x80North47\xcc"
    elif number == 40:
        ok = (len(groups) == 2 and all(rec[:2] == b"\xd3\x05" for _, _, rec in groups)
              and groups[0][2][7] == 2 and groups[1][2][7] == 0
              and middle[groups[0][1]:groups[1][0]].rstrip(b"\xcc") == b"North47")
    elif number == 48:
        ok = re.fullmatch(b"West\xe0[\x00\x02]North47\xe0[\x00\x02]East\xcc", compact)
    elif number == 56:
        ok = (compact == b"\xd6\x01Body\x80North47\xcc" and b"North47\xcc" in packet(data, groups[0][2]))
    elif number == 64:
        ok = compact == b"Pre\xd4\x1bNorth47\xd4\x1b\xcc" and groups[0][2] != groups[1][2]
    elif number == 80:
        ok = compact.startswith(b"Pre\xd4\x1a\xf0\x29\x01\xf0North47")
    elif number in (88, 96, 160):
        headings = []
        for i, (_, end, rec) in enumerate(groups):
            if rec[:2] == b"\xdd\x0a" and i + 1 < len(groups):
                following, _, close = groups[i+1]
                field = 8 + 2 * rec[5]
                if close[:2] == b"\xdd\x0b" and packet(data, rec, 0x30):
                    headings.append((rec[field+2] - 67, middle[end:following].replace(b"\x80", b" ")))
        if number == 88:
            ok = headings == [(1,b"North47"),(2,b"West"),(3,b"Summary"),(2,b"East"),(3,b"Summary")]
        elif number == 160:
            ok = (headings == [(1,b"Empty North47"),(1,b"Full North47")]
                  and compact.endswith(b"\xdd\x0b\xccBody\x80North47\xcc"))
        else:
            expected = b"\xd8\x06" + b"".join(b"\xda\x0c"+s+b"\xda\x0d.\x80North47\x80item\x80"+s+b"\xcc"
                                               for s in (b"1", b"2"))
            ok = (headings == [(1,b"West North47"),(1,b"East North47")]
                  and compact.count(expected) == 2 and all(
                      rec[7:11] == b"\x01\x00\x01\x00" for _, _, rec in groups if rec[:2] == b"\xd8\x06"))
    elif number == 104:
        ok = (compact == b"Before\x80North47\xd7\x00\xd7\x01\x80after\xcc"
              and b"Note\x80North47" in packet(data, groups[0][2]))
    elif number == 120:
        ok = re.fullmatch(b"Pre\xf2(.)\xf2North47\xf3\\1\xf3\xf2(.)\xf2End\xf3\\2\xf3\xcc",
                          middle, re.DOTALL)
    elif number == 128:
        ok = (compact in (b"North47\xcc", b"\xd6\x01North47\xcc") and any(b"North47" in packet(data, rec)
              for _, _, rec in controls(body) if rec[:2] in (b"\xd6\x00", b"\xd6\x01")))
    elif number == 136:
        ok = (compact == b"\xd4\x34Open\x80North47\xd4\x35\xcc"
              and packet(data, groups[0][2], 7) == b"https://example.org/reports/North47\0"
              and packet(data, groups[0][2], 23, 1) == b"\0\0")
    elif number == 152:
        ok = middle == b"Left\x80North47\xc7Right\x80North47\xcc"
    else:
        table_count = 2 if number == 144 else 1
        ok = (compact.count(b"\xd4\x2a") == compact.count(b"\xd0\x11") == table_count)
        if number == 72:
            ok &= b"West\xd0\x0aNorth47\xccSecond\xd0\x11" in compact
        elif number == 112:
            ok &= b"West\x80North47\xd0\x0a\xd0\x0aEast\x80North47\xd0\x11" in compact
        elif number == 144:
            ok &= (b"West\xd0\x0aNorth47\xd0\x11Caption\x80North47\xcc\xd4\x2a" in compact
                   and compact.endswith(b"East\xd0\x0aNorth47\xd0\x11"))
        else:
            raise ValueError(number)
    if not ok:
        raise ValueError(f"Missing native feature in WPD-{number:03}")


def independent_case(case, alternate):
    number = int(case.id[-3:])
    producer = "Corel WPFF field-table writer"
    data = case.data
    if alternate:
        data = export(number)
        producer = MANIFEST["producer"][case.id + ".wpd"]
    verify(number, data)
    return replace(case, data=data, producer=producer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="verify existing local exports offline")
    mode.add_argument("--generate", type=Path, metavar="BUILD-WPD.TS", help="path to the pinned documents.js helper")
    parser.add_argument("--odt2wp6", type=Path, help="path to the pinned odt2wp6 executable")
    args = parser.parse_args()
    if args.generate:
        generate(args.odt2wp6.resolve() if args.odt2wp6 else "odt2wp6", args.generate)
    for number in sorted(SUPPORTED):
        verify(number, export(number))
    print(f"Verified {len(SUPPORTED)} local WordPerfect exports")

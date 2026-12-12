"""Recover WP6 table boundaries and referenced text packets alongside Tika's text."""

import re
import struct
import subprocess
from pathlib import Path
from secrets import token_hex

from setup_tika import JAR

from .common import table
from .textual import html_elements


def groups(data, *, include_undo=False):
    """Visit complete function gates. Payload bytes are never parsed as controls."""
    pos = 0
    fixed = (4, 5, 3, 3, 3, 3, 4, 4, 4, 5, 5, 6, 6, 8, 8)
    while pos < len(data):
        code = data[pos]
        if code < 0xd0:
            pos += 1
            continue
        if code == 0xff or (code == 0xf1 and not include_undo):
            raise ValueError("Unsupported WordPerfect revision or reserved control")
        if code < 0xf0:
            size, = struct.unpack_from("<H", data, pos + 2)
            end = pos + size
            if size < 8 or data[end-3:end-1] != data[pos+2:pos+4]:
                raise ValueError("Invalid WordPerfect function length")
        else:
            end = pos + fixed[code - 0xf0]
        if end > len(data) or data[end-1] != code:
            raise ValueError("Unclosed WordPerfect function")
        yield pos, end, code, data[pos+1]
        pos = end


def active_body(body):
    """Remove WP6 undo history before interpreting active text and table boundaries."""
    if b"\xf1" not in body:
        return None
    output = bytearray()
    previous = depth = 0
    for start, end, group, sub in groups(body, include_undo=True):
        if group != 0xf1:
            continue
        if sub not in (0,1,2,3):
            raise ValueError("Unknown WordPerfect undo marker")
        if not depth:
            output.extend(body[previous:start])
        if sub == 0:
            depth += 1
        elif sub == 1:
            if not depth:
                raise ValueError("Unmatched WordPerfect undo marker")
            depth -= 1
        previous = end
    if depth:
        raise ValueError("Unclosed WordPerfect undo history")
    if previous:
        output.extend(body[previous:])
        return output
    return None


def packet(data, body_offset, packet_id, kind):
    index = struct.unpack_from("<H", data, 14)[0] or 16
    count, = struct.unpack_from("<H", data, index + 2)
    entry = index + 14 * packet_id
    if not 0 < packet_id < count or entry + 14 > body_offset or data[entry+1] != kind:
        raise ValueError("Invalid WordPerfect text packet reference")
    size, pos = struct.unpack_from("<II", data, entry+6)
    if pos + size > body_offset:
        raise ValueError("Invalid WordPerfect text packet bounds")
    return memoryview(data)[pos:pos+size]


def packet_text(data, body_offset, packet_id):
    raw = packet(data, body_offset, packet_id, 8)
    size = len(raw)
    blocks, offset = struct.unpack_from("<HI", raw)
    if not blocks or not 6 + 4 * blocks <= offset <= size:
        raise ValueError("Invalid WordPerfect text block directory")
    lengths = struct.unpack_from(f"<{blocks}I", raw, 6)
    if sum(lengths) > size - offset:
        raise ValueError("Invalid WordPerfect text blocks")
    result = []
    for length in lengths:
        result.append(raw[offset:offset+length])
        offset += length
    return b"\xcc".join(result)


def note_body(data):
    # The generated display number is a separate field from the author's note.
    start = None
    prefix_end = 0
    for pos, end, group, sub in groups(data):
        if start is None and pos != prefix_end:
            break
        if group == 0xe0 and start is None:
            prefix_end = end
        elif group == 0xda and sub in (14, 16) and start is None:
            start = (sub, end)
        elif start is not None and group == 0xda and sub == start[0] + 1:
            display = data[start[1]:pos]
            if display and display.isascii() and display.isalnum():
                return data[end:], display.decode("ascii")
            break
        else:
            break
    return data, ""


def paragraph_metadata(raw, records, data, offset):
    for i, (pos, end, group, sub) in enumerate(records):
        if (group, sub) == (0xdd, 10) and raw[pos+4] & 128:
            field = pos + 8 + 2 * raw[pos+5]
            if field + 3 <= end - 3 and 68 <= raw[field+2] <= 75:
                return {"type":"heading", "level":raw[field+2]-67}
        if (group, sub) == (0xda, 12) and i+1 < len(records):
            close, _, group2, sub2 = records[i+1]
            number = raw[end:close]
            if (group2, sub2) == (0xda, 13) and number.isdigit() and len(number) <= 9:
                return {"type":"list_item", "list_ordinal":int(number)}
        # Keep the destination for a complete linked paragraph. Local files
        # and macro actions have different semantics from a web URL.
        if (group, sub) == (0xd4, 52) and raw[pos+4] & 128 and raw[pos+5] == 2:
            # A document's initial style may precede its first visible text.
            if sum(b-a for a,b,_,_ in records[:i]) != pos:
                continue
            if raw[pos+12:pos+13] != b"\x01" or records[-1][2:] != (0xd4, 53) or records[-1][1] != len(raw):
                continue
            file_id, bookmark_id = struct.unpack_from("<HH", raw, pos+6)
            dest = bytes(packet(data, offset, file_id, 7))
            bookmark = bytes(packet(data, offset, bookmark_id, 23))
            if re.fullmatch(rb"https?://[!-~]+\x00", dest) and not any(bookmark):
                return {"href":dest[:-1].decode("ascii")}
    return {}


def styled_paragraphs(raw, data, offset):
    """Split at real paragraph boundaries outside function payloads."""
    previous = start = 0
    records = []
    for pos, end, group, sub in groups(raw):
        for match in re.finditer(b"\xcc", raw[previous:pos]):
            stop = previous + match.start()
            yield raw[start:stop], paragraph_metadata(raw[start:stop], records, data, offset)
            start, records = stop + 1, []
        if len(records) >= 4096:
            raise ValueError("WordPerfect paragraph exceeds function limit")
        records.append((pos-start, end-start, group, sub))
        previous = end
    for fragment in raw[previous:].split(b"\xcc"):
        stop = previous + len(fragment)
        yield raw[start:stop], paragraph_metadata(raw[start:stop], records, data, offset)
        start = previous = stop + 1
        records = []


def section(data, start):
    """Read a length-prefixed WP6 box field without crossing its parent."""
    size, = struct.unpack_from("<H", data, start)
    end = start + 2 + size
    if end > len(data):
        raise ValueError("Incomplete WordPerfect box field")
    return data[start+2:end], end


def boxed_table(data, offset, record):
    # DF01 references the 0x41 template followed by a 0x08 text packet when
    # its explicit text-rendering override enables a content prefix ID.
    if record[4] & 0xc0 != 0x80 or record[5] != 2:
        return None
    template_id, content_id = struct.unpack_from("<HH", record, 6)
    try:
        native, _ = section(record[:-3], 10)
        override_wrap, _ = section(native, 14)
        overrides, _ = section(override_wrap, 0)
        if overrides[:2] != b"\0\x20":
            return None
        content, _ = section(overrides, 2)
        if content[:2] != b"\0\x20":
            return None
        text_override, _ = section(content, 2)
        if len(text_override) < 4 or text_override[:2] != b"\0\x80" or not text_override[2] & text_override[3] & 1:
            return None
        template = packet(data, offset, template_id, 0x41)
        children, = struct.unpack_from("<H", template)
        contents, _ = section(template, 2 + children * 2)
        position = 0
        for _ in range(3):
            _, position = section(contents, position)
        settings, _ = section(contents, position)
        if len(settings) < 3 or settings[1] != 1:
            return None
        body = bytes(packet_text(data, offset, content_id))
        if len(body) > 1024 * 1024 or b"\xd4\x2a" not in body:
            return None
        plan = layout(data[:offset] + body, offset, boxes=False)
    except (ValueError, IndexError, struct.error):
        return None
    if plan:
        spans, order, stories, metadata = plan
        if len(order) == 3 and isinstance(order[1], list) and not (spans[order[0]] or spans[order[2]] or stories or metadata):
            return content_id, [[spans[cell] for cell in row] for row in order[1]]
    return None


def layout(data, offset, *, boxes=True):
    body = data[offset:]
    style_codes = (b"\xdd\x0a", b"\xda\x0c", b"\xd4\x34")
    if not any(key in body for key in (b"\xd4\x2a", b"\xd6", b"\xd7", b"\xdf\x01", *style_codes)):
        return None
    spans, order, stories = [], [], []
    start = 0
    rows = None
    columns = 0
    first_row = False
    story_size = 0

    def span(raw):
        if len(spans) >= 4096:
            raise ValueError("WordPerfect layout exceeds segment limit")
        spans.append(raw)
        return len(spans) - 1

    for pos, end, group, sub in groups(body):
        if boxes and (group, sub) == (0xdf, 1) and rows is None and (pos == start or body[pos-1] == 0xcc):
            nested = boxed_table(data, offset, body[pos:end])
            if nested:
                packet_id, raw_rows = nested
                order.append(span(body[start:pos]))
                order.append((packet_id, offset+pos, [[span(cell) for cell in row] for row in raw_rows]))
                start = end
        if group in (0xd6, 0xd7):
            kind = ({0:"header", 1:"header", 2:"footer", 3:"footer"} if group == 0xd6
                    else {0:"footnote", 2:"endnote"}).get(sub)
            if kind and body[pos+4] & 128 and body[pos+5]:
                packet_id, = struct.unpack_from("<H", body, pos+6)
                raw = packet_text(data, offset, packet_id)
                story_size += len(raw)
                if story_size > 8 * 1024 * 1024:
                    raise ValueError("WordPerfect stories exceed layout limit")
                raw, number = note_body(raw) if group == 0xd7 else (raw, "")
                stories.append((kind, packet_id, pos, span(raw), number))
        if group == 0xd4 and sub == 42:
            if rows is not None:
                raise ValueError("Nested WordPerfect table")
            order.append(span(body[start:pos]))
            rows, columns, first_row = [[]], 0, True
            start = None
        elif rows is not None and group == 0xd4 and sub == 44:
            columns += 1
        elif rows is not None and group == 0xd4 and sub == 43:
            start = end
        elif rows is not None and group == 0xd0 and 10 <= sub <= 19:
            if start is None or not columns:
                raise ValueError("Incomplete WordPerfect table definition")
            if 11 <= sub <= 16 and first_row and start == pos:
                start, first_row = end, False
                continue
            rows[-1].append(span(body[start:pos]))
            start, first_row = end, False
            if sub != 10:
                # A merged title cell can occupy an entire multi-column row.
                if len(rows[-1]) > columns:
                    raise ValueError("WordPerfect table exceeds its defined column count")
                if sub <= 16:
                    rows.append([])
                else:
                    order.append(rows)
                    rows = None
    if rows is not None:
        raise ValueError("Unclosed WordPerfect table")
    order.append(span(body[start:]))
    styled_order, metadata = [], {}
    for item in order:
        if not isinstance(item, int) or not any(code in spans[item] for code in style_codes):
            styled_order.append(item)
            continue
        # Leave ordinary paragraphs in their original span unless this body
        # chunk contains semantic codes. Preserve the normal Tika output when
        # the only style is WP's ubiquitous initial document style.
        parts = []
        for text, meta in styled_paragraphs(spans[item], data, offset):
            if text:
                if len(parts) >= 4096:
                    raise ValueError("WordPerfect paragraph limit")
                parts.append((text, meta))
        if any(meta for _, meta in parts):
            spans[item] = b""
            for text, meta in parts:
                idx = span(text)
                styled_order.append(idx)
                if meta:
                    metadata[idx] = meta
        else:
            styled_order.append(item)
    if not stories and not metadata and all(isinstance(i, int) for i in order):
        return None
    return spans, styled_order, stories, metadata


def enrich(data, original, folder):
    if (len(data) < 30 or len(data) > 16 * 1024 * 1024 or data[:4] != b"\xffWPC"
            or data[9:11] != b"\x0a\x02" or data[12:14] != b"\0\0"):
        return original
    offset, = struct.unpack_from("<I", data, 4)
    if not 16 <= offset <= len(data):
        return original
    active = active_body(data[offset:])
    if active is not None:
        data = bytearray(data[:offset]) + active
        if struct.unpack_from("<H", data, 14)[0] >= 24:
            struct.pack_into("<I", data, 20, len(data))
        path = Path(folder) / "active.wpd"
        path.write_bytes(data)
        proc = subprocess.run(["java", "-Xmx192m", "-jar", str(JAR), "-x", str(path)],
                              capture_output=True, timeout=40, check=True)
        original = list(html_elements(proc.stdout.decode("utf-8")))
    if b"\xe1\x24" in data[offset:]:
        references = character_references(data[offset:])
        if references:
            # Tika knows the legacy display fallback. Render a marked copy so the
            # Unicode reference can be restored at the same position in its XHTML.
            marker = "AIDocPrepChar" + token_hex(16)
            view = bytearray(data[:offset])
            source = memoryview(data)[offset:]
            last = 0
            replacements = {}
            for i, (start, end, value) in enumerate(references):
                token = f"{marker}{i}X"
                view.extend(source[last:start])
                view.extend(token.encode("ascii"))
                replacements[token] = value
                last = end
            view.extend(source[last:])
            if struct.unpack_from("<H", view, 14)[0] >= 24:
                struct.pack_into("<I", view, 20, len(view))
            path = Path(folder) / "characters.wpd"
            path.write_bytes(view)
            proc = subprocess.run(["java", "-Xmx192m", "-jar", str(JAR), "-x", str(path)],
                                  capture_output=True, timeout=40, check=True)
            markup = proc.stdout.decode("utf-8")
            pattern = re.compile(marker + r"\d+X")
            if set(pattern.findall(markup)) == replacements.keys():
                marked_body = list(html_elements(markup))
                items = enrich_layout(view, offset, marked_body, folder)
                def restore(value):
                    if isinstance(value, str):
                        return pattern.sub(lambda m: replacements[m[0]], value)
                    if isinstance(value, list):
                        return [restore(v) for v in value]
                    if isinstance(value, dict):
                        return {k: restore(v) for k, v in value.items()}
                    return value
                return restore(items)
    try:
        return enrich_layout(data, offset, original, folder)
    except (ValueError, IndexError, struct.error, OSError, subprocess.SubprocessError):
        return original


def character_references(body):
    """WPFF E124/E125 encloses a legacy rendering of an SGML character reference."""
    found = []
    opening = None
    for pos, end, group, sub in groups(body):
        if group == 0xe1 and sub == 0x24:
            opening = None
            if (end-pos >= 16 and body[pos+4] == 3 and body[pos+5:pos+7] == b"\x06\0"
                    and body[pos+8] in (0, 1)):
                value, = struct.unpack_from("<I", body, pos+9)
                if 32 <= value <= 0x10ffff and not 0xd800 <= value <= 0xdfff:
                    opening = pos, end, chr(value), body[pos+7]
        elif (opening and (group, sub) == (0xe1, 0x25)
              and (pos == opening[1] or body[opening[1]:pos] == bytes([opening[3]]))):
            found.append((opening[0], end, opening[2]))
            opening = None
            if len(found) > 65536:
                raise ValueError("WordPerfect character reference limit")
        else:
            opening = None
    return found


def restore_split_paragraphs(data, elements):
    # Tika splits unbroken WordPerfect text into 4096-character paragraphs.
    # Join only fragments that match a single printable source run exactly.
    maximum = 4096
    if not any(el["type"] == "paragraph" and len(el["text"]) == maximum for el in elements):
        return elements
    if data[:4] != b"\xffWPC" or len(data) < 16:
        return elements
    offset, = struct.unpack_from("<I", data, 4)
    paragraphs = {}
    for match in re.compile(rb"[\x21-\x7e]{4097,}").finditer(data, offset):
        if data[match.end():match.end() + 1] != b"\xcc":
            continue
        source = match[0].decode("ascii")
        paragraphs.setdefault(source[:maximum], []).append(source)
    if not paragraphs:
        return elements
    repaired = []
    index = 0
    while index < len(elements):
        first = elements[index]
        index += 1
        joined = first
        if first["type"] == "paragraph" and "runs" not in first:
            for source in paragraphs.get(first["text"], []):
                next_index, end = index, maximum
                while end < len(source) and next_index < len(elements):
                    piece = elements[next_index]
                    if (piece["type"] != "paragraph" or "runs" in piece or piece.get("part") != first.get("part")
                            or not piece["text"] or not source.startswith(piece["text"], end)):
                        break
                    end += len(piece["text"])
                    next_index += 1
                if end == len(source):
                    joined, index = dict(first, text=source), next_index
                    break
        repaired.append(joined)
    return repaired


def enrich_layout(data, offset, original, folder):
    plan = layout(data, offset)
    if not plan:
        return original
    spans, order, stories, metadata = plan
    # Let the same Tika character decoder render every native span. A new
    # paragraph delimits each span, including empty cells and repeated values.
    mark = "AIDocPrep" + token_hex(16)
    separator = b"\xcc" + mark.encode("ascii") + b"\xcc"
    view = bytearray(data[:offset]) + separator.join(spans) + b"\xcc"
    if struct.unpack_from("<H", data, 14)[0] >= 24:
        struct.pack_into("<I", view, 20, len(view))
    path = Path(folder) / "layout.wpd"
    path.write_bytes(view)
    proc = subprocess.run(["java", "-Xmx192m", "-Dfile.encoding=UTF-8", "-jar", str(JAR), "-x", str(path)],
                          capture_output=True, timeout=40, check=True)
    decoded = [[]]
    for element in html_elements(proc.stdout.decode("utf-8")):
        if element["text"] == mark:
            decoded.append([])
        else:
            decoded[-1].append(element)
    if len(decoded) != len(spans):
        return original
    output, transcript = [], []
    for item in order:
        if isinstance(item, int):
            transcript.extend(e["text"] for e in decoded[item])
            parts = decoded[item]
            if metadata.get(item) and len(parts) == 1:
                element = dict(parts[0])
                meta = metadata[item]
                if "href" in meta:
                    runs = element.get("runs") or [{"text":element["text"]}]
                    element["runs"] = [dict(r, href=meta["href"]) for r in runs]
                elif meta.get("type") == "list_item":
                    prefix = re.match(r"^" + str(meta["list_ordinal"]) + r"[.)]\s+", element["text"])
                    if prefix:
                        element.update(meta, text=element["text"][prefix.end():])
                        element.pop("runs", None)
                else:
                    element.update(meta)
                parts = [element]
            output.extend(parts)
        else:
            fields = {}
            rows = item
            if isinstance(item, tuple):
                packet_id, source_offset, rows = item
                fields = {"part": "text_box", "packet_id": packet_id, "source_offset": source_offset}
            grid = [["\n".join(e["text"] for e in decoded[cell]) for cell in row] for row in rows]
            output.append(dict(table(grid), **fields))
            if not fields:
                transcript.extend(value for row in grid for value in row)
    def words(values):
        return " ".join(" ".join(values).split())
    if words(transcript) != words(e["text"] for e in original):
        return original
    if not metadata and all(isinstance(item, int) for item in order):
        output = list(original)
    for kind, packet_id, pos, i, number in stories:
        fields = {"part":kind, "packet_id":packet_id, "source_offset":offset+pos}
        if number:
            fields["note_number"] = number
        output.extend(dict(e, **fields) for e in decoded[i])
    return output

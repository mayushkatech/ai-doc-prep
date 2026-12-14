import base64
import re
import zipfile
from email import policy
from email.parser import BytesParser
from itertools import groupby

from .common import STANDARD_BYTES, archive, decode


def zip_members(data, report, child):
    with archive(data) as z:
        for index, info in enumerate(z.infolist()):
            if index >= 100:
                report.skip("Stopped after the first 100 ZIP entries.")
                break
            if info.is_dir():
                continue
            if info.flag_bits & 1:
                report.skip(f"Encrypted ZIP entry: {info.filename}.")
                continue
            if info.file_size > 20 * 1024 * 1024:
                report.skip(f"ZIP entry exceeds 20 MB: {info.filename}.")
                continue
            try:
                blob = z.read(info)
            except (RuntimeError, NotImplementedError, OSError, zipfile.BadZipFile) as exc:
                report.skip(f"Unreadable ZIP entry {info.filename}: {exc}")
                continue
            yield from child(info.filename, blob)


def email_elements(data, report, child):
    message = BytesParser(policy=policy.default).parsebytes(data)
    transfer_wrappers = set()
    headers = {k: str(message[k]) for k in ("From", "To", "Cc", "Date", "Subject") if message[k]}
    if headers:
        yield {"type": "message_headers", "text": "\n".join(f"{k}: {v}" for k, v in headers.items()), "headers": headers}
    def body_text(part):
        raw = part.get_payload(decode=True) or b""
        try:
            return raw.decode(part.get_content_charset() or "utf-8")
        except (UnicodeError, LookupError):
            report.warnings.append("Used a fallback encoding for the email body.")
            return decode(raw)[0]

    def content(part, excluded=frozenset()):
        mime = part.get_content_type()
        if mime == "message/rfc822":
            nested = part.get_payload()
            if isinstance(nested, list) and nested:
                name = part.get_filename() or "forwarded.eml"
                inner = nested[0]
                if part.get("Content-Transfer-Encoding", "").strip().lower() == "base64":
                    # The email package treats the transfer text as a headerless child.
                    # Decode it before re-entering the real message reader.
                    transfer_wrappers.add(inner)
                    encoded = inner.get_payload(decode=True) or b""
                    try:
                        payload = base64.b64decode(b"".join(encoded.split()), validate=True)
                    except ValueError:
                        report.skip(f"Unreadable base64 email attachment: {name}.")
                        return
                else:
                    payload = inner.as_bytes(policy=policy.default)
                yield from child(name, payload)
            return
        if part.is_multipart():
            if mime in {"message/disposition-notification", "message/delivery-status"}:
                # The email package parses each report block as a message
                # whose headers carry the data, often with an empty body.
                for index, block in enumerate(part.iter_parts(), 1):
                    fields = [f"{key}: {value}" for key, value in block.items()]
                    if fields:
                        yield {"type": "record", "text": "\n".join(fields),
                               "report_type": mime, "report_block": index}
                    if block.get_payload():
                        yield from content(block, excluded)
                return
            if mime == "multipart/related":
                start = part.get_param("start")
                root = next((item for item in part.iter_parts() if item.get("Content-ID") == start), None) if start else None
                if root is not None:
                    # An explicit related root describes the visible body.
                    # Children with attachment metadata or non-text media
                    # remain eligible, including inline images.
                    for item in part.iter_parts():
                        if (item is root or item.get_filename() or item.get_content_disposition()
                                or not item.get_content_type().startswith("text/")):
                            yield from content(item, excluded)
                    return
            if mime == "multipart/alternative":
                plain = part.get_body(preferencelist=("plain",))
                html = part.get_body(preferencelist=("html",))
                if plain is not None and html is not None:
                    from .textual import html_elements
                    rich = list(html_elements(body_text(html)))
                    use_html = rich and (not body_text(plain).strip() or
                                         any(e.get("runs") or e["type"] != "paragraph" for e in rich))
                    excluded = excluded | {plain if use_html else html}
            for item in part.iter_parts():
                yield from content(item, excluded)
            return
        if part in excluded:
            return
        transfer = (part.get("Content-Transfer-Encoding") or "").strip().lower()
        if transfer not in {"", "7bit", "8bit", "binary", "base64", "quoted-printable"}:
            name = part.get_filename() or mime
            report.skip(f"Unsupported transfer encoding for MIME part {name}: {transfer}.")
            return
        if part.get_filename() or part.get_content_disposition() == "attachment" or not mime.startswith("text/"):
            name = part.get_filename() or str(part.get("Content-ID") or mime.replace("/", ".")).strip("<>")
            payload = part.get_payload(decode=True) or b""
            charset = part.get_content_charset()
            if mime.startswith("text/") and charset and len(payload) <= STANDARD_BYTES:
                try:
                    text = payload.decode(charset)
                    # An XML reader follows the declaration when reading the
                    # normalized bytes. Keep it consistent with the encoding.
                    if text.startswith("<?xml"):
                        text = re.sub(r"""^(<\?xml\s[^?>]*?\sencoding\s*=\s*)["'][^"']+["']""",
                                      r'\1"UTF-8"', text, count=1)
                    payload = text.encode("utf-8")
                except (LookupError, ValueError):
                    report.skip(f"Could not use declared charset for {name}. Tried automatic detection.")
            yield from child(name, payload)
        elif mime == "text/html":
            from .textual import html_elements
            yield from html_elements(body_text(part))
        else:
            for quoted, lines in groupby(body_text(part).splitlines(), lambda line: line.lstrip().startswith(">")):
                for block in re.split(r"\n[ \t]*\n", "\n".join(lines)):
                    if block.strip():
                        yield {"type": "quoted_reply" if quoted else "paragraph", "text": block.strip("\n")}

    yield from content(message)
    if any(p.defects for p in message.walk() if p not in transfer_wrappers):
        report.skip("The MIME structure or transfer encoding was malformed; readable parts were retained.")

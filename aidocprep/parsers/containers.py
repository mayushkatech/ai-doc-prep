import base64
import re
import zipfile
from email import policy
from email.parser import BytesParser
from itertools import groupby, zip_longest

from .common import STANDARD_BYTES, archive, decode, text_encoding
from .markup_encoding import decode_markup


def _html_notice(elements):
    """Recognize a short instruction to open the HTML version, never a whole thread."""
    if len(elements) != 1 or elements[0]["type"] != "paragraph":
        return False
    text = elements[0]["text"]
    if len(text) > 240:
        return False
    return bool(re.fullmatch(
        r"(?:please )?(?:(?:view|read|open|display|see) (?:this (?:e-?mail|message) )?"
        r"(?:in|using|with) (?:an? |your )?html(?:[- ](?:capable|enabled|compatible))?"
        r"(?: (?:e-?mail |mail )?(?:client|reader|viewer|browser))?"
        r"|this (?:e-?mail|message) (?:is|was sent) in html(?: format)?(?: only)?)[.!]?",
        " ".join(text.casefold().split()),
    ))


def _prefer_html(simple, rich, report):
    """Choose one usable representation and surface disagreements without exposing the body."""
    if _html_notice(rich):
        return False
    formatted = any(e.get("runs") or e["type"] != "paragraph" for e in rich)

    def words(elements):
        for element in elements:
            for match in re.finditer(r"\S+", element["text"]):
                yield match[0]

    # Compare without materializing every word of both bodies. Preserve a
    # longer version if one view ends early, and prefer plain quoted replies
    # over a different unformatted HTML view.
    for plain_word, html_word in zip_longest(words(simple), words(rich)):
        if plain_word != html_word:
            if plain_word is None or html_word is None:
                use_html = plain_word is None
            else:
                # A generic one-paragraph HTML view can accompany a longer
                # plain message. Keep the detailed view when neither has markup.
                plain_size = sum(len(e["text"].strip()) for e in simple)
                html_size = sum(len(e["text"].strip()) for e in rich)
                use_html = formatted or (html_size >= plain_size and
                                         not any(e["type"] == "quoted_reply" for e in simple))
            break
    else:
        return formatted
    chosen = "HTML" if use_html else "plain-text"
    warning = f"Email alternatives differ. Used the {chosen} body. Check the original message."
    if warning not in report.warnings:
        report.warnings.append(warning)
    return use_html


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

    def supported_transfer(part):
        transfer = (part.get("Content-Transfer-Encoding") or "").strip().lower()
        if transfer in {"", "7bit", "8bit", "binary", "base64", "quoted-printable"}:
            return True
        name = part.get_filename() or part.get_content_type()
        report.skip(f"Unsupported transfer encoding for MIME part {name}: {transfer}.")
        return False

    def html_charset(raw, charset, name):
        if charset:
            try:
                encoding = text_encoding(charset)
                raw.decode(encoding)  # Preserve recovery for an invalid MIME charset.
                return encoding
            except ValueError:
                report.skip(f"Could not use declared charset for {name}. Tried automatic detection.")

    def body_text(part):
        raw = part.get_payload(decode=True) or b""
        charset = part.get_content_charset()
        if part.get_content_type() == "text/html":
            encoding = html_charset(raw, charset, "the HTML email body")
            return decode_markup(raw, "html", report, encoding=encoding)
        try:
            return raw.decode(charset or "utf-8")
        except (UnicodeError, LookupError):
            report.warnings.append("Used a fallback encoding for the email body.")
            return decode(raw)[0]

    def body_elements(part, *, has_plain=False):
        mime = part.get_content_type()
        try:
            text = body_text(part)
            if mime == "text/html":
                from .textual import html_elements
                # Finish the probe before allowing a partially rendered view
                # to displace an intact plain alternative.
                rich = html_elements(text)
                yield from list(rich) if has_plain else rich
                return
            for quoted, lines in groupby(text.splitlines(), lambda line: line.lstrip().startswith(">")):
                for block in re.split(r"\n[ \t]*\n", "\n".join(lines)):
                    if block.strip():
                        yield {"type": "quoted_reply" if quoted else "paragraph", "text": block.strip("\n")}
        except ImportError:
            if part is message or mime != "text/html":
                raise
            hint = 'Install "aidocprep[full]" to read HTML email bodies.'
            if has_plain:
                report.warnings.append("Used the plain-text email alternative. " + hint)
            else:
                report.skip("Skipped the HTML email body. " + hint)
        except Exception as exc:
            # Decoders and HTML parsers have different failure types. A single
            # damaged view must not prevent traversing the remaining MIME parts.
            if part is message or isinstance(exc, (MemoryError, SystemError)):
                raise
            report.skip(f"Unreadable {mime} email body ({type(exc).__name__}).")

    selected = {}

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
                if plain is not None and html is not None and plain not in excluded and html not in excluded:
                    # Parse each view once. Exclude the body leaf only, because
                    # its multipart/related parent may contain attachments.
                    simple = list(body_elements(plain)) if supported_transfer(plain) else []
                    usable_plain = bool(simple) and not _html_notice(simple)
                    rich = list(body_elements(html, has_plain=usable_plain)) if supported_transfer(html) else []
                    use_html = bool(rich) and (not usable_plain or not html.defects)
                    if use_html and usable_plain and not plain.defects:
                        use_html = _prefer_html(simple, rich, report)
                    if simple and not usable_plain and not rich and not report.partial:
                        report.skip("Only a placeholder was available for the HTML email body.")
                    selected[html if use_html else plain] = rich if use_html else simple
                    excluded = excluded | {plain if use_html else html}
            for item in part.iter_parts():
                yield from content(item, excluded)
            return
        if part in excluded or not supported_transfer(part):
            return
        if part.get_filename() or part.get_content_disposition() == "attachment" or not mime.startswith("text/"):
            name = part.get_filename() or str(part.get("Content-ID") or mime.replace("/", ".")).strip("<>")
            payload = part.get_payload(decode=True) or b""
            charset = part.get_content_charset()
            if mime == "text/html" and charset and len(payload) <= STANDARD_BYTES:
                # Preserve the original bytes for embedded declarations. The
                # MIME charset has precedence only for this attachment.
                yield from child(name, payload, encoding=html_charset(payload, charset, name))
                return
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
        elif part in selected:
            yield from selected.pop(part)
        else:
            yield from body_elements(part)

    yield from content(message)
    if any(p.defects for p in message.walk() if p not in transfer_wrappers):
        report.skip("The MIME structure or transfer encoding was malformed; readable parts were retained.")

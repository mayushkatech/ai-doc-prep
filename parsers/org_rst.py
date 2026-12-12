"""Read Org and reStructuredText using Pandoc's sandboxed markup readers."""
import re
import subprocess
from html import escape

from pypandoc import get_pandoc_path

from .common import ParseError, decode
from .textual import html_elements


def outline_document(fmt, data, report):
    text, _ = decode(data)
    if fmt == "org":
        # Leave saved fixed-width results for the normal Org block reader.
        text = re.sub(r"(?im)^[ \t]*#\+RESULTS(?:\[[^\]\r\n]*\])?:[^\r\n]*\r?\n(?=[ \t]*: )", "\n", text)
        # Pandoc discards Org planning lines. Keep their literal contents after the
        # optional drawer so the drawer remains attached to its original headline.
        text = re.sub(
            r"(?m)^(\*+[ \t]+[^\r\n]+\r?\n)([ \t]*(?:DEADLINE|SCHEDULED|CLOSED):[^\r\n]*)(\r?\n[ \t]*:PROPERTIES:[\s\S]*?\r?\n[ \t]*:END:)?",
            lambda m: m[1] + ((m[3] or "").lstrip("\r\n") + "\n" if m[3] else "") +
                      "\n#+BEGIN_EXPORT html\n<p>" + escape(m[2].strip()) + "</p>\n#+END_EXPORT\n", text)
    try:
        command = [get_pandoc_path(), "--sandbox", "--from", fmt, "--to", "html5", "--wrap=none"]
        output = subprocess.run(command,check=False, input=text.encode("utf-8"),capture_output=True,timeout=60)
        if output.returncode and fmt == "org" and "{{{" in text:
            # A standalone file can reference export macros defined by its publishing project.
            # Preserve their authored spelling when Pandoc cannot expand them.
            protected = re.sub(r"\{\{\{[^\r\n~]*?\}\}\}", lambda m: "~" + m[0] + "~", text)
            if protected != text:
                output = subprocess.run(command,check=False, input=protected.encode("utf-8"),capture_output=True,timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ParseError("unavailable", f"Unable to run the {fmt} reader.", fmt) from exc
    if output.returncode:
        raise ParseError("damaged", f"Unable to read the {fmt} document.", fmt)
    yield from html_elements(output.stdout.decode("utf-8").replace("\r\n", "\n"), format_hint=fmt)

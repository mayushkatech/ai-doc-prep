import re

from .common import decode


def parse_plain(data, report):
    text, _ = decode(data, encoding=report.encoding)
    newline = r"(?:\r\n|\r(?!\n)|(?<!\r)\n)"
    for block in re.split(rf"{newline}(?:[ \t]*{newline})+|\f", text):
        if block.strip():
            yield {"type": "paragraph", "text": block.strip("\r\n")}

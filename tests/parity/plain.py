"""Plain text record boundaries and encodings, including independent byte encoders."""

import codecs
import io
from fixtures import Case
from interactions import build


def plain(n):
    key = f"TXT-{n:03}"
    group = (n - 1) // 8
    if n > 160:
        long_line = "    " + "word " * 1800 + "terminal"
        fence = chr(96) * 3
        tests = {
            177: [long_line + "\nShort sentence."],
            178: ["Balance −7 beside A-7."], 179: ["Q"],
            180: [f"Literal example\n{fence}\ncode = 7\n{fence}"],
            181: ["First paragraph", "Final paragraph"],
            182: ['The note says {"rate": 17}, literally.'],
            183: ["#!/usr/bin/env python\n# <section> example </section>"],
            184: ['Traceback (most recent call last):\n  File "entry.py", line 7\n  File "ledger.py", line 12\nValueError: missing account'],
        }
        paragraphs = tests[n]
        data = ("\n  \n\t\n".join(paragraphs) + "\n").encode()
        return Case(key, data, "plain", paragraphs)

    codec = {0: "utf-8-sig", 1: "utf-16-le", 2: "utf-16-be", 3: "utf-32", 4: "cp1252"}.get(group, "utf-8")
    def writer(units, alternate=False):
        blocks, gold = [], []
        for feature, value in units:
            if not feature:
                blocks.append(value)
                gold.append(value)
                continue
            paragraphs = {
                0: [f"First {value}"], 1: [f"Start {value} finish"], 2: [f"First {value} last"],
                3: [f"Rune Ω {value}"], 4: [f"Quote “{value}”"], 5: [f"Code {value}\t\tfield"],
                6: [f"name,value\n{value},17"], 7: [f"Front {value}", f"Back {value}"],
                8: [f"மதுரை क्षेत्र {value}"], 9: [f"Path {value}\\"],
                10: [f"First {value}\r\nMiddle {value}\nFinal {value}"],
                11: ["x" * (8193 - len(value)) + value],
                12: [f"Opening {value}", f"Centre {value}", f"Closing {value}"],
                13: [f"Label {value}\nUnique\nLabel {value}"],
                14: [f"She wrote “{value}!”"], 15: [f"Folder C:\\Ledger notes\\{value}.txt"],
                16: [f"Visit <https://example.org/{value}> today."],
                17: [f"Code excerpt\n\tname = '{value}'"], 18: [f"47. {value}"],
                19: [f"Opening {value}", f"SECTION {value}"],
            }[group]
            if group == 7:
                block = "\f".join(paragraphs)
            elif group == 12:
                block = paragraphs[0] + "\n\n" + paragraphs[1] + "\n\n\n\n" + paragraphs[2]
            else:
                block = "\n\n".join(paragraphs)
            blocks.append(block)
            gold.extend(paragraphs)
        if group == 6:
            blocks.insert(0, "#!/bin/sh")
            gold.insert(0, "#!/bin/sh")
        if group == 9 and not gold[-1].endswith("\\"):
            blocks[-1] += "\\"
            gold[-1] += "\\"
        if group == 19:
            blocks[0] = "\n" + blocks[0]
            if not gold[-1].startswith("SECTION"):
                blocks.append("FINAL HEADING")
                gold.append("FINAL HEADING")
        if alternate:
            # A streaming encoder with CRLF paragraph separators. Internal mixed EOL remains explicit.
            buffer = io.BytesIO()
            with io.TextIOWrapper(buffer, encoding=codec, newline="") as stream:
                for i, block in enumerate(blocks):
                    if i:
                        stream.write("\r\n\r\n")
                    stream.write(block)
                stream.flush()
                data = buffer.getvalue()
        else:
            data = "\n\n".join(blocks).encode(codec)
        return Case(key, data, "plain", gold)
    return build(key, writer)

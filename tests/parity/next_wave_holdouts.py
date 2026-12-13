"""Separately authored, source-labelled exports reserved for qualification."""

from dataclasses import replace
from zipfile import ZIP_DEFLATED

from fieldwork_track import fact
from fixtures import archive

# Each entry was authored as export bytes and expected cells as separate
# literals. None goes through the development csv.writer recipes.
TABLES = {
    "CSV-397": ("Community theatre volunteer sheet",
                b'"Shift\nLocation",Volunteer,Instruction\r\nEvening,Pat,"Open booth\nUse side lock"\r\n',
                [["Shift\nLocation", "Volunteer", "Instruction"], ["Evening", "Pat", "Open booth\nUse side lock"]]),
    "CSV-398": ("Local apothecary settlement",
                b'\xef\xbb\xbfsep=;\r\nMedicine;Unit rate;Issued\r\nBandage;7,25;18\r\n',
                [["Medicine", "Unit rate", "Issued"], ["Bandage", "7,25", "18"]]),
    "CSV-399": ("Community garden repeated measurements",
                b'Plot,Measured,Comment\r\nCedar,"",Open\r\nAlder,"   ",Measured\r\nCedar,"",Reviewed\r\n',
                [["Plot", "Measured", "Comment"], ["Cedar", "", "Open"], ["Alder", "   ", "Measured"],
                 ["Cedar", "", "Reviewed"]]),
    "CSV-400": ("Names exporter with explicit comma dialect",
                b'sep=,\r\nEntry,Rank,Meaning\r\n"sep=;",4,Text label\r\n',
                [["Entry", "Rank", "Meaning"], ["sep=;", "4", "Text label"]]),
    "CSV-401": ("Long print-order settlement",
                (b'Order,Paper\r\n' + b'036,Matte\r\n' * 21 + b'059,Coated,,,,,Signature 07\r\n'),
                [["Order", "Paper"], *[["036", "Matte"]] * 21,
                 ["059", "Coated", "", "", "", "", "Signature 07"]]),
    "CSV-402": ("Recovered venue reservation bundle",
                b'Location,Revision,Record\r\nBay Four,2024B,T61\r\nBay Four,2024C,T62\r\n',
                [["Location", "Revision", "Record"], ["Bay Four", "2024B", "T61"], ["Bay Four", "2024C", "T62"]]),
    "CSV-403": ("Meal-order terminal export",
                b'Guest,Literal comment\r\nIrene,"Menu \xe2\x80\x9c""house"""\r\n',
                [["Guest", "Literal comment"], ["Irene", 'Menu \u201c"house"']]),
    "CSV-404": ("Records counter reconciliation",
                b'"Origin\tShelf",Count,Flag\r\nArchive,0031,Verify\r\n,,\r\n',
                [["Origin\tShelf", "Count", "Flag"], ["Archive", "0031", "Verify"], ["", "", ""]]),
    "TSV-397": ("Museum loan inventory paste",
                b'\tHall\tAccession\r\n\tEast\tM-038\r\n\tWest\tM-039\r\n',
                [["", "Hall", "Accession"], ["", "East", "M-038"], ["", "West", "M-039"]]),
    "TSV-398": ("Orchard harvest manifest",
                b'Farm\tID\tComment\r\n"Farm\nOne"\tG21\tPicked\r\nFarm Two\tG22\t"Rain\ndelay"\r\n',
                [["Farm", "ID", "Comment"], ["Farm\nOne", "G21", "Picked"], ["Farm Two", "G22", "Rain\ndelay"]]),
    "TSV-399": ("Printer job report retaining significant spaces",
                b'Unit\tJob\tColor\r\n Press \tA61\t"Blue\twhite "\r\n Press \tA62\tBlack\r\n',
                [["Unit", "Job", "Color"], [" Press ", "A61", "Blue\twhite "], [" Press ", "A62", "Black"]]),
    "TSV-400": ("Training attendance export with a quoted directive label",
                b'"Header\nsep=\t"\tID\tAttendance\r\nSession\t019\tPresent\r\n',
                [["Header\nsep=\t", "ID", "Attendance"], ["Session", "019", "Present"]]),
    "TSV-401": ("Catering tallies with a late sparse selection",
                b'Room\tDay\tQty\r\nMain\t01\r\nmain\t02\r\nAnnex\t03\t\t\tNeeds signature\r\n',
                [["Room", "Day", "Qty"], ["Main", "01"], ["main", "02"], ["Annex", "03", "", "", "Needs signature"]]),
    "TSV-402": ("Recovered rail-ticket seller dispatch",
                b'Operator\tNote\r\nWest\tReplace\vbadge\r\n',
                [["Operator", "Note"], ["West", "Replace\vbadge"]]),
    "TSV-403": ("UTF-16LE workshop clipboard export ending in an empty cell",
                b'\xff\xfe' + 'Door\tInstruction\tFlag\r\n"West\nUpper"\tUnlock\t'.encode("utf-16-le"),
                [["Door", "Instruction", "Flag"], ["West\nUpper", "Unlock", ""]]),
    "TSV-404": ("Store issue ledger with separate sparse columns",
                b'Part\tReference\t\t\t\r\nBolt, blue; long\t00031\t\t\tA\r\n',
                [["Part", "Reference", "", "", ""], ["Bolt, blue; long", "00031", "", "", "A"]]),
}


JSON_EXPORTS = {
    "JSON-397": ('{"":{"station":"Walnut"},"destination":{"station":"Stone"}}',
                 [("", '{"station": "Walnut"}', "/"), ("destination", '{"station": "Stone"}', "/destination")]),
    "JSON-398": ('{"asset":9223372036854775859,"audit copy":"9223372036854775859"}',
                 [("asset", "9223372036854775859", "/asset"), ("audit copy", '"9223372036854775859"', "/audit copy")]),
    "JSON-399": ('{"scale A":7.1700e-0004,"scale B":7.1700e-0004,"scale C":0.000717}',
                 [("scale A", "7.1700e-0004", "/scale A"), ("scale B", "7.1700e-0004", "/scale B"),
                  ("scale C", "0.000717", "/scale C")]),
    "JSON-400": ('{"directions%2F/last~stop":"River station","directions//last~stop":"Dale station"}',
                 [("directions%2F/last~stop", '"River station"', "/directions%2F~1last~0stop"),
                  ("directions//last~stop", '"Dale station"', "/directions~1~1last~0stop")]),
    "JSON-401": ('{"preflight":"Juliet","later":"Metal\ufeffWorks"}',
                 [("preflight", '"Juliet"', "/preflight"), ("later", '"Metal\ufeffWorks"', "/later")]),
    "JSON-402": ('"{\\"template\\":true}"', [(None, '"{\\"template\\":true}"', "")]),
    "JSON-403": ('{"from":98765432101234567890314.0001,"to":98765432101234567890314.0002}',
                 [("from", "98765432101234567890314.0001", "/from"),
                  ("to", "98765432101234567890314.0002", "/to")]),
    "JSON-404": ('{"clip":{"type":"Title","text":"Released"},"e\u0301tat":"Open","\u00e9tat":"Closed"}',
                 [("clip", '{"type": "Title", "text": "Released"}', "/clip"),
                  ("e\u0301tat", '"Open"', "/e\u0301tat"), ("\u00e9tat", '"Closed"', "/\u00e9tat")]),
}

EVENT_EXPORTS = {
    "JSONL-397": ('{"pilot":true}\n{\n{"arrival":7}\n--\n{"departure":8}\n{"incomplete"\n',
                  [(1, '{"pilot":true}'), (3, '{"arrival":7}'), (5, '{"departure":8}')], [2, 4, 6]),
    "JSONL-398": ('{"upper":"Cabin"}\n  \t \n[]\n{"lower":"Deck"}\n',
                  [(1, '{"upper":"Cabin"}'), (3, '[]'), (4, '{"lower":"Deck"}')], []),
    "JSONL-399": ('null\nfalse\n0\n""\nfalse\n', [(1, "null"), (2, "false"), (3, "0"), (4, '""'), (5, "false")], []),
    "JSONL-400": ('{"start":"Order 17"}\n1 2\n{"actual":"Ledger 17"}\n',
                  [(1, '{"start":"Order 17"}'), (3, '{"actual":"Ledger 17"}')], [2]),
    "JSONL-401": ('{"a":"initial"}\nstartbroken A\n{"a":"centre"}\nstartbroken B\n{"a":"later"}',
                  [(1, '{"a":"initial"}'), (3, '{"a":"centre"}'), (5, '{"a":"later"}')], [2, 4]),
    "JSONL-402": ('{"first":"Ready"}\n\n{"last":325641789024647.218764}',
                  [(1, '{"first":"Ready"}'), (3, '{"last":325641789024647.218764}')], []),
    "JSONL-403": ('{"item":{"bin":"7A","bin":"7B"}}\r\n{"item":{"bin":"7C"}}\r\n',
                  [(1, '{"item":{"bin":"7A","bin":"7B"}}'), (2, '{"item":{"bin":"7C"}}')], []),
    "JSONL-404": ('Missing export record\n[]\n{"owner":"Q63"}\n{"owner":"Q63"}\n',
                  [(2, '[]'), (3, '{"owner":"Q63"}'), (4, '{"owner":"Q63"}')], [1]),
}

TEXT_EXPORTS = {
    "TXT-397": ('\ufeffRetail collections\n\nRecord\ufeffinternal', ["Retail collections", "Record\ufeffinternal"]),
    "TXT-398": ('Evening\u2028badge\u2029card\n\nLater note', ["Evening\u2028badge\u2029card", "Later note"]),
    "TXT-399": ('Summary:\t' + 'x' * 1024 + '\nQ1\n\n' + 'Summary:\t' + 'x' * 1024 + '\nQ2',
                ['Summary:\t' + 'x' * 1024 + '\nQ1', 'Summary:\t' + 'x' * 1024 + '\nQ2']),
    "TXT-400": ('Stock \u2708\ufe0f\n\nVehicle 91\u0301', ["Stock \u2708\ufe0f", "Vehicle 91\u0301"]),
    "TXT-401": ('Report starts\n\nOpening stock\n\u202f\n  Review signs off here',
                ["Report starts", "Opening stock\n\u202f\n  Review signs off here"]),
    "TXT-402": ('Library register\n\n' + 'b' * 8190 + '\u00e9' + 'dit\u00e9\n\nVerified',
                ["Library register", 'b' * 8190 + '\u00e9dit\u00e9', "Verified"]),
    "TXT-403": ('Dispatch ledger\rBay 31\r\rDispatch ledger\rBay 32', ["Dispatch ledger\rBay 31", "Dispatch ledger\rBay 32"]),
    "TXT-404": ('\fApproval memo\r\n\r\nSigned by Lea\u0301', ["Approval memo", "Signed by Lea\u0301"]),
}

XML_EXPORTS = {
    "XML-397": (('<catalog><tag xmlns:a="urn:show:hall" a:ref="West">Open</tag>'
                '<tag xmlns:a="urn:show:stage" a:ref="East">Closed</tag></catalog>'),
                [("Open", "/catalog[1]/tag[1]", {"attributes": {"{urn:show:hall}ref":"West"}}),
                 ("Closed", "/catalog[1]/tag[2]", {"attributes": {"{urn:show:stage}ref":"East"}})]),
    "XML-398": ('<closings xmlns:r="urn:reporting/receipts/close"><r:id a="7%2F">First closing</r:id></closings>',
                [("First closing", "/closings[1]/{urn:reporting/receipts/close}id[1]", {"attributes":{"a":"7%2F"}})]),
    "XML-399": (('<proof xml:space="preserve"><copy>  Signed  </copy><copy xml:space="default"><line>Signed</line>'
                '</copy><copy>  Signed  </copy></proof>'),
                [("  Signed  ", "/proof[1]/copy[1]", {}), ("Signed", "/proof[1]/copy[2]/line[1]", {}),
                 ("  Signed  ", "/proof[1]/copy[3]", {})]),
    "XML-400": ('<batch><tariff band="A&#x9;B\nC">Shipping</tariff></batch>',
                [("Shipping", "/batch[1]/tariff[1]", {"attributes":{"band":"A\tB C"}})]),
    "XML-401": ('<ledger><record/><record>0048</record><record/><record>0049</record></ledger>',
                [("0048", "/ledger[1]/record[2]", {}), ("0049", "/ledger[1]/record[4]", {})]),
    "XML-402": ('<closeout ticket="0031"><ticket>31</ticket></closeout>',
                [('{"ticket": "0031"}', "/closeout[1]", {"xml_content":"attributes"}),
                 ("31", "/closeout[1]/ticket[1]", {})]),
    "XML-403": ('<daily>Received <?archival step=signed?>at noon<late>Retained</late></daily>',
                [("Received at noon", "/daily[1]", {}), ("Retained", "/daily[1]/late[1]", {})]),
    "XML-404": (('<root><caption><![CDATA[Text &amp;]]> &amp; <id>Workshop 38</id> after</caption>'
                '<final>Signed</final></root>'),
                [("Text &amp; & ", "/root[1]/caption[1]", {}), ("Workshop 38", "/root[1]/caption[1]/id[1]", {}),
                 (" after", "/root[1]/caption[1]", {"xml_content": "tail"}), ("Signed", "/root[1]/final[1]", {})]),
}


def build(key):
    from next_wave import specimen

    if key in JSON_EXPORTS:
        data, rows = JSON_EXPORTS[key]
        encoding = "utf-16" if key == "JSON-401" else "utf-8"
        projection = [{"type": "record", "text": f"{owner}: {value}" if owner is not None else value,
                       "pointer": pointer} for owner, value, pointer in rows]
        return specimen(key, data.encode(encoding), "Reserved independent JSON export",
                        "Hand-authored JSON bytes", projection=projection, shared=[rows[-1][0] or "template"])
    if key in EVENT_EXPORTS:
        data, rows, skipped = EVENT_EXPORTS[key]
        projection = [{"type": "record", "line": line, "text": text} for line, text in rows]
        case = specimen(key, data.encode(), "Reserved independent event export", "Hand-authored NDJSON bytes",
                        projection=projection, warnings=[f"Skipped invalid JSON on source line {line}." for line in skipped])
        return replace(case, status="partial" if skipped else "complete")
    if key in TEXT_EXPORTS:
        data, rows = TEXT_EXPORTS[key]
        return specimen(key, data.encode(), "Reserved independent text export", "Hand-authored plain text bytes",
                        projection=[{"type": "paragraph", "text": text} for text in rows],
                        shared=[" ".join(rows[-1].split())] if len(rows[-1]) < 72 else [])
    if key in XML_EXPORTS:
        data, rows = XML_EXPORTS[key]
        return specimen(key, data.encode(), "Reserved independent XML export", "Hand-authored XML source",
                        facts=[fact(text, xml_path=path, **fields) for text, path, fields in rows],
                        shared=[rows[-1][0]])
    title, data, rows = TABLES[key]
    if not key.endswith("-402"):
        return specimen(key, data, title, "Separately hand-authored held-out delimited export",
                        matrices=[rows])
    filename = key.lower().split("-")[0]
    child = f"follow-up.{filename}"
    blob = archive([("initial.txt", b"", ZIP_DEFLATED),
                    (child, data, ZIP_DEFLATED),
                    ("receipt.txt", b"Received by desk", ZIP_DEFLATED)])
    case = specimen(key, blob, title, "Separately hand-authored held-out delivery bundle",
                    facts=[fact(rows=rows, source_path=[child]), fact("Received by desk", source_path=["receipt.txt"])],
                    format="zip")
    return replace(case, filename=key + ".zip", status="partial", warning="initial.txt (empty)")


RECIPES = dict.fromkeys(TABLES.keys() | JSON_EXPORTS.keys() | EVENT_EXPORTS.keys()
                       | TEXT_EXPORTS.keys() | XML_EXPORTS.keys(), build)

"""Verify the public document corpus against AIDocPrep's running local HTTP API."""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from email import policy
from email.parser import BytesParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup
from jsonschema import Draft202012Validator
from openpyxl import load_workbook
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCES = json.loads((ROOT / "tests/corpus_sources.json").read_text())
CACHE = ROOT / ".runtime/corpus/files"
SCHEMA = Draft202012Validator(json.loads((ROOT / "web/schemas/aidocprep-document-v1.json").read_text()))
CHART = [["", "2002", "2003", "2004", "2005"],
         ["Tech Partners", "4175", "3406", "3500", "2470"],
         ["R&D Partners", "7614", "6964", "6108", "5015"],
         ["Total", "11790", "10370", "9608", "7485"]]

# Each fixture must retain a known passage and its expected element type.
LANDMARKS = {
    "upstream.ipynb": ("heading", "nbconvert latex test"),
    "people.jsonl": ("record", "Michael"),
    "annotation-formatting.docx": ("paragraph", "hello"),
    "deep-table-cell.docx": ("table", "Nested level 4999"),
    "bar-chart.pptx": ("table", "1st Qtr"),
    "scatter-chart.pptx": ("table", "Sales"),
    "SimpleWithComments.xlsx": ("comment", "third cell"),
    "formatting.rtf": ("paragraph", "strikeout"),
    "014760.docx": ("table", "VEHICLES"),
    "LibreOfficeImpress_odp_1.3.odp": ("paragraph", "An example Impress file"),
    "accessible.epub": ("heading", "Colophon"),
    "currencies.zip": ("heading", "ISO 4217 Currency Codes"),
    "fosdem.odp": ("paragraph", "SNAPSHOT CONSISTENCY"),
    "gov-000001.doc": ("paragraph", "DA 05-2340"),
    "gov-000035.xls": ("table", "Swinomish Tribal"),
    "gov-000117.rtf": ("paragraph", "END OF SECTION"),
    "gov-000290.ppt": ("paragraph", "Eastern Region Laboratory"),
    "iris.csv": ("table", "virginica"),
    "odf-spec.odt": ("paragraph", "OASIS Standard"),
    "package.json": ("record", "vega-lite"),
    "pandas.md": ("heading", "pandas: powerful Python data analysis toolkit"),
    "population.xlsb": ("table", "68,909,283"),
    "population.xlsx": ("table", "68909283"),
    "release.eml": ("message_headers", "[PATCH] Python 3.12.0"),
    "rfc4180.txt": ("paragraph", "Shafranovich"),
    "rfc8259.html": ("code", "JavaScript Object Notation"),
    "rfc9457.pdf": ("paragraph", "Problem Details for HTTP APIs"),
    "rfc9651.xml": ("field", "Structured Field Values for HTTP"),
    "stock.ods": ("form_control", "Add Company"),
    "test-columnar.ods": ("table", "Square of the Record Number"),
    "test-columnar.xlsb": ("table", "Square of the Record Number"),
    "test-outlook.msg": ("field", "Nouvel utilisateur"),
    "testAltChunkHTML.docx": ("table", "ROW 2"),
    "testEXCEL.xls": ("table", "Numbers and their Squares"),
    "testMSChart-govdocs-428996.ppt": ("table", "11790"),
    "testMSChart-govdocs-428996.pptx": ("table", "11790"),
    "testRTFTableCellSeparation.rtf": ("table", "ä"),
    "testRFC822_multipart_attachments.eml": ("paragraph", "This is test email for EML1"),
    "testThunderbirdEml.eml": ("paragraph", "Dear Vladimir"),
    "testWORD.doc": ("heading", "Sample Word Document"),
    "unemployment.tsv": ("table", "72153"),
    "unicode.msg": ("heading", "Test for TIF files"),
    "wordperfect.wpd": ("paragraph", "APPENDIX"),
}


def read_input(name, fetch):
    info = SOURCES[name]
    path = ROOT / info["local"] if "local" in info else CACHE / name
    if not path.exists() and fetch and "local" not in info:
        CACHE.mkdir(parents=True, exist_ok=True)
        if "derived_from" in info:
            with Image.open(io.BytesIO(read_input(info["derived_from"], fetch))) as im:
                output = io.BytesIO()
                im.convert("L").save(output, format=path.suffix[1:])
                data = output.getvalue()
        else:
            with urlopen(info["url"], timeout=60) as response:
                data = response.read(20 * 1024 * 1024 + 1)
        assert hashlib.sha256(data).hexdigest() == info["sha256"], f"Source changed: {name}"
        with NamedTemporaryFile(dir=CACHE, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(path)
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == info["sha256"], f"Wrong fixture: {path}"
    return data


def check(name, data, result, fetch=False):
    fmt = Path(name).suffix[1:]
    expected = "application/vnd.wordperfect" if fmt == "wpd" else fmt
    assert result["format"].split(";")[0] == expected, f"identified as {result['format']}"
    assert result["status"] == "complete", result.get("error") or result.get("warnings")
    elements = result["elements"]
    def marked(text, mark):
        return any(text in r["text"] and mark in r.get("marks", [])
                   for e in elements for r in e.get("runs", []))

    ids = [e["id"] for e in elements]
    assert "chunks" not in result and "chunk_size" not in result
    assert re.findall(r' data-id="(e\d+)"', result["document_html"]) == ids, "document order changed"
    kind, phrase = ("paragraph", "Caltech") if name.startswith("feyn.") else LANDMARKS[name]
    assert any(e["type"] == kind and phrase in e["text"] for e in elements), (kind, phrase)
    if name.startswith("feyn."):
        assert all(e["method"] == "ocr" and e["page"] == 1 for e in elements)
        html_elements = BeautifulSoup(result["document_html"], "html.parser").select("body [data-id]")
        for el, block in zip(elements, html_elements):
            assert block["data-method"] == "ocr" and block["data-page"] == "1"
            if "ocr_confidence" in el:
                assert float(block["data-ocr-confidence"]) == el["ocr_confidence"]
            if "bbox" in el:
                assert json.loads(block["data-bbox"]) == el["bbox"]
        assert "MEMORIES OF" in elements[0]["text"]
        text = " ".join(e["text"] for e in elements)
        phrases = ["MEMORIES OF", "RICHARD FEYNMAN", "set of lectures", "Anthony J. G. Hey",
                   "well remember my arrival", "Pasadena", "the Caltech grad students", "No doodling in science"]
        positions = [text.index(s) for s in phrases]
        assert positions == sorted(positions), "magazine title, byline or column order changed"
    elif fmt == "jsonl":
        assert [e["text"] for e in elements] == data.decode().splitlines()
        assert [e["line"] for e in elements] == list(range(1, len(elements)+1))
    elif fmt == "ipynb":
        cells = json.loads(data)["cells"]
        assert list(dict.fromkeys(e["notebook_cell"] for e in elements)) == list(range(1, len(cells)+1))
        assert [e["text"] for e in elements if e["cell_type"] == "code" and e["part"] == "cell_source"] == [
            "".join(cell["source"]) for cell in cells if cell["cell_type"] == "code"]
        assert marked("Lorem ipsum", "bold")
        assert [(e["notebook_cell"], e["text"]) for e in elements if e["part"] == "cell_output"][:3] == [
            (4, "hello\n"), (6, "HTML"), (7, 'console.log("hi");')]
        assert any(e.get("method") == "ocr" and e["notebook_cell"] == 9 for e in elements)
    elif name == "formatting.rtf":
        assert [e["text"] for e in elements[1:]] == ["Small Caps", "bold", "italics", "bold and italics",
                                                     "underlined", "strikeout", "xsuperscript", "xsubscript"]
        for text, mark in [("secret","hidden"), ("and italics","bold"), ("and italics","italic"),
                           ("underlined","underline"), ("strikeout","strikethrough"),
                           ("superscript","superscript"), ("subscript","subscript")]:
            assert marked(text, mark), (text, mark)
        assert BeautifulSoup(result["document_html"], "html.parser").s.text == "strikeout"
    elif name == "gov-000117.rtf":
        assert marked("italics", "italic") and marked("Pay Item", "underline")
        assert any("Project Name" in e["text"] and e.get("part","").startswith("footer") for e in elements)
    elif name == "deep-table-cell.docx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            root = ET.fromstring(z.read("word/document.xml"))
        assert [e["text"] for e in elements] == [n.text for n in root.iterfind(".//{*}t")]
    elif name == "annotation-formatting.docx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            comments = ET.fromstring(z.read("word/comments.xml"))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        expected = [(n.get(ns+"id"), n.get(ns+"author"), n.get(ns+"date"), n.findtext(".//{*}t")) for n in comments]
        assert [(e["comment_id"], e["author"], e["date"], e["text"]) for e in elements if "comment_id" in e] == expected
        assert [e["text"] for e in elements[:2]] == ["A a a", "B b b"]
        assert [[(r["text"], r.get("comment_ids")) for r in e["runs"]] for e in elements[:2]] == [
            [("A ", None), ("a", ["0"]), (" ", None), ("a", None)],
            [("B ", None), ("b", ["1"]), (" ", None), ("b", None)]]
        dom = BeautifulSoup(result["document_html"], "html.parser")
        assert [(r.text, json.loads(r["data-comment-ids"])) for r in dom.select("span[data-comment-ids]")] == [
            ("a", ["0"]), ("b", ["1"])]
        assert dom.select_one('[data-comment-id="1"] u').text == "days"
    elif name in {"bar-chart.pptx", "scatter-chart.pptx"}:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            series = ET.fromstring(z.read("ppt/charts/chart1.xml")).find(".//{*}ser")
        source = [series.find("{*}"+key) for key in ("cat","xVal","val","yVal")]
        cols = [[p.findtext("{*}v") for p in n.findall(".//{*}pt")] for n in source if n is not None]
        assert list(map(list,zip(*cols))) == elements[1]["rows"][1:]
        assert elements[0]["slide"] == elements[1]["slide"] == 1
    elif name == "SimpleWithComments.xlsx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            root = ET.fromstring(z.read("xl/comments1.xml"))
        expected = [(n.get("ref"), "".join(n.itertext())) for n in root.findall(".//{*}comment")]
        assert [(e["cell"],e["text"]) for e in elements if e["type"]=="comment"] == expected
    elif fmt == "txt":
        assert " ".join(data.decode().split()) == " ".join(" ".join(e["text"] for e in elements).split())
    elif name == "testWORD.doc":
        assert marked("BOLD","bold") and marked("ITALIC","italic")
        assert "header" in elements[0]["text"] and "footer" in elements[-1]["text"]
    elif name == "odf-spec.odt":
        assert marked("OASIS Standard","bold") and marked("Chairs:", "bold")
        assert any(e.get("part","").startswith("footer") for e in elements)
    elif fmt in {"csv", "tsv"}:
        rows = csv.reader(io.StringIO(data.decode()), delimiter="," if fmt == "csv" else "\t")
        assert elements[0]["rows"] == list(rows), "delimited cells changed"
    elif name.startswith("testMSChart"):
        chart, = [e for e in elements if e.get("part") == "chart_datasheet"]
        assert chart["slide"] == 1 and chart["rows"] == CHART
    elif name == "testRTFTableCellSeparation.rtf":
        assert elements[0]["rows"] == [["a","b"],["c","d"],["ä","ë"],["ö","ü"]]
    elif name in {"population.xlsx", "population.xlsb"}:
        # The XLSB is an Excel export of this same Census workbook.
        book = load_workbook(io.BytesIO(data if fmt == "xlsx" else read_input("population.xlsx", fetch)),
                             read_only=True, data_only=True)
        try:
            expected = [[str(v).strip() for v in row if v is not None] for row in book.active.values]
            expected_format = book.active["F7"].number_format
        finally:
            book.close()
        actual = [[v.replace(",", "") if v.replace(",", "").isdigit() else v.strip() for v in row if v.strip()]
                  for e in elements for row in e.get("rows", [])]
        assert list(filter(None, actual)) == list(filter(None, expected)), "Census values or row order changed"
        if fmt == "xlsx":
            cell = next(c for e in elements for c in e.get("cells", []) if c["cell"] == "F7")
            assert cell["value"] == cell["raw_value"] == "68909283" and cell["number_format"] == expected_format
            html_cell = BeautifulSoup(result["document_html"], "html.parser").select_one('td[data-cell="F7"]')
            assert html_cell.text == html_cell["data-raw-value"] == "68909283"
            assert html_cell["data-number-format"] == expected_format
    elif name == "stock.ods":
        assert any(e["sheet"] == "Input" and any(c["cell"] == "C11" and c["value"] == "IBM"
                   for c in e.get("cells", [])) for e in elements)
        dom = BeautifulSoup(result["document_html"], "html.parser")
        assert dom.select_one('table[data-sheet="Input"] td[data-cell="C11"]').text == "IBM"
    elif name == "pandas.md":
        assert any(e["type"] == "table" and "NumFOCUS" in e["text"] for e in elements)
        assert any(e["type"] == "list_item" for e in elements)
    elif name == "currencies.zip":
        assert any(e.get("source_path", [""])[-1].endswith("README.md") and e["type"] == "heading" for e in elements)
        assert any(e.get("source_path", [""])[-1].endswith("codes-all.csv") and e["type"] == "table" for e in elements)
    elif name == "fosdem.odp":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            pages = ET.fromstring(z.read("content.xml")).findall(".//{*}presentation/{*}page")
        assert list(dict.fromkeys(e["slide"] for e in elements)) == list(range(1, len(pages) + 1))
        assert any(e["type"] == "speaker_notes" for e in elements)
    elif name == "accessible.epub":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            opf = ET.fromstring(z.read("EPUB/package.opf"))
            paths = {i.get("id"): "EPUB/"+i.get("href") for i in opf.findall("./{*}manifest/{*}item")}
            spine = [paths[r.get("idref")] for r in opf.findall("./{*}spine/{*}itemref")]
        assert list(dict.fromkeys(e["part"] for e in elements)) == spine
        assert marked("Constant width bold","bold") and marked("Constant width bold","code")
    elif name == "unicode.msg":
        assert {e["part"] for e in elements if e["part"].endswith(".tif")} == {"/import OleFileIO.tif", "/raised value error.tif"}
    elif name == "testRFC822_multipart_attachments.eml":
        message = BytesParser(policy=policy.default).parsebytes(data)
        expected = [(part.get_filename(),part.get_content().strip()) for part in message.iter_attachments()]
        assert [(e["source_path"][-1],e["text"]) for e in elements if "source_path" in e] == expected
        assert sum("This is test email for EML1" in e["text"] for e in elements)==1
    elif name == "release.eml":
        assert any("diff --git" in e["text"] and "\n" in e["text"] for e in elements)
        body = BytesParser(policy=policy.default).parsebytes(data).get_body().get_content()
        assert body.split() == " ".join(e["text"] for e in elements if e["type"]!="message_headers").split()
    elif name == "rfc8259.html":
        assert any(r.get("href") == "./rfc7159" and r["text"] == "7159"
                   for e in elements for r in e.get("runs", []))
        dom = BeautifulSoup(result["document_html"], "html.parser")
        assert any(a.text == "7159" for a in dom.select('[data-href="./rfc7159"]'))
    elif name == "rfc9457.pdf":
        assert sorted({e["page"] for e in elements}) == list(range(1,17))
        assert any("\n" in e["text"] and e.get("bbox") for e in elements)
        references = [e["text"] for e in elements if e["page"] == 12]
        assert '[HTML5] WHATWG, "HTML: Living Standard", <https://html.spec.whatwg.org>.' in references
    elif name == "testAltChunkHTML.docx":
        assert all(e["source_path"] == ["word/htmlDoc.html"] for e in elements)
        assert elements[-1]["rows"][0] == ["Col 1", "Col 2"]
    elif fmt == "json":
        assert len(elements) == len(json.loads(data))
        assert any(e["pointer"] == "/name" for e in elements)
        assert [e["text"] for e in elements] == [f"{k}: {json.dumps(v, ensure_ascii=False)}"
                                                  for k,v in json.loads(data).items()]
    elif fmt == "xml":
        assert all(e.get("xml_path", "").startswith("/rfc[1]") for e in elements)
        source = [s.strip() for s in ET.fromstring(data).itertext() if s.strip()]
        extracted = [e["text"].strip() for e in elements if e.get("xml_content") in {"text", "tail"} and e["text"].strip()]
        assert extracted == source, "mixed XML text or child order changed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--fetch", action="store_true", help="download missing public fixtures")
    parser.add_argument("--non-pdf", action="store_true", help="verify all corpus formats except PDF")
    parser.add_argument("--anonymous", action="store_true", help="upload every file with the same extensionless name")
    parser.add_argument("--results", type=Path, help="verify saved responses instead of calling AIDocPrep")
    args = parser.parse_args()

    def verify(name):
        try:
            data = read_input(name, args.fetch)
            if args.results:
                result = json.loads((args.results/(name+".json")).read_text())
            else:
                upload_name = "upload" if args.anonymous else name
                def post(route):
                    req = Request(f"http://127.0.0.1:{args.port}/api/{route}?"+urlencode({"name": upload_name}),
                                  data=data, headers={"Content-Type": "application/octet-stream"})
                    for attempt in range(6):
                        try:
                            with urlopen(req, timeout=300) as response:
                                return json.load(response)
                        except HTTPError as exc:
                            if exc.code != 429 or attempt == 5:
                                raise
                            exc.close()
                            time.sleep(.05 * 2 ** attempt)
                result = post("convert")
                canonical = post("document")
                SCHEMA.validate(canonical)
                assert canonical == {k:v for k,v in result.items() if k != "document_html"}, "preview and AI document differ"
                for index, el in enumerate(canonical["elements"], 1):
                    assert el["id"] == f"e{index}"
                    if "runs" in el:
                        assert "".join(r["text"] for r in el["runs"]) == el["text"]
                    for cell in el.get("formatted_cells", []):
                        assert "".join(r["text"] for r in cell["runs"]) == el["rows"][cell["row"]][cell["column"]]
            check(name, data, result, args.fetch)
            return name, None
        except Exception as exc:  # noqa: BLE001 - report failures across the entire corpus.
            return name, f"{type(exc).__name__}: {exc}"

    failures = 0
    names = [name for name in SOURCES if not (args.non_pdf and name.endswith(".pdf"))]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for name, error in pool.map(verify, names):
            print(f"{'FAIL' if error else 'PASS'} {name}" + (f" ({error})" if error else ""), flush=True)
            failures += error is not None
    print(f"{len(names)-failures}/{len(names)} passed")
    return int(bool(failures))


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O so corpus assertions are enabled.")
    sys.exit(main())

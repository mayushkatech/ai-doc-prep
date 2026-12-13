"""Recreate the five original Office samples in a new review directory."""

import argparse
import hashlib
import json
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[3]
RTF = (
    br"{\rtf1\ansi{\footer Dispatch review}\pard Inventory change\par "
    br"Move {\i spare boxes} to {\ul Bay Seven}.\par Approved for transfer.\par}"
)
SLIDES = """<?xml version="1.0" encoding="UTF-8"?>
<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
                 xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"
                 xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"
                 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
                 office:mimetype="application/vnd.oasis.opendocument.presentation"
                 office:version="1.3">
  <office:body><office:presentation>
    <draw:page draw:name="Route">
      <draw:frame svg:x="2cm" svg:y="3cm" svg:width="20cm" svg:height="3cm">
        <draw:text-box><text:p>Morning dispatch</text:p></draw:text-box>
      </draw:frame>
    </draw:page>
    <draw:page draw:name="Transfer">
      <draw:frame svg:x="2cm" svg:y="3cm" svg:width="20cm" svg:height="3cm">
        <draw:text-box><text:p>Check seal 417 before departure.</text:p></draw:text-box>
      </draw:frame>
    </draw:page>
  </office:presentation></office:body>
</office:document>
"""
WORKBOOK = """
const [lib, output] = process.argv.slice(1);
const XLSX = require(lib);
if (XLSX.version !== '0.20.3') throw Error('Expected SheetJS CE 0.20.3');
const book = XLSX.utils.book_new();
const grid = XLSX.utils.aoa_to_sheet([
  ['Depot', null, 'Week 1', null, 'Week 2'],
  ['North', null, 32700, null, 49805],
  ['South', null, 217009, null, 983],
  ['Total', null, 249709, null, 50788]
]);
for (const row of [2, 3, 4]) {
  for (const col of ['C', 'E']) grid[col + row].z = '#,##0';
}
XLSX.utils.book_append_sheet(book, grid, 'Crates');
for (const ext of ['xls', 'xlsb']) {
  XLSX.writeFile(book, output + '/dispatch.' + ext, {bookType: ext, bookSST: true});
}
"""


def remove_default_theme(path):
    """Keep the original sheet and cell formatting, omitting the producer's Office theme."""
    theme = "xl/theme/theme1.xml"
    links = {"[Content_Types].xml": ("PartName", "/" + theme),
             "xl/_rels/workbook.bin.rels": ("Target", "theme/theme1.xml")}
    payload = BytesIO()
    with ZipFile(path) as source, ZipFile(payload, "w") as target:
        for name in source.namelist():
            if name == theme:
                continue
            data = source.read(name)
            if name in links:
                attr, expected = links[name]
                root = ET.fromstring(data)
                match, = [node for node in root if node.get(attr) == expected]
                root.remove(match)
                ET.register_namespace("", root.tag[1:].split("}")[0])
                data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            target.writestr(entry, data)
    path.write_bytes(payload.getvalue())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--soffice", default="soffice")
    parser.add_argument("--sheetjs", type=Path, default=ROOT / ".runtime/parity/office-tools/node_modules/xlsx")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "dispatch.rtf").write_bytes(RTF)
    subprocess.run(["node", "-e", WORKBOOK, str(args.sheetjs.resolve()), str(out)], check=True)
    remove_default_theme(out / "dispatch.xlsb")
    with TemporaryDirectory() as temporary:
        folder = Path(temporary)
        slides = folder / "dispatch.fodp"
        slides.write_bytes(SLIDES.encode())
        for source, fmt in [(ROOT / "web/samples/payment-terms.docx", "doc:MS Word 97"),
                            (slides, "ppt:MS PowerPoint 97")]:
            subprocess.run([args.soffice, "-env:UserInstallation=" + (folder / "profile").as_uri(),
                            "--headless", "--convert-to", fmt, "--outdir", str(out), str(source)],
                           check=True, timeout=90)
            if not (out / (source.stem + "." + fmt.split(":")[0])).is_file():
                raise RuntimeError(f"Failed to convert {source.name}")
    print(json.dumps({path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(out.iterdir())},
                     indent=2))


if __name__ == "__main__":
    main()

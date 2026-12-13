"""Regenerate the workspace's fictional payment example without a Word template."""

from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

SAMPLE = Path(__file__).resolve().parents[1] / "web/samples/payment-terms.docx"

PARTS = {
    "[Content_Types].xml": """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Override PartName="/word/document.xml"
            ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>""",
    "_rels/.rels": """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Target="word/document.xml"
                Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>
</Relationships>""",
    "word/document.xml": """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:r><w:t xml:space="preserve">Payment due in </w:t></w:r>
      <w:r><w:rPr><w:i/><w:strike/></w:rPr><w:t>30 days</w:t></w:r>
      <w:r><w:t xml:space="preserve"> </w:t></w:r>
      <w:r><w:rPr><w:b/><w:u w:val="single"/></w:rPr><w:t>15 days</w:t></w:r>
      <w:r><w:t>.</w:t></w:r>
    </w:p>
    <w:tbl>
      <w:tblPr><w:tblW w:w="5760" w:type="dxa"/></w:tblPr>
      <w:tblGrid><w:gridCol w:w="2880"/><w:gridCol w:w="2880"/></w:tblGrid>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:strike/></w:rPr><w:t>Withdrawn</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Approved</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>""",
}


def payment_sample() -> bytes:
    """Use stored entries with fixed timestamps and permissions on every platform."""
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name, xml in PARTS.items():
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, xml.encode("utf-8"))
    return output.getvalue()


if __name__ == "__main__":
    SAMPLE.write_bytes(payment_sample())

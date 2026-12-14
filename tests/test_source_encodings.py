"""Preserve text encoded by the document producer and by MIME transfer."""
import io
import json
import unittest
import zipfile
from email.message import EmailMessage

import xlsxwriter

from aidocprep import convert, write_document, write_markdown


class SpreadsheetText(unittest.TestCase):
    def test_shared_and_inline_strings_round_trip_through_exports(self):
        values = ["INV_x0041_25", "Paid\r\nBalance", "_x000D_", "_x005F_", "_x0041__x000D_",
                  "A_X0041_B", "_x0041_x000d_", "_x0041_\r"]
        for inline in (False, True):
            with self.subTest(inline=inline):
                source = io.BytesIO()
                with xlsxwriter.Workbook(source, {"constant_memory": inline}) as book:
                    sheet = book.add_worksheet()
                    for i, value in enumerate(values):
                        sheet.write_string(i, 0, value)
                data = source.getvalue()
                result = convert("orders.xlsx", data)
                self.assertEqual((result["status"], result["warnings"]), ("complete", []))
                rows = result["elements"]
                self.assertEqual([row["cells"][0]["value"] for row in rows], values)
                self.assertEqual([row["text"] for row in rows], values)
                self.assertIn(values[0], result["document_html"])
                spool, markdown = io.BytesIO(), io.BytesIO()
                meta, _ = write_document("orders.xlsx", data, spool)
                self.assertEqual(json.loads(spool.getvalue())["elements"], rows)
                write_markdown(spool, meta, markdown)
                self.assertIn(b"A1=INV_x0041_25", markdown.getvalue())
                self.assertIn(br"A2=Paid\r\nBalance", markdown.getvalue())

    def test_rich_text_escapes_are_decoded_once_per_run(self):
        source = io.BytesIO()
        with xlsxwriter.Workbook(source, {"in_memory": True}) as book:
            sheet = book.add_worksheet()
            sheet.write_rich_string(0, 0, book.add_format({"bold": True}), "reference", "detail")
        with zipfile.ZipFile(source) as z:
            parts = {name: z.read(name) for name in z.namelist()}
        part = "xl/sharedStrings.xml"
        parts[part] = (parts[part].replace(b">reference<", b">INV_x005F_x0041_25<")
                       .replace(b">detail<", b">_x000d_\nPaid_xD83D__xDE00_ _xD800_<"))
        edited = io.BytesIO()
        with zipfile.ZipFile(edited, "w") as z:
            for name, value in parts.items():
                z.writestr(name, value)
        row, = convert("rich.xlsx", edited.getvalue())["elements"]
        runs = row["formatted_cells"][0]["runs"]
        self.assertEqual(runs[0], {"text": "INV_x0041_25", "marks": ["bold"]})
        self.assertEqual(runs[1]["text"], "\r\nPaid😀 _xD800_")
        self.assertEqual(row["cells"][0]["value"], "INV_x0041_25\r\nPaid😀 _xD800_")


class AttachmentText(unittest.TestCase):
    def test_declared_xml_charset_is_consistent_after_normalization(self):
        mail = EmailMessage()
        mail.set_content("Statement")
        xml = '<?xml version="1.0" encoding="iso-8859-15"?><total>€19.50</total>'
        mail.add_attachment(xml, subtype="xml", filename="invoice.xml", charset="iso-8859-15")
        result = convert("statement.eml", mail.as_bytes())
        self.assertEqual((result["status"], result["warnings"]), ("complete", []))
        value = result["elements"][-1]
        self.assertEqual((value["text"], value["source_path"]), ("€19.50", ["invoice.xml"]))

    def test_declared_charset_follows_transfer_decoding(self):
        for charset, value in (("iso-8859-15", "Total €19.50"), ("windows-1251", "Сумма 123")):
            for transfer in ("quoted-printable", "base64", "8bit"):
                with self.subTest(charset=charset, transfer=transfer):
                    mail = EmailMessage()
                    mail.set_content(value, charset=charset)
                    mail.add_attachment(value, filename="total.txt", charset=charset, cte=transfer)
                    result = convert("receipt.eml", mail.as_bytes())
                    self.assertEqual((result["status"], result["warnings"]), ("complete", []))
                    body, attachment = result["elements"]
                    self.assertEqual(body["text"], value)
                    self.assertEqual(attachment["text"], value)
                    self.assertEqual(attachment["source_path"], ["total.txt"])
                    self.assertEqual(attachment["source_format"], "txt")

    def test_invalid_declarations_keep_content_with_warning_and_continue(self):
        for charset in ("x-unknown", "us-ascii"):
            with self.subTest(charset=charset):
                mail = EmailMessage()
                mail.set_content("Statement")
                mail.add_attachment("Total €19.50".encode(), maintype="text", subtype="plain",
                                    filename="invoice.txt", params={"charset": charset})
                mail.add_attachment("End", filename="after.txt")
                result = convert("statement.eml", mail.as_bytes())
                self.assertEqual(result["status"], "partial")
                self.assertEqual([e["text"] for e in result["elements"]], ["Statement", "Total €19.50", "End"])
                self.assertEqual(len(result["warnings"]), 1)
                self.assertIn("invoice.txt", result["warnings"][0])
                self.assertIn("charset", result["warnings"][0])
                self.assertNotIn("19.50", result["warnings"][0])

    def test_binary_attachment_and_nested_text_preserve_provenance(self):
        nested = EmailMessage()
        nested.set_content("Cover")
        nested.add_attachment("Ref,Amount\n001,€19.50", subtype="csv", filename="invoice.csv",
                              charset="iso-8859-15")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("inside.txt", "Résumé")
        mail = EmailMessage()
        mail.set_content("Report")
        mail.add_attachment(nested, filename="forwarded.eml")
        mail.add_attachment(buf.getvalue(), maintype="application", subtype="zip",
                            filename="documents.zip", params={"charset": "iso-8859-15"})
        result = convert("message.eml", mail.as_bytes())
        self.assertEqual((result["status"], result["warnings"]), ("complete", []))
        table, inner = result["elements"][-2:]
        self.assertEqual(table["source_path"], ["forwarded.eml", "invoice.csv"])
        self.assertEqual(table["rows"][1], ["001", "€19.50"])
        self.assertEqual(inner["source_path"], ["documents.zip", "inside.txt"])
        self.assertEqual(inner["text"], "Résumé")

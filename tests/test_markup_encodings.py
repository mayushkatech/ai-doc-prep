"""Producer-specified markup encodings across SDK, exports and MIME."""
import io
import json
import unittest
from email.message import EmailMessage

from aidocprep import ParseError, convert, create_converter, write_document


CASES = (("windows-1251", "Россия"), ("Shift_JIS", "「日本語」"), ("gb18030", "计算机𠀀"))


def page(meta, value):
    return f"<html><head>{meta}</head><body><p>{value}</p></body></html>"


class MarkupEncodings(unittest.TestCase):
    def test_meta_charset_and_http_equiv_survive_both_exports(self):
        for codec, value in CASES:
            for meta in (f'<meta charset="{codec}">', f'<META CHARSET = {codec}>',
                         f'<meta content="text/html; charset={codec}" http-equiv="Content-Type">'):
                with self.subTest(codec=codec, meta=meta):
                    data = page(meta, value).encode(codec)
                    doc = convert("invoice.htm", data)
                    self.assertEqual((doc["status"], doc["warnings"]), ("complete", []))
                    self.assertEqual([e["text"] for e in doc["elements"]], [value])
                    self.assertIn(value, doc["document_html"])
                    output = io.BytesIO()
                    write_document("invoice.htm", data, output)
                    self.assertEqual(json.loads(output.getvalue())["elements"], doc["elements"])

    def test_leading_meta_on_anonymous_input_and_duplicate_aliases(self):
        data = '<meta charset="shift-jis"><meta charset=SJIS><p>「東京」</p>'.encode("shift_jis")
        doc = convert("anonymous", data)
        self.assertEqual((doc["format"], doc["warnings"], doc["elements"][0]["text"]), ("html", [], "「東京」"))

    def test_only_head_metadata_selects_the_codec(self):
        meta = '<meta charset="windows-1251">'
        for wrapper in (f"<!--{meta}-->", f"<script>var message='{meta}'</script>",
                        f"<style>/*{meta}*/</style>", f"<title>{meta}</title>",
                        '<meta name="description" content="text/html; charset=windows-1251">'):
            with self.subTest(wrapper=wrapper):
                data = page(wrapper + "<meta charset=UTF-8>", "España").replace("<body>", "<body>" + meta)
                doc = convert("country.html", data.encode())
                self.assertEqual((doc["status"], doc["warnings"]), ("complete", []))
                self.assertEqual(doc["elements"][-1]["text"], "España")

    def test_nested_templates_cannot_hide_or_override_head_encoding(self):
        for inside in ("<div>a</div>", "<meta charset=utf-8>", "<head></head>"):
            with self.subTest(inside=inside):
                template = f"<template><template></template>{inside}</template>"
                data = page(template + "<meta charset=windows-1251>", "Россия").encode("cp1251")
                doc = convert("country.html", data)
                self.assertEqual((doc["status"], doc["warnings"]), ("complete", []))
                self.assertEqual(doc["elements"][-1]["text"], "Россия")

    def test_bom_or_explicit_setting_resolves_declaration_conflict_with_warning(self):
        source = page("<meta charset=windows-1251>", "ગુજરાત")
        for codec in ("utf-8-sig", "utf-16", "utf-32", "utf-8"):
            with self.subTest(codec=codec):
                reader = create_converter(encoding="utf-8" if codec == "utf-8" else None)
                doc = reader.convert("invoice.html", source.encode(codec))
                self.assertEqual((doc["status"], doc["elements"][0]["text"]), ("partial", "ગુજરાત"))
                self.assertIn("conflicting charset", doc["warnings"][0])
        with self.assertRaisesRegex(ParseError, "byte order mark"):
            create_converter(encoding="cp1251").convert("invoice.html", source.encode("utf-8-sig"))

    def test_unknown_unsafe_and_conflicting_labels_cannot_silently_pass(self):
        for label in ("unknown-private", "unicode_escape", "utf-7", "base64", ""):
            with self.subTest(label=label):
                data = page(f'<meta charset="{label}">', "Private information").encode()
                with self.assertRaises(ParseError) as error:
                    convert("invoice.html", data)
                self.assertEqual((error.exception.code, error.exception.fmt), ("unsupported", "html"))
                self.assertNotIn("Private", str(error.exception))
                doc = create_converter(encoding="utf-8").convert("invoice.html", data)
                self.assertEqual(doc["status"], "partial")
                self.assertIn("unsupported charset", doc["warnings"][0])
        for head in ("<meta charset=utf-8><meta charset=windows-1251>",
                     "<meta charset=utf-8 charset=windows-1251>"):
            with self.assertRaisesRegex(ParseError, "Conflicting charset"):
                convert("conflict.html", page(head, "test").encode())

    def test_invalid_declared_bytes_fail_at_the_source_offset(self):
        for name, source in (("x.html", b'<meta charset="utf-8"><p>\xff</p>'),
                             ("x.xml", b'<?xml version="1.0" encoding="UTF-8"?><x>\xff</x>'),
                             ("x.xml", b'<x>\xff</x>')):
            with self.subTest(name=name), self.assertRaises(ParseError) as error:
                convert(name, source)
            self.assertEqual((error.exception.code, error.exception.fmt), ("damaged", name[2:]))
            self.assertIn(f"byte offset {source.index(255)} ", str(error.exception))

    def test_xml_multibyte_declarations_and_internal_entities(self):
        for codec, value in CASES:
            prolog = f'<?xml version="1.0" encoding="{codec}"?>'
            for source in (f"<item>{value}</item>",
                           f'<!DOCTYPE item [<!ENTITY local "{value}">]><item>&local;</item>'):
                with self.subTest(codec=codec, entity="DOCTYPE" in source):
                    doc = convert("invoice.xml", (prolog + source).encode(codec))
                    self.assertEqual((doc["status"], doc["warnings"]), ("complete", []))
                    self.assertEqual(doc["elements"][0]["text"], value)

    def test_xml_byte_order_before_charset_and_no_false_utf16(self):
        value = "東京銀行明細" * 75
        for codec in ("utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"):
            with self.subTest(codec=codec):
                source = f'<?xml version="1.0" encoding="{codec}"?><x>{value}</x>'
                doc = convert("x.xml", source.encode(codec))
                self.assertEqual((doc["warnings"], doc["elements"][0]["text"]), ([], value))
        with self.assertRaisesRegex(ParseError, "byte order"):
            convert("mismatch.html", b"<meta charset=utf-16><p>text</p>")

    def test_mime_precedence_and_recovery_do_not_affect_sibling(self):
        mail = EmailMessage()
        mail.set_content("Statement")
        source = page("<meta charset=windows-1252>", "Сумма").encode("cp1251")
        mail.add_attachment(source, maintype="text", subtype="html", filename="order.html",
                            params={"charset": "windows-1251"})
        source = page("<meta charset=shift_jis>", "「伝票」").encode("shift_jis")
        mail.add_attachment(source, maintype="text", subtype="html", filename="payment.html",
                            params={"charset": "us-ascii"})
        doc = convert("invoice.eml", mail.as_bytes())
        self.assertEqual(doc["status"], "partial")
        self.assertEqual([e["text"] for e in doc["elements"]], ["Statement", "Сумма", "「伝票」"])
        self.assertIn("order.html", doc["warnings"][0])
        self.assertIn("payment.html", doc["warnings"][1])

    def test_html_body_and_attachment_follow_their_own_charset(self):
        for codec, value in CASES:
            with self.subTest(codec=codec):
                mail = EmailMessage()
                source = page(f"<meta charset={codec}>", value).encode(codec)
                mail.set_content(source, maintype="text", subtype="html")
                mail.add_attachment(source, maintype="text", subtype="html", filename="invoice.html",
                                    params={"charset": codec})
                doc = convert("invoice.eml", mail.as_bytes())
                self.assertEqual((doc["status"], doc["warnings"]), ("complete", []))
                self.assertEqual([e["text"] for e in doc["elements"]], [value, value])
                self.assertEqual(doc["elements"][-1]["source_path"], ["invoice.html"])


if __name__ == "__main__":
    unittest.main()

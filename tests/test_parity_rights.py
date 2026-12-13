"""Offline controls for externally sourced benchmarks and original test recipes."""

import json
import sys
import unittest
from base64 import b64decode
from decimal import Decimal
from hashlib import pbkdf2_hmac, sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from zlib import decompress

import pyzipper
from Cryptodome.Cipher import AES
from Cryptodome.Util.Padding import unpad

from converter import ParseError, convert

PARITY = Path(__file__).with_name("parity")
with patch.object(sys, "path", [str(PARITY), *sys.path]):
    import fetch_holdouts
    import holdouts
    import markup_holdouts
    import wp_second_producer as wp
    from encrypted_samples import RTF_ENVELOPE, encrypted_odf
    from zip_cases import LOCKED
    from fixtures import Case
    from source_facts import fingerprint, json_fingerprint, matches, offsets


class SourceFacts(unittest.TestCase):
    def test_fingerprints_preserve_offsets_and_decoded_values(self):
        self.assertEqual(list(offsets("αβαβα", fingerprint("αβα"))), [0, 2])
        self.assertEqual(list(offsets("prefix É", fingerprint("É"), 6)), [7])
        self.assertFalse(matches("7", fingerprint("8")))
        self.assertFalse(matches(None, fingerprint("")))
        self.assertTrue(matches("original", "original"))  # Older local evidence.
        self.assertEqual(json_fingerprint({"a": 0, "b": [Decimal("12.30")]}),
                         json_fingerprint({"b": [Decimal("12.3")], "a": Decimal("-0")}))
        self.assertNotEqual(json_fingerprint("12"), json_fingerprint(12))
        self.assertNotEqual(json_fingerprint(True), json_fingerprint(1))

    def test_marked_content_must_be_inside_the_matching_run(self):
        anchor = {"text": fingerprint("shipment"), "contains": True, "marked": "underline"}
        case = Case("RTF-200", b"", "markup-heldout", {"anchors": [anchor]})
        entry = {"type": "paragraph", "text": "Read shipment",
                 "runs": [{"text": "shipment", "marks": ["underline"]}]}
        self.assertTrue(all(markup_holdouts.check(case, [entry], False).values()))
        entry["runs"][0]["text"] = "Read"
        self.assertFalse(all(markup_holdouts.check(case, [entry], False).values()))

    def test_coordinates_and_sheet_names_still_matter(self):
        gold = {"anchors": [[fingerprint("West"), "B2", fingerprint("19")]]}
        table = {"type": "table", "sheet": "West", "cells": [{"cell": "B2", "value": 19}]}
        self.assertTrue(all(holdouts.workbook_check(gold, [table], False).values()))
        table["sheet"] = "East"
        self.assertFalse(all(holdouts.workbook_check(gold, [table], False).values()))
        table["sheet"] = "West"
        table["cells"][0]["cell"] = "A2"
        self.assertFalse(all(holdouts.workbook_check(gold, [table], False).values()))

    def test_published_manifests_keep_digests_in_place_of_excerpts(self):
        def digest(value):
            self.assertEqual(set(value), {"length", "sha256"})
            self.assertRegex(value["sha256"], r"^[a-f0-9]{64}$")
            self.assertGreaterEqual(value["length"], 0)

        ordinary = fetch_holdouts.annotations()
        markup = markup_holdouts.LABELS
        self.assertEqual((len(ordinary), len(markup), len(ordinary.keys() | markup.keys())), (168, 48, 216))
        for key, meta in {**ordinary, **markup}.items():
            with self.subTest(case=key):
                self.assertTrue(meta["url"].startswith("https://"))
                self.assertRegex(meta["sha256"], r"^[a-f0-9]{64}$")
                self.assertTrue(meta["anchors"])
                for anchor in meta["anchors"] + meta.get("independent_anchors", []):
                    if isinstance(anchor, list):
                        digest(anchor[-1])
                        if meta.get("kind") == "heldout-grid":
                            digest(anchor[0])
                    else:
                        digest(anchor["text"])
                        for field in ("inline_code", "owner_subject"):
                            if field in anchor:
                                digest(anchor[field])
                        for _, _, value in anchor.get("cells", []):
                            digest(value)
                if "subject" in meta:
                    digest(meta["subject"])


class LocalSources(unittest.TestCase):
    def test_explicit_fetch_checks_bytes_and_rejects_stale_cache(self):
        value = b"original"
        meta = {"url": "https://example.org/source", "sha256": sha256(value).hexdigest()}
        with TemporaryDirectory() as tmp, patch.object(fetch_holdouts, "BASE", Path(tmp)), \
                patch.object(fetch_holdouts, "urlopen") as open_url:
            path = Path(tmp) / "markup-holdouts/MD-193.md"
            with self.assertRaises(FileNotFoundError):
                fetch_holdouts.read_input("MD-193", meta)
            open_url.assert_not_called()
            response = open_url.return_value.__enter__.return_value
            response.geturl.return_value = meta["url"]
            response.read.side_effect = [b"wrong", b"", value, b""]
            with self.assertRaises(ValueError):
                fetch_holdouts.read_input("MD-193", meta, fetch=True)
            self.assertFalse(path.exists())
            self.assertEqual(fetch_holdouts.read_input("MD-193", meta, fetch=True), value)
            self.assertEqual(fetch_holdouts.read_input("MD-193", meta), value)
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                fetch_holdouts.read_input("MD-193", meta, fetch=True)
            self.assertEqual(path.read_bytes(), b"changed")
            self.assertEqual(open_url.call_count, 2)

    def test_wp6_recipes_and_frozen_digests(self):
        generated = dict(wp.sources())
        self.assertEqual(len(generated), 12)
        for data in generated.values():
            self.assertEqual(ET.fromstring(data).tag.split("}")[-1], "document")
        expected = {f"WPD-{number:03}.wpd" for number in wp.SUPPORTED}
        self.assertEqual(set(wp.MANIFEST["producer"]), expected)
        self.assertEqual(set(wp.MANIFEST["sha256"]), generated.keys() | expected)
        with TemporaryDirectory() as tmp, patch.object(wp, "CACHE", Path(tmp)):
            with self.assertRaises(FileNotFoundError):
                wp.export(8)
            (Path(tmp) / "WPD-008.wpd").write_bytes(b"mismatch")
            with self.assertRaises(ValueError):
                wp.export(8)

    def test_zip_marker_has_only_project_plaintext(self):
        with pyzipper.AESZipFile(BytesIO(LOCKED)) as package:
            self.assertEqual(package.namelist(), ["locked.txt"])
            self.assertEqual(package.read("locked.txt", pwd=b"fixture-only"), b"Private fixture marker")

    def test_rtf_marker_has_only_project_plaintext_and_one_sibling(self):
        with pyzipper.AESZipFile(BytesIO(RTF_ENVELOPE)) as package:
            self.assertEqual(package.namelist(), ["private.rtf", "END.txt"])
            self.assertEqual(package.read("private.rtf", pwd=b"fixture-only"), br"{\rtf1\ansi Hidden dispatch note}")
            self.assertEqual(package.read("END.txt"), b"Readable sibling")
        result = convert("envelope.zip", RTF_ENVELOPE)
        self.assertEqual(result["status"], "partial")
        self.assertEqual([e["text"] for e in result["elements"]], ["Readable sibling"])

    def test_odf_markers_contain_only_a_minimal_authored_body(self):
        ns = "{urn:oasis:names:tc:opendocument:xmlns:manifest:1.0}"
        for fmt, kind in (("ODT", "text"), ("ODP", "presentation")):
            payload = encrypted_odf(fmt)
            with ZipFile(BytesIO(payload)) as package:
                self.assertEqual(package.namelist(), ["mimetype", "content.xml", "META-INF/manifest.xml"])
                manifest = ET.fromstring(package.read("META-INF/manifest.xml"))
                iv = b64decode(manifest.find(".//" + ns + "algorithm").get(ns + "initialisation-vector"))
                params = manifest.find(".//" + ns + "key-derivation")
                key = pbkdf2_hmac("sha1", sha256(b"fixture-only").digest(), b64decode(params.get(ns + "salt")),
                                  int(params.get(ns + "iteration-count")), 32)
                content = AES.new(key, AES.MODE_CBC, iv).decrypt(package.read("content.xml"))
                xml = ET.fromstring(decompress(unpad(content, 16), wbits=-15))
                self.assertEqual(xml[0][0].tag.split("}")[-1], kind)
                self.assertEqual(list(xml.itertext()), [])
            with self.assertRaises(ParseError) as error:
                convert("case." + fmt.lower(), payload)
            self.assertEqual(error.exception.code, "encrypted")

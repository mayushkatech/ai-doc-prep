"""Offline retrieval and source-citation contracts."""

import copy
import hashlib
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator
from openpyxl import Workbook

from aidocprep import CitationResolver, cite_chunk, convert, retrieval
from aidocprep.chunks import iter_chunks, write_chunks
from aidocprep.tokenizer import load_tokenizer
from compatibility.beta_client import FROZEN, frozen_json
from quality.retrieval import LABELS, Label, benchmark, evaluate


def with_id(chunk):
    payload = {k: v for k, v in chunk.items() if k != "chunk_id"}
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return dict(payload, chunk_id=hashlib.sha256(serialized.encode()).hexdigest())


class CitationTests(unittest.TestCase):
    def setUp(self):
        self.document = frozen_json("partial.json")
        self.chunk = json.loads((FROZEN / "partial.chunks.jsonl").read_bytes().splitlines()[-1])

    def test_archived_chunks_and_partial_conversions_need_no_tokenizer(self):
        with patch("aidocprep.tokenizer.load_tokenizer", side_effect=AssertionError):
            quote, = cite_chunk(self.document, self.chunk)
        self.assertEqual(quote["quote"], "Invoice A001 — ₹42")
        self.assertEqual(quote["source"], "bundle.zip")
        self.assertEqual(quote["source_path"], ["nested.zip", "invoice.txt"])
        self.assertEqual(quote["document_sha256"], self.chunk["document_sha256"])
        self.assertEqual(quote["chunk_id"], self.chunk["chunk_id"])
        quote["source_path"].clear()
        self.assertEqual(self.chunk["spans"][0]["source_path"], ["nested.zip", "invoice.txt"])
        self.assertEqual(self.document["elements"][-1]["source_path"], ["nested.zip", "invoice.txt"])

    def test_needs_full_document_and_valid_digests(self):
        for document in [None, {}, dict(self.document, excerpt=True), dict(self.document, element_count=2),
                         dict(self.document, warnings=[]), dict(self.document, schema_version="2.0"),
                         dict(self.document, elements=self.document["elements"] * 2)]:
            with self.subTest(document=document), self.assertRaises(ValueError):
                cite_chunk(document, self.chunk)
        for chunk in [None, {}, dict(self.chunk, chunk_id="0" * 64), dict(self.chunk, limit=30),
                      with_id(dict(self.chunk, document_sha256="0" * 64))]:
            with self.subTest(chunk=chunk), self.assertRaises(ValueError):
                cite_chunk(self.document, chunk)
        with self.assertRaises(ValueError):
            cite_chunk(self.document, self.chunk, include_context="no")

    def test_resolver_owns_its_snapshot_and_checks_each_lookup(self):
        with patch("aidocprep.tokenizer.load_tokenizer", side_effect=AssertionError):
            resolver = CitationResolver(self.document)
            expected = cite_chunk(self.document, self.chunk)
            self.document["elements"][-1]["text"] = "Changed"
            self.document["elements"][-1]["source_path"].clear()
            resolver.cite(self.chunk)[0]["source_path"].clear()
            self.assertEqual(resolver.cite(self.chunk), expected)
            with self.assertRaises(ValueError):
                CitationResolver(self.document).cite(self.chunk)
            with self.assertRaises(ValueError):
                resolver.cite(self.chunk, include_context=1)
            with self.assertRaises(ValueError):
                resolver.cite(dict(self.chunk, chunk_id="0" * 64))
            with self.assertRaises(ValueError):
                resolver.cite(with_id(dict(self.chunk, text="Wrong")))

    def test_recomputing_chunk_id_cannot_override_source_evidence(self):
        for changes in ({"source": "other.zip"}, {"status": "complete"}, {"text": "Other"},
                        {"spans": []}, {"token_count": 0}, {"tokenizer": "missing"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                cite_chunk(self.document, with_id({**self.chunk, **changes}))
        for changes in ({"start": -1}, {"start": False}, {"chunk_end": 12}, {"end": 99},
                        {"element_id": "e999"}, {"role": "context"}, {"page": 1},
                        {"source_path": ["invoice.txt"]}, {"source_format": "xlsx"}):
            modified = copy.deepcopy(self.chunk)
            modified["spans"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                cite_chunk(self.document, with_id(modified))

    def test_invalid_options_fail_before_loading_tokenizer(self):
        with patch("aidocprep.tokenizer.load_tokenizer", side_effect=AssertionError):
            for key in ("strategy", "table_headers"):
                for value in ("off", None, True, []):
                    with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                        list(iter_chunks(self.document, **{key: value}))
        for k in (-1, 0, False, 1.5):
            with self.assertRaises(ValueError):
                evaluate([], k=k)


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.encoder = load_tokenizer()
        except RuntimeError as error:
            raise unittest.SkipTest(str(error)) from error
        schema = Path(__file__).resolve().parents[1] / "web/schemas/aidocprep-chunks-v1.json"
        cls.validator = Draft202012Validator(json.loads(schema.read_bytes()))

    def verified(self, document, **options):
        chunks = list(iter_chunks(document, **options))
        encoder = load_tokenizer(options["tokenizer"]) if "tokenizer" in options else self.encoder
        resolver = CitationResolver(document)
        recovered = {e["id"]: "" for e in document["elements"]}
        for chunk in chunks:
            self.validator.validate(chunk)
            self.assertEqual(chunk["token_count"], len(encoder.encode_ordinary(chunk["text"])))
            self.assertLessEqual(chunk["token_count"], options.get("limit", 512))
            quotes = cite_chunk(document, chunk, include_context=True)
            self.assertEqual(resolver.cite(chunk, include_context=True), quotes)
            self.assertEqual(len(quotes), len(chunk["spans"]))
            content = [q for q in quotes if q["role"] == "content"]
            self.assertTrue(content)
            self.assertEqual(resolver.cite(chunk), content)
            self.assertEqual(cite_chunk(document, chunk), content)
            for quote in quotes:
                self.assertEqual(quote["quote"], chunk["text"][quote["chunk_start"]:quote["chunk_end"]])
                if quote["role"] == "content":
                    key = quote["element_id"]
                    self.assertEqual(quote["start"], len(recovered[key]))
                    recovered[key] += quote["quote"]
        self.assertEqual(recovered, {e["id"]: e["text"] for e in document["elements"]})
        return chunks

    def test_citations_expose_source_lines_and_json_pointers(self):
        for name, data, field, expected in (
            ("log.ndjson", b'{"id":1}\nbroken\n{"id":3}', "line", [1, 3]),
            ("data.json", b'{"a/b":1,"x~y":2}', "pointer", ["/a~1b", "/x~0y"]),
            ("array.json", b'["a","b"]', "pointer", ["/0", "/1"]),
            ("root.json", b'{}', "pointer", [""]),
        ):
            with self.subTest(source=name):
                doc = convert(name, data, preview=False)
                chunk, = self.verified(doc)
                self.assertTrue(all(field not in span for span in chunk["spans"]))
                self.assertEqual([quote[field] for quote in cite_chunk(doc, chunk)], expected)
                resolver = CitationResolver(doc)
                doc["elements"][0].pop(field)
                self.assertEqual([quote[field] for quote in resolver.cite(chunk)], expected)
                altered = copy.deepcopy(chunk)
                altered["spans"][0][field] = expected[-1]
                with self.assertRaises(ValueError):
                    resolver.cite(with_id(altered))

    def test_xml_labels_are_verified_but_only_source_values_are_quoted(self):
        data = b'<order><part qty="4">Bolt</part><part qty="1">Nut</part></order>'
        doc = convert("order.xml", data, preview=False)
        chunk, = self.verified(doc)
        self.assertEqual(chunk["text"], '/order[1]/part[1] qty="4" Bolt\n/order[1]/part[2] qty="1" Nut')
        resolver = CitationResolver(doc)
        first, second = resolver.cite(chunk)
        self.assertEqual((first["quote"], second["quote"]), ("Bolt", "Nut"))
        for quote, field in zip((first, second), doc["elements"], strict=True):
            for key in ("xml_path", "tag", "attributes", "xml_content"):
                self.assertEqual(quote[key], field[key])
        first["attributes"].clear()
        self.assertEqual(resolver.cite(chunk)[0]["attributes"], {"qty": "4"})
        forged = copy.deepcopy(chunk)
        forged["spans"][0]["attributes"] = {"qty": "9"}
        for changed in (forged, dict(chunk, text=chunk["text"].replace('qty="4"', 'qty="9"'))):
            with self.assertRaises(ValueError):
                resolver.cite(with_id(changed))
        # Archived chunks and tight budgets carry only the original text.
        plain, = self.verified(doc, limit=6, overlap=0)
        self.assertEqual(plain["text"], "Bolt\nNut")
        legacy = with_id(dict(plain, limit=512, overlap=64))
        self.assertEqual(cite_chunk(doc, legacy)[1]["attributes"], {"qty": "1"})

    def test_xml_fields_tails_and_overlap_follow_the_token_budget(self):
        data = '<root id="a"><item n="4">Тест</item> next <ok/><item n="6">雪</item></root>'
        doc = convert("notes.xml", data.encode(), preview=False)
        chunk, = self.verified(doc)
        attrs, item, tail, last = cite_chunk(doc, chunk)
        self.assertEqual(attrs["quote"], '{"id": "a"}')
        self.assertEqual(attrs["xml_content"], "attributes")
        self.assertEqual((item["xml_path"], last["xml_path"]), ("/root[1]/item[1]", "/root[1]/item[2]"))
        self.assertEqual((tail["xml_path"], tail["xml_content"], tail["quote"]), ("/root[1]", "tail", " next "))
        self.assertNotIn("attributes", tail)
        for limit in (4, 14, 20, 32, 40):
            with self.subTest(limit=limit):
                self.verified(doc, limit=limit, overlap=limit - 1)
        empty = convert("flags.xml", b"<root><paid/><approved/></root>", preview=False)
        stream = io.BytesIO()
        self.assertEqual(write_chunks(empty, stream), 0)
        self.assertEqual(stream.getvalue(), b"")

    def test_bulk_citations_index_the_document_and_each_table_only_once(self):
        # Guard against quadratic work without imposing timings on CI runners.
        doc = convert("orders.csv", b"Order,Count\n" + b"".join(
            f"A{i},{i}\n".encode() for i in range(256)), preview=False)
        chunks = list(iter_chunks(doc, limit=16, overlap=0, table_headers="first"))
        self.assertGreater(len(chunks), 50)
        with (patch.object(retrieval, "_source_index", wraps=retrieval._source_index) as index,
              patch.object(retrieval, "_table_pieces", wraps=retrieval._table_pieces) as rows,
              patch.object(retrieval, "_digest", wraps=retrieval._digest) as digest):
            resolver = CitationResolver(doc)
            self.assertEqual(rows.call_count, 0)
            for chunk in reversed(chunks):
                self.assertTrue(resolver.cite(chunk))
            self.assertEqual(index.call_count, 1)
            self.assertEqual(rows.call_count, 1)
            self.assertEqual(sum("elements" in call.args[0] for call in digest.call_args_list), 1)
        forged = copy.deepcopy(chunks[-1])
        forged["spans"][0]["row"] = 99
        with self.assertRaises(ValueError):
            resolver.cite(with_id(forged))

    def test_default_output_unchanged_and_paragraph_strategy_carries_heading(self):
        doc = convert("days.md", b"# Friday\n\nFirst.\n\nSecond.\n\n# Monday\n\nThird.")
        default = self.verified(doc)
        self.assertEqual(default, list(iter_chunks(doc, strategy="balanced", table_headers="auto")))
        self.assertEqual(len(default), 2)
        chunks = self.verified(doc, strategy="paragraph")
        self.assertEqual([c["text"] for c in chunks], ["Friday\nFirst.", "Friday\nSecond.", "Monday\nThird."])
        self.assertEqual([span["role"] for span in chunks[1]["spans"]], ["context", "content"])
        self.assertEqual([q["quote"] for q in cite_chunk(doc, chunks[1])], ["Second."])
        damaged = copy.deepcopy(chunks[1])
        damaged["spans"][0]["chunk_start"] = 1
        with self.assertRaises(ValueError):
            cite_chunk(doc, with_id(damaged))

    def test_sentence_boundaries_and_long_unicode_fallback(self):
        for first in ("Dispatch cost is 12.50 euros. ", "Ready? ", "“Complete!” ", "第一项。", "समाप्त। ", "اين؟ "):
            with self.subTest(first=first):
                doc = convert("guide.txt", (first + "Wait for the next step " * 3 + "🪐" * 6).encode())
                limit = len(self.encoder.encode_ordinary(first)) + 2
                chunks = self.verified(doc, strategy="sentence", limit=limit, overlap=1)
                self.assertEqual(chunks[0]["text"], first)
                self.assertTrue(any(s["role"] == "overlap" for c in chunks for s in c["spans"]))

    def test_header_controls_and_overlaps_are_distinct(self):
        for row in (b"1,2", b"Key,Value"):
            doc = convert("values.csv", row + b"\n3,4\n5,6\n7,8\n9,10\n11,12")
            for mode in ("auto", "first", "none"):
                with self.subTest(first=row, mode=mode):
                    chunks = self.verified(doc, limit=14, overlap=0, table_headers=mode)
                    self.assertGreater(len(chunks), 1)
                    headers = [s["row"] for c in chunks for s in c["spans"] if s["role"] == "context"]
                    expected = mode == "first" or (mode == "auto" and row == b"Key,Value")
                    self.assertEqual(headers, [1] * (len(chunks) - 1) if expected else [])

    def test_sparse_sheet_addresses_validated_across_row_fragments(self):
        workbook = Workbook()
        workbook.active["C7"] = "long notes " * 50
        workbook.active["H7"] = "end"
        stream = io.BytesIO()
        workbook.save(stream)
        workbook.close()
        doc = convert("stock.xlsx", stream.getvalue(), preview=False)
        chunks = self.verified(doc, limit=11, overlap=2, strategy="sentence")
        self.assertGreater(len(chunks), 3)
        self.assertEqual(cite_chunk(doc, chunks[0])[0]["cells"], ["C7"])
        wrong = copy.deepcopy(chunks[0])
        wrong["spans"][0]["cells"] = ["A1"]
        with self.assertRaises(ValueError):
            cite_chunk(doc, with_id(wrong))

    def test_jsonl_parity_for_mixed_content_and_small_budgets(self):
        doc = convert("sample.md", b"# Guide\n\nBrief.\n\n" + b"Many words. " * 7
                      + b"\n\nA|B\n---|---\n1|2\n3|4\n5|6\n\nDone.")
        for strategy in ("balanced", "paragraph", "sentence"):
            for limit in (2, 9, 20):
                options = dict(strategy=strategy, limit=limit, overlap=limit // 2, table_headers="first")
                with self.subTest(**options):
                    expected = self.verified(doc, **options)
                    stream = io.BytesIO()
                    self.assertEqual(write_chunks(doc, stream, **options), len(expected))
                    self.assertEqual([json.loads(line) for line in stream.getvalue().splitlines()], expected)

    def test_retrieval_metrics_count_misses_and_require_exact_location(self):
        documents = [convert(name, b"Common term") for name in ("one.txt", "two.txt")]
        labels = [Label("common", "two.txt", "e1", "term"), Label("absent", "one.txt", "e1", "term"),
                  Label("common", "one.txt", "e1", "term", "other.txt")]
        self.assertEqual(evaluate(documents, labels, k=1)["hits"], 0)
        result = evaluate(documents, labels, k=2)
        self.assertEqual([r["rank"] for r in result["ranks"]], [2, None, None])
        self.assertEqual(result["hit_at_k"], 1 / 3)
        self.assertEqual(result["mrr_at_k"], 1 / 6)

    def test_currency_and_amount_travel_together_at_token_boundaries(self):
        for amount in ("12.50 euros", "₹1,250.75", "USD12.00", "1 530,45 EUR", "CHF 4’245.00", "-25.09 USD"):
            doc = convert("cost.txt", ("First term. The new amount is " + amount + " per user.").encode())
            minimum = len(self.encoder.encode_ordinary(amount))
            for strategy in ("balanced", "sentence", "paragraph"):
                for limit in (minimum, minimum + 3):
                    with self.subTest(amount=amount, strategy=strategy, limit=limit):
                        chunks = self.verified(doc, strategy=strategy, limit=limit, overlap=limit - 1)
                        self.assertTrue(any(amount in q["quote"] for c in chunks for q in cite_chunk(doc, c)))
        # An indivisible amount larger than a chunk still has to make progress.
        doc = convert("cost.txt", b"USD 42.00 plus taxes")
        self.verified(doc, limit=1, overlap=0)

    def test_heading_context_does_not_emit_an_uncitable_chunk(self):
        doc = convert("note.md", b"# Invoice\n\nFirst.\n\nUSD 12.95 is due today.")
        for overlap in (0, 5):
            with self.subTest(overlap=overlap):
                chunks = self.verified(doc, strategy="paragraph", limit=6, overlap=overlap)
                self.assertEqual(chunks[0]["text"], "Invoice\nFirst.")
                self.assertTrue(chunks[1]["text"].startswith("USD 12.95"))

    def test_signed_currency_stays_intact_across_chunk_boundaries(self):
        self.check_signed_prices("o200k_base", self.encoder)

    def test_signed_currency_cl100k(self):
        try:
            encoder = load_tokenizer("cl100k_base")
        except RuntimeError as exc:
            self.skipTest(str(exc))
        self.check_signed_prices("cl100k_base", encoder)

    def check_signed_prices(self, tokenizer, encoder):
        for amount in ("-$12.50", "($12.50)", "−₹12.50", "-USD 12.50", "(12,50 EUR)", "CHF (12’300.00)"):
            lead = "The refund in this month is "
            doc = convert("refund.txt", (lead + amount + " after taxes.").encode())
            begin, end = len(lead), len(lead) + len(amount)
            minimum = len(encoder.encode_ordinary(amount))
            for limit, overlap in ((8, 0), (minimum, minimum - 1), (minimum + 2, 3)):
                with self.subTest(amount=amount, tokenizer=tokenizer, limit=limit, overlap=overlap):
                    chunks = self.verified(doc, tokenizer=tokenizer, limit=limit, overlap=overlap)
                    if limit >= minimum:
                        for chunk in chunks:
                            for span in chunk["spans"]:
                                if span["start"] < end and span["end"] > begin:
                                    self.assertLessEqual(span["start"], begin)
                                    self.assertGreaterEqual(span["end"], end)

    def test_labelled_benchmark_is_reproducible_offline(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError("unexpected network")):
            report = benchmark(k=3)
            self.assertEqual(report, benchmark(k=3))
        results = report["strategies"]
        self.assertEqual(set(results), {"balanced", "sentence", "paragraph"})
        for result in results.values():
            self.assertEqual(result["queries"], len(LABELS))
            self.assertEqual(result["hits"], len(LABELS))
            self.assertGreater(result["tokens"], 0)

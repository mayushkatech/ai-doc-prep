"""Compare chunk strategies on labelled, synthetic documents using offline BM25."""

import argparse
import io
import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aidocprep import CitationResolver, convert
from aidocprep.chunks import iter_chunks


@dataclass(frozen=True)
class Label:
    query: str
    source: str
    element_id: str
    answer: str
    member: str | None = None


# Labels are independent of chunk boundaries. The same answer can occur in
# multiple places. A hit requires evidence in the intended source element.
LABELS = (
    Label("night pickup refrigerated vans", "dispatch.md", "e2", "bay 12"),
    Label("night pickup parcel desk", "dispatch.md", "e3", "after 21:30"),
    Label("morning pickup parcel desk", "dispatch.md", "e5", "before 09:15"),
    Label("intact return seals", "returns.txt", "e1", "within 30 days"),
    Label("return fee for international orders", "returns.txt", "e1",
          "International orders incur a return fee of 12.50 euros."),
    Label("return confirmation number", "returns.txt", "e1", "for six months"),
    Label("Coimbatore delivery radius", "coverage.csv", "e1", "Coimbatore | 14"),
    Label("Pune delivery radius", "coverage.csv", "e1", "Pune | 25"),
    Label("express cart repair", "notices.jsonl", "e2", '"ticket":"B-704"'),
    Label("north depot delivery", "depots.zip", "e1", "gate seven", "north/gates.txt"),
    Label("south depot delivery", "depots.zip", "e2", "gate seven", "south/gates.txt"),
)


def documents():
    data = {
        "dispatch.md": (
            "# Night pickup\n\nRefrigerated vans should park in bay 12.\n\n"
            "The parcel desk releases express orders after 21:30.\n\n"
            "# Morning pickup\n\nThe parcel desk accepts delivery requests before 09:15."
        ),
        "returns.txt": (
            "Products with intact seals qualify for a return within 30 days. "
            "Refunds go directly to the original payment method after inspection. "
            "Keep a copy of the dispatch form and the tracking receipt. "
            "International orders incur a return fee of 12.50 euros. "
            "Domestic orders have no fee. Save the return confirmation number for six months."
        ),
        "coverage.csv": (
            "city,delivery radius km\nPune,25\nDelhi,28\nMumbai,38\nJaipur,15\n"
            "Kochi,18\nSurat,17\nBengaluru,33\nChennai,23\nCoimbatore,14"
        ),
        "notices.jsonl": (
            '{"job":"repair desk","ticket":"A-703"}\n'
            '{"job":"express cart repair","ticket":"B-704"}\n'
            '{"job":"refrigerated cart repair","ticket":"C-705"}'
        ),
    }
    archive = io.BytesIO()
    with ZipFile(archive, "w") as output:
        for depot in ("north", "south"):
            output.writestr(f"{depot}/gates.txt", f"The {depot} depot accepts delivery at gate seven.")
    return [convert(name, text.encode(), preview=False) for name, text in data.items()] + [
        convert("depots.zip", archive.getvalue(), preview=False)
    ]


def _words(text):
    return re.findall(r"\w+", text.casefold())


def _rank(chunks, queries):
    """BM25 with k1=1.2 and b=0.75. Ties keep corpus reading order."""
    terms = [Counter(_words(chunk["text"])) for chunk in chunks]
    lengths = [sum(counts.values()) for counts in terms]
    mean = sum(lengths) / len(terms) if any(lengths) else 1
    df = Counter(word for counts in terms for word in counts)
    idf = {word: math.log1p((len(terms) - freq + 0.5) / (freq + 0.5)) for word, freq in df.items()}
    for query in queries:
        words = dict.fromkeys(_words(query))
        scores = []
        for counts, length in zip(terms, lengths):
            norm = 1.2 * (0.25 + 0.75 * length / mean)
            scores.append(sum(idf[w] * counts[w] * 2.2 / (counts[w] + norm) for w in words if counts[w]))
        yield sorted((i for i, value in enumerate(scores) if value), key=scores.__getitem__, reverse=True)


def _matches(label, citations):
    return any(
        span["role"] == "content" and span["source"] == label.source
        and span["element_id"] == label.element_id and label.answer in span["quote"]
        and (label.member is None or span.get("source_path") == [label.member])
        for span in citations
    )


def evaluate(corpus, labels=LABELS, *, k=3, **options):
    """Count unanswered queries as zero for both hit rate and reciprocal rank."""
    if type(k) is not int or k < 1 or not labels:
        raise ValueError("Supply at least one label and a positive integer k.")
    chunks, citations = [], []
    for document in corpus:
        resolver = CitationResolver(document)
        for chunk in iter_chunks(document, **options):
            chunks.append(chunk)
            citations.append(resolver.cite(chunk))
    ranks = []
    for label, ranking in zip(labels, _rank(chunks, (item.query for item in labels))):
        rank = next((rank for rank, i in enumerate(ranking[:k], 1) if _matches(label, citations[i])), None)
        ranks.append({"query": label.query, "rank": rank})
    found = [result["rank"] for result in ranks if result["rank"] is not None]
    return {
        "chunks": len(chunks), "tokens": sum(chunk["token_count"] for chunk in chunks),
        "queries": len(ranks), "hits": len(found), "hit_at_k": len(found) / len(ranks),
        "mrr_at_k": sum(1 / rank for rank in found) / len(ranks), "ranks": ranks,
    }


def benchmark(*, k=3, limit=48, overlap=6, tokenizer="o200k_base", table_headers="auto"):
    corpus = documents()
    options = dict(limit=limit, overlap=overlap, tokenizer=tokenizer, table_headers=table_headers)
    return {
        "corpus": "synthetic-v1", "ranker": "BM25", "k": k, **options,
        "strategies": {
            strategy: evaluate(corpus, k=k, strategy=strategy, **options)
            for strategy in ("balanced", "paragraph", "sentence")
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--limit", type=int, default=48)
    parser.add_argument("--overlap", type=int, default=6)
    parser.add_argument("--tokenizer", choices=("o200k_base", "cl100k_base"), default="o200k_base")
    parser.add_argument("--table-headers", choices=("auto", "first", "none"), default="auto")
    try:
        report = benchmark(**vars(parser.parse_args()))
    except (ValueError, RuntimeError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))

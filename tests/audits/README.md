# Historical Docker audits

These eight rounds started on 7 December 2026. Their results describe the builds under test at that time. Each ledger contains per-file evidence. None of this material goes into the SDK archives.

| Round | Narrative | Counts | Per-file evidence |
| --- | --- | --- | --- |
| 1 | [Report](2026-12-07-docker-100x100/report.md) | [Summary](2026-12-07-docker-100x100/summary.json) | [Ledger](2026-12-07-docker-100x100/files.jsonl) |
| 2 | [Report](2026-12-07-docker-100x100-round2/report.md) | [Summary](2026-12-07-docker-100x100-round2/summary.json) | [Ledger](2026-12-07-docker-100x100-round2/files.jsonl) |
| 3 | [Report](2026-12-07-docker-100x100-round3/report.md) | [Summary](2026-12-07-docker-100x100-round3/summary.json) | [Ledger](2026-12-07-docker-100x100-round3/files.jsonl) |
| 4 | [Report](2026-12-07-docker-100x100-round4/report.md) | [Summary](2026-12-07-docker-100x100-round4/summary.json) | [Ledger](2026-12-07-docker-100x100-round4/files.jsonl) |
| 5 | [Report](2026-12-07-docker-100x100-round5/report.md) | [Summary](2026-12-07-docker-100x100-round5/summary.json) | [Ledger](2026-12-07-docker-100x100-round5/files.jsonl) |
| 6 | [Report](2026-12-07-docker-100x100-round6/report.md) | [Summary](2026-12-07-docker-100x100-round6/summary.json) | [Ledger](2026-12-07-docker-100x100-round6/files.jsonl) |
| 7 | [Report](2026-12-07-docker-100x100-round7/report.md) | [Summary](2026-12-07-docker-100x100-round7/summary.json) | [Ledger](2026-12-07-docker-100x100-round7/files.jsonl) |
| 8 | [Report](2026-12-07-docker-100x100-round8/report.md) | [Summary](2026-12-07-docker-100x100-round8/summary.json) | [Ledger](2026-12-07-docker-100x100-round8/files.jsonl) |

## Public records

The eight ledgers retain 80,000 distinct input fingerprints, response hashes where recorded, file sizes, format, batch, HTTP status, parser status and reviewed outcome. The public copies omit source URLs, file names, message contents, extracted text, warning details and examples. Each summary records the digest of the earlier ledger in `historical_ledger_sha256` and the public copy in `ledger_sha256`. The counts are from the original runs. A missing response hash means that the original run did not record one.

[SHA256SUMS](SHA256SUMS) covers the eight public ledgers using LF line endings and paths from the repository root. Run these offline checks from a full checkout.

```sh
python -m unittest discover -s tests -p test_license_policy.py -v
```

The [100-document](2026-12-07-public-100.md) and [54-document](2026-12-07-public-documents.md) checks keep only input hashes and outcomes. The [December 8 follow-up](2026-12-08-parser-fixes.json) retains aggregate results.

Keep raw source and extracted content outside Git and CI artifacts. Review new ledgers for rights and privacy before sharing. Earlier commits and the v1.0.0 tag still reference the original records. Use a shallow checkout of current main for the reduced dataset. See [third-party notices](../../THIRD_PARTY_NOTICES.md).

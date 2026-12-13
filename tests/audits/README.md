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

[SHA256SUMS](SHA256SUMS) names paths from the repository root. Digests cover the original Git blob bytes. Windows can change LF to CRLF on checkout. To check the committed bytes from a full checkout on either platform, enable `AIDOCPREP_TEST_INSTALL=1` as described in [the contributor guide](../../CONTRIBUTING.md#optional-package-and-corpus-checks) and run this command from the repository root.

```sh
python -m unittest discover -s tests -p test_release_contents.py -k historical_ledger -v
```

Keep these historical files and links until another reviewer has downloaded any replacements and verified every checksum. Earlier Git history still contains the files.

For future audits, commit the report, summary, SHA-256 manifest and a permanent download link for each versioned ledger. Before uploading any ledger, review rights and privacy under the [third-party notices](../../THIRD_PARTY_NOTICES.md), remove private content, and obtain maintainer authorization. Store approved ledgers as separate versioned release assets, outside the SDK and short-lived CI artifacts.

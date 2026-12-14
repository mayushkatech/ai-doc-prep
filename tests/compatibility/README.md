# Compatibility fixtures

The versioned fixtures come from the reviewed 0.3.0 candidate at commit
`d25ebf063ae9fdc4b255ea557c13b56b0028da44`. The Windows wheel used for capture
has SHA-256 `5d1edc7d32e2db581860aa9f5926ed053680aab331662635163b03491537c390`.

- [Complete document](v0.3.0/complete.json) contains two UTF-8 paragraphs.
- [Partial document](v0.3.0/partial.json) recovers two members of an archive,
  including one from a nested archive, and reports the skipped empty member.
- [Partial chunks](v0.3.0/partial.chunks.jsonl) use the partial document with
  `o200k_base`, a limit of 32 tokens and zero overlap.
- [Failed response](v0.3.0/failed.json) is HTTP 422 from `/api/document` for a
  malformed archive.

The JSON documents are the direct output of the beta SDK's binary
`write_document` writer. The document and chunk schemas are copies from the
reviewed server. [The client](beta_client.py) builds the synthetic inputs and
exercises the beta API, including the workspace multipart response and legacy
schema URL.

From the checkout root, run the compatibility tests with the existing test
requirements and local tokenizer cache.

```sh
python -m unittest discover -s tests -p test_compatibility.py -v
```

CI exercises the published [1.0.0 wheel](https://github.com/mayushkatech/ai-doc-prep/releases/download/v1.0.0/aidocprep-1.0.0-py3-none-any.whl)
and [1.0.1 wheel](https://github.com/mayushkatech/ai-doc-prep/releases/download/v1.0.1/aidocprep-1.0.1-py3-none-any.whl)
in separate jobs. To reproduce both, run the command below once per baseline.
The reviewed 0.3.0 wheel also works for local checks. The rehearsal verifies
the baseline version and SHA-256 before installation. Pass a platform-matching
local Pillow wheel to exercise the installed OCR provider in every stage.

```sh
python tests/compatibility/rehearse_upgrade.py BASELINE_WHEEL CANDIDATE_WHEEL --pillow-wheel PILLOW_WHEEL
```

The rehearsal uses two disposable environments and a loopback server. It
installs the baseline in the first environment, saves complete and partial CLI
outputs, upgrades that environment and reads the files through the candidate
SDK, then rolls back and reads the candidate files through the baseline SDK.
The second environment keeps the baseline installed while the frozen client connects
to the candidate's HTTP handler. The handler and schemas come from the
checkout. Tokenizer and chunk checks run in the compatibility tests.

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

Run the offline wheel rehearsal with the reviewed beta wheel and the candidate
wheel. Pass a platform-matching local Pillow wheel to exercise the installed
OCR provider in every stage.

```sh
python tests/compatibility/rehearse_upgrade.py BETA_WHEEL CANDIDATE_WHEEL --pillow-wheel PILLOW_WHEEL
```

The rehearsal uses two disposable environments and a loopback server. It
installs the beta in the first environment, saves complete and partial CLI
outputs, upgrades that environment and reads the files through the candidate
SDK, then downgrades and reads the candidate files through the beta SDK. The
second environment keeps the beta installed while the frozen client connects
to the candidate's HTTP handler. The handler and schemas come from the
checkout. Tokenizer and chunk checks run in the compatibility tests.

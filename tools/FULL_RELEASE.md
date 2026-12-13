# Full image release procedure for v1.0.1

**Distribution is on hold.** Work from a complete checkout on a private
Linux amd64 or Windows machine with a Linux Docker engine. Keep all generated
files under ignored `output/` directories on restricted storage. Never upload
the build cache, the original source tree, the private review, approval
documents, the local index or a rehearsal. The SDK and lean image have
separate review procedures.

## Rehearse without registry access

Use Python 3.14 with the project test dependencies, cryptography, and
[ORAS 1.4.0](https://oras.land/docs/installation/) on PATH. Verify the
[upstream release checksums](https://github.com/oras-project/oras/releases/download/v1.4.0/oras_1.4.0_checksums.txt)
before using ORAS. The Linux amd64 build is pinned in CI. Docker Desktop
must export an OCI archive preserving its index and linux/amd64 manifest.

1. Check the original review and [distribution records](../container/DISTRIBUTION.md).
   The source policy pins the reviewed build commit and local Docker image ID.
   Never substitute the current HEAD or a new build for the pinned application.
2. Run the [source selection](SOURCE_POLICY.md), the [offline rebuild and
   extraction checks](REBUILD.md) and the [native provenance checks](../container/NATIVE.md).
   For the latter, install `pypi-attestations==0.0.32` in a separate
   verification environment and run with `--signatures`. The first acquisition
   of public upstream evidence needs network access. Cached inputs support
   offline replay. An unsigned comparison fails the release check.
3. Run `python tests/full_offline.py aidocprep:full-1.0.1-private` after
   compilation stops. Check all 49 named and 49 extensionless documents.
   Preserve the results with the image ID and corpus hashes.
4. Run the following commands in the test environment. The paths assume the
   original private tree in `output/review-v1.0.1` and checks in
   `output/v101-engineering/{native,rebuild,sources}`. Use `--review` and
   `--work` to select equivalent restricted inputs.

~~~sh
python tools/full_release.py check-hold
python tools/full_release.py rehearse output/v101-engineering/rehearsal
python tools/full_release.py verify-rehearsal output/v101-engineering/rehearsal
~~~

Rehearsal regenerates and compares the source selection, checks evidence,
reinspects the local image, exports the platform manifest, signs the release
record with a disposable in-memory key and copies both OCI artifacts between
local layouts. It downloads the source layers locally with ORAS and checks
every signature and hash. The key is discarded. Rehearsal signatures have
a distinct purpose and cannot authorize a release. The rehearsal key stored
alongside its files provides a consistency check only.

The intended recipient files are explicitly listed in `payload/release.json`
plus that record and its detached signature. The record includes the
platform manifest digest, source part hashes, SBOM, checksums, library
instructions and [access guide](SOURCE_ACCESS.md). The announcement must
pin both OCI digests. The original private index includes a separate
build attestation and has a different digest. The OCI source digest covers
the signature, so it is recorded separately in the decision to avoid a
circular hash. Keep `inspection/`, `evidence.json`, `pending.json`,
`source-manifest.json`, native inputs and all clearance records private.

## Decisions for the company and qualified reviewer

Request a written decision for MAYUSHKA TECHNOLOGIES (OPC) PRIVATE LIMITED
covering this exact free, offline, publicly downloadable Linux image, the
source selection, downstream redistribution and intended territories. A
worldwide anonymous download needs a decision covering that scope. Record
restrictions and decline publication if this channel cannot honor them.

* **HEVC.** Ask about HEIC still-image decoding with libheif 1.23.7 and
  libde265 1.1.3. No x265 encoder is included. Describe the free download,
  use by businesses, possible mirrors and any paid offerings separately.
  Request the applicable patent programs, territories, exclusions, reporting
  duties, fees and downstream coverage. See the [Access Advance FAQ](https://accessadvance.com/faq/)
  and [contact channel](https://accessadvance.com/contact/). A response from
  one pool only addresses that pool. Keep the correspondence private.
* **Rights and source coverage.** Review GPL and LGPL versions and
  exceptions, static Haskell and GCC runtime linkage, Java and model terms,
  PDFium dependencies, third-party fixtures inside selected archives,
  packaging changes, notices, replacement and debugging rights. Reconcile
  each inclusion and exclusion in the private manifest. Review evidence of
  the actual upstream compilation process for the
  [GCC runtime exception](https://www.gnu.org/licenses/gcc-exception-3.1.html).
  Require additional permission, source materials or a new build wherever
  necessary. Repeat checks for any changed bytes.
* **Delivery.** Confirm the proposed same-repository OCI access, no-cost
  downloads, source retention and recovery arrangements satisfy each
  applicable license. Test again after publication and throughout the
  required availability period. Retain exact source copies and signed
  mappings even if a tag changes. Suspend further binary distribution if
  access fails and restore the approved sources promptly.

## Controlled release after clearance

There is no automatic full image publisher or registry credential in CI.
Use a controlled release host, trusted checkout and exclusive registry
writer. Public registry operation requires separate maintainer authorization.
The steps below explain a future release. Leave the checked-in hold intact
throughout private review.

1. After initial legal review prepare a new unsigned candidate with
   `python tools/full_release.py prepare output/approved-candidate`.
   Verify the proposed recipient files and both build identities. The
   authorized release signer signs the **exact bytes** of
   `payload/release.json` using Ed25519. Write the 64 raw signature bytes
   to `payload/release.sig`. Retain private keys outside this repository and
   offline from the publication host. Supply the independent trusted
   32-byte public key as 64 lowercase hex characters.
2. Run `python tools/full_release.py seal output/approved-candidate --public-key TRUSTED_HEX_KEY`.
   Check both OCI digests and the evidence hash in `pending.json`.
   Compare to the legal review. Do not reuse any rehearsal record.
3. The company clearance officer records the final written decision in a
   separate `clearance.json` copied from this pending record. Record the
   reviewer, private decision reference and inclusive UTC approval and
   expiry dates as YYYY-MM-DD. Mark each applicable check true only after
   explicit approval of all scopes. An unresolved scope blocks release.
   Use a second independent Ed25519 key to sign the final file bytes into
   `clearance.sig`. Never place counsel correspondence in the source artifact.
4. In a separately authorized change on main review the hold in CI and
   the corresponding test. Pin both independently authenticated public
   keys and the SHA-256 of the exact clearance file in
   `full-release-policy.json`. Enable only for the authorized operation.
   The verifier rejects missing, expired, partial, modified, mismatched and
   rehearsal decisions. A changed source or binary requires a fresh review.
5. Use an existing, listable, public GHCR package namespace for
   `ghcr.io/mayushkatech/aidocprep`. Confirm the release operator can list
   tags and write packages. Arrange exclusive access to prevent another
   writer changing tags during the operation. Check [GitHub's registry
   guidance](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).
   The tool will stop if it cannot list tags. It never creates a namespace
   or changes its visibility.
6. Only after these checks run
   `python tools/full_release.py publish output/approved-candidate`.
   The tool checks both tags for conflicts and publishes the approved
   source artifact first. It resolves the tag without registry credentials
   or cached content, fetches every file by digest into an empty directory
   and verifies the signature and contents. Only then can it copy the
   approved image. It reads back the public image and checks every blob.
   An exact retry reuses matching tags. It refuses to replace different
   artifacts. A partial failure can leave an approved source or image
   visible. Inspect registry state before recovery. Restore the hold and
   revoke write access after the operation.
7. Verify from an independent network using the [recipient instructions](SOURCE_ACCESS.md)
   in the delivered artifact. Preserve the results and time. Publish the
   image digest, matching source digest, independently authenticated public
   key and instructions together. Keep registry access intact for the
   reviewed retention period. Do not announce any unverified artifact.

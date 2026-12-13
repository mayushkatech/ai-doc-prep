# AIDocPrep 1.0.1 for Linux amd64

Use this guide with the signed release record. A rehearsal has no public
release and grants no permission to distribute any files. The commands below
describe access after clearance and publication.

| Artifact | Reference |
| --- | --- |
| Image | `ghcr.io/mayushkatech/aidocprep@IMAGE_DIGEST` |
| Matching source files, checksums and notices | `ghcr.io/mayushkatech/aidocprep:1.0.1-source` |

Use [ORAS](https://oras.land/docs/installation/) to download the source
artifact without a registry account. Check the resolved digest against the
source digest in the release announcement. Download by digest into a new
directory. Replace the uppercase arguments with the published values.

~~~sh
oras resolve ghcr.io/mayushkatech/aidocprep:1.0.1-source
oras pull ghcr.io/mayushkatech/aidocprep@SOURCE_DIGEST -o download
python tools/full_release.py verify-download download --public-key TRUSTED_HEX_KEY --image-digest IMAGE_DIGEST
docker pull ghcr.io/mayushkatech/aidocprep@IMAGE_DIGEST
~~~

Run the verifier from a trusted checkout with Python 3.14 and cryptography.
Obtain the release public key through an independent trusted channel. The
detached Ed25519 signature `release.sig` covers the exact bytes of
`release.json`, including the image manifest digest and SHA-256 of every
asset. `SHA256SUMS` also supports `sha256sum -c SHA256SUMS` in the download
directory. A checksum alone does not authenticate a release.

Extract each numbered source tar into the same empty directory. Open
`SOURCE_POLICY.md` there for the contents and modifications. Extract
`aidocprep-build-inputs.zip` separately for the original application and
container build scripts. Keep `licenses/` with the sources. The component
inventory is `full.cdx.json`. See `NATIVE.md` and the extracted
`container/heif/README.md` for rebuilding and testing compatible libraries.
The application, libraries, models and other inputs have separate terms.
Retain all applicable notices and rights to modify, replace and debug the
covered components.

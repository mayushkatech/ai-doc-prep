"""Project-authored password-boundary inputs for RTF, ODT and ODP case 177."""

from base64 import b64encode, b64decode
from hashlib import pbkdf2_hmac, sha256
from zlib import compress

from fixtures import archive


# Frozen because pyzipper chooses a fresh salt. The password is "fixture-only".
# test_parity_rights verifies both the complete plaintext and the sibling.
RTF_ENVELOPE = b64decode(
    "UEsDBBQAAQBjAAAAIVAAAAAAPQAAACEAAAALAAsAcHJpdmF0ZS5ydGYBmQcAAgBBRQMAAHxhRcNMNB8r"
    "dYWUiMLpl7mZkJihb+xuyYj49aov2frrw8xKI679IEli3jhLbidOxAfXGEPYSP7L51WzRaNQSwMEFAAA"
    "AAAAAAAhUL90op0QAAAAEAAAAAcAAABFTkQudHh0UmVhZGFibGUgc2libGluZ1BLAQIUABQAAQBjAAAA"
    "IVAAAAAAPQAAACEAAAALAAsAAAAAAAAAAACAAQAAAABwcml2YXRlLnJ0ZgGZBwACAEFFAwAAUEsBAhQA"
    "FAAAAAAAAAAhUL90op0QAAAAEAAAAAcAAAAAAAAAAAAAAIABcQAAAEVORC50eHRQSwUGAAAAAAIAAgB5"
    "AAAApgAAAAAA"
)


def encrypted_odf(fmt):
    """Wrap a minimal original document in an ODF package with encrypted content."""
    from Cryptodome.Cipher import AES
    from Cryptodome.Util.Padding import pad

    kind = {"ODT": "text", "ODP": "presentation"}[fmt]
    media = "application/vnd.oasis.opendocument." + kind
    ns = "urn:oasis:names:tc:opendocument:xmlns:"
    xml = (f'<office:document-content xmlns:office="{ns}office:1.0" office:version="1.3">'
           f'<office:body><office:{kind}/></office:body></office:document-content>').encode()
    content = compress(xml, wbits=-15)
    # Public, deterministic test vectors only. There are no private credentials.
    salt = sha256(("test salt " + fmt).encode()).digest()[:16]
    iv = sha256(("test iv " + fmt).encode()).digest()[:16]
    key = pbkdf2_hmac("sha1", sha256(b"fixture-only").digest(), salt, 10000, 32)
    encrypted = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(content, 16))
    checksum = b64encode(sha256(content[:1024]).digest()).decode()
    manifest = (
        f'<manifest:manifest xmlns:manifest="{ns}manifest:1.0" manifest:version="1.3">'
        f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{media}"/>'
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml" '
        f'manifest:size="{len(xml)}"><manifest:encryption-data manifest:checksum="{checksum}" '
        'manifest:checksum-type="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#sha256-1k">'
        '<manifest:algorithm manifest:algorithm-name="http://www.w3.org/2001/04/xmlenc#aes256-cbc" '
        f'manifest:initialisation-vector="{b64encode(iv).decode()}"/>'
        '<manifest:start-key-generation manifest:start-key-generation-name="http://www.w3.org/2000/09/xmldsig#sha256" '
        'manifest:key-size="32"/>'
        '<manifest:key-derivation manifest:key-derivation-name="PBKDF2" manifest:key-size="32" '
        f'manifest:iteration-count="10000" manifest:salt="{b64encode(salt).decode()}"/>'
        '</manifest:encryption-data></manifest:file-entry></manifest:manifest>'
    )
    return archive([("mimetype", media.encode(), 0), ("content.xml", encrypted, 0),
                    ("META-INF/manifest.xml", manifest.encode(), 8)])

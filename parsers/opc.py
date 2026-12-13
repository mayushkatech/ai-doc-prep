"""Package-root and part-relative Office relationships."""
import posixpath
from urllib.parse import unquote, urlsplit

from defusedxml import ElementTree as ET

from .common import ParseError


def relationships(z, owner, *, unique=False):
    path = posixpath.join(posixpath.dirname(owner), "_rels", posixpath.basename(owner) + ".rels")
    if path not in z.NameToInfo:
        return {}
    if z.getinfo(path).file_size > 80 * 1024**2:
        raise ParseError("limit", "Office relationships exceed 80 MB.")
    result = {}
    for rel in ET.fromstring(z.read(path)):
        key = rel.get("Id")
        # Workbook sheet identities must not silently take the last duplicate.
        result[key] = None if unique and key in result else rel
    return result


def main_part(z, default):
    for rel in relationships(z, "").values():
        if rel.get("Type", "").endswith("/officeDocument") and rel.get("TargetMode") != "External":
            return member_path("", rel.attrib["Target"])
    return default


def member_path(part, target):
    url = urlsplit(target)
    if url.scheme or url.netloc:
        raise ValueError("External resource")
    path = posixpath.normpath(posixpath.join(posixpath.dirname(part), unquote(url.path))).lstrip("/")
    if path == ".." or path.startswith("../"):
        raise ValueError("Resource outside the package")
    return path

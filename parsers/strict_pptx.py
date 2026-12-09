"""Adapt Strict OOXML namespace names for the python-pptx reader."""
import io
from zipfile import ZipFile

from lxml import etree

from .common import ParseError, archive
from .opc import relationships


STRICT = "http://purl.oclc.org/ooxml/"
TRANSITIONAL = "http://schemas.openxmlformats.org/"


def equivalent(uri):
    if not uri.startswith(STRICT):
        return uri
    family, _, rest = uri[len(STRICT):].partition("/")
    return TRANSITIONAL + family + "/2006/" + rest


def qname(name):
    if not name.startswith("{" + STRICT):
        return name
    uri, local = name[1:].split("}", 1)
    return "{" + equivalent(uri) + "}" + local


def translate_xml(data):
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, load_dtd=False,
                                                  no_network=True, remove_comments=True, remove_pis=True))
    if root.getroottree().docinfo.doctype:
        raise ParseError("unsupported", "DTD declarations in Strict Office XML parts are unsupported.")
    # Rebuild namespace declarations as well as expanded names. Some Office
    # attributes (e.g. mc:Requires) refer to a prefix only in their value.
    nodes = {}
    for source in root.iter():
        if not isinstance(source.tag, str):
            continue
        parent = source.getparent()
        ns = {k: equivalent(v) for k, v in source.nsmap.items()
              if parent is None or parent.nsmap.get(k) != v}
        dest = (etree.Element(qname(source.tag), nsmap=ns) if parent is None
                else etree.SubElement(nodes[parent], qname(source.tag), nsmap=ns))
        for key, value in source.attrib.items():
            if ((key == "Type" and source.tag.endswith("}Relationship")) or
                    (key == "uri" and source.tag.endswith("}graphicData"))):
                value = equivalent(value)
            dest.set(qname(key), value)
        dest.text, dest.tail = source.text, source.tail
        nodes[source] = dest
    return etree.tostring(nodes[root], encoding="UTF-8", xml_declaration=True)


def presentation_stream(data):
    with archive(data) as original:
        if not any(r.get("Type", "").startswith(STRICT) for r in relationships(original, "").values()):
            return io.BytesIO(data)
        stream = io.BytesIO()
        with ZipFile(stream, "w") as out:
            for part in original.infolist():
                payload = original.read(part)
                if part.filename.endswith((".xml", ".rels")):
                    payload = translate_xml(payload)
                out.writestr(part.filename, payload)
        stream.seek(0)
        return stream

"""Interactive PDF structures in addition to painted page content."""
import io

from pypdf import PdfReader
from pypdf.errors import PdfReadError

READER_ERRORS = (PdfReadError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError)


def pdf_metadata(data, report):
    try:
        reader = PdfReader(io.BytesIO(data))
        for name, field in (reader.get_fields() or {}).items():
            kind = field.get("/FT")
            if not kind:
                continue
            item = {"type": "form_control", "text": str(name), "field_name": str(name),
                    "field_type": str(kind).lstrip("/")}
            value = field.get("/V")
            if isinstance(value, list):
                item["value"] = [str(v) for v in value]
            elif value is not None and not isinstance(value, dict):
                item["value"] = str(value)
            if kind == "/Btn":
                flags = int(field.get("/Ff") or 0)
                if flags & (1 << 16):
                    item["control_type"] = "pushbutton"
                elif flags & (1 << 15):
                    item["control_type"] = "radio"
                else:
                    item["control_type"] = "checkbox"
                    widget = field.indirect_reference.get_object()
                    state = value if value is not None else widget.get("/AS")
                    if state is not None:
                        item["checked"] = str(state) != "/Off"
            if field.get("/TU"):
                item["label"] = str(field["/TU"])
            try:
                pages = sorted({p.page_number + 1 for p in reader.get_pages_showing_field(field)})
            except READER_ERRORS:
                pages = []
                report.skip(f"Could not locate PDF field {name} on a page.")
            if pages:
                item.update(page=pages[0], pages=pages)
            yield item

        pending = [(entry, 1) for entry in reversed(reader.outline)]
        while pending:
            entry, level = pending.pop()
            if isinstance(entry, list):
                pending.extend((child, level + 1) for child in reversed(entry))
                continue
            page = reader.get_destination_page_number(entry)
            if entry.title and page is not None and page >= 0:
                yield {"type": "bookmark", "text": str(entry.title), "level": level, "page": page + 1}

        for number, page in enumerate(reader.pages, 1):
            for ref in page.annotations or ():
                annot = ref.get_object()
                kind = annot.get("/Subtype")
                action = annot.get("/A")
                action = action.get_object() if action else {}
                if kind == "/Link" and action.get("/S") == "/URI" and action.get("/URI"):
                    target = str(action["/URI"])
                    yield {"type": "link", "page": number, "text": str(annot.get("/Contents") or target),
                           "href": target}
                elif kind in ("/Text", "/FreeText") and annot.get("/Contents"):
                    yield {"type": "annotation", "page": number, "annotation_type": str(kind)[1:],
                           "text": str(annot["/Contents"])}
    except READER_ERRORS as exc:
        report.skip(f"Could not finish reading PDF forms, bookmarks or annotations: {exc}")

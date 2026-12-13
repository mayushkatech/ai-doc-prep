"""Downstream SDK extension probes, shared by CI and the wheel rehearsal."""

from io import BytesIO


def check_custom_reader():
    from aidocprep import Converter, ParserSpec, create_converter

    calls = []

    def loader():
        calls.append("loader")

        def read(data, context):
            calls.append((context.name, context.format, context.top_level))
            yield {"type": "paragraph", "text": data.removeprefix(b"DEMO!").decode()}

        return read

    reader = create_converter(
        "demo", parsers={"demo": ParserSpec("external-demo", loader)},
        detectors=[("demo", lambda name, data: data.startswith(b"DEMO!"))],
        ocr="off", preview=False,
    )
    assert isinstance(reader, Converter)
    assert not calls, calls
    doc = reader.convert("reference", b"DEMO!Amount 42")
    assert calls == ["loader", ("reference", "demo", True)], calls
    assert (doc["status"], doc["format"], doc["parser"]) == ("complete", "demo", "external-demo"), doc
    assert doc["elements"] == [{"id": "e1", "type": "paragraph", "text": "Amount 42"}], doc
    return doc


def check_ocr_provider():
    from PIL import Image

    from aidocprep import ParseError, create_converter

    png = BytesIO()
    image = Image.new("RGB", (32, 20), "white")
    image.putpixel((2, 2), (0, 0, 0))
    image.save(png, format="PNG")

    calls = []

    def factory():
        calls.append("factory")

        def recognize(bitmap):
            calls.append(bitmap.size)
            yield {"text": "OCR 0042", "bbox": (2, 2, 24, 15), "confidence": 92}

        return recognize

    reader = create_converter(["txt", "png"], ocr=factory, preview=False)
    reader.convert("native.txt", b"Native text")
    assert not calls, calls
    doc = reader.convert("image.png", png.getvalue())
    assert calls == ["factory", (32, 20)], calls
    assert (doc["status"], doc["parser"]) == ("complete", "custom-ocr"), doc
    [element] = doc["elements"]
    assert (element["id"], element["page"], element["text"], element["method"]) == (
        "e1", 1, "OCR 0042", "ocr",
    ), element
    assert tuple(element["bbox"]) == (2, 2, 24, 15), element
    assert element["ocr_confidence"] == 92, element

    wrong = create_converter("png", ocr=lambda: None, preview=False)
    try:
        wrong.convert("image.png", png.getvalue())
    except ParseError as error:
        assert (error.code, error.fmt) == ("provider", "png"), error
    else:
        raise AssertionError("Invalid OCR factory was accepted")
    return doc

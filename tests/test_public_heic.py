"""Exercise local additional readers and, optionally, the private full build."""

import argparse
import http.client
from importlib.util import find_spec
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile


# The image reader detects the container brand before looking for a decoder.
BRAND = b"\x00\x00\x00\x14ftypheic\x00\x00\x00\x00mif1"


def sample():
    from PIL import Image

    image = Image.new("RGB", (96, 64), "white")
    image.paste("black", (0, 0, 48, 64))
    return image


def encode_heic():
    # Host only. No HEIC fixture or encoder is installed in either image.
    from pillow_heif import from_pillow

    data = BytesIO()
    from_pillow(sample()).save(data)
    return data.getvalue()


class OptionalHeic(unittest.TestCase):
    def check_readers(self, data):
        import app
        from converter import create_converter

        with app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .05})
            thread.start()
            try:
                for endpoint, name in (("workspace", "photo.heic"), ("document", "upload")):
                    client = http.client.HTTPConnection(*server.server_address, timeout=10)
                    try:
                        client.request("POST", f"/api/{endpoint}?name={name}", data,
                                       {"Content-Type": "application/octet-stream"})
                        response = client.getresponse()
                        self.assertEqual(response.status, 422)
                        body = json.load(response)
                        self.assertEqual((body["code"], body["format"]), ("dependency", "heic"))
                        self.assertIn("pillow-heif", body["error"])
                    finally:
                        client.close()
            finally:
                server.shutdown()
                thread.join()

        convert = create_converter(ocr="off", preview=False).convert
        png = BytesIO()
        sample().save(png, format="PNG")
        self.assertEqual(convert("photo.heic", png.getvalue())["format"], "png")
        archive = BytesIO()
        with ZipFile(archive, "w") as output:
            output.writestr("photo.heic", data)
            output.writestr("notes.txt", "Keep this text")
        result = convert("photos.zip", archive.getvalue())
        self.assertEqual(result["status"], "partial")
        self.assertIn("pillow-heif", " ".join(result["warnings"]))
        self.assertEqual(result["elements"][0]["text"], "Keep this text")

    def check_optional(self, data):
        from converter import create_converter

        convert = create_converter(ocr="off", preview=False).convert
        for name in ("photo.heic", "upload"):
            result = convert(name, data)
            self.assertEqual(result["format"], "heic")
            self.assertEqual(result["elements"][0]["pixel_size"], [96, 64])

    def test_missing_heic_decoder_preserves_other_documents(self):
        with patch.dict(sys.modules, {"pillow_heif": None}):
            self.check_readers(BRAND)

    def test_installed_heic_decoder_reads_named_and_anonymous_files(self):
        self.check_optional(encode_heic())


def probe(image, mode, data):
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", "--", image], text=True).strip()
    script = Path(__file__).read_text(encoding="utf8")
    subprocess.run(["docker", "run", "--rm", "-i", "--network=none", "--pull=never",
                    "--read-only", "--tmpfs", "/tmp", "--cap-drop=ALL", "--entrypoint", "python",
                    image_id, "-B", "-c", script, mode], check=True, input=data, timeout=90)
    print(f"{mode} HEIC check passed for {image_id}")


if __name__ == "__main__":
    if sys.argv[1:] == ["readers"]:
        if find_spec("pillow_heif") is not None:
            raise SystemExit("The additional readers image unexpectedly contains pillow-heif")
        OptionalHeic().check_readers(sys.stdin.buffer.read())
    elif sys.argv[1:] == ["optional"]:
        OptionalHeic().check_optional(sys.stdin.buffer.read())
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--readers", required=True, help="Local additional readers build without HEIC")
        parser.add_argument("--optional", help="Private full build with HEIC. Requires pillow-heif on the test host.")
        args = parser.parse_args()
        payload = encode_heic() if args.optional else BRAND
        probe(args.readers, "readers", payload)
        if args.optional:
            probe(args.optional, "optional", payload)
